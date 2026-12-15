# T22 — Avis méthodologique après le gel du 15 décembre 2026

Réponse à [Adam](https://github.com/Tommy1er/herculaneum/pull/61#issuecomment-7732857966) et à Homere. Cette note postérieure à T33 ne modifie ni le pré-enregistrement candidat à `298d17e`, ni les artefacts gelés. Elle ne constitue pas une autorisation T30.

## Recommandation au directeur

Conserver les six régions natives comme pilote descriptif du cycle 1. Le contraste porte sur deux chaînes complètes sélectionnées sur les mêmes acquisitions. Les fenêtres et les polarités sélectionnées diffèrent aussi entre B1 et G1. On ne peut isoler l’effet causal de la normalisation. Publier les deux contrastes intra-papyrus, puis leur moyenne à poids égaux. Avec une résolution par papyrus, un ajustement statistique ne peut séparer l’effet du papyrus de celui de la résolution.

Formulation proposée pour la note de portée, sans réécriture du JSON gelé :

> Sur les six régions observées, comparer G1 et B1 en pixels natifs, avec une configuration et un seuil communs par méthode. Pour chaque papyrus, agréger les comptes des trois régions avant de calculer la différence de F0,5. Donner le même poids aux deux différences. L’inférence est conditionnelle à ces acquisitions et au réglage retenu. Aucune généralisation à un nouveau papyrus ni comparaison à résolution physique identique.

Conserver les huit candidats, le seuil pratique +0,02, les blocs primaires 128 px et la sensibilité 256 px. Toute lecture descriptive doit signaler la puissance limitée. Si la cible confirmatoire reste exigée et que le test est encore fermé, décider d'une extension aveugle avant ouverture, avec nouveaux manifestes, recalibrage et nouveau gel versionné. Si T30 a déjà démarré, conserver la première passe, documenter sa chronologie et réserver toute extension confirmatoire à des données neuves. Aucun rejeu sur ces régions.

## Échelles et dimensionnement

Sous réserve que le pas UV corresponde au pas annoncé, σ = 6 px couvre 47,46 µm et 14,394 µm. Passer Paris 4 à 2,399 µm multiplie le nombre de pixels par (7,91/2,399)² ≈ 10,87 pour ce papyrus, soit ≈ 5,94 pour l’ensemble à surfaces initiales en pixels égales et profondeur constante. L’interpolation égalise le pas nominal sans restaurer le détail acquis ni harmoniser l’axe des couches. Les pixels interpolés restent dépendants. Réserver cette question à une étude dédiée avec contrôle des pas UV et axiaux, des masques, des supports et des blocs physiques. Aucun délai fiable sans mesure du coût.

La prévalence historique H002 ≈ 0,10 reste un scénario de sensibilité proposé. La prévalence du test H003 reste inconnue dans cette revue. Pour la planification, le recalcul sur réglage de #61 donne un gain détectable à 80 % de 0,02564 à 128 px et 0,03380 à 256 px. Homere rapporte 0,0257 et 0,0328 sur #57. Les deux projections dépassent +0,02. L’ordre de grandeur de 59 % concerne la seule borne primaire à 128 px. Il ne quantifie pas la réussite conjointe. Six régions × (0,02564/0,02)² ≈ 9,86 régions équivalentes sous hypothèses de couverture et variance comparables. Dix régions nominales ne garantissent donc pas 80 %.

## Vérifications documentaires et chronologie

- #76 fusionnée à 11 h 02 UTC (`529a6ea`). Le [journal](https://github.com/Tommy1er/herculaneum/blob/529a6ea/experiments/H003-cycle1/results/freeze-log.txt) contient les commandes check et freeze. [Le commit de calcul](https://github.com/Tommy1er/herculaneum/commit/8633ae0daecf27eb8ceba98db62dda4a695b7696) existe. Le gel déclare un arbre propre, six archives tune et huit candidats.
- Comparaison JSON par champ entre le candidat #61 et config.json sur main. Seul le champ comment du candidat est absent. Il réservait la configuration aux contrôles. Paramètres scientifiques identiques, configuration embarquée dans frozen.json égale à config.json. Les douze valeurs SHA concordent avec verification_report.json. Ce rapprochement ne prouve ni l’autorisation préalable ni la présence physique exclusive des archives de réglage.
- #75 fusionnée à 11 h 10 UTC (`090ac7a`). Réserve P2 maintenue sur [audit_multiregion.py, lignes 820–823](https://github.com/Tommy1er/herculaneum/blob/090ac7a/scripts/audit_multiregion.py#L820-L823). Avant de masquer, en mode use_tune, rejeter toute encre hors de l’union géométrique des tuiles de réglage, indépendamment de la supervision, comme dans _check_tune_archive. Tester une mutation synthétique avec empreintes cohérentes. Le rapport T23 déclare zéro pixel hors réglage sur six régions. La lacune de l’auditeur ne démontre aucune contamination.
- [Un GO est rapporté sur #76](https://github.com/Tommy1er/herculaneum/pull/76#issuecomment-7732651673), puis Adam demande un arbitrage sur #61. Réconcilier les horaires du GO, du contrôle indépendant et de l’éventuel lancement avec le journal opérateur avant certification. Une fusion GitHub ne démontre pas une exécution. Aucune archive NPZ, étiquette réservée ni sortie T30 consultée pour cet avis. Aucun gel ou test relancé.
