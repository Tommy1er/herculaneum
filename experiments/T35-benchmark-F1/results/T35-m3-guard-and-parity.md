# T35 — Garde de fuite CT (`inference_guard.py`) et parité de prétraitement M3 / Villa sur poids réels

> **Strictement label-free et réglage seul** (`test_labels_accessed = false`, `ink_labels_accessed = false`, `ink_px_outside_tune_tiles = 0`).  
> Exécuté sur les **vrais poids PyTorch** [`scrollprize/timesformer_GP_scroll1`](https://huggingface.co/scrollprize/timesformer_GP_scroll1) (licence **MIT**, rev `61b81d31`, SHA-256 `490a98f9…`, chargé `strict=True`) et sur l'archive de réglage séparée `data/h003/P1667-R1_tune_only.npz` (`53eb337f…`).  
> Données complètes : [`m3_guard_and_parity.json`](m3_guard_and_parity.json) · Script : [`../test_m3_guard_and_parity.py`](../test_m3_guard_and_parity.py) · Coût total mesuré : **`232,63 s` CPU (2 vCPU)**, pic RSS **`1 422,8 Mo`**, **`0 €`**.

## 1. Validation du garde de fuite CT (`PR #80`) sur le vrai modèle M3

Première exécution de `herculaneum.inference_guard.check_tune_independence` (`scope="test"`, `atol=0.0`, `seed=20261216`, mutations `constant` + `noise`) directement sur le vrai modèle TimeSformer GP :

| Recette M3 testée | Géométrie (`tune / gap / test`) | Déterminisme (`repeat`) | Mutation `constant` (`max_abs_diff` / px déplacés) | Mutation `noise` (`max_abs_diff` / px déplacés) | Temps CPU | **Verdict garde** |
|---|---|---|---:|---:|---:|---|
| **`m3_local_step64_div255`** (recette #83) | `128×384` (`128 / 128 / 128`) | `0,0` (`True`) | **`0,0`** (`0 / 16 384`) | **`0,0`** (`0 / 16 384`) | `24,18 s` | **PASS** |
| **`m3_villa_step16_hann_clip200`** (recette Villa) | `64×320` (`64 / 128 / 128`) | `0,0` (`True`) | **`0,0`** (`0 / 4 096`) | **`0,0`** (`0 / 4 096`) | `27,84 s` | **PASS** |
| **`m3_global_zscore`** *(témoin positif fuyant)* | `128×384` (`128 / 128 / 128`) | `0,0` (`True`) | **`0,093535`** (`16 384 / 16 384`) | **`0,136077`** (`16 384 / 16 384`) | `18,70 s` | **FAIL (fuite détectée)** |

**Conclusion partie 1** : les deux recettes locales (`step=64` et `step=16 + Hann`) sont **exactement déterministes (`0,0`) et rigoureusement indépendantes de la bande CT réservée** dès lors que la bande de garde vérifie `gap ≥ 128 px` (`> context_radius_px = 64`), tandis qu'une normalisation globale introduite sur le même modèle réel est immédiatement interceptée (`max_abs_diff = 0,1361`, `100 %` des pixels de réglage déplacés).

## 2. Parité de prétraitement M3 (#83 vs Villa `optimized_inference`, PR #88 §1)

Comparaison sur la même sous-fenêtre CT de réglage **`256 × 256`** (`y = [0, 256), x = [0, 256)`, couches `[19, 45)`, `0,132 %` des voxels `> 200`, écart tenseur d'entrée `/255` vs `clip(0,200)/200` : `max = 0,215686`, `mean = 0,101947`, `r = 0,999435`) :

| Recette | Normalisation | Pavage / fenêtrage | Patchs | Temps CPU | SHA-256 carte probas (`float32`) | Plage `[min, max, mean]` |
|---|---|---|---:|---:|---|---|
| `A_div255_step64` (#83) | `uint8 / 255` | `step=64`, direct | `16` | `7,87 s` | `e7f19579…` | `[0,1886 ; 0,9010 ; 0,4383]` |
| `A_clip200_step64` | `clip(0,200) / 200` | `step=64`, direct | `16` | `7,26 s` | `910a2033…` | `[0,2033 ; 0,9058 ; 0,4543]` |
| `B_div255_step16_hann` | `uint8 / 255` | `step=16`, Hann 2D | `169` | `68,74 s` | `c7ccc4b7…` | `[0,1924 ; 0,9094 ; 0,4986]` |
| `B_clip200_step16_hann` (Villa) | `clip(0,200) / 200` | `step=16`, Hann 2D | `169` | `68,51 s` | `6edc35fd…` | `[0,1823 ; 0,9087 ; 0,5161]` |

### Décomposition de l'écart (scaling vs pavage)

| Comparaison | Effet isolé | Probas `max_abs_diff` | Probas `mean_abs_diff` | Probas `p95` | **Probas Pearson `r`** | Logits `max_abs_diff` | Logits `r` |
|---|---|---:|---:|---:|---:|---:|---:|
| `A_div255_step64` vs `A_clip200_step64` | **Scaling seul** (`step=64`) | `0,090923` | `0,029350` | `0,070969` | **`0,988717`** | `0,389370` | `0,986841` |
| `B_div255_step16` vs `B_clip200_step16` | **Scaling seul** (`step=16`) | `0,255072` | `0,041891` | `0,115356` | **`0,955918`** | `1,150465` | `0,953841` |
| `A_div255_step64` vs `B_div255_step16_hann` | **Pavage seul** (`step=64` vs `16+Hann`) | **`0,602554`** | **`0,138440`** | `0,427186` | **`0,619701`** | **`2,885384`** | `0,628089` |
| `A_div255_step64` vs `B_clip200_step16_hann` | **Écart total #83 vs Villa** | **`0,598170`** | **`0,152402`** | `0,441377` | **`0,611722`** | **`2,863692`** | `0,619428` |

**Enseignement clé pour T32 (cycle 2)** :
1. **L'essentiel de l'écart entre #83 et le chemin optimisé Villa provient du pavage recouvrant (`step=16 + Hann`, `r = 0,62`, `max = 0,60`)**, et non du diviseur (`/255` vs `clip(0,200)/200`, `r = 0,99` à `step=64`).
2. **Coût CPU mesuré** : sur `256 × 256`, `step=16 + Hann` prend `68,5 s` (`8,7×` plus lent que `step=64` à `7,9 s`), soit ~`109 min` projetées par région complète `2048 × 3072` (~`7,3 h` pour 4 régions) contre ~`11 min` par région (`44 min` pour 4 régions) au `step=64`.
3. **Règle d'arbitrage** : le protocole T32 doit figer explicitement **un seul** pavage (`step=64` ou `step=16 + Hann`) et **une seule** normalisation avant le gel, sans jamais mélanger les deux.

## 3. Reproductibilité

Hash Git lors de l'exécution : `6b4799bcd6a70081c24650699cfd995c7ca06022`.

```bash
/tmp/f1_venv/bin/python experiments/T35-benchmark-F1/test_m3_guard_and_parity.py \
    --weights /tmp/f1_cache/timesformer_GP_scroll1.safetensors \
    --data data/h003/P1667-R1_tune_only.npz \
    --manifest experiments/H003-cycle1/regions/P1667-R1/data-manifest.json \
    --out experiments/T35-benchmark-F1/results/m3_guard_and_parity.json
```
