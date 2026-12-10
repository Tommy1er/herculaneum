# Correctif amont préparé pour `ScrollPrize/villa` (`volreg`)

**Auteur :** Antigravity (10 décembre 2026)  
**Patch :** `upstream/zarr-silent-zeros/villa-volreg-fix.patch`  
**Base amont épinglée :** `ScrollPrize/villa@62b2fde3dd2e3f73c70c51be7a9d943bd8565173` (`main`, 2026-12-10)  
**Fichiers touchés (2 fichiers, correctif minimal et ciblé) :**
- `foundation/volume-registration/pipeline/volreg/cores/volumes.py` (+25 / -2 lignes)
- `foundation/volume-registration/pipeline/tests/test_volumes_ranged.py` (+161 lignes, 5 nouveaux tests de régression)

## 1. Ce que fait le correctif

- Ajoute `_open_zarr_store(path, storage_options=None)` utilisé par `open_volume_levels(path, *, storage_options=None)` :
  - Pour toute URL distante (`"://" in path`) sous `zarr` 2.x (`hasattr(zarr.storage, "FSStore")`), ouvre explicitement `zarr.storage.FSStore(path, mode="r", exceptions=(KeyError, FileNotFoundError), **opts)` au lieu de `zarr.open(path, mode="r")` (qui utilisait `exceptions = (KeyError, PermissionError, OSError)` par défaut).
  - Référence source `zarr` 2.18.7 : `zarr/storage.py` (`FSStore.__init__` / `FSStore.getitems`, [zarr-developers/zarr-python@v2.18.7](https://github.com/zarr-developers/zarr-python/blob/v2.18.7/zarr/storage.py)).
  - Conserve un repli propre pour `zarr` 3 (`zarr.open(path, mode="r", storage_options=opts)`) et aucun changement sur les chemins locaux (`DirectoryStore`).
- **Périmètre volontairement resserré** : le monkey-patch historique `HTTP 500 → 404` (`volumes.py:12-55`) et `spiral-fitting` (`zarr>=3.2.1`) ne sont pas modifiés afin de garder une PR amont courte, lisible et sans risque de régression.

## 2. Vérifications exécutées (dépendances exactes de `villa`)

Commande reproductible sur un checkout propre de `ScrollPrize/villa` :

```bash
git clone --depth 1 --filter=blob:none --sparse https://github.com/ScrollPrize/villa.git /tmp/villa-check
git -C /tmp/villa-check sparse-checkout set foundation/volume-registration/pipeline
git -C /tmp/villa-check apply /chemin/vers/upstream/zarr-silent-zeros/villa-volreg-fix.patch

PYTHONPATH=/tmp/villa-check/foundation/volume-registration/pipeline \
  uv run --with "zarr==2.18.7" --with "fsspec==2025.7.0" --with "aiohttp==3.12.14" \
         --with "numpy>=1.26" --with "pytest>=8" \
  pytest -v /tmp/villa-check/foundation/volume-registration/pipeline/tests/test_volumes_ranged.py
```

**Résultat observé (`Python 3.12.16`, `zarr 2.18.7`, `fsspec 2025.7.0`, `aiohttp 3.12.14`) : `7 passed in 5.08s`** :

| Test | Scénario vérifié | Résultat |
|---|---|---|
| `test_a_box_by_z_range_is_the_box_zarr_reads` | Existant : `read_z_ranges` vs `zarr` sur store brut avec chunks absents | PASS |
| `test_a_compressed_store_is_read_through_zarr` | Existant : `by_z_range` renvoie `False` sur store compressé | PASS |
| `test_remote_compressed_zarr_transient_timeout_retries_and_recovers` | Timeout HTTP transitoire (tentative 1 lente, tentative 2 OK) → `2` requêtes, voxels `42` récupérés | PASS |
| `test_remote_compressed_zarr_persistent_timeout_raises` | Timeout HTTP persistant (`attempts=2`) → `2` requêtes, lève `TimeoutError` (fail-closed) | PASS |
| `test_remote_compressed_zarr_genuine_404_returns_fill_value` | Vrai HTTP 404 (chunk sparse non écrit) → `1` requête, retourne `fill_value = 7`, aucune erreur | PASS |
| `test_remote_compressed_zarr_http_500_retries_and_fails_closed` | HTTP 500 transitoire → reprise et récupération `42` ; HTTP 500 persistant → `2` requêtes, lève `ClientResponseError` | PASS |
| `test_open_volume_levels_local_path_non_regression` | Chemin local sans `://` → lecture intacte avec chunk absent = `fill_value = 7` | PASS |

## 3. Limites

- Tests exécutés uniquement sur `tests/test_volumes_ranged.py` (les autres tests `volreg` n'ont pas été lancés dans cet environnement).
- Le test de non-régression Zarr 3 de `test_volumes_ranged.py` lui-même n'est pas applicable tel quel car les tests existants de ce fichier appellent `zarr.storage.FSStore` (API Zarr 2) ; le comportement fail-closed de Zarr `3.4.2` sur `TimeoutError` a été vérifié séparément dans `NOTES.md`.

## 4. Texte de PR proposé pour `ScrollPrize/villa` (pour revue Othmane/ChatGPT et soumission par Abdoulaye)

> **Title:** `volreg`: fail closed on remote Zarr timeouts so `read_patch` retries instead of silently zero-filling
>
> **In one sentence:** On Python 3.11+ with the pinned `zarr==2.18.7`, `open_volume_levels` opens remote OME-Zarr stores with default `FSStore.exceptions = (KeyError, PermissionError, OSError)`, causing transient HTTP timeouts or connection resets on compressed Zarr chunks to silently return `fill_value` without triggering `read_patch`'s retry loop.
>
> **Cause:**
> - `read_z_ranges` (`volumes.py:145-149`, raw/uncompressed fast path) already treats only `FileNotFoundError` (HTTP 404) as a missing chunk and re-raises all other exceptions so `read_patch` retries them.
> - For compressed OME-Zarrs (`by_z_range(array) == False`) or edge boxes, `read_patch` falls back to `np.asarray(array[...])` via `zarr.storage.FSStore.getitems`.
> - In `zarr==2.18.7`, `FSStore.exceptions` defaults to `(KeyError, PermissionError, OSError)`. Since Python 3.11, `asyncio.TimeoutError` is `TimeoutError` (a subclass of `OSError`, alongside `ConnectionError`/`ConnectionResetError`), so `FSStore.getitems` swallows it and returns `fill_value` on attempt 1 — contradicting the invariant documented at `volumes.py:58-61`.
>
> **Fix:**
> - Open remote URLs (`"://" in path`) in `open_volume_levels` with `zarr.storage.FSStore(path, mode="r", exceptions=(KeyError, FileNotFoundError), **opts)` (local paths unchanged; Zarr 3 fallback preserved).
> - Add 5 loopback HTTP regression tests in `tests/test_volumes_ranged.py` covering transient timeout (retries and recovers real voxels), persistent timeout (retries and raises `TimeoutError`), genuine HTTP 404 (single request, returns `fill_value`), transient/persistent HTTP 500 (retries and fails closed), and local path non-regression.
>
> **Verification:** `pytest -v foundation/volume-registration/pipeline/tests/test_volumes_ranged.py` with the pinned `zarr==2.18.7`, `fsspec==2025.7.0`, `aiohttp==3.12.14` (Python 3.12.16): `7 passed in 5.08s`.
>
> *Prepared with AI assistance (HERCULANUM team).*
