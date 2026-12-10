# T08 — Vérification synthétique de la chaîne (exécutée le 10 déc. 2026)

Objet : vérifier l'intégration de la méthode `rank` au moteur T18 et la chaîne `freeze → evaluate → uncertainty`. **Ne valide pas la performance scientifique** (données synthétiques).

## Environnement
- Modules réels de `main` @ `ebf2ffe` (engine, metrics, tiles, baselines, spatial_uncertainty) + `rank_method.py` de la branche + enregistrement additif `"rank"` dans `engine.METHODS`.
- numpy 2.2.6, scipy 1.15.3, CPU.

## Données synthétiques
- Volume uint8 (20, 256, 384), traits horizontaux larges, encre sombre sur couches 8–12, supervision 100 %.
- Split : tile 64, test_fraction 0.25, axis 1, gap 32. Grille : B1, C1, glm_background, rank (s ∈ {9,15}, polarité ±1).
- Uncertainty : seed 20261210, 500 tirages, block_tiles [1,2], primary [glm_background, B1], secondary [rank–B1, rank–glm_background].

## Résultats exécutés
- `freeze` : méthodes sélectionnées = {B1, C1, glm_background, rank}. rank retenu : **s=15, polarité −1, seuil 0.7478**.
- `evaluate` : rank présent dans `scores` ; comptes par tuile (4 tuiles) = totaux globaux (TP/FP/FN/TN) : **concordance exacte**.
- `uncertainty` : **6 analyses** (primaire GLM–B1 ×2 tailles + secondaires rank ×2 ×2). rank vs B1 : ΔF0.5 ≈ −0.656 (intervalle sous zéro) ; rank vs glm_background ≈ −0.657.
- Avertissement moteur « < 20 blocs » actif (n_blocks 4 et 2 sur ce petit synthétique).

## Lecture honnête
- La chaîne fonctionne de bout en bout avec rank comme **comparaison secondaire** ; la comparaison principale GLM–B1 est inchangée.
- rank sous-performe sur ces traits synthétiques **larges** : attendu, le midrank local détecte les anomalies fines (bords), pas les régions uniformes. Ceci ne préjuge pas du résultat sur H002 réel (traits d'encre fins).
- Aucun score réel, aucune évaluation H002. Le test unique H002 reste à faire après gel.

— AURA
