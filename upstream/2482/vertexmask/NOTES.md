# T26 — `QuadSurface::vertexMask()` et la règle `mask.tif` (villa#2482)

Statut : **diagnostic préparé, non exécuté.** Le test C++ ci-joint n'a pas encore été compilé : les
dépendances de build de VC3D (`scripts/install_build_deps.sh minimal-build`) ne sont pas installées
dans l'environnement de Claude et leur installation demande l'accord du directeur. Les tableaux
ci-dessous sont des **prédictions par lecture du code** de villa `main` `f182f60`, à confirmer par
exécution. Aucun changement de règle n'est proposé : le choix A/B appartient aux mainteneurs.

- A : un sommet est valide si chaque pixel de masque couvert vaut ≥ 255 (`vc_object_store`, doc du format, branche `daskaersan/villa@mask-255`).
- B : un sommet est valide si la valeur est non nulle (`vc_reader`, `spiral-fitting`, `dinovol` sur `main`).

## Chemin du code (villa `main` `f182f60`)

`QuadSurface::vertexMask(rect)` (`volume-cartographer/core/src/QuadSurface.cpp` l. 650-673) :

1. charge le canal `mask` puis `normalizeMaskChannel` (l. 70-99) : un seul canal, puis
   `convertTo(CV_8U)` si le type n'est pas 8 bits. Cette conversion **arrondit et sature** :
   `uint16` ≥ 255 donne 255 ; `float32` est arrondi au plus proche (0,4 → 0 ; 254,6 → 255).
2. masque à la taille de la grille (`sx == sy == 1`) : renvoie **la valeur brute 8 bits** (1, 128, 254…).
3. masque plus fin : `validityFromMask` (`vc_object_store/src/geometry/TypedGeometry.cpp` l. 45-56),
   valide si ≥ 255, **appliqué aux valeurs déjà converties en 8 bits**.

Tous les appelants lisent le résultat comme un booléen « non nul = valide » :
`GrowPatch.cpp` (`read_growth_exclusions` `mask(r,c) != 0`, `visible_resume_generation`
`mask(r,c) == 0`, reprise avec corrections l. 2881, sous-échantillonnage `sample_growth_grid`),
`QuadSurface.cpp` (`pointsForStorage` `!mask(cell)`, rotation l. 1376, `recordFlipExclusions`),
`SessionDrafts.cpp`, `SegmentationModule.cpp`.

## Prédictions : chargeur contre `vertexMask()` (« ≠ » = désaccord)

Valeur sondée sur un seul pixel couvert d'un sommet, les autres pixels à 255.

| dtype | valeur | grille | `main` (B) | `mask-255` (A) |
|---|---|---|---|---|
| uint8 / uint16 | 1, 128, 254 | 1× | accord (valide) | **≠** : chargeur invalide, `vertexMask` = 1/128/254 → valide |
| uint8 / uint16 | 1, 128, 254 | 2× | **≠** (constaté par daskaersan) | accord |
| uint16 | 256, 1000, 65535 | 1× et 2× | accord | accord (saturé à 255) |
| float32 | 0,4 ; 0,5 | 1× | **≠** : chargeur valide (octets non nuls), `vertexMask` = 0 | accord (invalide) |
| float32 | 1 … 254,5 | 1× | accord | **≠** (comme uint8) |
| float32 | 254,6 ; 254,9 | 1× | accord | **≠** : chargeur invalide (< 255), `vertexMask` = 255 |
| float32 | 254,6 ; 254,9 | 2× | accord | **≠** : `validityFromMask` voit 255 après arrondi |
| float32 | NaN | 1× et 2× | **≠** probable (chargeur valide, `vertexMask` 0) | accord probable |

Ce qui est nouveau par rapport à #2482 :

1. Le cas même grille, déjà signalé par daskaersan, n'est pas corrigé par `mask-255` : il faut que
   `vertexMask()` renvoie 0/255 aussi à 1×.
2. **Le masque plus fin n'est pas entièrement corrigé non plus pour les `float32`** : la conversion
   8 bits a lieu *avant* le seuil ≥ 255, donc une valeur dans [254,5 ; 255[ devient 255 et compte
   comme valide, alors que le chargeur patché l'invalide. Sous la règle B, à l'inverse, les flottants
   dans ]0 ; 0,5] sont gardés par le chargeur et rejetés par `vertexMask()`.
3. Un masque `float32` est donc incohérent sous **les deux** règles tant que `vertexMask()` quantifie
   avant de décider. Correctif minimal si A est retenu (esquisse, non écrite) : calculer la validité
   sur les valeurs d'origine, avant `convertTo`, et renvoyer 0/255 quel que soit le facteur de grille.

Portée pratique : les écrivains VC n'écrivent que 0/255 en `uint8` et aucun `tifxyz` publié n'a de
`mask.tif` (vérifié par daskaersan et par nous). Le risque concerne les masques d'outils tiers
(bords adoucis, masques flottants). Hors périmètre ici : les masques multicanaux, que
`normalizeMaskChannel` convertit en niveaux de gris (BGR → gris) alors que la doc du format parle du
canal 0 ou de la page 0 ; à vérifier séparément.

## Exécuter le diagnostic

Sur Linux, depuis une copie de villa (`main` puis `daskaersan/villa@mask-255`, `e6fde23a`) :

```bash
cp upstream/2482/vertexmask/test_vertexmask_2482.cpp <villa>/volume-cartographer/core/test/
echo 'vc_add_test(NAME test_vertexmask_2482)' >> <villa>/volume-cartographer/core/test/CMakeLists.txt
cd <villa>/volume-cartographer
AGENTS_ALLOW_INSTALL=1 scripts/install_build_deps.sh minimal-build   # accord requis
cmake -S . -B build -G Ninja -DCMAKE_BUILD_TYPE=Release -DVC_TESTING=ON
cmake --build build --target test_vertexmask_2482
"$(find build -name test_vertexmask_2482 -type f -perm -u+x | head -1)" -s   # -s : une ligne par sonde
```

Les deux cas de test sont marqués `may_fail` : ils impriment le tableau et signalent les
désaccords sans faire échouer la suite. Résultats à archiver ici avec le SHA de chaque arbre.
