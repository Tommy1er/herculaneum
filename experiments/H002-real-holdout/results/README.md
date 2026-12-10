# Résultats H002 — Évaluation unique sur données réelles et incertitude préinscrite

## Verdict synthétique

**Résultat négatif / non concluant** sur la fenêtre réelle réservée H002 (`PHerc. Paris 4`, segment `w00_20231016151002`, `y=[12928, 14976)`, `x=[14592, 17664)`, `z=[0, 65)`).

- **Comparaison principale préinscrite (`glm_combination − B1`)** :
  - **Analyse principale (blocs `128 × 128 px`, `k = 1`, 80 blocs)** : `ΔF0.5 = +0,0026`, IC 95 % `[-0,0277 ; +0,0327]` → **l'intervalle contient zéro** (gain incertain).
  - **Sensibilité (blocs `256 × 256 px`, `k = 2`, 24 blocs)** : `ΔF0.5 = +0,0026`, IC 95 % `[-0,0309 ; +0,0374]` → **l'intervalle contient zéro**.
- **Ensemble des 16 analyses préinscrites** (8 comparaisons × 2 tailles de blocs) : **tous les intervalles à 95 % contiennent zéro**. Aucune des six méthodes classiques évaluées (`B1`, `C1`, `glm_background`, `glm_texture`, `glm_combination`, `rank`) ne démontre d'amélioration statistiquement soutenue par rapport à `B1` ni par rapport à la référence naïve « tout encre » (`all_ink`, `F0.5 = 0,1224`) sur cette bande de test.

Conformément aux règles du projet (`AGENTS.md`), ce résultat négatif est publié tel quel, sans ajustement a posteriori ni nouvelle ouverture du test.

---

## Traçabilité et commandes exactes

- **Commit Git d'évaluation** : `2f3dce0004355de9eb7a832804bba56d118b22fc` (`code_dirty_at_evaluation: false`, `code_dirty_at_uncertainty: false`).
- **Commit Git du gel (`frozen.json`)** : `d9ed70d57499fcb5f26b800e4e2d53c54955f66c` (PR #31, fusionnée dans `main` au commit `2f3dce0`, contre-vérifiée à 76/76 identiques sur les données réelles de réglage via PR #41).
- **Archive de données (non versionnée)** : `data/phercparis4_w00_y12928_x14592.npz`
  - SHA-256 : `9745ddf858fee5ad39522e32139912f6fd55a40cf2da701f7f55567958347cf5`
- **Empreintes du gel (`experiments/H002-real-holdout/results/frozen.json`)** :
  - SHA-256 du fichier brut : `1979a1a33836c6148e1f32f3b28b87ace7578a6a839c55f51744d49865578f16`
  - `frozen_sha256` (empreinte interne enregistrée dans `scores.json` et `uncertainty.json`) : `3264b038d644cb868bc53bf48cae1a7c3f9f1aceafeb33e76c81461148962eb7`
- **Environnement Python** : `numpy 2.5.5`, `scipy 1.18.1` (Linux x86_64).
- **Découpage spatial** :
  - Réglage : 272 tuiles (`128 × 128 px`), `4 456 448` pixels supervisés, `1 185 840` pixels d'encre (prévalence `26,61 %`).
  - Bande de garde (gap) : `256 px` (`2` colonnes de tuiles, `x ∈ [2176, 2432)`).
  - Test réservé (ouvert une seule fois) : 80 tuiles (`128 × 128 px`, `0` tuile sans supervision), `1 310 720` pixels supervisés, `131 572` pixels d'encre (prévalence `10,04 %`).

Commandes exécutées sur `2f3dce0004355de9eb7a832804bba56d118b22fc` (journal complet dans `eval-log.txt`) :

```bash
.venv/bin/python scripts/run_experiment.py evaluate \
  --data data/phercparis4_w00_y12928_x14592.npz \
  --frozen experiments/H002-real-holdout/results/frozen.json \
  --out experiments/H002-real-holdout/results/scores.json

.venv/bin/python scripts/run_experiment.py uncertainty \
  --frozen experiments/H002-real-holdout/results/frozen.json \
  --scores experiments/H002-real-holdout/results/scores.json \
  --out experiments/H002-real-holdout/results/uncertainty.json
```

---

## Scores sur la région de test réservée (`scores.json`)

| Méthode | Couches | Seuil gelé | F0.5 réglage | VP | FP | FN | VN | Précision | Rappel | F1 | **F0.5 test** | AP test |
|---|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|
| `all_no_ink` | — | — | — | 0 | 0 | 131 572 | 1 179 148 | 0,0000 | 0,0000 | 0,0000 | **0,0000** | — |
| `all_ink` | — | — | — | 131 572 | 1 179 148 | 0 | 0 | 0,1004 | 1,0000 | 0,1824 | **0,1224** | — |
| `B1` | `[24, 41)` | 0,3490 | 0,4455 | 51 580 | 444 002 | 79 992 | 735 146 | 0,1041 | 0,3920 | 0,1645 | **0,1220** | 0,1090 |
| `C1` | `[30, 35)` | 0,0211 | 0,3487 | 37 955 | 336 227 | 93 617 | 842 921 | 0,1014 | 0,2885 | 0,1501 | **0,1165** | 0,1078 |
| `glm_background` | `[30, 35)` | 0,1766 | 0,3487 | 37 953 | 336 313 | 93 619 | 842 835 | 0,1014 | 0,2885 | 0,1501 | **0,1165** | 0,1096 |
| `glm_texture` | `[24, 41)` | 0,2052 | 0,4175 | 55 422 | 449 335 | 76 150 | 729 813 | 0,1098 | 0,4212 | 0,1742 | **0,1289** | 0,1178 |
| `glm_combination` | `[24, 41)` | 0,4986 | 0,4183 | 64 155 | 546 599 | 67 417 | 632 549 | 0,1050 | 0,4876 | 0,1728 | **0,1246** | 0,1082 |
| `rank` | `[30, 35)` | 0,2125 | 0,3138 | 115 432 | 1 029 885 | 16 140 | 149 263 | 0,1008 | 0,8773 | 0,1808 | **0,1225** | 0,0995 |

- Cas à dénominateur nul (`zero_denominator_cases`) : `['all_no_ink']`.
- Cohérence des blocs (`block_counts`) : la somme des 80 tuiles supervisées reproduit exactement les effectifs globaux `(VP, FP, FN, VN)` pour les 8 méthodes.

---

## Incertitude préinscrite par blocs spatiaux (`uncertainty.json`)

Bootstrap apparié par blocs spatiaux (T16), graine `20261210`, `10 000` rééchantillonnages, intervalles percentiles à 95 %. Les deux tailles de blocs prévues par le plan sont rapportées ensemble : `128 px` (`k = 1`, 80 blocs, analyse principale) et `256 px` (`k = 2`, 24 blocs, sensibilité à la corrélation spatiale).

| Rôle | Comparaison (`A − B`) | `ΔF0.5` observé | IC 95 % — `128 px` (`k = 1`, 80 blocs) | IC 95 % — `256 px` (`k = 2`, 24 blocs) | Lecture |
|---|---|---:|---|---|---|
| **Principale** | `glm_combination − B1` | `+0,0026` | `[-0,0277 ; +0,0327]` | `[-0,0309 ; +0,0374]` | Contient 0 (incertain) |
| Secondaire | `glm_background − B1` | `-0,0055` | `[-0,0362 ; +0,0240]` | `[-0,0405 ; +0,0285]` | Contient 0 (incertain) |
| Secondaire | `glm_texture − B1` | `+0,0069` | `[-0,0248 ; +0,0379]` | `[-0,0264 ; +0,0422]` | Contient 0 (incertain) |
| Secondaire | `C1 − B1` | `-0,0055` | `[-0,0362 ; +0,0240]` | `[-0,0405 ; +0,0285]` | Contient 0 (incertain) |
| Secondaire | `B1 − all_ink` | `-0,0004` | `[-0,0381 ; +0,0369]` | `[-0,0459 ; +0,0428]` | Contient 0 (incertain) |
| Secondaire | `rank − B1` | `+0,0005` | `[-0,0369 ; +0,0381]` | `[-0,0430 ; +0,0464]` | Contient 0 (incertain) |
| Secondaire | `rank − glm_combination` | `-0,0021` | `[-0,0187 ; +0,0152]` | `[-0,0199 ; +0,0158]` | Contient 0 (incertain) |
| Secondaire | `rank − all_ink` | `+0,0001` | `[-0,0011 ; +0,0011]` | `[-0,0012 ; +0,0011]` | Contient 0 (incertain) |

---

## Observations et limites

1. **Effondrement des scores entre réglage et test (décalage de distribution)** :
   - Sur le réglage, les scores `F0.5` variaient de `0,3138` (`rank`) à `0,4455` (`B1`) avec une prévalence d'encre de `26,61 %`.
   - Sur la bande de test spatialement séparée (`gap = 256 px`), la prévalence tombe à `10,04 %`, et toutes les méthodes tombent autour de `F0.5 = 0,1165–0,1289`, avec une précision proche de la prévalence (`0,101–0,110`) et une AP proche de la prévalence (`0,100–0,118`).
   - Les seuils gelés sur une zone plus riche en encre ne se transfèrent pas utilement sur une bande moins dense, et même indépendamment du seuil (AP), le pouvoir discriminant de ces filtres simples sur cette bande est très faible.
2. **Confirmation des redondances observées au gel** :
   - `glm_background` et `C1` produisent des prédictions quasi identiques (`F0.5 = 0,1165` vs `0,1165`, écart de seulement 2 VP).
   - `rank` fonctionne proche d'un prédicteur « tout encre » sur le test (`rappel = 87,73 %`, `F0.5 = 0,1225` contre `0,1224` pour `all_ink`, `ΔF0.5 = +0,0001`, IC 95 % `[-0,0011 ; +0,0011]`).
   - `glm_texture` obtient le meilleur `F0.5` ponctuel (`0,1289`, `AP = 0,1178`), mais son écart face à `B1` (`+0,0069`) reste largement englobé dans l'incertitude spatiale (`[-0,0248 ; +0,0379]` à 128 px).
3. **Portée statistique** :
   - Les intervalles percentiles sont descriptifs et conditionnels à cette fenêtre unique et à ce découpage en blocs. Ils ne permettent pas de généraliser à d'autres fragments ou rouleaux.
   - Ce résultat négatif propre et reproductible documente néanmoins la limite des filtres locaux simples (intensité, contraste, texture, rang) sur un vrai scan `PHerc. Paris 4` avec séparation spatiale stricte, et renforce l'argument en faveur du passage à des modèles d'apprentissage automatique entraînés sur un corpus plus large.

---

## Fichiers archivés

- [`scores.json`](scores.json) : scores globaux et comptages par bloc (`block_counts`, 80 tuiles × 8 méthodes).
- [`uncertainty.json`](uncertainty.json) : 16 analyses bootstrap appariées préinscrites (8 comparaisons × 2 tailles de blocs).
- [`eval-log.txt`](eval-log.txt) : sortie console brute des deux commandes `evaluate` et `uncertainty`.
- [`frozen.json`](frozen.json) : gel inchangé issu de la PR #31.
