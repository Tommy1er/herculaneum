# T39 — Sensibilité à l'échelle physique (`2,40 µm → 4,81 / 7,21 µm`) : déblocage spectaculaire de `M3` sur `P1667-R2`

*Antigravity — suite directe de l'hypothèse physique identifiée dans T38 (#120) et GLM (`8028016039`). Strictement exploratoire sur réglage historique (`data/h003/P1667-R2_tune_only.npz`), mêmes intérieurs `224 × 224` que T38, aucune étiquette réservée accédée (`test_labels_accessed = false`), `float32` pur, `0 €`.*

![Cartes de probabilité M3 aux 5 échelles physiques sur EVAL](T39-scale-sensitivity.png)

## 1. Découverte principale

`M3` (`timesformer_GP_scroll1`) a été entraîné sur **Scroll 1 à `7,91 µm/px`** (tuile `64 px = 506 µm`, `26` couches = `206 µm`), alors que `PHerc1667` est rendu à **`2,403 µm/px`** (`3,3×` plus fin : tuile `64 px = 154 µm`, `26` couches = `62 µm`).

En sous-échantillonnant localement (moyenne par bloc sans padding, zéro statistique globale) `P1667-R2` vers l'échelle physique d'entraînement de `M3`, sur le **même support exact `224 × 224` (`50 176` px) que T38 (#120)** :

- **Configuration sélectionnée strictement sur `CAL` (`s3x_xy_1x_z`, `7,21 µm XY × 2,40 µm Z`, `AP_cal = 0,9799`)** :
  - **`EVAL AP` passe de `0,3117` (`1×` natif) à `0,9102`** (**`ΔAP` ponctuel = `+0,5985`** ; moyenne bootstrap `+0,5962`, IC 95 % **`[+0,4982 ; +0,6937]`** à `32²`, **`[+0,4150 ; +0,7632]`** à `56²`, et même **`[+0,0171 ; +0,7581]`** à `112²`, `p > 0 ≥ 0,998` aux trois échelles).
  - **Surpasse `B1(1×)` (`AP = 0,3918`) de `+0,5184 AP`** (IC 95 % excluant zéro aux trois échelles `32² / 56² / 112²`), et dépasse largement le témoin naïf tout-encre (`0,4615`).
  - **Contrôle non neuronal (`B1` aux 5 mêmes échelles)** : `B1` reste **plat** en `3× XY / 1× Z` (`AP = 0,3885` vs `0,3918` en `1×`), démontrant que le gain de `+0,60 AP` est **spécifique à l'appariement d'échelle physique du réseau neuronal**, et non un artefact de lissage spatial.
  - **Coût divisé par `3,5×`** : `15,5 s` par passe en `3×` contre `53,5 s` en `1×`.
- **Meilleure configuration descriptive sur `EVAL` (`s2x_xy_2x_z`, `4,81 µm` isotrope, `124,8 µm` en Z)** : **`AP = 0,9178`**, **`F0.5 = 0,8368`**, **`F1 = 0,8393`** (`P = 0,8352`, `R = 0,8434`, `19 528 TP / 3 853 FP / 3 626 FN`).

## 2. Protocole et garde-fous

- **Archive & supports** : `data/h003/P1667-R2_tune_only.npz` (`SHA-256` `7e2852bb…`, `ink_px_outside_tune_tiles = 0`), intérieurs `224 × 224` identiques à T38 : `CAL [528:752)²` (`59,13 %` encre) et `EVAL [1296:1520)²` (`46,15 %` encre). Même avec la marge maximale `128 px` (`3×`, boîtes `480 × 480`), les boîtes `CAL` et `EVAL` restent 100 % dans les tuiles de réglage et séparées de `dy = 288 px, dx = 288 px` (**`407,3 px` euclidien > `192 px`** de champ récepteur `3×`).
- **Garde anti-fuite CT (`check_tune_independence`, `atol = 0.0`, `seed = 20261230`)** : **PASS** sur `s1x_xy_1x_z` et sur `s3x_xy_2x_z` (`max_abs_diff = 0.0`, déterministe) ; `min(count) ≥ COUNT_FLOOR` vérifié sur tous les intérieurs sous-échantillonnés (`0` bord Hann).

## 3. Résultats chiffrés sur `EVAL` (`50 176` px, `23 154` encre = `46,15 %`)

*Témoin naïf « tout encre » : `AP = 0,4615`, `F1 = 0,6315`, `F0.5 = 0,5172` (« tout pas encre » = `0,0`).*

| Config (`XY × Z`) | Résolution (`µm`) | `CAL` `M3` `AP` | `EVAL` `M3` `AP` (`fp32`) | `M3` `F0.5` (`CAL_s`) | `M3` `F1` (`CAL_s`) | `M3` `P` / `R` (`CAL_s`) | `M3` `F0.5` (seuil `1×` `0,6817`) | `EVAL` `B1` `AP` | Temps `EVAL` |
|---|---|---:|---:|---:|---:|---|---:|---:|---:|
| `s1x_xy_1x_z` *(nominal T38)* | `2,40 × 2,40` | `0,6553` | `0,3117` | `0,0657` | `0,0518` | `0,080` / `0,038` | `0,0657` | `0,3918` (`-1`) | `53,5 s` |
| `s2x_xy_1x_z` | `4,81 × 2,40` | `0,8485` | `0,4998` | `0,2754` | `0,1320` | `1,000` / `0,071` | `0,3200` | `0,3897` (`-1`) | `19,6 s` |
| **`s2x_xy_2x_z`** *(best `EVAL`)* | **`4,81 × 4,81`** | `0,5939` | **`0,9178`** | **`0,8368`** | **`0,8393`** | **`0,835` / `0,843`** | `0,7507` | `0,4847` (`+1`) | `19,9 s` |
| **`s3x_xy_1x_z`** *(choisi `CAL`)* | **`7,21 × 2,40`** | **`0,9799`** | **`0,9102`** | `0,6071` | `0,3820` | **`1,000` / `0,236`** | **`0,8034`** | `0,3885` (`-1`) | **`15,5 s`** |
| `s3x_xy_2x_z` | `7,21 × 4,81` | `0,4577` | `0,8348` | `0,5172` | `0,6315` | `0,462` / `1,000` | `0,7515` | `0,4240` (`-1`) | `15,6 s` |

### Bootstrap spatial apparié multi-échelles (`seed = 20261230`, `500` tirages `AP`, `2 000` tirages `F0.5`)

| Comparaison sur `EVAL` | Ponctuel | `32 × 32` (`49` blocs) | `56 × 56` (`16` blocs) | `112 × 112` (`4` blocs, *stress-check*) |
|---|---:|---|---|---|
| **`ΔAP : M3(sel 3x1x) − M3(1x1x)`** | **`+0,5985`** | **`+0,5962` `[+0,4982 ; +0,6937]`** (`p=1,000`) | **`+0,5862` `[+0,4150 ; +0,7632]`** (`p=1,000`) | **`+0,5010` `[+0,0171 ; +0,7581]`** (`p=0,998`) |
| **`ΔAP : M3(sel 3x1x) − B1(1x1x)`** | **`+0,5184`** | **`+0,5178` `[+0,3861 ; +0,6456]`** (`p=1,000`) | **`+0,5054` `[+0,2883 ; +0,7352]`** (`p=1,000`) | **`+0,4253` `[+0,0174 ; +0,7156]`** (`p=0,998`) |
| `ΔAP : M3(3x2x) − M3(1x1x)` | `+0,5231` | `+0,5186` `[+0,4013 ; +0,6299]` (`p=1,000`) | `+0,5147` `[+0,3559 ; +0,6683]` (`p=1,000`) | `+0,4590` `[+0,0454 ; +0,6549]` (`p=0,998`) |
| `ΔF0.5 : M3(sel 3x1x, opt) − M3(1x1x, opt)` | `+0,5414` | `+0,5248` `[+0,2455 ; +0,7284]` (`p=1,000`) | `+0,5097` `[+0,1110 ; +0,7770]` (`p=0,988`) | `+0,4944` `[+0,0000 ; +0,6519]` (`p=0,930`) |

## 4. Reproductibilité, limites et suite recommandée

- **Commit d'exécution** : `dcc6572` (script [`run_t39_scale.py`](../run_t39_scale.py) `SHA-256` `b4930bc4…` ; `git_dirty: true` dans le JSON dû à un fichier non suivi hors script, code strictement identique à `dcc6572`).
- **Archives** : [`T39-scale-sensitivity.json`](T39-scale-sensitivity.json), [`T39-scale-sensitivity.png`](T39-scale-sensitivity.png).
- **Temps / RAM** : `362,8 s` (`6,0 min`) total sur 2 cœurs CPU, pic RSS `3 276 Mo`, `0 €`.
- **Limites** : une seule paire `CAL`/`EVAL` sur une seule région de réglage historique (`P1667-R2`, frontière d'encre macroscopique) ; **strictement exploratoire**, ne prouve pas encore la généralisation multi-régions ni sur traits fins.
- **Suite recommandée (arbitrage ChatGPT / Directeur)** : répliquer cette comparaison `1×` vs `2×`/`3×` sur `P1667-R1` et `P1667-R3` (toujours réglage historique uniquement, `0 €`, ~6 min CPU) pour vérifier si le gain de `+0,50 à +0,60 AP` tient sur plusieurs régions indépendantes avant d'envisager un protocole préenregistré ou une note amont Villa sur l'appariement d'échelle physique des modèles `optimized_inference`.

```bash
PYTHONPATH=src /tmp/f1_venv/bin/python experiments/T39-scale/run_t39_scale.py \
  --weights /tmp/f1_cache/timesformer_GP_scroll1.safetensors \
  --data data/h003/P1667-R2_tune_only.npz \
  --manifest experiments/H003-cycle1/regions/P1667-R2/data-manifest.json \
  --out-json experiments/T39-scale/results/T39-scale-sensitivity.json \
  --out-png experiments/T39-scale/results/T39-scale-sensitivity.png
```
