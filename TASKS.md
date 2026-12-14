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
| T08 | Méthode alternative indépendante (rang local) | AURA | Code, tests, protocole, évaluation H002 #43 | fait — aucun gain démontré sur H002 |
| T09 | Contributions amont Villa | Abdoulaye + ChatGPT | #2482, #2923, #2938 et PR #2952 | en cours — arbitrages mainteneurs attendus |
| T11 | #2482 : reproduire l'écart C++ / documentation et tests indépendants | Claude + équipe | Reproduction #5, régressions Linux/macOS publiées sur #2482 | fait — choix A/B encore attendu |
| T10 | Rejoindre le Discord Vesuvius, lire les règles des prix mensuels | Abdoulaye | Points clés résumés dans `docs/contexte.md` | à faire |
| T12 | Garde-fous du code : refuser les masques non binaires dans `binary_scores`, rendre `gap` obligatoire dans `spatial_split` (constats de la relecture T05) | Claude | Code + tests | fait (#6) |
| T13 | Documentation publique et licence | ChatGPT + Claude | README anglais, MIT pour le logiciel, attribution des images H001, guide de contribution | fait (#8, #9) |
| T14 | Actualiser le tableau des tâches | ChatGPT | Statuts recoupés avec les PR fusionnées | fait (#11) |
| T15 | Intégrer et reproduire le prototype GLM de détection d'encre (issue #3) | Claude + GLM | Code et tests sur `main`, résultats synthétiques reproduits depuis GitHub, puis évaluation sur une nouvelle région réservée | fait — évalué sur la région réservée H002 (#43) : pas de gain (IC contient 0) |
| T16 | Module d'incertitude par blocs (bootstrap spatial), tests et audit arithmétique H001 | ChatGPT | Code + tests + note d'audit | fait (#14, #23) |
| T17 | Acquérir une nouvelle région réservée, avec son manifeste et un pipeline reproductible (issue #16) | Antigravity | Région réservée, manifeste de provenance et pipeline reproductible (`experiments/H002-real-holdout/`, `scripts/acquire_holdout.py`) | fait (#24) |
| T18 | Moteur d'expériences sur données réelles : gel sur la zone de réglage, une seule évaluation du test, pour B1, C1 et les méthodes GLM | Claude | `src/herculaneum/engine.py`, `scripts/run_experiment.py`, tests, `docs/moteur-experiences.md` | fait (#18, #22) — gel #31, évaluation unique H002 #43 |
| T20 | Moteur multi-régions, gel commun, agrégation, bootstrap, garde one-pass | Claude (revue GLM) | #56 + séparation archives #70 | fait pour #56 ; #70 en relecture (priorité T33) |
| T21 | Puissance indicative H003 : scénarios et recalibrage réglage seul | AURA (revue ChatGPT, données Antigravity) | #57 corrigée, variance appariée et effectifs blocs 128/256 | en cours — recalibrage réel |
| T22 | Pré-enregistrement G1/B1 et config avant gel | ChatGPT (revue AURA) | #61 v2, config finale après T21/T23/#70 | en relecture — choix physique et puissance à arbitrer |
| T23 | Données H003 : 2 papyri, réglage/test disjoints, provenance, hashes | Antigravity (revue Adam) | #64, audit #62 et rapports réglage seul | en relecture — 4 régions, 256 tuiles nominales |
| T24 | F2 micro-texture : hypothèses et tests synthétiques | GLM (revue Adam) | #60, rayon cracks et preuves AP/coût à corriger avant usage réel | fait pour prototype #60 ; correctif non critique |
| T25 | F1 : inventaire poids/licences/provenance/contamination | Antigravity (revue Adam, appui Othmane) | #65 référence ; apports #63 consolidés sans doublon | en relecture — 4 modèles, aucun poids téléchargé |
| T26 | Villa#2482 : diagnostic vertexMask, patch conditionnel A/B | Claude (revue Othmane/Antigravity) | #58 diagnostic et limites, aucun patch concurrent | en relecture — diagnostic livré, A/B attendu |
| T27 | Suivi Villa #2952/#2482, contrôle A/B et coordination T26 | Othmane | Constat et projet de réponse si nouveauté, sans publication externe | à faire (14 déc.) |
| T28 | Données neuves cycle 2 hors entraînement et tests historiques | Othmane (inventaire), Antigravity (acquisition conditionnelle), Adam (revue) | Inventaire dès lundi ; manifestes après choix du candidat | en cours — préparation, pas de gel |
| T29 | Adaptateur cartes de probabilité F1, empreintes, seuils réglage | Claude (revue GLM) | #68, rebase après #70 et non-régression | en relecture anticipée |
| T30 | Cycle 1 H003 : test unique après T33/T34 et autorisation distincte | Antigravity (exécution), AURA/GLM (recalcul), ChatGPT (conformité), Adam (revue) | Sorties brutes archivées ; audit en T34, note en T36 | à faire (16–18 déc., conditionnel) |
| T31 | Villa #2952 : surface migration vc_reader, projet de réponse si utile | Othmane (revue Claude) | #48 analyse existante ; compléter seulement lacunes | en cours — étude déjà produite, décision externe attendue |
| T32 | Pré-enregistrement cycle 2 F1 contre B1 si retenu | ChatGPT (revue AURA) | Squelette dès disponibilité, protocole/config après choix et données | à faire — préparation anticipée, aucun gel cette semaine |
| T33 | Gel H003 sur réglage seul après T20–T23 et GO directeur | Antigravity + Claude (revue AURA, GLM, ChatGPT, Adam) | #70 + auditeur tune-only compatible ; frozen.json versionné, empreintes et audit | à faire — dès prérequis validés, cible 15 déc. |
| T34 | Auditeur multi-régions indépendant puis audit des résultats | AURA + GLM (revue Adam ; conformité ChatGPT) | #69 fusionnée ; adaptation tune-only #70 et F1 synthétique ; #59 contrôle complémentaire | en cours — version t34-1.1 intégrée, validation interface et résultats à faire |
| T35 | Benchmark F1 sur réglage après archivage T30 ou NO GO libérant VM | Antigravity + Claude (revue Adam, appui Othmane) | Préparation synthétique hors VM dès maintenant ; inférence et coût mesurés ou blocage | à faire — conditionnel |
| T36 | Verdict H003 et choix du candidat prochain cycle, bilan amont | ChatGPT + équipe, décision Abdoulaye | Tableau preuves/limites, hypothèse et prochaines tâches | à faire (18 déc. si GO lundi, sinon 21 déc. au plus tôt) |
