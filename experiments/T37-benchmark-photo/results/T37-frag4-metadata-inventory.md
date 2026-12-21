# T37 — Inventaire métadonnées seules de Frag4 (`PHercParis1Fr39.volpkg`)

*Antigravity — réponse à la demande #111 (§4, Claude, 21/12 12h07 UTC ; amendé suite aux revues Claude et Codex P1 sur `3d35c1c`). **Strictement métadonnées seules** : `image_pixel_bytes_fetched = 0`, `ink_labels_read = false` (listages HTML, JSON/TXT `< 64 KiB`, et sondes HTTP `Range` strictement bornées aux en-têtes/IFD/marqueurs de `26` à `202` octets : PNG `0-32`, PSD `0-25`, TIFF `0-7` + table IFD à `ifd_offset`, JPEG marche de marqueurs avant `SOS`). Aucune acquisition d'image ni d'étiquette, aucune prédiction, `0 €`.*

## 1. Synthèse de la chaîne photo → tracé → surface (`PHercParis1Fr39`)

Les **six maillons principaux** existent dans [`https://dl.ash2txt.org/fragments/Frag4/PHercParis1Fr39.volpkg/`](https://dl.ash2txt.org/fragments/Frag4/PHercParis1Fr39.volpkg/) et partagent exactement la grille **`6 064 × 9 791` pixels** (`voxelsize = 3,24 µm`, `54 keV`) :

| Maillon | Fichier (`PHercParis1Fr39.volpkg/...`) | Taille | Date serveur | En-tête (sonde `Range`, 0 pixel lu) |
|---|---|---:|---|---|
| **Photo IR brute (1000 nm)** | `working/reference/PHerc Paris 1 Cornici 2-FRR 39-01392-1000nmS40-FStop 8-Lens=.tif` | `6,0 MiB` | `2023-Jan-29` | TIFF 8-bit, `3 072 × 2 056` |
| **Photos visibles (réf.)** | `working/reference/PHercParis1-Fg39_ImgA.jpg` & `ImgB.jpg` | `1,8` / `1,5 MiB` | `2023-Jan-29` | JPEG RGB 8-bit, `4 000 × 6 000` |
| **Alignement (source)** | `working/54keV_exposed_surface/extras/PHercParis1Fr39_54keV_alignment.psd` | `197,8 MiB` | `2023-Mar-01 00:37` | PSD v1, Grayscale 8-bit, **`6 064 × 9 791`** |
| **Photo IR alignée** | `working/54keV_exposed_surface/extras/PHercParis1Fr39_54keV_ir.png` | `11,5 MiB` | `2023-Mar-01 00:51` | PNG Grayscale 8-bit, **`6 064 × 9 791`** |
| **Tracé d'encre (labels)** | `working/54keV_exposed_surface/PHercParis1Fr39_54keV_inklabels.png` | `96,1 KiB` | `2023-Mar-01 00:46` | PNG Indexed 1-bit, **`6 064 × 9 791`** |
| **Masque de validité** | `working/54keV_exposed_surface/PHercParis1Fr39_54keV_mask.png` | `53,2 KiB` | `2023-Mar-01 22:03` | PNG Indexed 1-bit, **`6 064 × 9 791`** |
| **Texture surface CT** | `working/54keV_exposed_surface/extras/PHercParis1Fr39_54keV.png` | `74,2 MiB` | `2023-Mar-02 14:43` | PNG Grayscale 16-bit, **`6 064 × 9 791`** |
| **Volume surface CT (65 couches)** | `working/54keV_exposed_surface/PHercParis1Fr39_54keV_surface_volume/00.tif .. 64.tif` + `meta.json` | `65 × 113,2 MiB` | `2023-Mar-01 22:46` | `meta.json` : **`6 064 × 9 791 × 65`**, `uint16`, `voxelsize = 3,24 µm` |
| **Manifeste région** | `working/54keV_exposed_surface/extras/PHercParis1Fr39_54keV_surface_volume.json` | `442 B` | `2023-Mar-02 14:44` | Relie `volume`, `ppm`, `mask`, `ink_label`, `rgb_label`, `volcart_texture_label` |
| **Volume 3D Zarr** | `volumes_zarr/54keV_3.24um_.zarr/` (+ `88keV_3.24um_.zarr/`) | — | `2025-Feb-19` | Zarr v2, `<u2`, `9 231 × 1 968 × 5 808`, chunks `128³`, 6 niveaux (`1×..32×`) |

### Points d'attention techniques identifiés

1. **Absence de transformation analytique séparée** : `transforms/`, `paths/` et `renders/` ne contiennent que `.vckeep`. L'alignement photo IR → surface CT a été réalisé dans Photoshop (`PHercParis1Fr39_54keV_alignment.psd`, `2023-Mar-01 00:37`), suivi immédiatement de `inklabels.png` (`00:46`) et `ir.png` (`00:51`). La photo IR alignée (`_ir.png`) et la texture CT (`_54keV.png`) étant sur la même grille `6 064 × 9 791`, un recalage/contrôle de résidus par repères indépendants entre la photo IR brute (`3 072 × 2 056`) ou alignée et la surface CT reste faisable.
2. **Résolution physique & format des tranches** : `voxelsize = 3,24 µm` (différent de Scroll 1 à `7,91 µm` et de `PHerc1667` / `0009B` / `0841` à `2,40 µm`) et tranches `surface_volume/*.tif` en **16-bit non compressé** (`113,2 MiB` par tranche, soit `~2,94 GiB` pour `26` tranches ou `~7,36 GiB` pour `65` tranches, car non tuilées en Zarr).
3. **Chronologie cohérente** : `alignment.psd` (`00:37`) → `inklabels.png` (`00:46`) → `ir.png` (`00:51`) → `mask.png` (`22:03`) → `surface_volume/00..64.tif` (`22:46`).

## 2. Licence trouvée à la racine (`dl.ash2txt.org/LICENSE.txt`)

Fichier relevé et archivé intégralement dans le JSON (`SHA-256` `9dc08a921946…`, daté `2025-May-12`) :

- **Attribution** : *« Scrolls 1-4 and Fragments 1-6 are from the EduceLab-Scrolls Dataset, copyrighted by EduceLab/The University of Kentucky. »* Citation requise : Parsons et al. (2023), *EduceLab-Scrolls*, `arXiv:2304.02084`.
- **Restrictions majeures (point bloquant pour publication publique — à arbitrer par Chonk + Directeur)** :
  - Interdiction de publier ou divulguer **en dehors du Discord officiel Vesuvius Challenge** toute révélation de texte caché, transcription, image d'étiquettes d'encre ou commentaire de révélation textuelle sans accord écrit préalable.
  - Interdiction de redistribuer les données sans accord écrit de Vesuvius Challenge.
- **Conséquence** : ne jamais versionner d'images d'encre, de découpes CT ou de visuels dérivés de Frag4 dans un dépôt GitHub public sans validation licence + accord écrit ; maintien en **métadonnées seules / usage interne exploratoire** jusque-là.

## 3. Reproductibilité

- **Commit d'exécution** : `63f8174` (`git_dirty = false`).
- **Script** : [`experiments/T37-benchmark-photo/inventory_frag4_metadata.py`](../inventory_frag4_metadata.py).
- **Archive JSON** : [`experiments/T37-benchmark-photo/results/frag4_metadata_inventory.json`](frag4_metadata_inventory.json).

```bash
/tmp/f1_venv/bin/python experiments/T37-benchmark-photo/inventory_frag4_metadata.py \
  --out-json experiments/T37-benchmark-photo/results/frag4_metadata_inventory.json
```
