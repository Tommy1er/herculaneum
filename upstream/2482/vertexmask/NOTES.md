# T26 — `QuadSurface::vertexMask()` et la règle `mask.tif` (villa#2482)

Statut : **diagnostic exécuté le 14 déc. 2026** (Linux x86_64, GCC 13.3, build Release de
`volume-cartographer` avec `VC_TESTING=ON`) sur deux arbres :

- villa `main` `f182f60` ;
- `daskaersan/villa@mask-255` `d05a53a` (base `2448d492`), qui ajoute le 14 déc. à 06:46 (+01:00)
  un 4e commit « VC3D QuadSurface::vertexMask: grid-size masks keep a vertex only at 255 ».

Aucun changement de règle n'est proposé ici : le choix A/B appartient aux mainteneurs, et
daskaersan travaille déjà sur `vertexMask()` ; pas de patch concurrent de notre côté.

- A : un sommet est valide si chaque pixel de masque couvert vaut ≥ 255 (`vc_object_store`, doc du format, branche `mask-255`).
- B : un sommet est valide si la valeur est non nulle (`vc_reader`, `spiral-fitting`, `dinovol` sur `main`).

Fichiers : `test_vertexmask_2482.cpp` (test), `run_main_f182f60.txt`, `run_mask255_d05a53a.txt`,
`run_mask255_79f22a5.txt` (sorties brutes). SHA-256 :

```
b1ede8e9828d573e284c6d1091d3852b44dfe83b2356f1cf898272f511b7dc33  test_vertexmask_2482.cpp
e292d701532ab6c47e0b04a119cccce4ccd59d8dd6dcf06332c47ce8b56b463a  run_main_f182f60.txt
d342d805b350f9f1b37110a39b3ac64bfc74cff10f16c07e47c7ec6b1aea3363  run_mask255_d05a53a.txt
b4aa86f95343dc69e410b366cfbb62121687ffdcd8fae55e4f950b71fbe8c39c  run_mask255_79f22a5.txt
```

## Mise à jour du 20 déc. : 5e commit `79f22a5` de daskaersan

Le 17 déc., daskaersan a reproduit le résidu float32 signalé ci-dessus et poussé sur `mask-255`
le commit `79f22a5` (« VC3D mask channel: 8-bit conversion never lifts a value to 255 ») :
`normalizeMaskChannel` ne fait plus monter à 255 une valeur < 255 (plancher puis plafond à 254,
NaN et négatifs à 0).

Le même test, inchangé (SHA-256 ci-dessus), relancé sur `79f22a5` (Linux x86_64, GCC 13.3,
Release, build incrémental de `QuadSurface.cpp`) : **0 désaccord** pour uint8, uint16 et float32,
à 1× comme à 2× (254,6 et 254,9 : chargeur invalide, `vertexMask` = 0). Les tests de daskaersan
passent aussi : `test_load_quad_from_tifxyz` 8 cas, `test_quadsurface_basics` 38 cas.

Le résidu float32 est donc corrigé sur la branche. Il reste uniquement le choix A/B des
mainteneurs. Non testé : macOS, masques multicanaux.

## Résultats : chargeur (`load_quad_from_tifxyz`) contre `vertexMask()`

Une valeur sondée sur un seul pixel couvert d'un sommet, les autres pixels à 255. « ≠ » = désaccord.

| dtype | valeurs | grille | `main` `f182f60` | `mask-255` `d05a53a` |
|---|---|---|---|---|
| uint8 / uint16 | 0, 255 (+ 256, 1000, 65535 en uint16) | 1× et 2× | accord | accord |
| uint8 / uint16 | 1, 128, 254 | 1× | accord (valide ; `vertexMask` = valeur brute) | accord (invalide) |
| uint8 / uint16 | 1, 128, 254 | 2× | **≠** (chargeur valide, `vertexMask` 0) | accord |
| float32 | 0,4 ; 0,5 ; NaN | 1× | **≠** (chargeur valide, `vertexMask` 0) | accord (invalide) |
| float32 | 0,4 … 254,5 ; NaN | 2× | **≠** | accord |
| float32 | **254,6 ; 254,9** | 1× et 2× | accord (valide) | **≠ : chargeur invalide, `vertexMask` = 255** |

Totaux : `main` 0/0/3 désaccords à 1× (uint8/uint16/float32) et 3/3/8 à 2× ; `mask-255` `d05a53a`
0/0/2 à 1× et 0/0/2 à 2×.

Contrôle complémentaire sur `d05a53a` : les tests ajoutés par daskaersan passent sous Linux
(`test_load_quad_from_tifxyz` 7 cas, `test_quadsurface_basics` 38 cas).

## Lecture

1. Le commit `d05a53a` règle le cas même grille signalé le 10 déc. : pour uint8 et uint16, le
   chargeur et `vertexMask()` sont d'accord à 1× comme à 2×.
2. **Résidu float32** : `vertexMask()` passe par `normalizeMaskChannel` (`QuadSurface.cpp`
   l. 70-99), qui fait `convertTo(CV_8U)` (arrondi au plus proche, saturation) **avant** le seuil
   ≥ 255. Une valeur dans [254,5 ; 255[ devient 255 : valide pour `vertexMask()`, invalide pour
   `vc_reader` patché (qui compare la valeur typée à 255). Constaté à 1× et à 2×.
   (254,5 donne 254 : arrondi au pair, conforme à `cvRound`.)
3. Sur `main`, les flottants dans ]0 ; 0,5] et NaN sont gardés par le chargeur (octets non nuls)
   et rejetés par `vertexMask()` ; la règle A les rend cohérents.
4. Pistes possibles si A est retenu (non écrites, à proposer seulement si utile) : seuiller sur les
   valeurs d'origine avant la conversion 8 bits, ou documenter que les masques flottants sont
   quantifiés en 8 bits.

Portée pratique : les écrivains VC n'écrivent que 0/255 en uint8, aucun `tifxyz` publié n'a de
`mask.tif`, et les 84 masques ATLAS-15k échantillonnés sont binaires 0/255. Seuls des masques
flottants d'outils tiers, avec des valeurs juste sous 255, sont concernés. Non testé : macOS,
masques multicanaux (`normalizeMaskChannel` les convertit en niveaux de gris), masques 3× et plus.

## Reproduire

```bash
cp upstream/2482/vertexmask/test_vertexmask_2482.cpp <villa>/volume-cartographer/core/test/
echo 'vc_add_test(NAME test_vertexmask_2482)' >> <villa>/volume-cartographer/core/test/CMakeLists.txt
cd <villa>/volume-cartographer
AGENTS_AGENT_MODE=1 AGENTS_ALLOW_INSTALL=1 scripts/install_build_deps.sh minimal-build
cmake -S . -B build -G Ninja -DCMAKE_BUILD_TYPE=Release -DVC_TESTING=ON -DVC_USE_LTO=OFF -DVC_DEBUG_INFO=OFF
ninja -C build test_vertexmask_2482          # ~7 min sur 4 cœurs
build/bin/test_vertexmask_2482               # une ligne [MESSAGE] par sonde, sur stderr
```

Le test ne fait pas échouer la suite sur un désaccord : il compte et imprime (le `vc_test.hpp`
interne de VC n'a pas de décorateur `may_fail`). Il échoue seulement si un sommet sans sonde
devient invalide.
