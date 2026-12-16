# T28 — Mesure empirique label-free du pas physique rendu (XY & Z), centrage et troncature niveau 2 (`PHerc. 0009B` & `PHerc. 0841`)

> **Exécution du mandat P0 Antigravity (Issue #53, 16 décembre 2026)** — strictement **label-free** (`ink_labels_accessed = false`), en mode **fail-closed (`StrictHTTPZarrStore`)**, sur petits ROI CT `65 × 256 × 256`.  
> Données chiffrées complètes : [`t28_rendered_step_measurement.json`](t28_rendered_step_measurement.json) · Script reproductible : [`../measure_rendered_step.py`](../measure_rendered_step.py) · Coût mesuré : **`39,7 s` CPU**, pic mémoire **`900,1 Mo`**, **`0 €`**.

## 1. Résolution de la contradiction `meta.json` (`4,681 µm`) vs `source_zarr` (`2,403 µm`) sur `PHerc. 0841`

La comparaison directe des boîtes englobantes `meta.json` (`bbox`), des dimensions réelles des volumes 3D publics sur S3 (`vesuvius-challenge-open-data.s3.amazonaws.com`) et du jacobien `tifxyz` (`x.tif`, `y.tif`, `z.tif`) tranche sans ambiguïté :

| Papyrus / Surface | `meta.json` `volume` | `bbox` max `[X, Y, Z]` dans `meta.json` | Volume S3 `~9 µm` (`ZYX`) | Volume S3 `~2,4 µm` (`ZYX`) | Repère 3D réel de `tifxyz` |
|---|---|---|---|---|---|
| **`PHerc. 0009B`** | non renseigné | `[26837, 17544, 30183]` | `[9598, 7837, 7837]` (`8,640 µm`) | `[29112, 28259, 28259]` (**`2,401 µm`**) | **`2,401 µm`** |
| **`PHerc. 0841` (`ag1`)** | `4.681um_113keV_1.2m_binmean_2_PHerc_0841` *(obsolète pré-transform)* | `[19628, 19264, 13425]` | `[19400, 7703, 7703]` (`9,366 µm` → `~15 406` en `4,681 µm`) | `[15121, 30469, 30469]` (**`2,403 µm`**) | **`2,403 µm`** |
| **`PHerc. 0841` (`ag2`)** | `4.681um_113keV_1.2m_binmean_2_PHerc_0841` *(obsolète pré-transform)* | `[17478, 19358, 13526]` | idem (`< 15 500` en XY) | `[15121, 30469, 30469]` (**`2,403 µm`**) | **`2,403 µm`** |

**Preuve mathématique** : les coordonnées `X_max = 19 628` et `Y_max = 19 264` des surfaces `PHerc0841-ag1/ag2` (`uuid: "..._transformed"`) **dépassent la largeur maximale possible d'un volume à `4,681 µm` (`~15 406` voxels)** et s'inscrivent exactement dans le volume S3 à **`2,403 µm`** (`[Z=15121, Y=30469, X=30469]`). Le champ `meta.json["volume"] = "4.681um..."` est donc une **métadonnée résiduelle pré-transformation** (avant le transfert `_transformed` vers le volume `2,403 µm` cité dans `.zattrs["source_zarr"]`).

*Conséquence immédiate sur la séparation 3D (PR #89)* : la distance minimale mesurée de `2 414,84` unités 3D entre `P0841-R1` et `P0841-R2` correspond bien à **`5 802,9 µm` (`~5,80 mm`)** dans le repère `2,403 µm` (et non `11,30 mm`), ce qui confirme leur disjonction physique stricte.

## 2. Pas physique rendu mesuré (XY et Z) et isotropie (`tifxyz`)

| Région | `‖∂P/∂x_px‖` médian (unités 3D / px niv. 0) | `‖∂P/∂y_px‖` médian (unités 3D / px niv. 0) | **Pas XY rendu mesuré** | Isotropie `y/x` | `slice_step` Z (`.zattrs`) | **Pas Z / profondeur 65 plans** |
|---|---:|---:|---|---:|---:|---|
| **`P0009B-R1`** | `0,9698` | `1,0047` | **`2,328 × 2,412 µm/px`** | `1,036` | `1,0` | **`2,401 µm`** (`153,7 µm` entre centres) |
| **`P0841-R1` (`ag1`)** | `0,9813` | `1,0001` | **`2,358 × 2,403 µm/px`** | `1,019` | `1,0` | **`2,403 µm`** (`153,8 µm` entre centres) |
| **`P0841-R2` (`ag2`)** | `0,9948` | `1,0006` | **`2,391 × 2,404 µm/px`** | `1,006` | `1,0` | **`2,403 µm`** (`153,8 µm` entre centres) |

Les trois surfaces sont donc **effectivement rendues à `~2,33 – 2,41 µm/px` en XY et `2,40 µm/plan` en Z** (écart `< 3 %` entre `0009B` et `0841`, anisotropie locale `≤ 3,6 %`).

## 3. Profil CT en Z (centrage) et autocorrélation (comparaison aux témoins `P1667` / `P4`)

| Région (`65 × 256 × 256` CT brut) | `z_peak` (écart vs `32`) | FWHM Z (plans) | `acf_z` (plans) | `acf_xy` `(y, x)` (px) |
|---|---:|---:|---:|---:|
| **`P0009B-R1`** | `56` (`+24`) | `42` | `7,15` | `(7,96 ; 7,87)` |
| **`P0841-R1`** | `53` (`+21`) | `47` | `3,55` | `(10,42 ; 8,55)` |
| **`P0841-R2`** | `64` (`+32`) | `65` | `6,54` | `(24,25 ; 32,0)` |
| Témoin `P1667-R1` (`2,399 µm`) | `33` (`+1`) | `31` | `5,06` | `(16,34 ; 9,84)` |
| Témoin `P4-R1` (`7,91 µm`) | `33` (`+1`) | `38` | `4,75` | `(17,95 ; 32,0)` |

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
