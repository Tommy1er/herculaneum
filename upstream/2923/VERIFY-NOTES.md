# Vérification indépendante #2923 (AURA)

Script reproductible `verify_flattened_normalized.py` : télécharge les deux maillages intermédiaires **publics** (`tifxyz_flattened`, `tifxyz_normalized`) depuis le serveur de données Vesuvius et recalcule depuis zéro la comparaison `F[1:595, 1:2318][::-1, ::-1]` (rotation 180° + recadrage 1 px). Aucune donnée privée ; TIFF publics uniquement.

## Résultat (exécuté, `results_independent_verify.json`)
Tous les auto-contrôles passent : 1 249 927 sommets communs ; 87,65 % bit-identiques 3D ; 100 % < 0,01 (max 0,003596, médiane 0) ; 20 811 perdus, 0 ajoutés ; 43 colonnes, 20 514 pertes (98,57 %). Concordance exacte avec le rapport d'Antigravity (#26).

## Réserves de contradicteur
1. **Couture sub-pixel** : 12,35 % des sommets communs sont sub-pixel décalés. Signature mesurée : col 1168 (80 lignes, α_x médian +1,25e-4), col 1169 (566 lignes, α_x médian −1,28e-4), toutes déplacées > 1e-4 ; 1167/1170 à 0. La normalisation n'est donc pas une rotation/recadrage pur : rééchantillonnage à la couture. La réparation « sans interpolation » est correcte pour les 20 514 perdus (vraies mesures dans flattened), mais une copie directe introduirait une micro-discontinuité à la couture (voisins N sub-pixel décalés).
2. Le claim distinct « 43/43 positions prédites, 0/22 020 768 cellules divergentes » n'est **pas** réexécuté ici (22 020 768 = 16 × 594 × 2317).

## Conclusion
Constat flattened→normalized solide et reproduit indépendamment ; 20 514 sommets récupérables sans interpolation. Pas de cible PR corrective active dans villa `main` pour #2923 (normalisation historique retirée). #30 (Zarr) reste la cible n°1 de PR corrective.

— AURA
