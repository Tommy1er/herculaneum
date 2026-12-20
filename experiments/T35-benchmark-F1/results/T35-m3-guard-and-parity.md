# T35 — Garde de fuite CT (`inference_guard.py`) et parité de prétraitement M3 / variante locale inspirée de Villa sur poids réels

> **Cloisonnement et provenance du run archivé** :
> - **Aucune étiquette de test consultée** (`test_labels_accessed = false`).
> - **Aucune étiquette d'encre utilisée dans l'inférence** : le tableau `z["ink"]` de l'archive de réglage séparée `data/h003/P1667-R1_tune_only.npz` (`53eb337f…`) est lu **uniquement** pour le contrôle d'intégrité fail-closed vérifiant `ink_px_outside_tune_tiles == 0` (la clé `"ink_labels_accessed": false` du JSON archivé au run `93c2f06` désignait l'absence d'usage dans l'inférence ; conservée telle quelle dans le JSON pour préserver l'artefact exact du run).
> - Exécuté sur les **vrais poids PyTorch** [`scrollprize/timesformer_GP_scroll1`](https://huggingface.co/scrollprize/timesformer_GP_scroll1) (licence **MIT**, rev `61b81d31`, SHA-256 `490a98f9…`, chargé `strict=True`).
> - **Traçabilité du script** : exécuté sur la base Git `6b4799bcd6a70081c24650699cfd995c7ca06022` avec [`../test_m3_guard_and_parity.py`](../test_m3_guard_and_parity.py) au commit `93c2f06` (SHA-256 du script exécuté : `56477d7de6d4153c036126af7a8e2cf8fcf509962536ad7a93c74297030181f6`).
> - Données complètes : [`m3_guard_and_parity.json`](m3_guard_and_parity.json) · Coût total mesuré : **`232,63 s` CPU (2 vCPU)**, pic RSS **`1 422,8 Mo`**, **`0 €`**.

## 1. Validation du garde de fuite CT (`PR #80`) sur le vrai modèle M3

Première exécution de `herculaneum.inference_guard.check_tune_independence` (`scope="test"`, `atol=0.0`, `seed=20261216`, mutations `constant` + `noise`) directement sur le vrai modèle TimeSformer GP :

| Recette M3 testée | Géométrie (`tune / gap / test`) | Déterminisme (`repeat`) | Mutation `constant` (`max_abs_diff` / px déplacés) | Mutation `noise` (`max_abs_diff` / px déplacés) | Temps CPU | **Verdict garde** |
|---|---|---|---:|---:|---:|---|
| **`m3_local_step64_div255`** (recette #83) | `128×384` (`128 / 128 / 128`) | `0,0` (`True`) | **`0,0`** (`0 / 16 384`) | **`0,0`** (`0 / 16 384`) | `24,18 s` | **PASS** |
| **`m3_villa_step16_hann_clip200`** *(variante locale inspirée de Villa)* | `64×320` (`64 / 128 / 128`) | `0,0` (`True`) | **`0,0`** (`0 / 4 096`) | **`0,0`** (`0 / 4 096`) | `27,84 s` | **PASS** |
| **`m3_global_zscore`** *(témoin positif fuyant)* | `128×384` (`128 / 128 / 128`) | `0,0` (`True`) | **`0,093535`** (`16 384 / 16 384`) | **`0,136077`** (`16 384 / 16 384`) | `18,70 s` | **FAIL (fuite détectée)** |

**Conclusion partie 1** : les deux recettes locales (`step=64` et variante locale `step=16 + Hann`) sont exactement déterministes (`0,0`) et ne dépendent pas de la bande CT réservée avec `gap = 128 px` (`> 64 px`, aucun patch touchant une tuile de réglage n'atteint la bande test), ce qui confirme l'absence de normalisation globale cachée ; à l'inverse, une normalisation globale volontairement introduite sur le même modèle réel est immédiatement interceptée (`max_abs_diff = 0,1361`, `100 %` des pixels de réglage déplacés).

## 2. Sensibilité des cartes au prétraitement M3 (#83 vs variante locale inspirée de Villa, PR #88 §1)

> **Distinction vis-à-vis de Villa `optimized_inference`** : les recettes `B_*` de ce run sont une **variante locale inspirée de Villa** (`step=16`, fenêtre de Hann 2D avec plancher `1e-6` aux coins). Le code officiel de Villa normalise la fenêtre de Hann par sa somme et pondère également par la validité (laissant `1 020` pixels de bord à poids cumulé nul sur `256²` au pas 16 avant traitement final). Ce tableau mesure la **sensibilité des cartes** aux choix de prétraitement sur `256 × 256` (où les bords pèsent lourd), pas la qualité de détection ni une parité stricte avec le conteneur Villa.

Sous-fenêtre CT de réglage **`256 × 256`** (`y = [0, 256), x = [0, 256)`, couches `[19, 45)`, `0,132 %` des voxels `> 200`, écart tenseur d'entrée `/255` vs `clip(0,200)/200` : `max = 0,215686`, `mean = 0,101947`, `r = 0,999435`) :

| Recette | Normalisation | Pavage / fenêtrage | Patchs (`256²`) | Temps CPU (`256²`) | SHA-256 carte probas (`float32`) | Plage `[min, max, mean]` |
|---|---|---|---:|---:|---|---|
| `A_div255_step64` (#83) | `uint8 / 255` | `step=64`, direct | `16` | `7,87 s` | `e7f19579…` | `[0,188564 ; 0,900985 ; 0,438284]` |
| `A_clip200_step64` | `clip(0,200) / 200` | `step=64`, direct | `16` | `7,26 s` | `910a2033…` | `[0,203303 ; 0,905841 ; 0,454273]` |
| `B_div255_step16_hann` | `uint8 / 255` | `step=16`, Hann 2D (plancher `1e-6`) | `169` | `68,74 s` | `c7ccc4b7…` | `[0,192405 ; 0,909369 ; 0,498595]` |
| `B_clip200_step16_hann` *(variante Villa)* | `clip(0,200) / 200` | `step=16`, Hann 2D (plancher `1e-6`) | `169` | `68,51 s` | `6edc35fd…` | `[0,182327 ; 0,908743 ; 0,516125]` |

### Décomposition des écarts (alignée exactement sur `m3_guard_and_parity.json`)

| Comparaison | Contraste | Probas `max_abs_diff` | Probas `mean_abs_diff` | Probas `p95` | **Probas Pearson `r`** | Logits `max_abs_diff` | Logits `r` |
|---|---|---:|---:|---:|---:|---:|---:|
| `A_div255_step64` vs `A_clip200_step64` | Scaling seul (`step=64`) | `0,090923` | `0,029350` | `0,070969` | **`0,988717`** | `0,389370` | `0,986841` |
| `B_div255_step16` vs `B_clip200_step16` | Scaling seul (`step=16`) | `0,255072` | `0,041891` | `0,142058` | **`0,955918`** | `1,093237` | `0,959225` |
| `A_div255_step64` vs `B_div255_step16_hann` | Pavage seul (`div255`) | `0,602554` | `0,138440` | `0,427186` | **`0,619701`** | `2,885384` | `0,628089` |
| `A_div255_step64` vs `B_clip200_step16_hann` | Écart combiné (#83 vs variante Villa) | `0,598170` | `0,152402` | `0,441377` | **`0,611722`** | `2,863692` | `0,619428` |

*(Le 4e contraste du plan 2×2 — pavage seul à `clip200` constant, `A_clip200_step64` vs `B_clip200_step16_hann` — a été ajouté au script pour toute exécution ultérieure ; il n'est pas recalculé rétroactivement dans le JSON archivé.)*

### Projection de coût CPU par région complète (`2048 × 3072`, d'après `tile_starts`)

Le coût suit le **nombre de patchs** (et non l'aire) :

| Pavage (`tile_starts`) | Patchs / région `2048×3072` | Temps projeté / région (débit mesuré sur `256²`) | Temps projeté / 4 régions | Ratio de coût |
|---|---:|---:|---:|---:|
| **`step=64`** (`32 × 48`) | **`1 536`** | **`~12,6 min`** (`0,492 s/patch`) | **`~50 min`** | `1,0×` |
| **`step=16`** (`125 × 189`) | **`23 625`** | **`~160 min`** (`0,406 s/patch`) | **`~10,7 h`** | **`~12,7×`** |

**Enseignement clé pour T32 (cycle 2)** : les cartes de probabilités sont fortement sensibles au pavage (`r = 0,6197` sur `256²` entre `step=64` sans recouvrement et `step=16 + Hann`, contre `r = 0,9887` pour le seul changement de diviseur `/255` vs `clip(0,200)/200`), avec un surcoût CPU d'environ **`12,7×`** au pas `16` sur une région complète. Le protocole T32 doit figer explicitement **un seul** pavage et **une seule** normalisation avant le gel, sans jamais mélanger les deux.

## 3. Reproductibilité

```bash
/tmp/f1_venv/bin/python experiments/T35-benchmark-F1/test_m3_guard_and_parity.py \
    --weights /tmp/f1_cache/timesformer_GP_scroll1.safetensors \
    --data data/h003/P1667-R1_tune_only.npz \
    --manifest experiments/H003-cycle1/regions/P1667-R1/data-manifest.json \
    --out experiments/T35-benchmark-F1/results/m3_guard_and_parity.json
```
