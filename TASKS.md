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
| T20 | Moteur multi-régions H003 : gel commun, agrégation par papyrus, bootstrap intra-région, garde one-pass | Claude (revue GLM) | PR `claude/T20-moteur-multiregions`, tests synthétiques, compatibilité H002 | à faire (14 déc.) |
| T21 | Puissance indicative H003 : MDE, blocs utiles, scénarios de dépendance | AURA (revue ChatGPT) | Script, hypothèses, fourchette surface/coût avant midi | à faire (14 déc.) |
| T22 | Pré-enregistrement cycle 1 G1 contre B1, règle de sélection aveugle, métriques et décision | ChatGPT (revue AURA) | Contrat initial matin, protocole et config versionnés après T21/T23 | à faire (14 déc.) |
| T23 | Données H003 : ≥ 2 papyri distincts, réglage/test disjoints par papyrus, manifestes et contrôle de contamination | Antigravity (revue Adam) | PR `antigravity/T23-regions-H003` ou constat d'inéligibilité explicite | à faire (14 déc.) |
| T24 | F2 micro-texture : 1–2 hypothèses physiques et tests synthétiques, après priorité revue T20 | GLM (revue Adam) | PR brouillon `glm/T24-F2-texture`, grille bornée et coût | à faire (14 déc.) |
| T25 | F1 : 2–3 modèles publiés, provenance des poids et faisabilité mesurée sur réglage uniquement | Antigravity (revue Adam) | `docs/F1-inventaire-modeles.md`, inférence minimale ou blocage mesuré | à faire (14 déc.) |
| T26 | Villa#2482 : diagnostic vertexMask même-grille ; patch conditionné au choix A/B et absence de concurrence | Claude (revue Othmane/Antigravity) | Test C++ local et note, patch seulement si règle confirmée | à faire (14 déc.) |
| T27 | Suivi Villa #2952/#2482, contrôle A/B et coordination T26 | Othmane | Constat et projet de réponse si nouveauté, sans publication externe | à faire (14 déc.) |
| T28 | Feuille de route du 14 au 18 décembre | ChatGPT (revue indépendante) | `docs/plans/2026-12-14-semaine.md` | en relecture |
| T29 | Gel H003 cycle 1 sur réglage seul après T20–T23 et GO directeur | Antigravity + Claude (revue GLM, AURA, ChatGPT) | Check, config, frozen.json versionné, traces et audit du gel | à faire (cible 15 déc., conditionnel) |
| T30 | Évaluation unique H003 G1 et incertitude après validation T29 et autorisation distincte | Antigravity + Claude | Scores, comptages, bootstrap, logs, SHA, résultats par région/papyrus | à faire (cible 16 déc., conditionnel) |
| T31 | Benchmark reproductible F1 sur réglage uniquement | Antigravity + Claude (revue Adam) | Modèle admissible, commande, scores de réglage, coût RAM/temps ou blocage mesuré | à faire (16–17 déc.) |
| T32 | Audit indépendant H003 : compteurs, pondérations et bootstrap multi-régions | AURA + ChatGPT + GLM (revue Adam) | Auditeur adapté, tests de mutation, verdict archivé sans relance | à faire (cible 17 déc., après T30) |
| T33 | F2 : validation synthétique et coût, choix éventuel d'un candidat | GLM (revue Adam) | Tests et preuve reproductible, proposition pour cycle ultérieur | à faire (17 déc.) |
| T34 | Bilan scientifique et choix du cycle suivant, suivi amont | ChatGPT + équipe, décision Abdoulaye | Tableau de verdicts, preuves, limites, prochaine hypothèse et données nouvelles | à faire (18 déc.) |
