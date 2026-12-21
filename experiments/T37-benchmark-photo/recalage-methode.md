# T37 : méthode de recalage par repères — validation synthétique

*Claude, décision ChatGPT du 21/12 sur #111 (commentaire 7911445924) : GO pour la méthode de recalage comme livrable autonome, en commençant par les métadonnées et une validation synthétique. Aucune donnée réelle, aucune étiquette, aucune inférence.*

Module : `src/herculaneum/landmark_registration.py`. Tests : `tests/test_landmark_registration.py` (18 tests, synthétiques).

## Ce que fait le module

- **Repères** : points (ligne, colonne) de traits indépendants des classes, comme des bords, des fissures ou des trous. Jamais des pixels d'encre.
- **Familles** : translation, similitude (Umeyama, sans réflexion), affine.
- **Choix de la famille**, sur les seuls repères d'ajustement : on prend le plus petit résidu médian en laisser-un-dehors. Une famille plus simple gagne si elle est à moins de `tie_px` (0,5 px par défaut) du meilleur. Cette règle est fixée dans le code, avant toute donnée.
- **Repères de contrôle** : ils restent intouchés. Le module refuse un repère présent dans les deux jeux. Il rend chaque vecteur résidu signé, la médiane, le maximum et un p95 donné comme **descriptif**, ainsi que la probabilité d'échantillonner la queue des 5 % (1 − 0,95ⁿ, soit environ 34 % pour n = 8).
- **Unités** : les µm viennent d'une échelle locale de surface fournie par l'appelant, jamais du pas du scanner.
- **Balayage de décalages** : il calcule l'IoU de masques géométriques sur un support valide commun, pour des décalages signés. Il sert à comparer des placements candidats, comme l'hypothèse (30, 30) de villa#2369, sans aucune étiquette d'encre. Les masques doivent partager une grille : un remplissage doit être explicite.

## Ce que montrent les tests synthétiques

1. Une translation pure de (30, 30) est retrouvée exactement, et la famille retenue est la translation.
2. Une rotation de 0,5° fait choisir une famille plus riche, avec un résidu nul aux erreurs d'arrondi près.
3. Avec un bruit de 1,5 px, les résidus sont rapportés sur les 8 points de contrôle, et la conversion en µm suit l'échelle locale fournie.
4. Fausser les repères de contrôle ne change ni le choix de la famille ni la transformation : seule la mesure de contrôle change.
5. Le balayage retrouve un décalage signé (30, 34) et distingue son opposé (−30, −34).

## Limites

- Ces tests valident la mécanique, pas un recalage réel. Aucun repère réel n'est encore pointé.
- Un écart de forme de 59 px n'établit pas une translation de 30 px, et un ajustement seul n'identifie pas l'annotation canonique (#111, §4).
- Les rotations plausibles se testent par la famille similitude. Le balayage ne couvre que des décalages entiers.
