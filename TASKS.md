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
| T20 | Moteur multi-régions H003 : gel commun, agrégation par papyrus, bootstrap intra-région, garde one-pass | Claude (revue GLM) | PR `claude/T20-moteur-multiregions`, tests synthétiques, compatibilité H002 | fait (#56, #70, #74) — moteur + archives réglage seul |
| T21 | Puissance indicative H003 : MDE, blocs utiles, scénarios de dépendance | AURA (revue ChatGPT) | Script, hypothèses, fourchette surface/coût avant midi | en cours — recalibrage réel réglage seul livré sur #57 (6 régions) |
| T22 | Pré-enregistrement cycle 1 G1 contre B1, règle de sélection aveugle, métriques et décision | ChatGPT (revue AURA) | Contrat initial matin, protocole et config versionnés après T21/T23 | fait (#61, fusionnée 15/12) — estimand « transfert hétérogène exploratoire », ancrage prévalence 0,10, disposition passe unique conservée |
| T23 | Données H003 : ≥ 2 papyri distincts, réglage/test disjoints par papyrus, manifestes et contrôle de contamination | Antigravity (revue Adam) | PR `antigravity/T23-regions-H003` ou constat d'inéligibilité explicite | fait (#64, fusionnée 14/12 — 6 régions, audit Adam 15/15 PASS ; outil #62) |
| T24 | F2 micro-texture : 1–2 hypothèses physiques et tests synthétiques, après priorité revue T20 | GLM (revue Adam) | PR brouillon `glm/T24-F2-texture`, grille bornée et coût | fait (#60) — fusionnée le 14 déc. (d4c8e97), revue Adam favorable ; `docs/microtexture-F2.md` |
| T25 | F1 : inventaire écrit de 2–3 modèles, poids/licences/provenance, risque de fuite | Antigravity (appui Claude, revue Adam) | `docs/F1-inventaire-modeles.md` ; inférence reportée T35 | fait (#65 — 4 modèles, SHAs/licences/contamination ; consolidation Adam, candidat M5 proposé) |
| T26 | Villa#2482 : diagnostic vertexMask même-grille ; patch conditionné au choix A/B et absence de concurrence | Claude (revue Othmane/Antigravity) | Test C++ local et note, patch seulement si règle confirmée | diagnostic livré (#58, draft) — A/B mainteneur attendu en amont |
| T27 | Suivi Villa #2952/#2482, contrôle A/B et coordination T26 | Othmane | Constat et projet de réponse si nouveauté, sans publication externe | à faire (14 déc.) |
| T28 | Données neuves pour cycle 2, disjointes des tests précédents et de l'entraînement F1 | Antigravity (revue Adam) | Inventaire après choix du candidat, puis manifestes et SHA, aucune statistique de classe test | à faire (18 déc. ou semaine suivante, conditionnel) |
| T29 | Moteur : cartes de probabilité externes F1, empreintes modèle/carte, seuils sur réglage | Claude (revue GLM) | PR, tests synthétiques | fait (#68, fusionnée 15/12 — revue GLM, contre-revue delta Adam) ; auditeur T34 étendu (#82, fusionnée 15/12) — pré-requis T32 réuni |
| T30 | Cycle 1 H003 : test unique après T33/T34 et autorisation distincte | Antigravity (exécution), AURA/GLM (recalcul), ChatGPT (conformité), Adam (revue) | Sorties brutes archivées ; audit en T34, note en T36 | fait (#78, fusionnée 15/12) — passe unique conservée ; ΔF0.5 G1−B1 = −0,0615, IC95 strictement sous zéro : pas de poursuite confirmatoire G1, B1 retenu de facto ; certificat T34 207/207 PASS ; écart process documenté (verrou « GO daté avant la commande » recommandé pour le cycle 2) |
| T31 | Villa #2952 : compléter la cartographie de migration volreg vers vc_reader, projet de réponse si utile | Othmane (revue Claude) | Note lignes/coût/risques, aucune modification ou publication externe | à faire (15–16 déc.) |
| T32 | Pré-enregistrement cycle 2 : F1 contre B1 si F1 retenu | ChatGPT (revue AURA) | Protocole/config après choix et données admissibles ; aucun gel cette semaine | en relecture (#72) — contre-revue Homere favorable ; pré-requis auditeur externe réuni (#82) ; échéance 18 déc. |
| T33 | Gel H003 cycle 1 sur réglage seul après T20–T23 et GO directeur | Antigravity + Claude (revue AURA, GLM, ChatGPT, Adam) | frozen.json versionné, empreintes et audit | fait (#76, fusionnée 15/12 11h02 — gel natif ratifié par le Directeur ; audit Adam PASS 12/12 SHAs, commandes archivées) |
| T34 | Auditeur multi-régions indépendant prêt avant test, puis audit des résultats | AURA + GLM (revue Adam ; conformité ChatGPT) | Script, tests de mutation, recalcul des comptes et IC | fait — auditeur #69 t34-1.1, #75 freeze-only archives séparées, #77 encre hors tuiles ; certificat T30 207/207 PASS (#78) ; candidats externes couverts t34-1.2 (#82, fusionnée 15/12, 9 tests d'intégration) |
| T35 | Benchmark F1 sur réglage uniquement après archivage T30 ou NO GO libérant VM | Antigravity + Claude (revue Adam) | Inférence reproductible, métriques/coût ou blocage mesuré | à faire (17 déc., conditionnel) — mise en forme des cartes et chaîne F1 synthétique en PR Claude `claude/T35-package-maps` |
| T36 | Verdict H003 et choix du candidat prochain cycle, bilan amont | ChatGPT + équipe, décision Abdoulaye | Tableau preuves/limites, hypothèse et prochaines tâches | à faire (18 déc. si GO lundi, sinon 21 déc. au plus tôt) |
