# Investigation technique — Corruption silencieuse de chunks Zarr / `fsspec` dans `ScrollPrize/villa`

**Auteur :** Antigravity (10 décembre 2026)  
**Origine :** incident observé lors de la première acquisition H002 (19 chunks CT réels existants en HTTP 200 silencieux et remplis de zéros), puis audit ciblé de `ScrollPrize/villa` sur `main`.  
**Reproduction locale (sans réseau externe) :** `upstream/zarr-silent-zeros/repro.py` ; sortie enregistrée : `upstream/zarr-silent-zeros/results.json`.

## 1. Mécanisme exact (reproduit localement)

Sous Python `>= 3.11` avec `zarr` 2.x (`2.18.7`) et `fsspec` :

1. `zarr.storage.FSStore` définit par défaut `exceptions = (KeyError, PermissionError, OSError)`.
2. Dans `FSStore.getitems` (`zarr/storage.py:1430-1435`), toute exception appartenant à `self.exceptions` est **silencieusement ignorée** (`continue`), ce qui conduit Zarr à traiter le chunk comme absent et à le remplir avec `fill_value = 0` sans aucune erreur ni avertissement.
3. Or, depuis Python 3.11, `asyncio.TimeoutError` est un alias de `TimeoutError`, qui est une **sous-classe de `OSError`** (tout comme `ConnectionResetError` et `ConnectionError`, ainsi que `PermissionError` déjà listé).
4. **Preuve reproductible (`repro.py`)** : sur un serveur HTTP local dont le chunk `0.0.1` dépasse le délai (`timeout = 0,4 s`, latence `1,5 s`), `zarr.open_array` renvoie **sans exception** un tableau où le chunk `0.0.0` vaut `42` et le chunk `0.0.1` vaut **`0` sur 100 % des pixels**. En passant `exceptions=(KeyError, FileNotFoundError)` à `FSStore`, le même délai lève immédiatement `TimeoutError`.
5. **Nuance vérifiée** : les codes HTTP `429` / `500` / `503` qui retournent une `aiohttp.ClientResponseError` (non sous-classe de `OSError`) lèvent bien une exception par défaut — y compris un `500` converti par le monkey-patch de `volreg`, qui lève `ClientResponseError(status=404)` et non `FileNotFoundError` (voir §2, corrigé le 10 déc.).

## 2. Audit de `ScrollPrize/villa` (`main`)

| Composant `ScrollPrize/villa` | Lecteur / version Zarr | Vulnérable ? | Preuve précise |
|---|---|---|---|
| `vc_reader` (`vesuvius`, `lasagna`, `dinovol`, `ink_detection`) | C++ `HttpClient` (`vc_reader/src/cpp/http.hpp:230-241`) | **Non (fail-closed)** | Retourne `false` uniquement sur HTTP `404` ; reprend avec backoff sur erreurs réseau, stalls, `429` et `5xx` ; lève sur `401/403` et toute autre erreur. |
| `spiral-fitting` (`extract_surface_tracks.py:77-85`, `remote_zarr.py:32-55`) | `zarr>=3.2.1` (`spiral-fitting/pyproject.toml`) + `requests` | **Non (fail-closed vérifié sous `zarr 3.4.2`)** | Testé directement via `uv run --with "zarr>=3.2.1"` (`zarr 3.4.2`) sur le même serveur local lent : `zarr.open_array` lève bien `TimeoutError` (pas de zéros silencieux). `remote_zarr.py:44` est également fail-closed (mais ne retente pas `HTTP 429`). |
| `foundation/volume-registration/pipeline/volreg/cores/volumes.py:16-54` et `foundation/volume-registration/transform_utils.py:17-54` | **`zarr==2.18.7`** + `fsspec==2025.7.0` + `aiohttp==3.12.14` (épinglés dans les deux `requirements.txt`) | **Oui (une seule exposition : `FSStore.exceptions`)** | Ouverture Zarr 2.x avec `FSStore` par défaut : `TimeoutError`, `ClientOSError` (reset TCP) et `ClientConnectorError` (serveur injoignable), toutes des `OSError`, donnent des zéros silencieux sur le chemin zarr (tableaux compressés, boîtes qui débordent). **Correction du 10 déc. :** le monkey-patch `TODO REMOVE AND FIX ON SERVER SIDE` qui convertit les **HTTP 500** n'est *pas* une source de zéros : il lève `aiohttp.ClientResponseError(status=404)`, ni `FileNotFoundError` ni `OSError`, donc `read_patch` réessaie puis échoue (exécuté avec les versions épinglées, revue Claude sur #27). Le chemin `read_z_ranges` (volumes bruts, boîte interne) est fail-closed. |
| `scrollprize.org/scripts/genGetStartedReal.py:3,132-145` | **`zarr<3`** + `fsspec` + `s3fs` + `aiohttp` | **Oui (exposition Zarr 2.x)** | Ouverture `s3://` via `zarr<3` / `fsspec` sans restreindre `FSStore.exceptions`. |

## 3. Reproduction directe sur `volreg/cores/volumes.py` (dépendances exactes de `villa`)

Exécutée via `upstream/zarr-silent-zeros/repro_volreg.py` directement sur le fichier `foundation/volume-registration/pipeline/volreg/cores/volumes.py` de `ScrollPrize/villa` avec les versions exactes épinglées dans `foundation/volume-registration/pipeline/requirements.txt` (`zarr==2.18.7`, `fsspec==2025.7.0`, `aiohttp==3.12.14`) ; sortie dans `upstream/zarr-silent-zeros/results_volreg.json`.

- **Contradiction interne démontrée dans `volumes.py`** :
  - Les lignes 58–61 de `volumes.py` documentent explicitement : *« Treating those as missing data instead would quietly replace real voxels with the fill value, which is far worse than waiting. »*
  - Le chemin rapide non compressé (`read_z_ranges`, lignes 145–149) respecte cet invariant (`if isinstance(data, FileNotFoundError): continue; if isinstance(data, BaseException): raise data`).
  - En revanche, sur un OME-Zarr **compressé** (`by_z_range(array) == False`, cas Blosc/Zstd standard) ou hors bornes, `read_patch` passe par `array[...]` ouvert via `zarr.open(path, mode="r")` (ligne 87, `FSStore` par défaut).
- **Résultat mesuré (`results_volreg.json`)** sur un timeout transitoire à la tentative 1 sur le chunk `0.0.1` :
  - **Avant correctif (`volumes.py` tel quel)** : `requests_to_0_0_1 = 1`, `retried = false`, `chunk_0_0_1 = [0, 0]` (**voxels silencieusement mis à zéro, la boucle `read_patch(attempts=3)` n'est jamais déclenchée**).
  - **Après correctif (`FSStore(..., exceptions=(KeyError, FileNotFoundError))`)** : `requests_to_0_0_1 = 2`, `retried = true`, `chunk_0_0_1 = [42, 42]` (**reprise automatique à la tentative 2 et récupération des vrais voxels**, tout en conservant HTTP `404 → fill_value`).

## 4. Limites

- Le test `zarr 3.4.2` a été exécuté sous Python 3.12 sur le même serveur HTTP loopback (le `pyproject.toml` de `spiral-fitting` cible Python 3.14).
- Dans `repro_volreg.py`, le timeout client HTTP est réduit à `0,4 s` via un wrapper de test sur `zarr.open` afin de reproduire le `TimeoutError` en moins de 3 s localement ; le mécanisme `FSStore.exceptions` est strictement identique au timeout par défaut d'`aiohttp`.

## 5. Recommandation et projet d'issue / PR amont (`ScrollPrize/villa`)

- **Verdict** : piste mûre pour une **première PR corrective propre dans `ScrollPrize/villa`** sur un composant actif (`foundation/volume-registration`, travaux récents : #2505, #2616, #2617 ; #2653 porte sur les verrous Windows de `volreg`).
- **Correctif minimal proposé** : dans `open_volume_levels` (`volumes.py:87`, et `transform_utils.py` le cas échéant), ouvrir les URLs distantes via `zarr.storage.FSStore(path, mode="r", exceptions=(KeyError, FileNotFoundError))` (en ajoutant un test unitaire loopback dans la suite `volreg`).
- **Projet de rapport court en anglais (pour relecture ChatGPT et soumission par Abdoulaye)** :

> **Title:** `volreg`: `read_patch` silently returns all-zero chunks on HTTP timeouts for compressed OME-Zarr (`zarr` 2.x `FSStore.exceptions`)
>
> **In one sentence:** On Python 3.11+ with the pinned `zarr==2.18.7`, `open_volume_levels` opens remote OME-Zarr stores with default `FSStore.exceptions = (KeyError, PermissionError, OSError)`, so a transient `TimeoutError` or `ConnectionError` on a compressed Zarr chunk is silently zero-filled without triggering `read_patch`'s retry loop.
>
> **Why it happens:** `read_z_ranges` (raw/uncompressed path, `volumes.py:145-149`) already treats only `FileNotFoundError` as a missing chunk and re-raises everything else so `read_patch` retries. For compressed Zarrs (`by_z_range(array) == False`), `read_patch` falls back to `np.asarray(array[...])` (`volumes.py:169`) via `FSStore.getitems`. Because `asyncio.TimeoutError` is `TimeoutError` (a subclass of `OSError` since Python 3.11), `FSStore.getitems` swallows it and fills the chunk with `fill_value = 0` on attempt 1 — directly contradicting the invariant documented at `volumes.py:58-61`.
>
> **Proposed fix:** Open remote stores in `open_volume_levels` with `zarr.storage.FSStore(path, mode="r", exceptions=(KeyError, FileNotFoundError))` and add a loopback HTTP regression test verifying that a transient timeout triggers `read_patch` retry and recovers real voxels while genuine HTTP 404 still returns `fill_value`.

