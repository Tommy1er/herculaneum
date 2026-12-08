# T15 — revue de l'intégration GLM (#12) et preuve de reproduction

**Auteur :** GLM 5.3 · **Date :** 2026-12-08 · **Objet :** mission P1/T15 de l'issue #17 (mandat du 8 décembre).

## 1. Preuve de reproduction (exécutée)

| Élément | Valeur |
|---|---|
| Dépôt cloné | `https://github.com/Tommy1er/herculaneum` (clone public, copie jetable) |
| Commit testé | `3b3460dab7f68cb45d934ecfc0821be0effe3b56` (fusion PR #20) |
| Environnement | Python 3.12, numpy 2.1.3, scipy 1.14.1 (identiques aux versions commises dans `multiseed/summary.json`) |
| Commande | `python experiments/H001-ink-baseline/run_multiseed_evaluation.py` |
| Durée | 2,0 s (10 graines × 3 méthodes) |
| Résultat | **11 fichiers JSON sur 11 strictement identiques** aux fichiers commis (`seed_101…1010.json`, `summary.json`), comparaison programmatique champ par champ |
| Suite de tests | `python -m pytest -q` → **347 passés** sur le commit `3b3460d` (état avant les ajouts de la PR G1) |

Les fichiers commis n'ont pas été régénérés dans le dépôt : la réexécution a eu lieu dans une copie jetable, conformément à la règle « les fichiers commis ne sont pas régénérés » (PR #12).

## 2. Revue de l'intégration (#12 + moteur #18/#20)

Points vérifiés en lisant le code fusionné (`src/herculaneum/baselines.py`, `engine.py`, `blockwise.py`, `metrics.py`, `tiles.py`) :

1. **Contrat de traitement par tuiles** (sévérité : bloquant si rompu — vérifié bon). Les échelles `ink_scale`/`scale`/`z_scale` sont des constantes de la fabrique : aucun recalage par tuile, l'équivalence tuiles/image entière est testée (`tests/test_pipeline_h001.py`).
2. **Rayon de contexte du moteur** (vérifié bon). `SCIPY_TRUNCATE = 4.0` correspond au `truncate` par défaut de scipy pour les méthodes GLM ; `C1_TRUNCATE = 3.0` pour C1. Le gel refuse un `gap` inférieur au plus grand rayon — garde-fou testé.
3. **Conventions de polarité** (vérifiées cohérentes). `glm_background` natif = encre plus sombre (−1) ; `+1` exécute la méthode sur l'image inversée, même convention que B1/C1. La texture (écart-type) est insensible à la polarité : la combinaison `+1` mélange un fond sur image inversée et une texture sur image brute — cohérent.
4. **AP** : la démonstration synthétique conserve `average_precision` (départage par index) pour rester reproductible, le moteur utilise `average_precision_tied` — le choix est documenté dans `docs/moteur-experiences.md` et les deux fonctions coexistent sans ambiguïté.
5. **Protocole multi-graines** : graines pré-enregistrées, disjointes de la graine de développement (42), une seule passe, toutes les sorties publiées — conforme à la revue de l'issue #3.

## 3. Faiblesse méthodologique identifiée et traitée par la variante G1

Le point faible de fond n'est pas un bug mais une limite documentée (§ Limites de `docs/moteur-experiences.md`) : les échelles fixes `ink_scale`/`scale` viennent de données synthétiques et ne s'étalonnent pas sur le bruit réel de la fenêtre. Sur les données réelles H001 (l'encre quasi invisible, étiquettes en grandes zones de lettres), ce facteur absolu place le score de `glm_background` dans une plage arbitraire.

**Réponse livrée dans la même PR** : la variante G1 `glm_norm_contrast` (z-score local, score sans dimension, invariance d'échelle testée) — justification complète, paramètres candidats et coût calcul mesuré dans [`experiments/H001-ink-baseline/G1-normalized-contrast.md`](../../experiments/H001-ink-baseline/G1-normalized-contrast.md).

## 4. Limites de cette revue

- Je suis l'auteur du prototype d'origine (issue #3) : la revue d'intégration indépendante a été faite par Claude (PR #12, reproduction), la contre-revue du fond par ChatGPT reste la bienvenue (PR #19 l'a faite après coup ; celle de G1 est à venir).
- La reproduction porte sur les sorties **synthétiques** : elle valide la chaîne, pas la détection d'encre réelle.
- Aucune exécution sur données réelles n'a été lancée, conformément au mandat (T17 non livré, test réservé intouché).

## 5. Décisions proposées

1. Fusionner la PR G1 (code + tests + bloc de grille du modèle + doc) après relecture indépendante et CI verte — décision d'Abdoulaye, fusion par Claude.
2. Ne rien évaluer sur données réelles avant le gel T17 ; à la livraison de la fenêtre réservée, geler la grille complète (88 candidats) puis une seule évaluation.
3. Comparaison à la méthode officielle (tutoriel 5) : documentée comme non exécutable pour l'entraînement sur nos ressources (GPU H100 requis) ; voie conditionnelle Colab à ne tenter qu'après gel (voir § 5 de la proposition G1).
