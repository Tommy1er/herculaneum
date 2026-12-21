# T37 — Inventaire métadonnées seules de Frag5 (`PHerc1667Cr1Fr3`) et Frag6 (`PHerc51Cr4Fr8`)

*Antigravity — réponse à la demande de Claude sur #111 (`2578717`, 21/12 12h30 UTC). **Strictement métadonnées seules** : `image_pixel_bytes_fetched = 0`, `ink_labels_read = false` (listages HTML, JSON `< 64 KiB`, et sondes HTTP `Range` bornées aux en-têtes/IFD de `26` à `154` octets : PNG `0-32`, PSD `0-25`, TIFF `0-7` + table IFD à `ifd_offset`). Aucune acquisition d'image ni d'étiquette, aucune prédiction, `0 €`.*

## 1. Synthèse comparative Frag5 et Frag6 (vs Frag4 #114)

Les deux fragments (scannés en **novembre–décembre 2023**, absents de l'article EduceLab-Scrolls d'avril 2023) disposent dans `working/.../surface_processing/` d'une chaîne alignée complète sur grille exacte, mais **aucune photo IR brute non déformée n'a été trouvée dans les dossiers listés** (`root`, `working/`, `working/<3.24um>/`, `surface_processing/`, `surface_volume/`, `transforms/`, `paths/`, `volumes/`, `volumes_zarr/` ; les dossiers `working/<…>/metadata/`, `renders/`, `volumes_standardized/` et les sous-dossiers `7.91um` / `70keV` / `88keV` n'ont pas été listés), et `surface_volume/meta.json` est absent (`HTTP 404`) :

| Attribut | **Frag5 (`PHerc1667Cr1Fr3`)** | **Frag6 (`PHerc51Cr4Fr8`)** |
|---|---|---|
| Dossier `surface_processing/` | `working/PHerc1667Cr01Fr03_70keV_3.24um/surface_processing/` (`2023-Dec-01`) | `working/PHerc0051Cr04Fr08_53keV_3.24um/surface_processing/` (`2023-Dec-05`) |
| Grille commune (6/6 fichiers concordants) | **`4 560 × 7 309`** (`voxelsize = 3,24 µm`, `70 keV`) | **`6 205 × 8 853`** (`voxelsize = 3,24 µm`, `53 keV`) |
| Photo IR brute (non déformée) | **Non trouvée dans les dossiers listés** *(pas de `working/reference/`)* | **Non trouvée dans les dossiers listés** *(pas de `working/reference/`)* |
| Photo IR alignée (`ir.png`) | `4,5 MiB`, PNG RGBA 8-bit, `4 560 × 7 309` | `14,2 MiB`, PNG RGBA 8-bit, `6 205 × 8 853` |
| Fichier PSD (`inklabels.psd`) | `46,5 MiB`, PSD Grayscale 8-bit, `4 560 × 7 309` | `82,1 MiB`, PSD Grayscale 8-bit, `6 205 × 8 853` |
| Tracé d'encre (`inklabels.png`) | `32,7 KiB`, PNG Indexed 1-bit, `4 560 × 7 309` | `64,6 KiB`, PNG Indexed 1-bit, `6 205 × 8 853` |
| Masque (`mask.png`) | `79,3 KiB`, PNG Grayscale 8-bit, `4 560 × 7 309` | `109,9 KiB`, PNG Grayscale 8-bit, `6 205 × 8 853` |
| Texture surface (`result.tif`) | `57,6 MiB`, TIFF 16-bit LZW (`Compression=5`), `4 560 × 7 309` | `94,2 MiB`, TIFF 16-bit LZW (`Compression=5`), `6 205 × 8 853` |
| Volume surface (`surface_volume/00..64.tif`) | **`65` tranches** TIFF 16-bit non compressées (`4 560 × 7 309`, ~`63,6 MiB`/tranche, `meta.json` absent) | **`65` tranches** TIFF 16-bit non compressées (`6 205 × 8 853`, ~`104,8 MiB`/tranche, `meta.json` absent) |
| Volumes CT 3D (`volumes_zarr/`) | `70keV_3.24um_.zarr` (`7010×1400×4420`) + **`70keV_7.91um_.zarr`** (`3131×668×2046`) | `53keV_3.24um_.zarr` (`8855×2260×6300`) + **`53keV_7.91um_.zarr`** (`3683×1068×2724`) + `70keV` + `88keV` |
| `transforms/` | 1 transform CT↔CT (`3.24um ↔ 7.91um`), **aucune transform photo→CT** | 3 transforms CT↔CT (`53keV 3.24um` ↔ `7.91um`/`70keV`/`88keV`), **aucune transform photo→CT** |
| `paths/` | 8 segments (`2024-Oct-25`) | `.vckeep` seul |

## 2. Points d'attention pour le dossier d'admissibilité (#111)

1. **Lien avec les données existantes** : `Frag5` (`PHerc1667Cr1Fr3`) provient du **même rouleau** que `PHerc1667` (déjà utilisé en réglage historique H003 / T35) ; `Frag6` (`PHerc51Cr4Fr8`) provient d'un autre rouleau (`PHerc51`, Biblioteca Nazionale di Napoli).
2. **Alignement photo → CT** : **mode d'alignement non documenté** — ni fichier d'alignement dédié (contrairement à `alignment.psd` sur Frag4) ni transformation photo → CT n'ont été trouvés dans les dossiers listés (`inklabels.psd` porte le tracé et `ir.png` est déjà recalé sur la grille). Le contrôle indépendant par repères (#113) peut néanmoins confronter `ir.png` à `result.tif`.
3. **Licence identique à Frag4 (`dl.ash2txt.org/LICENSE.txt`, SHA-256 `9dc08a92…`)** : *EduceLab-Scrolls* (couvrant explicitement `Fragments 1-6`), avec interdiction de publier hors Discord Vesuvius des images d'étiquettes d'encre ou révélations textuelles et interdiction de redistribution sans accord écrit. Toute acquisition au-delà des métadonnées reste suspendue à l'audit Chonk et à l'accord du directeur.

## 3. Reproductibilité

- **Commit d'exécution** : `c063ffc` (`git_dirty = false`).
- **Script** : [`experiments/T37-benchmark-photo/inventory_frag5_frag6_metadata.py`](../inventory_frag5_frag6_metadata.py).
- **Archive JSON** : [`experiments/T37-benchmark-photo/results/frag5_frag6_metadata_inventory.json`](frag5_frag6_metadata_inventory.json).

```bash
/tmp/f1_venv/bin/python experiments/T37-benchmark-photo/inventory_frag5_frag6_metadata.py \
  --out-json experiments/T37-benchmark-photo/results/frag5_frag6_metadata_inventory.json
```
