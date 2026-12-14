# T32 — Cycle 2, comparaison d’un modèle publié F1 à B1

**Projet de pré-enregistrement du 14 décembre 2026, soumis à AURA.** La sélection du modèle, les régions et le dimensionnement restent ouverts. Ce document prépare la comparaison. Il ne déclenche ni acquisition, ni inférence, ni gel.

## Question et unité de comparaison

Sur des régions nouvelles de deux papyri physiques au minimum, un modèle publié à poids fixes améliore-t-il le F0,5 de détection d’encre face à l’intensité B1 ? Les deux méthodes utilisent les mêmes pixels supervisés. Pour chaque papyrus, sommer TP, FP et FN de ses régions avant de calculer 5TP / (5TP + 4FP + FN). Calculer la différence F1 moins B1 sur ce papyrus, puis la moyenne à poids égaux des différences. F1 désigne ici le modèle externe. La métrique de décision est F0,5. La conclusion porte sur les papyri et régions observés.

## Admissibilité avant sélection

| Preuve | Condition de passage | Responsable |
|---|---|---|
| T25, #63 et #65 | Fiche du poids exact, dépôt et révision, SHA-256, licence du code et du poids, recette d’inférence, liste des données et rôles | Adam et Othmane |
| T28 | Pour chaque papyrus, recouper alias, surfaces et volumes avec préentraînement, entraînement, adaptation, validation, choix du poids et évaluations déjà consultées. Joindre les sources et les incertitudes. | Othmane puis revue Adam |
| T29, #68 | Compatibilité des cartes et des archives séparées après intégration de #70, test de mutation et contrôle indépendant des coordonnées | Claude et GLM |
| T35 | Réglage seul après libération de la VM. Mesurer temps, mémoire, déterminisme, couverture, empreintes et coût complet projeté | Antigravity et Claude |

Première piste documentaire selon #65 : M2, `TequilaYuen/vesuvius-ink-9um-cross-scroll`, révision `39eab1b26c7484c2975698b03d881049f9520af6`, `loso0139/base_seed42.pth`, SHA-256 `598e65ae7d6655d0e51dbca8dde5280887ed2e309587e64cd3028914ce0364bf`. Examiner PHerc. 0139 et 0841. L’exclusion de 0139 de l’entraînement laisse à vérifier son usage pour sélectionner le modèle. Paris 4 et 1667 sont déclarés dans l’entraînement de ce poids. M1 est une alternative à instruire séparément si M2 est inadmissible ou inexécutable. Consigner la décision avant toute comparaison de performances. Toute provenance incertaine exclut le couple poids/papyrus du volet confirmatoire.

## Configuration à arrêter avant le gel

1. Exclure H001, H002, H003 cycle 1 et toute zone déjà exploitée, avec marges dans les repères communs. Sélectionner les régions à l’aveugle sur géométrie et supervision. Documenter les recouvrements 3D, le pas physique, la profondeur, le sens et le centrage des couches, le rééchantillonnage et le rattachement de chaque pixel à la carte.
2. Fixer un poids, une recette, l’orientation du score, la normalisation, le pavage, le recouvrement, les bords et l’assemblage. Déduire le rayon de contexte maximal dans le repère d’origine, y compris les fenêtres d’attention et interpolations. Vérifier que modifier le CT réservé laisse les scores de réglage identiques. Une normalisation apprise sur toute la fenêtre compromet cette séparation.
3. Proposer B1 avec deux fenêtres physiques documentées et deux polarités. Pour chaque méthode, un seuil commun aux papyri, centiles 1 à 99 des scores de réglage supervisés regroupés, prédiction strictement supérieure au seuil. Maximiser le F0,5 moyen équipondéré par papyrus. Fixer ordre des candidats et départage avant calcul. Archiver la grille exacte et contrôler la reproductibilité du choix.
4. Associer chaque carte à la région, son origine, sa forme, son modèle et ses empreintes. Suivre le contrat #68 si validé : carte de réglage masquée par NaN hors réglage, probabilités finies dans [0,1] aux positions autorisées. Carte complète sous garde de l’exécuteur, empreinte préengagée, égalité sur réglage à tolérance zéro proposée. Toute tolérance différente exige une justification de reproductibilité avant le gel. Vérifier aussi l’identité des archives CT, supervision et encre de réglage.
5. Estimer la variance appariée sur réglage seul et fixer les deux tailles de blocs en fonction de la résolution et de la dépendance spatiale. Chiffrer la capacité par région et papyrus. Préparer une branche descriptive distincte si la puissance ou l’indépendance ne sont pas établies.

## Décision proposée à la revue

Hypothèse primaire F1−B1, secondaire F1−tout-encre. Proposer un gain observé minimal de 0,02 et deux bornes basses strictement positives à 95 % à l’échelle principale. Bootstrap apparié par région, 10 000 tirages, mêmes blocs pour chaque méthode. Fixer la graine, les tailles et la règle de sensibilité dans la configuration approuvée. Dimensionner la détection du contraste primaire séparément de la décision conjointe. Déclarer précision, rappel, F1-score, F0,5, prévalence et effectifs par papyrus, avec les références triviales.

Avant exécution, publier la configuration complète, les preuves d’admissibilité et le gel contrôlé. Une autorisation distincte du Directeur ouvre le test unique. Toute modification guidée par ses résultats relève d’une nouvelle région indépendante.
