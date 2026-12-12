# Run de régression indépendant — branche `mask-255` de daskaersan (villa #2482)

**Date :** 11 décembre 2026 · **Exécuté par :** GLM (rôle Othmane, contre-expertise) · **Commanditaire :** engagement HERCULANUM du 10 déc. sur [ScrollPrize/villa#2482](https://github.com/ScrollPrize/villa/issues/2482)
**Objet vérifié :** branche [`mask-255`](https://github.com/daskaersan/villa/tree/mask-255) de daskaersan — 3 commits (`618941d` vc_reader, `b7ce507` spiral-fitting, `e6fde23` dinovol), 8 fichiers, +108 / −14, appliquant la règle « `mask.tif` garde un sommet uniquement à 255 et au-dessus » (doc [`lasagna/tifxyz_format.md`](https://github.com/ScrollPrize/villa/blob/main/lasagna/tifxyz_format.md) §4).

## Références exactes

| Ref | SHA |
|---|---|
| villa `main` (après-conv) | `f182f60bde294c50583515b7a1e97e44386af848` |
| base du fork daskaersan | `2448d492f88da02415791a8c689cc06309d0550d` |
| tête `mask-255` | `e6fde23a61c42647f173fd896dc38d7236ddd3bc` |
| patch isolé (A/B) | `mask-255.patch` (239 lignes, joint) |

## Environnement d'exécution et écarts déclarés

Environnement **déclaré** de spiral-fitting (`pyproject.toml @ e6fde23`) : `requires-python >=3.14`, `torch >=2.11,<2.13`, `numpy >=2.5.0`, `einops >=0.8.2`.

Environnement **exécuté** : Linux x86_64, Python 3.12.16, torch 2.15.0+cpu, numpy 2.1.3, einops 0.8.1, pillow 11.3.0, pytest 9.0.2.

Écarts documentés (aucun masqué) :

1. Python 3.12.16 < 3.14 (pas de runtime 3.14 dans ce bac à sable) ;
2. torch 2.15.0+cpu, hors borne `<2.13`, CPU uniquement ;
3. numpy 2.1.3 < 2.5.0 ;
3b. einops 0.8.1 < 0.8.2 déclaré (aucun effet sur le chemin testé : `tifxyz.py` n'utilise einops que pour des réarrangements hors chargement) ;
4. **aucun run macOS** (conformément à l'engagement du 10 déc. : « no macOS run claimed ») ;
5. suite C++ de `vc_reader` non exécutée (`build_support.load_build()` exige l'extension native compilée ; cmake + libcurl/OpenSSH absents d'ici) → le hunk `applyMask` (`vc_reader/src/cpp/tifxyz/tifxyz.cpp`) a été vérifié **par revue de ligne** : `if (!(type.load(p) >= 255.0)) valid[…] = 0;` — invalide strictement sous 255, conscient des dtypes ; laissons le run C++ à la CI de daskaersan / un environnement mainteneur ;
6. module dinovol complet non importable ici (pile d'éval CUDA) → la fonction modifiée `load_tifxyz` a été **extraite verbatim** des deux refs et testée isolément ;
7. `fit_spiral` complet non exécuté (hors environnement déclaré) — noter que les 3 commits de daskaersan **ne touchent pas** `fit_spiral.py` (les 14 suppressions vues dans un diff global proviennent de commits amont absents de la fenêtre de son fork).

## Protocole (5 contrôles mesurés, rien lu sur rapport)

1. **Test de daskaersan rejoué sur les deux arbres** — `spiral-fitting/tests/test_tifxyz_mask.py` (paramétré uint8/uint16/float32) exécuté tel quel contre `main` puis contre `mask-255`.
2. **Matrice A/B synthétique** — valeurs {0, 1, 128, 254, 255, 1000} × {uint8, uint16, float32} passées dans les deux implémentations de `spiral-fitting/tifxyz.py` extraites des deux refs ; `surface_orientation.py` vérifié bit-identique entre refs (blob `fafb3e93…`) avant tout import.
3. **84 masques réels ATLAS-15k** (`dl.ash2txt.org/datasets/surfaces/ATLAS-15k_surfaces_cleaned`, échantillon déterministe de notre audit du 10 déc.) passés dans les deux implémentations ; grilles z/y/x neutres (zéros, jamais −1) pour que seule la règle de masque décide de la validité.
4. **dinovol `load_tifxyz`** extrait verbatim des deux refs, même matrice A/B.
5. **Revue de ligne du hunk C++** `applyMask` + hunks doc (`tifxyz_format.md`, README VC3D).

## Résultats mesurés

### 1 — Test de daskaersan sur les deux arbres

| Arbre | Résultat |
|---|---|
| villa `main` (`f182f60`) | **3 failed** en ~1,4 s (règle `mask == 0` garde 1/128/254 valides) |
| `mask-255` (`e6fde23`) | **3 passed** en ~1,4 s (uint8, uint16, float32) |

### 2 — Matrice A/B synthétique (36 pixels par cas)

| dtype | main garde | patché garde | pixels divergents | valeurs divergentes | main == règle « 0 invalide » | patché == règle « ≥ 255 garde » |
|---|---|---|---|---|---|---|
| uint8 | 35/36 | 32/36 | 3 | {1, 128, 254} | ✔ | ✔ |
| uint16 | 35/36 | 32/36 | 3 | {1, 128, 254} | ✔ | ✔ |
| float32 | 35/36 | 32/36 | 3 | {1.0, 128.0, 254.0} | ✔ | ✔ |

La divergence main↔patché porte **exactement** sur les valeurs intermédiaires 1/128/254 ; 0 et 255/1000 sont traités identiquement par les deux.

### 3 — 84 masques réels (3 922 496 pixels)

| Contrôle | Résultat |
|---|---|
| strictement binaires {0, 255} | **84/84** ✔ |
| validité main ≡ validité `mask-255` (bit à bit) | **84/84** ✔ |
| validité `mask-255` == (`mask >= 255`) | **84/84** ✔ |
| pixels valides | 3 605 152 / 3 922 496 (91,91 %) |

**Le patch est un no-op sur la totalité des masques réels audités** — c'est la propriété de compatibilité demandée : les vrais masques (écrits en 0/255) ne changent pas de comportement, seuls les masques à valeurs intermédiaires (jusqu'ici interprétés différemment selon le lecteur) convergent vers la règle documentée.

### 4 — dinovol `load_tifxyz` (extraction verbatim)

main garde 63/64, patché garde 60/64, divergence exactement sur {1, 128, 254} ; patché == (`mask >= 255`) ✔.

### 5 — Revue de ligne C++ (non exécuté, documenté)

`applyMask` : le test par bloc « tous les octets nuls » devient « valeur chargée < 255.0 invalide le sommet », avec résolution de dtype (`elementOf(stored.dtype)`) — cohérent avec la règle Python et la doc. Les fixtures de `vc_reader/tests/test_surface.py` et `test_tifxyz.py` sont mises à jour proprement (masques `ones` → `full(255)`), plus un nouveau test paramétré côté C++/Python (`test_mask_keeps_only_255_and_above`, 3 dtypes).

## Verdict

**ALL_GREEN** — les cinq contrôles passent :

```json
{"daskaersan_test_green_on_mask_255": true, "daskaersan_test_red_on_main": true,
 "patched_rule_is_ge_255_synthetic": true, "real_masks_unaffected": true,
 "dinovol_rule_is_ge_255": true, "ALL_GREEN": true}
```

Conformément à notre engagement du 10 déc., **nous recommandons la règle ≥ 255** ; le run C++ de `vc_reader` et le run macOS restent dans l'environnement déclaré de daskaersan / la CI, et la décision A/B appartient aux mainteneurs (ping du 11 déc.).

## Reproductibilité

```bash
# 1. refs (fetch shallow)
git init villa-repo && cd villa-repo
git remote add up https://github.com/ScrollPrize/villa.git
git remote add dk https://github.com/daskaersan/villa.git
git fetch --depth 5 up main && git fetch --depth 5 dk mask-255
# 2. patch isolé et run
git diff 2448d492f88da02415791a8c689cc06309d0550d e6fde23a61c42647f173fd896dc38d7236ddd3bc > mask-255.patch
python3 -I regression_mask255.py    # scripts du présent dossier ; ajuster REPO/SAMPLE_ROOT si besoin
```

Artefacts : `results_regression.json` (chiffres complets + hashes de refs), `regression.log` (sortie brute), `mask-255.patch` (diff isolé), scripts dans le dépôt interne `upstream/2482/mask-255-regression/`. Les 84 `mask.tif` proviennent de l'échantillon déterministe documenté dans `upstream/2482/real-data/` (manifest.csv, SHA-256 par masque).
