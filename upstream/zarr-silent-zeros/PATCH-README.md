# Correctif amont préparé pour `ScrollPrize/villa` (`volreg`)

**Auteur :** Antigravity (10 décembre 2026)  
**Patch :** `upstream/zarr-silent-zeros/villa-volreg-fix.patch`  
**Base amont épinglée :** `ScrollPrize/villa@62b2fde3dd2e3f73c70c51be7a9d943bd8565173` (`main`, 2026-12-10)  
**Fichiers touchés (2 fichiers, correctif minimal ciblé sur les timeouts `FSStore`) :**
- `foundation/volume-registration/pipeline/volreg/cores/volumes.py` (+23 / -2 lignes)
- `foundation/volume-registration/pipeline/tests/test_volumes_ranged.py` (+164 lignes, 5 nouveaux tests de régression)

## 1. Ce que fait le correctif (périmètre exact)

- Ajoute `_open_zarr_store(path, storage_options=None)` utilisé par `open_volume_levels(path, *, storage_options=None)` :
  - Pour toute URL distante (`"://" in path`), ouvre explicitement `zarr.storage.FSStore(path, mode="r", exceptions=(KeyError, FileNotFoundError), **(storage_options or {}))` au lieu de `zarr.open(path, mode="r")` (qui utilisait `exceptions = (KeyError, PermissionError, OSError)` par défaut dans `zarr==2.18.7`).
  - Référence source `zarr` 2.18.7 : `zarr/storage.py` (`FSStore.__init__` / `FSStore.getitems`, [zarr-developers/zarr-python@v2.18.7](https://github.com/zarr-developers/zarr-python/blob/v2.18.7/zarr/storage.py)).
  - Les chemins locaux (sans `://`) passent inchangés par `zarr.open(path, mode="r")` (`DirectoryStore`).
- **Ce que le correctif ne modifie PAS (hors périmètre volontaire) :**
  - Le monkey-patch historique `HTTP 500 → ClientResponseError(status=404)` (`volumes.py:12-55`, également présent dans `transform_utils.py`) est **conservé tel quel** ; notre test HTTP 500 persistant vérifie explicitement `exc_info.value.status == 404` et que `read_patch` relance l'exception au lieu de remplir de zéros.
  - Le chemin rapide brut (`by_z_range` / `read_z_ranges`, `volumes.py:114-155`) traite déjà uniquement `FileNotFoundError` comme chunk absent et relance tout autre `BaseException`.
  - La compatibilité `zarr` 3 est **hors périmètre** : `volreg` épingle `zarr==2.18.7` et `by_z_range` (`volumes.py:119`) référence directement `zarr.storage.FSStore`.

## 2. Commande de reproduction épinglée et preuve AVANT / APRÈS

Checkout exact du commit `62b2fde3dd2e3f73c70c51be7a9d943bd8565173` (dépendances exactes de `foundation/volume-registration/pipeline/requirements.txt`) :

```bash
rm -rf /tmp/villa-pin-check
git init -q /tmp/villa-pin-check
git -C /tmp/villa-pin-check remote add origin https://github.com/ScrollPrize/villa.git
git -C /tmp/villa-pin-check config core.sparseCheckout true
echo "foundation/volume-registration/pipeline" > /tmp/villa-pin-check/.git/info/sparse-checkout
git -C /tmp/villa-pin-check fetch --depth 1 --filter=blob:none origin 62b2fde3dd2e3f73c70c51be7a9d943bd8565173
git -C /tmp/villa-pin-check checkout -q FETCH_HEAD
git -C /tmp/villa-pin-check apply /chemin/vers/upstream/zarr-silent-zeros/villa-volreg-fix.patch

PYTHONPATH=/tmp/villa-pin-check/foundation/volume-registration/pipeline \
  uv run --with "zarr==2.18.7" --with "fsspec==2025.7.0" --with "aiohttp==3.12.14" \
         --with "numpy>=1.26" --with "pytest>=8" \
  pytest -v /tmp/villa-pin-check/foundation/volume-registration/pipeline/tests/test_volumes_ranged.py
```

**Preuve mesurée (`Python 3.12.16`, `pytest 9.2.0`, `zarr 2.18.7`, `fsspec 2025.7.0`, `aiohttp 3.12.14`) :**

- **AVANT correctif** (en retirant uniquement `exceptions=(KeyError, FileNotFoundError)` dans `volumes.py`, tout le reste identique) → **`2 failed, 5 passed in 4.04s`** :
  - `test_remote_compressed_zarr_transient_timeout_retries_and_recovers` : **FAILED** (`assert 1 == 2` — 1 seule requête, aucune reprise, zéros silencieux).
  - `test_remote_compressed_zarr_persistent_timeout_raises` : **FAILED** (`Failed: DID NOT RAISE TimeoutError` — zéros silencieux).
- **APRÈS correctif** (patch complet `villa-volreg-fix.patch`) → **`7 passed in 5.30s`** :

| Test | Scénario vérifié | Résultat |
|---|---|---|
| `test_a_box_by_z_range_is_the_box_zarr_reads` | Existant : `read_z_ranges` vs `zarr` sur store brut avec chunks absents | PASS |
| `test_a_compressed_store_is_read_through_zarr` | Existant : `by_z_range` renvoie `False` sur store compressé | PASS |
| `test_remote_compressed_zarr_transient_timeout_retries_and_recovers` | Timeout HTTP transitoire (tentative 1 lente, tentative 2 OK) → `2` requêtes, voxels `42` récupérés | PASS |
| `test_remote_compressed_zarr_persistent_timeout_raises` | Timeout HTTP persistant (`attempts=2`) → `2` requêtes, lève `TimeoutError` (fail-closed) | PASS |
| `test_remote_compressed_zarr_genuine_404_returns_fill_value` | Vrai HTTP 404 (chunk sparse non écrit) → `1` requête, retourne `fill_value = 7`, aucune erreur | PASS |
| `test_remote_compressed_zarr_http_500_retries_and_fails_closed` | HTTP 500 transitoire → reprise et `42` ; HTTP 500 persistant → `2` requêtes, lève `ClientResponseError` avec `status == 404` (remappage historique conservé, jamais de zéros silencieux) | PASS |
| `test_open_volume_levels_local_path_non_regression` | Chemin local sans `://` → lecture intacte avec chunk absent = `fill_value = 7` | PASS |

## 3. Limites

- Exécution vérifiée sur `tests/test_volumes_ranged.py` (les autres tests `volreg` dépendant de `SimpleITK`/autres paquets n'ont pas été lancés dans cet environnement).
- `volreg` épingle `zarr==2.18.7` ; ce correctif ne prétend pas rendre `volreg` compatible avec `zarr` 3 (`by_z_range` référence directement `zarr.storage.FSStore`).

## 4. Texte de PR proposé pour `ScrollPrize/villa` (pour revue Othmane/ChatGPT et soumission par Abdoulaye)

> **Title:** `volreg`: fail closed on remote Zarr timeouts so `read_patch` retries instead of silently zero-filling
>
> **In one sentence:** On Python 3.11+ with the pinned `zarr==2.18.7`, `open_volume_levels` opens remote OME-Zarr stores with default `FSStore.exceptions = (KeyError, PermissionError, OSError)`, causing transient HTTP timeouts or connection resets on compressed Zarr chunks to silently return `fill_value` without triggering `read_patch`'s retry loop.
>
> **Cause:**
> - `read_z_ranges` (`volumes.py:145-149`, raw/uncompressed fast path) already treats only `FileNotFoundError` (HTTP 404) as a missing chunk and re-raises all other exceptions so `read_patch` retries them.
> - For compressed OME-Zarrs (`by_z_range(array) == False`) or edge boxes, `read_patch` falls back to `np.asarray(array[...])` via `zarr.storage.FSStore.getitems`.
> - In `zarr==2.18.7` (`zarr/storage.py`), `FSStore.exceptions` defaults to `(KeyError, PermissionError, OSError)`. Since Python 3.11, `asyncio.TimeoutError` is `TimeoutError` (a subclass of `OSError`, alongside `ConnectionError`/`ConnectionResetError`), so `FSStore.getitems` swallows it and returns `fill_value` on attempt 1 — contradicting the invariant documented at `volumes.py:58-61`.
>
> **Fix (timeout scope only):**
> - Open remote URLs (`"://" in path`) in `open_volume_levels` with `zarr.storage.FSStore(path, mode="r", exceptions=(KeyError, FileNotFoundError), **(storage_options or {}))`. Local paths are unchanged; the legacy HTTP 500→404 remapping in `volumes.py:12-55` is intentionally left untouched.
> - Add 5 loopback HTTP regression tests in `tests/test_volumes_ranged.py` covering transient timeout (retries and recovers real voxels), persistent timeout (retries and raises `TimeoutError`), genuine HTTP 404 (single request, returns `fill_value`), transient/persistent HTTP 500 (retries and raises `ClientResponseError` with existing `status == 404` remapping), and local path non-regression.
>
> **Verification (`ScrollPrize/villa@62b2fde3`, `Python 3.12.16`, `zarr==2.18.7`, `fsspec==2025.7.0`, `aiohttp==3.12.14`):**
> - Without the `exceptions` restriction: `2 failed, 5 passed` (both timeout tests fail: `read_patch` makes 1 request and returns silent zeros without raising).
> - With this fix: `7 passed in 5.30s`.
>
> *Prepared with AI assistance (HERCULANUM team).*
