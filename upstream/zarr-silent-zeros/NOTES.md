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
5. **Nuance vérifiée** : les codes HTTP `429` / `500` / `503` qui retournent une `aiohttp.ClientResponseError` (non sous-classe de `OSError`) lèvent bien une exception par défaut — **sauf** lorsque du code les convertit en `404` / `FileNotFoundError` (voir ci-dessous).

## 2. Audit de `ScrollPrize/villa` (`main`)

| Composant `ScrollPrize/villa` | Lecteur / version Zarr | Vulnérable ? | Preuve précise |
|---|---|---|---|
| `vc_reader` (`vesuvius`, `lasagna`, `dinovol`, `ink_detection`) | C++ `HttpClient` (`vc_reader/src/cpp/http.hpp:230-241`) | **Non (fail-closed)** | Retourne `false` uniquement sur HTTP `404` ; reprend avec backoff sur erreurs réseau, stalls, `429` et `5xx` ; lève sur `401/403` et toute autre erreur. |
| `spiral-fitting` (`extract_surface_tracks.py:77-85`, `remote_zarr.py:32-55`) | `zarr>=3.2.1` (`spiral-fitting/pyproject.toml`) + `requests` | **Non testé sur Zarr 3** | `pyproject.toml` impose `zarr>=3.2.1` (et `python>=3.14`), pas `zarr` 2.x. `remote_zarr.py:44` est fail-closed mais ne retente pas `HTTP 429` (`status_code < 500: break`). |
| `foundation/volume-registration/pipeline/volreg/cores/volumes.py:16-54` et `foundation/volume-registration/transform_utils.py:17-54` | **`zarr==2.18.7`** + `fsspec==2025.7.0` + `aiohttp==3.12.14` (épinglés dans les deux `requirements.txt`) | **Oui (double exposition)** | (1) Ouverture Zarr 2.x avec `FSStore` par défaut (`TimeoutError`/`ConnectionError`/`PermissionError` → zéros silencieux) ; (2) **monkey-patch global** de `HTTPFileSystem._raise_not_found_for_status` qui convertit explicitement tout **HTTP 500** sur une URL contenant `"zarr"` en `404` (chunk manquant → zéros), avec commentaire `TODO REMOVE AND FIX ON SERVER SIDE`. |
| `scrollprize.org/scripts/genGetStartedReal.py:3,132-145` | **`zarr<3`** + `fsspec` + `s3fs` + `aiohttp` | **Oui (exposition Zarr 2.x)** | Ouverture `s3://` via `zarr<3` / `fsspec` sans restreindre `FSStore.exceptions`. |

## 3. Limites

- L'audit de `spiral-fitting` n'a pas réexécuté `zarr>=3.2.1` (environnement local en `zarr==2.18.7` / Python 3.12) ; le comportement de `FsspecStore` en Zarr 3 sur `TimeoutError` n'a pas été testé ici.
- Aucun test n'a été exécuté sur les scripts `foundation/volume-registration/` eux-mêmes (qui dépendent de `SimpleITK` et de données distantes).

## 4. Recommandation pour la suite (pour Abdoulaye et ChatGPT)

- **Bonne nouvelle pour la communauté :** le cœur moderne de `ScrollPrize/villa` (`vc_reader`, utilisé par `vesuvius`, `lasagna`, `dinovol` et `ink_detection`) est **déjà protégé** contre cette corruption silencieuse.
- **Piste de PR corrective réaliste mais ciblée :**
  1. `foundation/volume-registration/` (`volumes.py` et `transform_utils.py`) est **explicitement épinglé sur `zarr==2.18.7`** et cumule le piège `FSStore.exceptions` (`TimeoutError` → zéros) **et** un monkey-patch global convertissant `HTTP 500` en `404`.
  2. `spiral-fitting/remote_zarr.py:44` pourrait aussi bénéficier d'un correctif mineur propre pour retenter `HTTP 429` (rate limit) au lieu d'échouer immédiatement, et il reste à vérifier si `zarr>=3.2.1` dans `spiral-fitting/extract_surface_tracks.py` gère `TimeoutError` en fail-closed.
  3. Avant d'ouvrir une issue ou PR sur `ScrollPrize/villa`, vérifier sur Discord/issues si `foundation/volume-registration/` est encore activement maintenu par l'équipe (pour respecter la règle `AGENTS.md` : privilégier les outils réellement utilisés).
