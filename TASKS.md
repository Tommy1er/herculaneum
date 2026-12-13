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
| T15 | Intégrer et reproduire le prototype GLM de détection d'encre (issue #3) | Claude + GLM | Code et tests sur `main`, résultats synthétiques reproduits depuis GitHub, puis évaluation sur une nouvelle région réservée | fait — évalué sur la région réservée H002 (#43) : pas de gain (IC contient 0) |
| T16 | Module d'incertitude par blocs (bootstrap spatial), tests et audit arithmétique H001 | ChatGPT | Code + tests + note d'audit | fait (#14, #23) |
| T17 | Acquérir une nouvelle région réservée, avec son manifeste et un pipeline reproductible (issue #16) | Antigravity | Région réservée, manifeste de provenance et pipeline reproductible (`experiments/H002-real-holdout/`, `scripts/acquire_holdout.py`) | fait (#24) |
| T18 | Moteur d'expériences sur données réelles : gel sur la zone de réglage, une seule évaluation du test, pour B1, C1 et les méthodes GLM | Claude | `src/herculaneum/engine.py`, `scripts/run_experiment.py`, tests, `docs/moteur-experiences.md` | fait (#18, #22) — gel #31, évaluation unique H002 #43 |
| T20 | Moteur multi-régions pour H003 (gel commun, test unique sur plusieurs fenêtres, référence par permutation des étiquettes, prévalence par région) | Claude | PR `claude/T20-moteur-multiregions`, tests, rejeu H002 identique | à faire (plan du 14 déc.) |
| T21 | Puissance a priori pour H003 depuis les blocs H002 | AURA | Script + effet minimal détectable et nombre de blocs requis | à faire (plan du 14 déc.) |
| T22 | Pré-enregistrement du cycle 1 H003 (G1 contre B1) | ChatGPT (contrôle AURA) | `experiments/H003-*/README.md` | à faire (plan du 14 déc.) |
| T23 | Régions réservées H003 (≥ 2 régions, ≥ 2 papyri) avec manifeste | Antigravity | PR `antigravity/T23-regions-H003` | à faire (plan du 14 déc.) |
| T24 | F2 micro-texture : observables non-intensité, code et tests synthétiques seulement | GLM | PR brouillon `glm/T24-F2-texture` | à faire (plan du 14 déc.) |
| T25 | Inventaire F1 : modèles d'encre publiés, données d'entraînement, risque de fuite, coût CPU | Antigravity | `docs/F1-inventaire-modeles.md` | à faire (plan du 14 déc.) |
| T26 | villa#2482 : correctif `vertexMask` même-grille (≥ 255) + test C++ | Claude (exécution du test : Antigravity) | `upstream/2482/vertexmask/` | à faire (plan du 14 déc.) |
