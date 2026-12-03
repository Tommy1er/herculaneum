# Tâches

Une ligne = un livrable vérifiable. Statuts : `à faire`, `en cours`, `en relecture`, `fait`, `abandonné`.

| ID | Tâche | Responsable | Livrable | Statut |
|----|-------|-------------|----------|--------|
| T01 | Structure du dépôt, CI, règles | Claude | Ce dépôt, CI verte | fait |
| T02 | Vérifier le Lenovo (`python scripts/check_env.py`) | Abdoulaye | Sortie du script collée dans `docs/contexte.md` | à faire |
| T03 | Métriques et découpage spatial (`src/herculaneum`) | Claude | Code + tests | fait — à relire par Qwen |
| T04 | Relire T03 | Qwen | Commentaires sur la PR ou « OK » | à faire |
| T05 | Valider le protocole H001 (`experiments/H001-ink-baseline/README.md`) | ChatGPT | Protocole H001 validé (PR #1) | fait |
| T06 | Récupérer un vrai extrait de fragment avec son masque d'encre | Claude | `scripts/fetch_crop.py` + manifeste (PHerc. Paris 4, fenêtre 2048 × 3072) | en relecture |
| T07 | Référence naïve H001 (seuils simples) | Claude | `experiments/H001-ink-baseline/results/` — B1 F0.5 0,234 vs 0,212 pour « tout encre » | en relecture |
| T08 | Méthode alternative H001 indépendante, sur une **nouvelle** fenêtre réservée | Qwen / GLM | Tableau de scores dans `results/` | à faire (données disponibles) |
| T09 | Choisir une issue `villa` pour la voie B (voir `upstream/`) — première piste : #2482 | Abdoulaye + ChatGPT | Issue choisie, vérifiée libre, comportement attendu confirmé par un mainteneur, noté dans `docs/decisions.md` | en cours |
| T11 | #2482 : reproduire l'écart C++ / documentation sur un petit masque synthétique (sans corriger) | Claude | Script de reproduction + constat, dans `upstream/2482/` | en relecture — reproduction exécutée (règle 0 vs 255 confirmée) |
| T10 | Rejoindre le Discord Vesuvius, lire les règles des prix mensuels | Abdoulaye | Points clés résumés dans `docs/contexte.md` | à faire |
| T12 | Garde-fous du code : refuser les masques non binaires dans `binary_scores`, rendre `gap` obligatoire dans `spatial_split` (constats de la relecture T05) | Claude | Code + tests | en relecture |
