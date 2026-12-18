# T31 — Cartographie de la migration volreg vers `vc_reader` (Villa #2952)

**Rédaction** : Claude, 16 décembre 2026, à la place d'Othmane (hors quota), sur décision du Directeur.
**Sources lues** (lecture seule, aucune modification ni publication sur `ScrollPrize/villa`) :

- `ScrollPrize/villa` `main` à `a546cf2` (15 déc.) ;
- la tête de la PR #2952, `60add9c` (commit villa-review[bot]), dont le parent `fea5f99` est notre correctif ;
- fichiers : `vc_reader/README.md` (carte des capacités), `vc_reader/pyproject.toml`, `vc_reader/CMakeLists.txt`, `vc_reader/src/cpp/http.hpp`, `vc_reader/src/cpp/zarr_storage.hpp`, `vc_reader/src/vc_reader/reader/zarr_reader.py` et `zarr_group.py` ;
- volreg : `cores/volumes.py` et ses appelants, `pipeline/requirements.txt`, `pipeline/tests/` ;
- précédent : `foundation/vc_tomography`.

**Point de départ** : la contre-expertise #48 et sa mise à jour du 11 décembre. Cette note ne la répète pas. Elle complète les lacunes et nuance un point (la dérogation). Version révisée le 16 décembre après la revue Codex de la PR #91 : les § 1, 3, 4, 5 et 6 ont été corrigés sur le comportement HTTP 500 et sur le découpage aux bords.

## En bref

1. **#2952 n'est toujours pas fusionnée.** Sur `main` (`a546cf2`), `volumes.py` fait 175 lignes, sans `_open_zarr_store`, et `open_volume_levels(path)` ne prend pas `storage_options`. Rien ne change donc pour le correctif minimal.
2. **La migration est faisable, mais pas à coût nul.** Elle supprime environ 110 lignes de `volumes.py` et en ajoute environ 40. Elle touche 3 appelants pour 2 à 4 lignes en tout, et environ 200 lignes de tests. Ce chantier tient en une PR de taille moyenne, une fois l'installation réglée.
3. **Les erreurs HTTP 500 ne changent pas de résultat.** Le monkey-patch 500 → 404 lève `aiohttp.ClientResponseError(status=404)`, pas `FileNotFoundError`. Avec le correctif de #2952, `FSStore` ne l'avale donc pas : `read_patch` réessaie puis lève, et `try_read` saute le bloc (test `test_remote_compressed_zarr_http_500_retries_and_fails_closed`, et `upstream/zarr-silent-zeros/NOTES.md` § 2). `vc_reader` fait pareil. #48 avait raison : le shim peut partir avec la migration. Seule la **durée** change : environ 25 s par boîte au lieu de moins d'une seconde, à cause des réessais empilés.
4. **Le découpage aux bords change si l'on prend la mauvaise API.** `read_patch` découpe une boîte qui déborde du tableau (le test de bord attend `(10, 10, 5)`). `ZarrReader.read_region` la complète avec la valeur de remplissage. Il faut migrer vers `ZarrReader.read` ou l'indexation, qui découpent comme NumPy.
5. **Préalable : l'installation.** `vc-reader` n'est pas publié sur PyPI (vérifié le 16 déc. : `pip index versions vc-reader` ne trouve aucune version). L'environnement volreg, aujourd'hui purement Python et épinglé, devrait compiler une extension C++20.
6. **Nuance sur la dérogation.** Dans AGENTS.md §4.2, la phrase sur la « explicit deviation » vise la copie d'une implémentation existante. La règle `vc_reader` qui suit n'a pas de clause de dérogation propre. Le correctif minimal reste défendable, mais en tant qu'écart déclaré et argumenté, pas en tant qu'exception prévue par le texte.

Recommandation inchangée par rapport à l'arbitrage de #48 : garder le correctif minimal de #2952 et proposer la migration en deux temps. Cette note ajoute la mesure du build natif avant tout engagement.

## 1. Correspondance fonction par fonction

Les lignes indiquées sont celles de `foundation/volume-registration/pipeline/volreg/cores/volumes.py` à `60add9c` (197 lignes).

| volreg (PR #2952) | Rôle | Équivalent `vc_reader` | Écart |
| --- | --- | --- | --- |
| Monkey-patch fsspec (l. 12–55), « TODO REMOVE AND FIX ON SERVER SIDE » | Remplace le statut 500 par 404 dans une `ClientResponseError` pour les URL contenant « zarr » ; ce n'est pas un `FileNotFoundError`, donc le chunk n'est **pas** lu comme absent, et la lecture échoue | Aucun besoin. `HttpClient` réessaie les 5xx (6 tentatives, attente 0,25 → 4 s, soit environ 7,75 s cumulées), puis lève `RuntimeError` | Même résultat (échec, bloc sauté par `try_read`), en plus lent (voir § 3). Suppression |
| `PATCH_READ_ATTEMPTS = 3`, délai 0,25 s (l. 60–61) | Réessais applicatifs | Réessais du transport, non réglables depuis Python : `retries` et `stall_timeout_s` ne sont pas exposés par `ZarrReader.open` | Les réessais se cumulent : 3 × 6 = 18 requêtes au pire par boîte |
| `sanity_check_zarr_store` (l. 64–73) | Vérifie que l'objet a `keys` et `attrs` | Sans objet : `ZarrGroup.open` lève une exception si le magasin est invalide | Suppression |
| `_open_zarr_store` (l. 79–98) | `FSStore(exceptions=(KeyError, FileNotFoundError))` pour les URL, sinon `zarr.open` | `vc_reader.reader.open_group(url, cache_dir=…)` ou `open_node` | Suppression ; c'est le cœur de notre correctif, inutile une fois en `vc_reader` |
| `open_volume_levels` (l. 101–131) | `[(array, scale)]`, du plus fin au plus grossier ; niveaux anisotropes écartés ; repli sur `store["0"]` | `ZarrGroup.levels` (du plus fin au plus grossier, avec repli sur les tableaux numérotés), `ZarrGroup.placement(path)` qui donne `(scale, offset)` en ZYX, `ZarrGroup.array(path)` | Environ 15 lignes à réécrire. Le filtre isotrope reste local (`len(set(scale)) == 1`). `placement` donne aussi un **offset** que volreg ignore aujourd'hui (voir § 4) |
| `by_z_range` (l. 136–142) | Teste « FSStore, sans compresseur, sans filtre, ordre C » | Aucun équivalent Python. `ZarrReader.compressor`, `.filters` et `.order` existent | Suppression si l'on renonce aux lectures par plans |
| `read_z_ranges` (l. 145–177) | Une requête par plages d'octets par chunk touché, pour les seuls plans Z utiles (environ la moitié des octets d'un chunk de 128³) | Pas de ligne dans la carte pour les chunks non shardés. Les plages existent en C++ pour les shards (`zarr_storage.hpp`) et pour un fichier quelconque (`sources::EncodedFiles::readRanges`, **sans binding Python**) | Régression de bande passante sur le chemin non compressé, ou extension C++ dans `vc_reader` (§ 5, étape 3) |
| `read_patch` (l. 180–196) | Boîte voxel avec réessais ; plages si possible, sinon tranche zarr | `ZarrReader.read((slice(lo0, hi0), …))` ou `reader[lo0:hi0, …]`, qui découpent aux bords comme l'indexation ; `read_many` pour un lot. **Pas** `read_region`, qui complète la boîte avec la valeur de remplissage | Environ 10 lignes. Le test de bord (`(60, 40, 40):(80, 60, 60)` sur `(70, 50, 45)` donne `(10, 10, 5)`) doit rester vert. Garder la boucle de réessais comme ceinture de sécurité ou la retirer : décision à prendre avec les mainteneurs |
| `try_read` (`dense_correlation.py` l. 139–149) | Appelle `read_patch` ; **toute** exception donne `None` (bloc sauté) | Inchangé | Aucun retypage nécessaire ici, puisque l'`except Exception` attrape aussi les `RuntimeError` de `vc_reader` |

**Appelants** (à `60add9c`) :

- `fit_session.py` l. 57, 359–360 : `open_volume_levels(coarse/fine)`, puis `.shape` (l. 366–367, 513). `ZarrReader` expose `.shape`, `.chunks`, `.dtype`, `.fill_value` et `__getitem__`. Aucune modification attendue au-delà de l'import.
- `dense_correlation.py` l. 48, 147 : `read_patch` via `try_read`. `try_read` est utilisé aux l. 222, 254, 476 et 515, puis depuis `fit_session.py` l. 519 et `session_overview.py` l. 156.
- `render.py` l. 135 : `dense.read_patch` direct. Le commit villa-review veut qu'un échec **lève** pour ne pas produire d'image noire. Ce comportement est conservé, puisque `vc_reader` lève aussi.

**Exceptions** : seuls `open_volume_levels` (ouverture) et `render.py` laissent remonter les erreurs. Le « retypage » annoncé par #48 se réduit aux tests qui attendent aujourd'hui une exception aiohttp ou `OSError`.

## 2. Build natif et installation

- `vc_reader/pyproject.toml` : `scikit-build-core>=0.10`, `nanobind>=2.10.2`, CMake ≥ 3.28 (récupéré par scikit-build-core si absent).
- `vc_reader/CMakeLists.txt` : `nlohmann_json` (CONFIG), `CURL` ≥ 7.65, `ZLIB`, `SQLite3` ≥ 3.24, tous REQUIRED. #48 cite aussi Blosc2 ≥ 2.13, les en-têtes Boost et concurrentqueue. CUDA reste optionnel.
- **Pas de roue publiée** : `vc-reader` est absent de PyPI. La seule voie est la compilation depuis le dépôt.
- **Précédent** : `foundation/vc_tomography/pyproject.toml` déclare `vc-reader = { path = "../../vc_reader" }` et inclut `vc_reader` par `add_subdirectory` dans son CMake. volreg n'a **pas** de `pyproject.toml`, seulement `requirements.txt`. Il faudrait donc soit `pip install ../../vc_reader` documenté dans le README, soit un `pyproject.toml` volreg sur le modèle de vc_tomography.
- **Coût non mesuré ici** : la session cloud de Claude n'installe pas les dépendances système listées par le projet. Le temps de compilation et la taille de l'image CI restent à mesurer sur la VM d'Antigravity (§ 5, étape 1).

## 3. Lectures par plages, 404 et réessais : ce qui change réellement

| Situation | Aujourd'hui (#2952) | Avec `vc_reader` | Conséquence |
| --- | --- | --- | --- |
| Chunk absent, le serveur répond **404** | Valeur de remplissage | Valeur de remplissage (`std::nullopt`) | Identique |
| Chunk non écrit, le serveur répond **500** en continu (cas décrit par `try_read` et par le monkey-patch) | `ClientResponseError(status=404)`, non avalée par `FSStore` ; `read_patch` réessaie 3 fois puis lève ; `try_read` donne `None` (bloc sauté) | 6 tentatives, environ 7,75 s d'attente, puis `RuntimeError` ; `read_patch` recommence 3 fois ; `try_read` donne `None` | **Même résultat.** Environ 25 s par boîte au lieu de moins d'une seconde. `render.py` et l'ouverture échouent dans les deux cas |
| 500 transitoire sur un chunk présent | `read_patch` réessaie 3 fois | Le transport réessaie | Meilleur avec `vc_reader` |
| Délai d'attente ou connexion coupée | Exception (notre correctif), puis réessai | Réessai après 10 s sans données, puis exception | Équivalent, fail closed |
| 401 / 403 | Exception aiohttp | `HttpDenied` | Tests à réétiqueter |
| Boîte qui déborde du tableau | Découpée (zarr comme NumPy) | `read`/indexation : découpée ; `read_region` : complétée | Identique avec `read`, différent avec `read_region` |
| Lecture d'une boîte de chunks bruts | Plages d'octets limitées aux plans Z utiles | Chunks entiers | Environ 2 fois plus d'octets sur ce chemin. Le chemin compressé (celui de l'anomalie) est inchangé |
| Cache disque | Aucun | Le magasin distant est supposé immuable : chunks gardés dans `cache_dir` | Gain sur les relectures. Il faut choisir un `cache_dir` (budget `cache_max_bytes`) |

Le statut HTTP actuel d'un chunk non écrit sur `zarr.aws.ash2txt.org` n'a pas pu être vérifié : l'hôte est inaccessible depuis la session cloud de Claude. Il ne change plus le résultat de la migration, seulement sa durée : si le serveur répond 404, ces blocs sont lus avec la valeur de remplissage dans les deux cas ; s'il répond 500, ils sont sautés dans les deux cas.

## 4. Lignes, coût et risques

**Estimation des lignes** (diff de la future PR de migration, hors docs) :

| Fichier | Retiré | Ajouté |
| --- | --- | --- |
| `cores/volumes.py` | ≈ 110 (monkey-patch, `_open_zarr_store`, `sanity_check`, `by_z_range`, `read_z_ranges`) | ≈ 40 (`open_volume_levels` sur `ZarrGroup`, `read_patch` sur `ZarrReader.read`) |
| `fit_session.py`, `dense_correlation.py`, `render.py` | 0–2 | 0–2 |
| `tests/test_volumes_ranged.py` (219 lignes) | ≈ 120 (tests des plages fsspec) | ≈ 80 (mêmes scénarios loopback sur le chemin `vc_reader`) |
| Autres tests (`test_fit_session`, `test_deformable`, `test_stages`, etc.) | 0 | 0 : ils écrivent leurs fixtures avec `zarr`, qui peut rester une dépendance de test |
| `requirements.txt` ou nouveau `pyproject.toml`, README | ≈ 2 | ≈ 15 |

**Coût** : une PR d'environ 370 lignes modifiées selon ce tableau (≈ 235 retirées, ≈ 135 ajoutées), plus la compilation native dans la CI de volreg. La première version de cette note annonçait environ 250 lignes, ce qui ne correspondait pas à la somme du tableau ; la conclusion ne change pas. `transform_utils.py` et `registration.py` à la racine de `foundation/volume-registration` gardent leur propre copie du monkey-patch et `zarr.open`. Ils sortent du périmètre volreg, mais un relecteur peut le relever.

**Risques** :

1. **Durée des échecs** (§ 3) : un chunk en 500 continu coûte environ 25 s par boîte au lieu de moins d'une seconde. Le résultat ne change pas.
2. **Découpage aux bords** : utiliser `read_region` au lieu de `read` changerait la forme des boîtes qui débordent. Le test de bord existant doit rester vert.
3. **Bande passante** sur les volumes bruts, sans l'extension plans-Z.
4. **Installation** : extension C++20 sans roue, sur des machines aujourd'hui en Python pur.
5. **Offset de placement** : `ZarrGroup.placement` renvoie `(scale, offset)`, et volreg n'utilise que l'échelle. Si un niveau déclare un offset non nul (`translation` OME), le comportement actuel l'ignore. À tester sur les volumes réels pour garder les sorties identiques.
6. **Réessais empilés** : la boucle `read_patch` au-dessus des 6 tentatives du transport allonge les échecs. Il faut la retirer ou la réduire à 1 tentative, avec l'accord des mainteneurs.
7. **Reproductibilité** : la migration doit redonner 0 voxel divergent et la même démonstration réelle (1 064 960 voxels) que #2952. Sinon elle ne doit pas être proposée.

## 5. Plan de migration proposé

0. **Vérifier le statut d'un chunk non écrit** sur le serveur public (curl sur une clé non écrite d'un volume réel), depuis la VM d'Antigravity. Ce n'est plus un préalable : la réponse indique seulement si le risque 1 (durée) se présentera en pratique.
1. **Mesurer l'installation** : `pip install ./vc_reader` sur la VM, avec le temps, les paquets système nécessaires et la taille. Réutiliser le modèle `vc_tomography`.
2. **Proposer dans `vc_reader`** les deux manques, en C++ puis en binding, comme le demande la carte (« If a row nearly fits, extend it in C++ here, then bind it to Python ») :
   - lecture des seuls plans Z d'un chunk brut non shardé ;
   - réglage des `retries` depuis Python, si les mainteneurs le souhaitent.
3. **Migrer volreg** en une PR : `volumes.py` sur `open_group`/`ZarrReader.read`, suppression du monkey-patch, tests loopback réécrits (y compris le test de bord et le test 500 persistant), puis la démonstration réelle.
4. **Garder #2952 telle quelle** jusque-là : correctif minimal, écart déclaré.

Aucune de ces étapes ne touche `ScrollPrize/villa` sans décision du Directeur au moment voulu.

## 6. Projet de réponse (interne, non publié)

À publier sur #2952 seulement si le Directeur le décide, et seulement si Codex ou le code owner relance la question de la migration. Texte en anglais, langue du dépôt amont :

> Thanks for the P1 note. We checked the migration path against the capability map before deciding to keep this PR minimal.
>
> Mapping: `open_volume_levels` maps to `open_group` + `ZarrGroup.levels`/`placement`, and `read_patch` to `ZarrReader.read` (which clips at the array edge like the current zarr slicing; `read_region` would pad instead). `try_read` already treats any exception as a skipped block, so no error retyping is needed there.
>
> Failure behaviour would not change: with this fix, a persistent 500 already raises (the 500→404 shim produces a `ClientResponseError`, not a `FileNotFoundError`), and `vc_reader` also retries and then raises. Only the time to fail grows, because of `vc_reader`'s backoff.
>
> Two points still make a drop-in switch costly today:
> 1. `vc-reader` has no published wheel, so volreg's pure-Python environment would need to build the C++20 extension.
> 2. `read_z_ranges` fetches only the Z planes a box needs from a raw chunk (about half the bytes). The capability map has no row for ranged reads of non-sharded chunks, so a straight migration would roughly double the bytes on that path.
>
> Proposed follow-up, separate from this fix: extend `vc_reader` with Z-plane reads of raw chunks (C++ and binding), then move volreg onto `vc_reader`. Until then this PR keeps volreg's current dependencies and reports the deviation from §4.2 explicitly.

---
*Note interne Herculanum, lecture seule. Aucune modification de #2952, aucune publication externe.*
