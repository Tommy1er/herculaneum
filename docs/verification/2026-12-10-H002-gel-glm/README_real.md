# Contre-vérification indépendante H002 sur données réelles (réglage seul)

Ce dossier complète le recalcul indépendant du gel H002 ([PR #37](https://github.com/Tommy1er/herculaneum/pull/37), script de Claude pour le rôle GLM) en versionnant **le script producteur exact** et **le rapport sur les vraies données de réglage seul** (`report_real.json`).

## Reproductibilité et entrées exactes

- **Commit du dépôt vérifié** : `2f3dce0004355de9eb7a832804bba56d118b22fc` (fusion du gel H002, PR #31).
- **Script producteur versionné** : [`independent_freeze_check.py`](independent_freeze_check.py)
  - Copie bit-à-bit du commit `5df8927` de la PR #37 (`claude/H002-contre-verif-glm`).
  - SHA-256 : `f6ef5ef9e624b53486c5951cfdca23a45aaf9d0d72f99b6a32aa6ed45458a3d9`.
- **Gel vérifié** : `experiments/H002-real-holdout/results/frozen.json`
  - SHA-256 brut : `1979a1a33836c6148e1f32f3b28b87ace7578a6a839c55f51744d49865578f16`.
- **Archive de réglage seul (non versionnée)** : `data/phercparis4_w00_y12928_x14592_tune_only.npz`
  - Produite par `scripts/acquire_holdout.py` (zéro étiquette hors zone de réglage : `real_ink_px_outside_tune = 0`).
  - SHA-256 : `d10017bcd1b6982ba1a4ef9879b148f93229e36fde4cc89b53c7906976bac1fb`.
  - Archive complète associée (non lue ici) : `9745ddf858fee5ad39522e32139912f6fd55a40cf2da701f7f55567958347cf5`.
- **Environnement Python** : `numpy 2.5.5`, `scipy 1.18.1` (Linux x86_64).

## Commande exacte exécutée

```bash
.venv/bin/python -I docs/verification/2026-12-10-H002-gel-glm/independent_freeze_check.py \
  . \
  experiments/H002-real-holdout/results/frozen.json \
  docs/verification/2026-12-10-H002-gel-glm/report_real.json \
  data/phercparis4_w00_y12928_x14592_tune_only.npz
```

## Résultats archivés ([`report_real.json`](report_real.json))

| Contrôle | Résultat |
|---|---|
| `split_tune_equal` / `split_test_equal` | `true` / `true` (`272` tuiles réglage, `80` tuiles test, gap `256 px`) |
| `real_tune_px` / `real_tune_ink_px` | `4 456 448` / `1 185 840` |
| `real_ink_px_outside_tune` | `0` (aucune étiquette de test lue) |
| `real_rows_compared` | `76 / 76` |
| `real_max_abs_df05` | `0.0` |
| `real_max_abs_dthreshold` | `0.0` |
| `real_selected_equal` (6 méthodes) | `6 / 6` (`true` pour `B1`, `C1`, `glm_background`, `glm_texture`, `glm_combination`, `rank`) |
| `real_engine_rows_equal_frozen` | `true` |
| Durée recalcul indépendant | `426.3 s` |
