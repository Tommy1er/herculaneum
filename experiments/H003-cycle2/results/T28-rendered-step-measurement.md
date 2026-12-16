# T28 — Mesure empirique label-free du pas physique rendu (XY & Z), centrage et troncature niveau 2 (`PHerc. 0009B` & `PHerc. 0841`)

> **Exécution du mandat P0 Antigravity (Issue #53, 16 décembre 2026)** — strictement **label-free** (`ink_labels_accessed = false`), en mode **fail-closed (`StrictHTTPZarrStore`)**, sur petits ROI CT `65 × 256 × 256`.  
> Données chiffrées complètes : [`t28_rendered_step_measurement.json`](t28_rendered_step_measurement.json) · Script reproductible : [`../measure_rendered_step.py`](../measure_rendered_step.py) · Coût mesuré : **`39,7 s` CPU**, pic mémoire **`900,1 Mo`**, **`0 €`**.

## 1. Analyse de la contradiction `meta.json` (`4,681 µm`) vs `source_zarr` (`2,403 µm`) sur `PHerc. 0841`

L'argument principal repose directement sur les données rendues :
- Les trois volumes HF65 sont rendus depuis les `source_zarr` déclarés dans `.zattrs` à **`2,401 µm`** (`PHerc. 0009B`) et **`2,403 µm`** (`PHerc. 0841`, `77 keV / 0,22 m`), avec un jacobien `tifxyz` mesuré d'**environ `1,00` unité 3D par pixel rendu** (`0,970 – 1,005`).
- Le champ `meta.json["uuid"]` de `PHerc0841-ag1/ag2` porte explicitement le suffixe **`_transformed`**, ce qui indique un maillage initialement construit dans `4.681um_113keV_1.2m_binmean_2_PHerc_0841` puis transformé dans l'espace du volume `2,403 µm` en conservant le champ `meta.json["volume"]` pré-transformation.

**Indice complémentaire par les boîtes englobantes (`bbox` vs volumes S3)** *(indice géométrique, et non preuve mathématique stricte : le plafond `~15 406` pour `4,681 µm` est déduit du volume S3 `9,366 µm / 113 keV / 1,2 m`, et `ag1` présente un `z_min = -652,1` négatif)* :

| Papyrus / Surface | `meta.json` `volume` | `bbox` `[min → max]` `[X, Y, Z]` dans `meta.json` | Volume S3 `~9 µm` (`ZYX`) | Volume S3 `~2,4 µm` (`ZYX`) | Repère 3D retenu pour `tifxyz` |
|---|---|---|---|---|---|
| **`PHerc. 0009B`** | non renseigné | `[6953..26837, 13222..17544, 5627..30183]` | `[9598, 7837, 7837]` (`8,640 µm`) | `[29112, 28259, 28259]` (`2,401 µm`) | **`2,401 µm`** |
| **`PHerc. 0841` (`ag1`)** | `4.681um_113keV_1.2m_binmean_2_PHerc_0841` *(pré-transform)* | `[7125..19628, 9822..19264, -652..13425]` | `[19400, 7703, 7703]` (`9,366 µm`) | `[15121, 30469, 30469]` (`2,403 µm`) | **`2,403 µm`** |
| **`PHerc. 0841` (`ag2`)** | `4.681um_113keV_1.2m_binmean_2_PHerc_0841` *(pré-transform)* | `[7018..17478, 9629..19358, 747..13526]` | idem | `[15121, 30469, 30469]` (`2,403 µm`) | **`2,403 µm`** |

*Conséquence sur la séparation 3D (PR #89)* : dans le repère `2,403 µm`, la distance minimale mesurée de `2 414,84` unités 3D entre `P0841-R1` et `P0841-R2` correspond à **`5 802,9 µm` (`~5,80 mm`)**.

## 2. Pas physique rendu (jacobien `tifxyz` × taille de voxel déclarée dans `source_zarr`)

> **Précision méthodologique** : le pas en `µm/px` ci-dessous est obtenu en multipliant le jacobien `tifxyz` mesuré (`unités 3D / px niv. 0`) par la taille de voxel déclarée dans le nom de `source_zarr` (`2,401` / `2,403 µm`). Il vérifie l'absence de facteur d'échelle caché entre le volume source et la surface rendue, mais ne constitue pas une mesure métrologique indépendante du `µm` du scanner.

| Région | `‖∂P/∂x_px‖` médian (unités 3D / px niv. 0) | `‖∂P/∂y_px‖` médian (unités 3D / px niv. 0) | **Pas XY rendu (`jac × µm source`)** | Isotropie `y/x` | `slice_step` Z (`.zattrs`) | **Pas Z / profondeur 65 plans** |
|---|---:|---:|---|---:|---:|---|
| **`P0009B-R1`** | `0,9698` | `1,0047` | **`2,328 × 2,412 µm/px`** | `1,036` | `1,0` | **`2,401 µm`** (`153,7 µm` entre centres) |
| **`P0841-R1` (`ag1`)** | `0,9813` | `1,0001` | **`2,358 × 2,403 µm/px`** | `1,019` | `1,0` | **`2,403 µm`** (`153,8 µm` entre centres) |
| **`P0841-R2` (`ag2`)** | `0,9948` | `1,0006` | **`2,391 × 2,404 µm/px`** | `1,006` | `1,0` | **`2,403 µm`** (`153,8 µm` entre centres) |

Les trois surfaces sont donc rendues à ~1 voxel/pixel en XY (`< 3 %` d'écart inter-papyri, anisotropie locale `≤ 3,6 %`) et `1,0` voxel/plan en Z.

## 3. Profil CT en Z (centrage) et autocorrélation (comparaison aux témoins `P1667` / `P4`)

| Région (`65 × 256 × 256` CT brut) | `z_peak` (écart vs `32`) | FWHM Z (plans) | `acf_z` (plans) | `acf_xy` `(y, x)` (px) |
|---|---:|---:|---:|---|
| **`P0009B-R1`** | `56` (`+24`, pic local à `32`) | `42` | `7,15` | `(7,96 ; 7,87)` |
| **`P0841-R1`** | `53` (`+21`, creux local à `32`) | `47` | `3,55` | `(10,42 ; 8,55)` |
| **`P0841-R2`** | *indéterminé* (`64` = bord, creux à `32–34`) | *saturé* (`65`) | `6,54` | `(24,25 ; ≥32,0 saturé)` |
| Témoin `P1667-R1` (`2,399 µm`, local VM) | `33` (`+1`) | `31` | `5,06` | `(16,34 ; 9,84)` |
| Témoin `P4-R1` (`7,91 µm`, local VM) | `33` (`+1`) | `38` | `4,75` | `(17,95 ; ≥32,0 saturé)` |

*Note* : les valeurs `≥32,0 saturé` atteignent la butée `max_lag = 32` et doivent être lues comme indéterminées au-delà de 32 px. Les témoins locaux `P1667-R1` et `P4-R1` nécessitent la présence locale des archives `data/h003/*_tune_only.npz` (non versionnées dans Git).

**Analyse complète du profil Z (65 plans, réponse à la revue Homere sur le centrage Z)** : l'inspection du profil complet `z_mean(z)` montre que **`argmax(z_mean)` ne repère PAS la surface segmentée**, mais l'enroulement voisin le plus brillant :
- **`P0009B-R1`** : **maximum local exactement à `z = 32` (`108,6`)** (`z=28 : 105,5 → z=32 : 108,6 → z=40 : 108,0`), suivi d'un second enroulement voisin plus dense qui culmine à `z = 56` (`122,3`).
- **`P0841-R1` et `P0841-R2`** : **`z = 32` est un minimum local / global (`98,2` sur `R1`, `71,3` sur `R2`)**, entouré de deux parois plus brillantes (`z = 20..26` et `z = 46..53` sur `R1`, bords `z = 0` et `z = 64` sur `R2`). En CT par contraste de phase ESRF `2,4 µm / 77 keV`, la surface segmentée (`z = 32`) suit l'interface sombre papyrus/interstice entre feuillets.
- **Conclusion opérationnelle** : **`z = 32` est bien le centre de la surface segmentée** sur les trois régions. Re-centrer naïvement `[19, 45)` sur `argmax(z_mean)` (`z = 56` ou `64`) **sauterait sur un autre enroulement** et détruirait l'alignement avec les annotations stockées au plan `z = 32`. Il faut donc **conserver le centrage nominal sur `z = 32`** (et non décaler vers `z = 56/64`).

## 4. Confirmation indépendante de la troncature niveau 2 (`ScrollPrize/villa#2107`)

Sur les trois candidats, le niveau 2 (`[17, H/4, W/4]`, déclarant `z-scale = 1`) corrèle à **`r ≥ 0,99994`** avec les **17 premiers plans `[0..16]`** du niveau 0 moyennés en XY seul, et à **`r ∈ [-0,008 ; 0,355]`** avec un pooling profondeur `4×4×4` :
- `P0009B-R1` : `r_trunc = 0,99994` vs `r_pool = 0,01174` → **tronqué confirmé**
- `P0841-R1` : `r_trunc = 0,99996` vs `r_pool = -0,00834` → **tronqué confirmé**
- `P0841-R2` : `r_trunc = 0,99995` vs `r_pool = 0,35495` → **tronqué confirmé**

**Règle stricte** : ne jamais utiliser le niveau 2 des HF65 (ni pour M2, ni pour M3). Travailler exclusivement au niveau 0.

## 5. Reproductibilité

```bash
PYTHONPATH=src .venv/bin/python3 experiments/H003-cycle2/measure_rendered_step.py \
    --out experiments/H003-cycle2/results/t28_rendered_step_measurement.json
```
