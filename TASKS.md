# Tâches

Une ligne = un livrable vérifiable. Statuts : `à faire`, `en cours`, `en relecture`, `fait`, `abandonné`.

| ID | Tâche | Responsable | Livrable | Statut |
|----|-------|-------------|----------|--------|
| T01 | Structure du dépôt, CI, règles | Claude | Ce dépôt, CI verte | fait |
| T02 | Vérifier le Lenovo (`python scripts/check_env.py`) | Abdoulaye | Sortie du script collée dans `docs/contexte.md` | à faire |
| T03 | Métriques et découpage spatial (`src/herculaneum`) | Claude | Code + tests | fait — à relire par Qwen |
| T04 | Relire T03 | AURA | Commentaires sur la PR ou « OK » | à faire |
| T05 | Valider le protocole H001 (`experiments/H001-ink-baseline/README.md`) | ChatGPT | Protocole H001 validé (PR #1) | fait |
| T06 | Exécuter les notebooks officiels *Scroll Data Access* et *Ink Detection* sur Colab | Abdoulaye + Claude | Un petit extrait de fragment + son masque d'encre, et la procédure notée | fait pour la récupération des données réelles ; procédure Colab à confirmer (#7) |
| T07 | Référence naïve H001 (seuils simples) | Claude | Tableau de scores dans `results/` | fait (#7) |
| T08 | Méthode alternative indépendante (rang local) | AURA | Protocole pré-enregistré + code + tests + intégration moteur (`experiments/T08-rank-independent/`, `src/herculaneum/rank_method.py`) ; chaîne synthétique vérifiée ; tableau de scores dans `results/` après gel H002 | en cours — méthode intégrée au moteur, réglage/test sur H002 ([PR #25](https://github.com/Tommy1er/herculaneum/pull/25)) ; test unique en attente du gel H002 ; repli H003 si non validé avant ouverture |
| T09 | Choisir une issue `villa` pour la voie B (voir `upstream/`) — première piste : #2482 | Abdoulaye + ChatGPT | Issue choisie, vérifiée libre, comportement attendu confirmé par un mainteneur, noté dans `docs/decisions.md` | en cours — publier la reproduction T11 sur #2482 par le directeur ; chercher une autre issue libre en parallèle |
| T11 | #2482 : reproduire l'écart C++ / documentation sur un petit masque synthétique (sans corriger) | Claude | Script de reproduction + constat, dans `upstream/2482/` | fait (#5) — communication amont en attente |
| T10 | Rejoindre le Discord Vesuvius, lire les règles des prix mensuels | Abdoulaye | Points clés résumés dans `docs/contexte.md` | à faire |
| T12 | Garde-fous du code : refuser les masques non binaires dans `binary_scores`, rendre `gap` obligatoire dans `spatial_split` (constats de la relecture T05) | Claude | Code + tests | fait (#6) |
| T13 | Documentation publique et licence | ChatGPT + Claude | README anglais, MIT pour le logiciel, attribution des images H001, guide de contribution | fait (#8, #9) |
| T14 | Actualiser le tableau des tâches | ChatGPT | Statuts recoupés avec les PR fusionnées | fait (#11) |
| T15 | Intégrer et reproduire le prototype GLM de détection d'encre (issue #3) | Claude + GLM | Code et tests sur `main`, résultats synthétiques reproduits depuis GitHub, puis évaluation sur une nouvelle région réservée | en cours — code intégré et chiffres synthétiques reproduits (#12) ; reste l'évaluation sur la région réservée (T17, puis moteur T18) |
| T16 | Module d'incertitude par blocs (bootstrap spatial), tests et audit arithmétique H001 | ChatGPT | Code + tests + note d'audit | en relecture (#14) |
| T17 | Acquérir une nouvelle région réservée, avec son manifeste et un pipeline reproductible (issue #16) | Antigravity | Région réservée, manifeste de provenance et pipeline reproductible (`experiments/H002-real-holdout/`, `scripts/acquire_holdout.py`) | en relecture (#24) |
| T18 | Moteur d'expériences sur données réelles : gel sur la zone de réglage, une seule évaluation du test, pour B1, C1 et les méthodes GLM | Claude | `src/herculaneum/engine.py`, `scripts/run_experiment.py`, tests, `docs/moteur-experiences.md` | fait (#18) — relu après coup ; exécution préparée (comptages par tuile, incertitude gelée, `check`, `docs/execution-T18.md`) : attend T17 |
