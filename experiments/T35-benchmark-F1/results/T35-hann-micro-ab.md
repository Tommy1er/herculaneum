# T35 — Micro-A/B réel Hann (`1e-6`) et isolement pur `bf16` vs `float32` sur réglage historique (`P1667-R1`)

*Antigravity — mandat du sprint 20–27/12 (#53, arbitrage ChatGPT du 19/12, revue Homere sur #103, contre-revues ChatGPT et Codex sur #109). Strictement exploratoire sur réglage historique (`P1667-R1_tune_only.npz`), aucune étiquette réservée accédée (`test_labels_accessed = false`), `0 €`.*

## 1. Synthèse

1. **Plancher Hann `1e-6` (`float32`, mêmes sommes `pred`/`count` accumulées, découpe autonome `256 × 256` à `[512:768, 256:512)`, `60,97 %` d'encre)** :
   - Sur la découpe autonome, le correctif conditionnel (`where=count > 0`) modifie exactement **`148 / 65 536` pixels `uint8` (`0,2258 %`)**, tous situés à **`≤ 3 px` du bord** (`74` portant de l'encre), avec un écart fort localement (`max |Δuint8| = 225`, médiane `107`, `max |Δprob| = 0,8819`).
   - L'impact sur les métriques de détection reste **négligeable et non directionnel** : `ΔAP (float32) = -0,000611` (`0,550408 → 0,549797`), `ΔAP (uint8) = -0,000630`, `ΔF0.5` entre `-0,000089` (à `0,50`) et `+0,000124` (à `0,30`). Par ailleurs, sur cette sous-fenêtre `256²`, l'AP avant/après (`0,550408` / `0,549797`) et le `F0.5` aux trois seuils restent **sous le témoin naïf « tout encre »** (`AP = 0,609680`, `F0.5 = 0,661304`).
   - À l'intérieur (`count ≥ 1e-6`, `64 368` pixels) : **`0` pixel modifié**, **`0,0` d'écart métrique**.
   - **Réserve de support natif (arbitrage ChatGPT 19/12, suite D GLM, PR #108 Claude)** : le zéro natif est calculé géométriquement sous grille complète pour `P1667-R1` (`42 567 × 80 157`) sur la fenêtre `1024 × 1024` à `(11 136, 8 064)`, où `min(count) = 0,003892 >> 1e-6` → **`0` pixel affamé**, **`0` pixel modifié**. Les `148` pixels affectés ici sont strictement un artefact de bord de découpe autonome et ne démontrent **aucun gain de lecture en surface complète**.

2. **Isolement pur `bf16` vs `float32` (même assemblage `villa_accumulate`, seul `torch.autocast("cpu", bfloat16)` varie, sous-ROI `128 × 128` à `[512:640, 256:384)`, `53,39 %` d'encre)** :
   - Répond aux demandes d'isolement de ChatGPT / Claude (#103) et de quantification métrique d'Homere (#103) : **`2 303 / 16 384` pixels `uint8` changés (`14,06 %`, `2 249` intérieur)**, tous de **`±1` niveau** (`max |Δprob| = 0,002947`, moyenne `0,000565`, p95 `0,001823`).
   - **Impact métrique** : `ΔAP (float32) = +0,001787` (`0,648829 → 0,650616`, intérieur `+0,001872`), `ΔAP (uint8) = +0,002056` (`0,633648 → 0,635704`, intérieur `+0,001699`). *(Les supports `128²` et `256²` ayant des prévalences et géométries différentes, on ne compare pas directement l'amplitude relative de `ΔAP` entre les deux expériences.)*
   - **Limite de saturation des seuils sur `128²`** : dans les deux précisions et aux trois seuils (`0,25 / 0,30 / 0,50`), `TP + FP = 8 482 + 7 394 = 15 876 = 126²` ; les `508` pixels du périmètre ont un poids Hann nul (`count = 0` → sortie `0`) et les `266` faux négatifs sont tous sur ce périmètre. Les prédictions binaires retiennent donc **tout l'intérieur et seulement l'intérieur** : les `0` bascule binaire (`ΔF0.5 = 0,0`) ne sont pas informatives sur ce support, tandis que le classement continu (`AP`) bouge d'environ `0,002`. Cela confirme qu'il faut **figer `float32` comme référence** pour tout A/B ou gel ultérieur.

## 2. Témoins naïfs (`AGENTS.md`, calculés sans nouvelle inférence)

Calculés exactement depuis les effectifs `(N, P)` archivés dans le JSON (`AP` groupée constante = `P / N`, `F1` tout encre = `2P / (N + P)`, `F0.5` tout encre = `5P / (4N + P)` ; « tout pas encre » donne `P = R = F1 = F0.5 = 0,0`) :

| Support supervisé | `N` pixels | `P` positifs (encre) | Prévalence = `AP` constante | `F1` tout encre | `F0.5` tout encre | `F1` / `F0.5` tout pas encre |
|---|---:|---:|---:|---:|---:|---:|
| `256 × 256` (`[512:768, 256:512)`) | `65 536` | `39 956` | `0,609680` | `0,757517` | `0,661304` | `0,0` |
| `128 × 128` (`[512:640, 256:384)`) | `16 384` | `8 748` | `0,533936` | `0,696164` | `0,588821` | `0,0` |

## 3. Résultats détaillés

### Comparaison 1 — Plancher Hann `1e-6` avant vs après (`float32`, `256 × 256`, `169` tuiles)

| Métrique (`256 × 256`, `65 536` px, `39 956` encre) | Témoin tout encre | Avant (Villa `clip 1e-6`) | Après (`where=count > 0`) | Delta (après − avant) | Delta intérieur (`64 368` px) |
|---|---:|---:|---:|---:|---:|
| Pixels `uint8` modifiés | — | — | — | `148` (`0,2258 %`, `≤ 3 px` bord) | `0` |
| `AP` (`float32`, tie-aware) | `0,609680` | `0,550408` | `0,549797` | `-0,000611` | `0,0` |
| `AP` (`uint8 / 255`) | `0,609680` | `0,553642` | `0,553012` | `-0,000630` | `0,0` |
| `F0.5` @ `0,25` (`float32`) | `0,661304` | `0,634695` | `0,634765` | `+0,000070` (`69` flips) | `0,0` |
| `F0.5` @ `0,30` (`float32`) | `0,661304` | `0,619136` | `0,619260` | `+0,000124` (`77` flips) | `0,0` |
| `F0.5` @ `0,50` (`float32`) | `0,661304` | `0,573735` | `0,573646` | `-0,000089` (`81` flips) | `0,0` |
| `F1` @ `0,50` (`float32`) | `0,757517` | `0,608330` | `0,608518` | `+0,000188` | `0,0` |

### Comparaison 2 — Isolement pur `bf16` vs `float32` (`128 × 128`, `25` tuiles, assemblage identique)

| Métrique (`128 × 128`, `16 384` px, `8 748` encre) | Témoin tout encre | `float32` (référence) | `autocast bf16` CPU | Delta (`bf16 − fp32`) | Delta intérieur (`15 728` px) |
|---|---:|---:|---:|---:|---:|
| Pixels `uint8` modifiés | — | — | — | `2 303` (`14,06 %`, 100 % `±1`) | `2 249` (`14,30 %`, 100 % `±1`) |
| `max |Δprob|` / `mean |Δprob|` | — | — | — | `0,002947` / `0,000565` | `0,002947` / `0,000583` |
| `AP` (`float32`, tie-aware) | `0,533936` | `0,648829` | `0,650616` | `+0,001787` | `+0,001872` |
| `AP` (`uint8 / 255`) | `0,533936` | `0,633648` | `0,635704` | `+0,002056` | `+0,001699` |
| `F0.5` @ `0,25 / 0,30 / 0,50` *(seuils saturés : `126²` intérieur)* | `0,588821` | `0,586973` | `0,586973` | `0,0` (`0` flip — non informatif) | `0,0` |

## 4. Reproductibilité et garde-fous

- **Commit d'exécution** : `90e7ae2` (`git_dirty = false`).
- **Script** : [`experiments/T35-benchmark-F1/hann_micro_ab_real.py`](../hann_micro_ab_real.py) (`SHA-256` : `4b95af0b…`, conforme au JSON archivé — aucune relance Hann effectuée).
- **Archive JSON** : [`experiments/T35-benchmark-F1/results/T35-hann-micro-ab.json`](T35-hann-micro-ab.json).
- **Données** : `data/h003/P1667-R1_tune_only.npz` (`SHA-256` : `53eb337f…`, `ink_px_outside_tune_tiles = 0`), poids M3 `timesformer_GP_scroll1.safetensors` (`SHA-256` : `490a98f9…`).
- **Temps / RAM** : `169,36 s` wall time (`75,20 s` fp32 `256²` + `10,04 s` fp32 `128²` + `75,49 s` bf16 `128²` + `8,63 s` de chargement modèle/données et métriques sur 2 cœurs CPU, `torch 2.15.0+cpu`), pic RSS `1 381,2 Mo`.

```bash
PYTHONPATH=src /tmp/f1_venv/bin/python experiments/T35-benchmark-F1/hann_micro_ab_real.py \
  --weights /tmp/f1_cache/timesformer_GP_scroll1.safetensors \
  --data data/h003/P1667-R1_tune_only.npz \
  --manifest experiments/H003-cycle1/regions/P1667-R1/data-manifest.json \
  --y0 512 --x0 256 \
  --out experiments/T35-benchmark-F1/results/T35-hann-micro-ab.json
```

## 5. Limites et conclusion

- Évaluation **strictement exploratoire** sur une seule sous-fenêtre de réglage historique de `PHerc1667` (`P1667-R1`) ; aucune conclusion de performance générale, aucune conclusion confirmatoire et aucun accès aux étiquettes réservées.
- Confirme l'avis **NO GO** (Claude PR #108, arbitrage ChatGPT 19/12 et 21/12) pour un correctif amont Hann `1e-6` présenté comme gain de lecture : l'effet est circonscrit à `148` pixels de bord de découpe autonome (`0` à l'intérieur d'un rendu natif calculé géométriquement sous grille complète).
- Confirme la recommandation d'Homere (#103) : **`float32` doit rester la référence** pour tout micro-A/B ou gel futur, `bf16` CPU introduisant une perturbation de classement (`ΔAP ≈ +0,0018–0,0021`) dans l'intérieur de la carte.
