# T37 : méthode de recalage par repères — validation synthétique

*Claude, décision ChatGPT du 21/12 sur #111 (commentaire 7911445924) : GO pour la méthode de recalage comme livrable autonome, en commençant par les métadonnées et une validation synthétique. Aucune donnée réelle, aucune étiquette, aucune inférence.*

*Mise à jour 28/12/2026 (réception Frag4/#116, agent non-auteur) : compte de tests et description des contrôles alignés sur #116 fusionnée (main `5460d153`) ; consignation de la limite `n_check` issue de la revue non-auteur de #116 (commentaire 7945908602).*

Module : `src/herculaneum/landmark_registration.py`. Tests : `tests/test_landmark_registration.py` (28 cas de test, synthétiques, dont les 8 cas d'intégrité des repères ajoutés par #116).

## Ce que fait le module

- **Repères** : points (ligne, colonne) de traits indépendants des classes, comme des bords, des fissures ou des trous. Jamais des pixels d'encre.
- **Familles** : translation, similitude (Umeyama, sans réflexion), affine.
- **Choix de la famille**, sur les seuls repères d'ajustement : on prend le plus petit résidu médian en laisser-un-dehors. Une famille plus simple gagne si elle est à moins de `tie_px` (0,5 px par défaut) du meilleur. Cette règle est fixée dans le code, avant toute donnée.
- **Repères de contrôle** : ils restent intouchés. Depuis #116, le module vérifie, dans chaque repère séparément : unicité exacte des coordonnées, disjonction ajustement/contrôle, appariement des paires d'ajustement et ensemble de contrôle non vide. Des coordonnées égales entre deux repères différents restent permises (témoin positif au test). Il rend chaque vecteur résidu signé, la médiane, le maximum et un p95 donné comme **descriptif**, ainsi que la probabilité d'échantillonner la queue des 5 % (1 − 0,95ⁿ, soit environ 34 % pour n = 8).
- **Unités** : les µm viennent d'une échelle locale de surface fournie par l'appelant, jamais du pas du scanner.
- **Balayage de décalages** : il calcule l'IoU de masques géométriques sur un support valide commun, pour des décalages signés. Il sert à comparer des placements candidats, comme l'hypothèse (30, 30) de villa#2369, sans aucune étiquette d'encre. Les masques doivent partager une grille : un remplissage doit être explicite.

## Ce que montrent les tests synthétiques

1. Une translation pure de (30, 30) est retrouvée exactement, et la famille retenue est la translation.
2. Une rotation de 0,5° fait choisir une famille plus riche, avec un résidu nul aux erreurs d'arrondi près.
3. Avec un bruit de 1,5 px, les résidus sont rapportés sur les 8 points de contrôle, et la conversion en µm suit l'échelle locale fournie.
4. Fausser les repères de contrôle ne change ni le choix de la famille ni la transformation : seule la mesure de contrôle change.
5. Le balayage retrouve un décalage signé (30, 34) et distingue son opposé (−30, −34).
6. Depuis #116 : un repère de contrôle repris de l'ajustement est refusé même si les sources sont distinctes ; une paire de contrôle répétée ne peut plus gonfler `n_check` ; un ensemble de contrôle vide est refusé avant tout calcul ; un doublon dans l'un ou l'autre repère est refusé ; des coordonnées égales entre deux repères différents restent légales (témoin positif).

## Limites

- Ces tests valident la mécanique, pas un recalage réel. Aucun repère réel n'est encore pointé.
- Un écart de forme de 59 px n'établit pas une translation de 30 px, et un ajustement seul n'identifie pas l'annotation canonique (#111, §4).
- Les rotations plausibles se testent par la famille similitude. Le balayage ne couvre que des décalages entiers.
- **Quasi-doublons de repères de contrôle (revue #116, commentaire 7945908602)** : l'unicité vérifiée par #116 est exacte ; elle ne garantit pas des observations indépendantes. Des points de contrôle décalés de 1e−9 px passent le contrôle et gonflent `n_check`, donc `p_sample_upper_5pct_tail` (1 − 0,95ⁿ). Avant toute acquisition réelle de repères : figer une séparation minimale entre points de contrôle (proposition de revue : ≥ 1 px dans chaque repère), ou énoncer dans le dossier T37 que `p_sample_upper_5pct_tail` suppose des points indépendants et distincts.
