# T35 — Micro-A/B réel M3 vs B1 et cartographie des erreurs sur réglage historique (`P1667-R1`)

*Antigravity — mandat P0 du 21/12/2026 (#53, arbitrage ChatGPT `7908131992`). Strictement exploratoire sur réglage historique (`data/h003/P1667-R1_tune_only.npz`), aucune étiquette réservée accédée (`test_labels_accessed = false`), `float32`, `0 €`.*

![Cartographie des erreurs M3 vs B1 sur EVAL](T35-m3-vs-b1-error-map.png)

## 1. Protocole et garde-fous

- **Données** : `data/h003/P1667-R1_tune_only.npz` (`PHerc1667`, `w013_20240304141531_2um`, `SHA-256` `53eb337f…`, `ink_px_outside_tune_tiles = 0`), poids M3 `timesformer_GP_scroll1.safetensors` (`SHA-256` `490a98f9…`).
- **Séparation spatiale stricte à l'intérieur de la zone de réglage (`2048 × 2048`)** :
  - **`CAL`** (calibration seule) : boîte CT `[1024:1280, 256:512)` → intérieur évalué `[1040:1264, 272:496)` (`224 × 224 = 50 176` px supervisés, `16 357` px d'encre = `32,60 %`).
  - **`EVAL`** (évaluation gelée) : boîte CT `[1536:1792, 1792:2048)` → intérieur évalué `[1552:1776, 1808:2032)` (`224 × 224 = 50 176` px supervisés, `10 394` px d'encre = `20,72 %`).
  - **Écart bord-à-bord `CAL ↔ EVAL`** : `dy = 256 px`, `dx = 1 280 px` (**`1 305,35 px` euclidien**, `> 20×` la taille de tuile `64 px`).
- **Même support et zéro artefact de bord Hann** : rognage de `16 px` autour de chaque boîte `256²` → `min(count) = 0,00026467 >> 1e-6` (`0` pixel affamé, `0` pixel de bord nul), `float32` pur (sans autocast `bf16`), division conditionnelle `where=count > 0`, même tranche `[19:45)` (26 couches) pour `M3` et `B1` (`engine._b1`).
- **Garde anti-fuite CT (`herculaneum.inference_guard.check_tune_independence`, `atol = 0.0`, `seed = 20261221`)** : **PASS** pour `M3` (`worst_max_abs_diff = 0.0`, déterministe) et **PASS** pour `B1` (`worst_max_abs_diff = 0.0`, déterministe).

## 2. Résultats : calibration (`CAL`) puis évaluation gelée (`EVAL`)

### Témoins naïfs (`AGENTS.md`)

| Sous-zone (`50 176` px supervisés) | Encre (`P`) | Prévalence = `AP` constante | `F1` tout encre | `F0.5` tout encre | Tout pas encre (`F1` / `F0.5`) |
|---|---:|---:|---:|---:|---:|
| **`CAL`** (`[1040:1264, 272:496)`) | `16 357` | `0,325993` | `0,491696` | `0,376783` | `0,0` |
| **`EVAL`** (`[1552:1776, 1808:2032)`) | `10 394` | `0,207151` | `0,343206` | `0,246189` | `0,0` |

### Calibration sur `CAL` (paramètres gelés avant lecture de `EVAL`)

- **M3 (`float32`)** : `AP = 0,691459` ; seuil `F0.5`-optimal = **`0,853997`** (`F0.5 = 0,674383`, `F1 = 0,557643`, `P = 0,783769`, `R = 0,432781`) ; seuil `F1`-optimal = `0,725342` (`F1 = 0,613252`, `F0.5 = 0,590838`).
- **B1 (`engine._b1`, 26 couches `[19:45)`)** : polarité sélectionnée = **`-1`** (`AP = 0,376243` vs `0,283363` pour `+1`) ; seuil `F0.5`-optimal = **`-0,320664`** (`F0.5 = 0,411308`, `F1 = 0,426865`, `P = 0,401552`, `R = 0,455585`) ; seuil `F1`-optimal = `-0,453846` (`F1 = 0,494253`, `F0.5 = 0,382857`).

### Évaluation hors-échantillon (réglage) sur `EVAL` (`50 176` px, `20,72 %` d'encre)

| Méthode (seuils gelés depuis `CAL`) | `AP` (`float32`) | Précision | Rappel | `F1` | `F0.5` | `TP` / `FP` / `FN` |
|---|---:|---:|---:|---:|---:|---|
| Témoin naïf « tout encre » | `0,207151` | `0,207151` | `1,000000` | `0,343206` | `0,246189` | `10 394` / `39 782` / `0` |
| **B1 (`pol = -1`, seuil `F0.5` = `-0,3207`)** | **`0,257593`** | `0,225481` | `0,420916` | **`0,293654`** | **`0,248563`** | `4 375` / `15 028` / `6 019` |
| **M3 (`float32`, seuil `F0.5` = `0,8540`)** | `0,170865` *(u8: `0,176892`)* | `0,232787` | `0,006831` | `0,013272` | `0,030567` | `71` / `234` / `10 323` |
| **Delta `M3 − B1` (primaire `F0.5`)** | **`-0,086728`** | `+0,007306` | **`-0,414085`** | **`-0,280382`** | **`-0,217996`** | — |
| *Secondaire : seuils `F1` de `CAL` (`M3 0,7253` vs `B1 -0,4538`)* | *(idem)* | `0,2362` vs `0,2126` | `0,0197` vs `0,8440` | `0,0364` vs `0,3397` | `0,0739` vs `0,2500` | `ΔF0.5 = -0,176098` |

### Incertitude spatiale appariée (bootstrap par blocs `32 × 32`, `49` blocs, `seed = 20261221`)

| Écart `M3 − B1` sur `EVAL` | Moyenne bootstrap | Écart-type | IC 95 % | `P(Δ > 0)` |
|---|---:|---:|---|---:|
| `ΔF0.5` (`2 000` tirages) | `-0,218072` | `0,082543` | `[-0,383987 ; -0,053948]` | `0,0055` |
| `ΔF1` (`2 000` tirages) | `-0,275488` | `0,077357` | `[-0,428222 ; -0,115881]` | `0,0000` |
| `ΔAP` (`500` tirages) | `-0,085170` | `0,067407` | `[-0,218815 ; +0,039295]` | `0,0980` |

## 3. Cartographie des erreurs et modes de défaillance (`EVAL`)

### Accord apparié `M3` vs `B1` (`50 176` pixels)

- **Tous deux justes** : `24 591` px (`49,01 %`).
- **`M3` seul juste** : **`15 028` px (`29,95 %`)**, dont **`14 973` `M3=TN / B1=FP`** (M3 rejette quasi totalement les bandes horizontales de fibres qui piègent B1) et `55` `M3=TP / B1=FN`.
- **`B1` seul juste** : **`4 538` px (`9,04 %`)**, dont **`4 359` `B1=TP / M3=FN`** et `179` `B1=TN / M3=FP`.
- **Tous deux faux** : `6 019` px (`12,00 %`), dont **`5 964` `FN` partagés** (`98,8 %` en composantes `≥ 64 px`, max `3 082 px`) et `55` `FP` partagés.

### Signatures physiques CT des classes d'erreurs (cause de l'effondrement de `M3` sur `EVAL`)

| Classe sur `EVAL` | Pixels | Intensité CT moy. (`[19:45)`) | Contraste local `5×5` | Pic axial `argmax_z` (médiane / moy.) | Proba `M3` moy. |
|---|---:|---:|---:|---:|---:|
| Toute l'encre (`all_ink`) | `10 394` | `85,99` | `5,18` | **`41,0`** / `39,78` | **`0,2016`** |
| Tout non-encre (`all_non_ink`) | `39 782` | `89,94` | `5,02` | `37,0` / `36,75` | **`0,2280`** |
| `M3 TP` | `71` | `85,32` | `3,07` | **`29,0`** / `36,87` | `0,8716` |
| `M3 FP` | `234` | `88,48` | `3,12` | **`34,0`** / `35,51` | `0,8839` |
| **`M3 FN` seul (`B1=TP`)** | **`4 359`** | **`59,27`** | `4,08` | **`45,0`** / **`41,75`** | `0,1850` |
| **`FN` partagés (`M3` et `B1`)** | **`5 964`** | **`105,52`** | `6,00` | `34,0` / `38,37` | `0,2057` |

### Trois diagnostics exploitables pour la suite (piste benchmark photographique & Villa)

1. **Dérive sévère de calibration / échelle de probabilité de `M3` à l'intérieur d'un même papyrus** : sur `CAL`, `M3` obtient `AP = 0,6915` et calibre son seuil à `0,8540` ; `1 305 px` plus loin sur `EVAL`, la probabilité moyenne de `M3` sur l'encre chute à `0,2016` (sous le non-encre `0,2280`), réduisant le rappel à `0,68 %` (`1` seule composante connexe de `10 323` FN).
2. **Corrélation avec le décalage axial en profondeur `z`** : les seuls pixels où `M3` répond fortement (`TP`/`FP`) ont leur pic axial centré (`z ≈ 29–34`), alors que les `4 359` `FN` propres à `M3` (captés par `B1`) ont un pic axial médian à **`z = 45`** (bord de la fenêtre `[19:45)`).
3. **Modes d'erreur strictement complémentaires entre `M3` et `B1`** : `B1` (`pol = -1`) échoue par faux positifs massifs sur les bandes sombres de fibres (`15 028` FP, `98,5 %` en amas `≥ 64 px`), que `M3` rejette proprement (`14 973` TN) ; inversement, `M3` rate en bloc les zones d'encre décalées en profondeur ou en contraste.

## 4. Reproductibilité et limites

- **Script** : [`experiments/T35-benchmark-F1/m3_vs_b1_error_map.py`](../m3_vs_b1_error_map.py) (`SHA-256` `a4dd394f…`, commit `5e929b8` ; `git_dirty: true` dans le JSON uniquement parce que le PNG venait d'être écrit dans le dépôt avant l'appel `git_info()`).
- **Archives** : [`T35-m3-vs-b1-error-map.json`](T35-m3-vs-b1-error-map.json), [`T35-m3-vs-b1-error-map.png`](T35-m3-vs-b1-error-map.png) (`SHA-256` `ebe48223…`).
- **Temps / RAM** : `146,60 s` wall time sur 2 cœurs CPU (`15,17 s` garde + `61,22 s` CAL + `58,02 s` EVAL), pic RSS `1 408,0 Mo`.
- **Limites** : une seule paire `CAL`/`EVAL` sur un seul papyrus de réglage historique (`PHerc1667`, hors test réservé) ; résultat **strictement exploratoire et diagnostique**, ne constituant ni un test confirmatoire ni une évaluation générale de `M3` sur d'autres rouleaux.

```bash
PYTHONPATH=src /tmp/f1_venv/bin/python experiments/T35-benchmark-F1/m3_vs_b1_error_map.py \
  --weights /tmp/f1_cache/timesformer_GP_scroll1.safetensors \
  --data data/h003/P1667-R1_tune_only.npz \
  --manifest experiments/H003-cycle1/regions/P1667-R1/data-manifest.json \
  --out-json experiments/T35-benchmark-F1/results/T35-m3-vs-b1-error-map.json \
  --out-png experiments/T35-benchmark-F1/results/T35-m3-vs-b1-error-map.png
```
 l'encre tombe à `0,2016` (sous le non-encre `0,2280`, `AP = 0,1709`), réduisant la fraction prédite positive à `0,61 %` (`1` seule composante connexe de `10 323` FN).
2. **Association statistique observée avec `argmax_z` (sans preuve causale du feuillet porteur d'encre)** : sur `EVAL`, les `305` pixels positifs de `M3` présentent un maximum d'intensité CT médian autour de `z ≈ 29–34`, alors que les `4 359` FN propres à `M3` (captés par `B1`) ont un maximum CT médian à `z = 45`. Un maximum d'intensité CT à `z = 45` ne prouve toutefois pas à lui seul la position du feuillet porteur d'encre (il peut refléter un feuillet voisin plus brillant) ; c'est une piste d'investigation, pas une cause démontrée.
3. **Recouvrement partiel des erreurs entre `M3` et `B1`** : les deux méthodes partagent **`5 964` FN** (plus de la moitié de l'encre de `EVAL`). Sur le reste, leurs erreurs divergent : `B1` (`pol = -1`) produit `15 028` FP en bandes horizontales de fibres (`98,5 %` en amas `≥ 64 px`) que `M3` rejette (`14 973` M3-TN / B1-FP), tandis que `M3` manque `4 359` pixels d'encre sombres détectés par `B1`.

## 4. Reproductibilité et limites

- **Script** : [`experiments/T35-benchmark-F1/m3_vs_b1_error_map.py`](../m3_vs_b1_error_map.py) (`SHA-256` `a4dd394f…`, commit `5e929b8` ; `git_dirty: true` dans le JSON uniquement parce que le PNG venait d'être écrit dans le dépôt avant l'appel `git_info()`).
- **Archives** : [`T35-m3-vs-b1-error-map.json`](T35-m3-vs-b1-error-map.json), [`T35-m3-vs-b1-error-map.png`](T35-m3-vs-b1-error-map.png) (`SHA-256` `ebe48223…`).
- **Temps / RAM** : `146,60 s` wall time sur 2 cœurs CPU (`15,17 s` garde + `61,22 s` CAL + `58,02 s` EVAL), pic RSS `1 408,0 Mo`.
- **Limites** : une seule paire `CAL`/`EVAL` sur un seul papyrus de réglage historique (`PHerc1667`, hors test réservé) ; résultat **strictement exploratoire et diagnostique**, ne constituant ni un test confirmatoire ni une évaluation générale de `M3` sur d'autres rouleaux. Pour tout diagnostic ultérieur, journaliser également les quantiles de scores par classe sur `CAL` et `EVAL`.

```bash
PYTHONPATH=src /tmp/f1_venv/bin/python experiments/T35-benchmark-F1/m3_vs_b1_error_map.py \
  --weights /tmp/f1_cache/timesformer_GP_scroll1.safetensors \
  --data data/h003/P1667-R1_tune_only.npz \
  --manifest experiments/H003-cycle1/regions/P1667-R1/data-manifest.json \
  --out-json experiments/T35-benchmark-F1/results/T35-m3-vs-b1-error-map.json \
  --out-png experiments/T35-benchmark-F1/results/T35-m3-vs-b1-error-map.png
```
