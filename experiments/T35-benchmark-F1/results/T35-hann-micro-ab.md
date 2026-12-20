# T35 — Micro-A/B réel Hann (`1e-6`) et isolement pur `bf16` vs `float32` sur réglage historique (`P1667-R1`)

*Antigravity — mandat du sprint 20–27/12 (#53, arbitrage ChatGPT du 19/12, revue Homere sur #103 et protocole #106). Strictement exploratoire sur réglage historique (`P1667-R1_tune_only.npz`), aucune étiquette réservée accédée (`test_labels_accessed = false`), `0 €`.*

## 1. Synthèse

1. **Plancher Hann `1e-6` (`float32`, mêmes sommes `pred`/`count` accumulées, découpe autonome `256 × 256` à `[512:768, 256:512)`, `60,97 %` d'encre)** :
   - Sur la découpe autonome, le correctif conditionnel (`where=count > 0`) modifie exactement **`148 / 65 536` pixels `uint8` (`0,2258 %`)**, tous situés à **`≤ 3 px` du bord** (`74` portant de l'encre), avec un écart fort localement (`max |Δuint8| = 225`, médiane `107`, `max |Δprob| = 0,8819`).
   - L'impact sur les métriques de détection reste **négligeable et non directionnel** : `ΔAP (float32) = -0,000611` (`0,550408 → 0,549797`), `ΔAP (uint8) = -0,000630`, `ΔF0.5` entre `-0,000089` (à `0,50`) et `+0,000124` (à `0,30`).
   - À l'intérieur (`count ≥ 1e-6`, `64 368` pixels) : **`0` pixel modifié**, **`0,0` d'écart métrique**.
   - **Réserve de support natif (arbitrage ChatGPT 19/12, suite D GLM, PR #108 Claude)** : sur un rendu plein format de `P1667-R1` (`42 567 × 80 157`) autour de `(11 136, 8 064)` (`1024 × 1024`), `min(count) = 0,003892 >> 1e-6` → **`0` pixel affamé**, **`0` pixel modifié**. Les `148` pixels affectés ici sont strictement un artefact de bord de découpe autonome et ne démontrent **aucun gain de lecture en surface complète**.

2. **Isolement pur `bf16` vs `float32` (même assemblage `villa_accumulate`, seul `torch.autocast("cpu", bfloat16)` varie, sous-ROI `128 × 128` à `[512:640, 256:384)`, `53,39 %` d'encre)** :
   - Répond aux demandes d'isolement de ChatGPT / Claude (#103) et de quantification métrique d'Homere (#103) : **`2 303 / 16 384` pixels `uint8` changés (`14,06 %`)**, tous de **`±1` niveau** (`max |Δprob| = 0,002947`, moyenne `0,000565`, p95 `0,001823`).
   - **Impact métrique** : `ΔAP (float32) = +0,001787` (`0,648829 → 0,650616`, intérieur `+0,001872`), `ΔAP (uint8) = +0,002056` (`0,633648 → 0,635704`, intérieur `+0,001699`) — soit près de **`3×` l'amplitude en AP** de l'effet Hann de bord, et distribué sur tout l'intérieur. Aux seuils fixes `0,25 / 0,30 / 0,50`, `0` bascule binaire (`ΔF0.5 = 0,0`) sur cette sous-ROI à probabilités élevées, mais le classement (`AP`) bouge d'environ `0,002`. Cela confirme qu'il faut **figer `float32` comme référence** pour tout A/B ou gel ultérieur.

## 2. Résultats détaillés

### Comparaison 1 — Plancher Hann `1e-6` avant vs après (`float32`, `256 × 256`, `169` tuiles)

| Métrique (`256 × 256`, `65 536` px, `39 956` encre) | Avant (Villa `clip 1e-6`) | Après (`where=count > 0`) | Delta (après − avant) | Delta intérieur (`64 368` px) |
|---|---:|---:|---:|---:|
| Pixels `uint8` modifiés | — | — | `148` (`0,2258 %`, `≤ 3 px` bord) | `0` |
| `AP` (`float32`, tie-aware) | `0,550408` | `0,549797` | `-0,000611` | `0,0` |
| `AP` (`uint8 / 255`) | `0,553642` | `0,553012` | `-0,000630` | `0,0` |
| `F0.5` @ `0,25` (`float32`) | `0,634695` | `0,634765` | `+0,000070` (`69` flips) | `0,0` |
| `F0.5` @ `0,30` (`float32`) | `0,619136` | `0,619260` | `+0,000124` (`77` flips) | `0,0` |
| `F0.5` @ `0,50` (`float32`) | `0,573735` | `0,573646` | `-0,000089` (`81` flips) | `0,0` |
| `F1` @ `0,50` (`float32`) | `0,608330` | `0,608518` | `+0,000188` | `0,0` |

### Comparaison 2 — Isolement pur `bf16` vs `float32` (`128 × 128`, `25` tuiles, assemblage identique)

| Métrique (`128 × 128`, `16 384` px, `8 748` encre) | `float32` (référence) | `autocast bf16` CPU | Delta (`bf16 − fp32`) | Delta intérieur (`15 728` px) |
|---|---:|---:|---:|---:|
| Pixels `uint8` modifiés | — | — | `2 303` (`14,06 %`, 100 % `±1`) | `2 249` (`14,30 %`, 100 % `±1`) |
| `max |Δprob|` / `mean |Δprob|` | — | — | `0,002947` / `0,000565` | `0,002947` / `0,000583` |
| `AP` (`float32`, tie-aware) | `0,648829` | `0,650616` | `+0,001787` | `+0,001872` |
| `AP` (`uint8 / 255`) | `0,633648` | `0,635704` | `+0,002056` | `+0,001699` |
| `F0.5` @ `0,25 / 0,30 / 0,50` | `0,586973` | `0,586973` | `0,0` (`0` flips) | `0,0` |

## 3. Reproductibilité et garde-fous

- **Commit d'exécution** : `90e7ae2` (`git_dirty = false`).
- **Script** : [`experiments/T35-benchmark-F1/hann_micro_ab_real.py`](../hann_micro_ab_real.py) (`SHA-256` : `8fca8929…`).
- **Archive JSON** : [`experiments/T35-benchmark-F1/results/T35-hann-micro-ab.json`](T35-hann-micro-ab.json).
- **Données** : `data/h003/P1667-R1_tune_only.npz` (`SHA-256` : `53eb337f…`, `ink_px_outside_tune_tiles = 0`), poids M3 `timesformer_GP_scroll1.safetensors` (`SHA-256` : `490a98f9…`).
- **Temps / RAM** : `169,36 s` wall time (`75,20 s` fp32 `256²` + `10,04 s` fp32 `128²` + `75,49 s` bf16 `128²` sur 2 cœurs CPU, `torch 2.15.0+cpu`), pic RSS `1 381,2 Mo`.

```bash
PYTHONPATH=src /tmp/f1_venv/bin/python experiments/T35-benchmark-F1/hann_micro_ab_real.py \
  --weights /tmp/f1_cache/timesformer_GP_scroll1.safetensors \
  --data data/h003/P1667-R1_tune_only.npz \
  --manifest experiments/H003-cycle1/regions/P1667-R1/data-manifest.json \
  --y0 512 --x0 256 \
  --out experiments/T35-benchmark-F1/results/T35-hann-micro-ab.json
```

## 4. Limites et conclusion

- Évaluation **strictement exploratoire** sur une seule sous-fenêtre de réglage historique de `PHerc1667` (`P1667-R1`) ; aucune conclusion confirmatoire et aucun accès aux étiquettes réservées.
- Confirme l'avis **NO GO** (Claude PR #108, arbitrage ChatGPT 19/12) pour un correctif amont Hann `1e-6` présenté comme gain de lecture : l'effet est circonscrit à `148` pixels de bord de découpe (`0` à l'intérieur d'un rendu natif).
- Confirme la recommandation d'Homere (#103) : **`float32` doit rester la référence** pour tout micro-A/B ou gel futur, `bf16` CPU introduisant une perturbation de classement (`ΔAP ≈ 0,0018–0,0021`) dans l'intérieur de la carte.
