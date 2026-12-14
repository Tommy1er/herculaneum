# T23 — Données réelles H003 Cycle 1 : 2 papyri distincts, 4 régions disjointes

Ce dossier archive les manifestes de provenance, les contrôles d'alignement visuels et quantitatifs (zone de réglage uniquement) et la vérification de non-chevauchement pour **H003 Cycle 1** (`T23` du plan consolidé du 14 décembre 2026, `#50` / `#53`).

**Garde anti-fuite stricte** : aucune étiquette d'encre de la zone de test n'a été lue ni résumée (`test_ink_px: null` et `test_labels_accessed: false` dans les 4 manifestes). Les archives `.npz` complètes et `*_tune_only.npz` restent locales (`data/h003/`, ignoré par Git) et ne sont jamais versionnées.

---

## 1. Inventaire des sources éligibles (sélection aveugle)

L'inventaire des métadonnées du bucket public `scrollprize/datasets/ink` (EduceLab-Scrolls, **CC BY-NC 4.0**) recense **8 dossiers de papyri** (`0009b`, `0139`, `0500p2`, `1667`, `814`, `841`, `man5`, `phercparis4`). `man5/MAN5_outer_3` a été écarté d'emblée (dimensions incompatibles entre volume `[65, 24120, 29900]` et étiquettes `[65, 24061, 29841]`).

La sélection des fenêtres a été effectuée **strictement à l'aveugle** à partir du seul niveau 5 (`32×` sous-échantillonné) de `supervision_mask.zarr` (sans jamais ouvrir `inklabels.zarr`), en cherchant deux papyri physiquement distincts disposant chacun de **2 fenêtres disjointes `2048 × 3072 px`** alignées sur la grille de chunks `128 px`, avec marge ≥ `512 px` entre régions et vis-à-vis des fenêtres déjà révélées **H001** et **H002**.

---

## 2. Les 4 régions acquises (2 papyri physiques distincts)

| `region_id` | `papyrus_id` | Surface (`frame`) | Résolution CT | `origin_yx` (`y0, x0`) | Boîte `y × x` (`z=[0,65)`) | Couv. sup. | Tuiles rég. / test (`gap=256`) | Prévalence réglage | `test_ink_px` |
|---|---|---|---|---|---:|---:|---:|---:|---|
| **`P4-R1`** | `PHercParis4` (Scroll 1) | `phercparis4/w00_20231016151002` | `7,91 µm` (`s1_090_surf`) | `[3584, 24192]` | `[3584, 5632) × [24192, 27264)` | `100,00 %` | `256 / 64` | `21,71 %` (`910 612 / 4 194 304`) | `null` |
| **`P4-R2`** | `PHercParis4` (Scroll 1) | `phercparis4/w00_20231016151002` | `7,91 µm` (`s1_090_surf`) | `[12928, 18176]` | `[12928, 14976) × [18176, 21248)` | `100,00 %` | `256 / 64` | `23,50 %` (`985 812 / 4 194 304`) | `null` |
| **`P1667-R1`** | `PHerc1667` (Scroll 4) | `1667/w013_20240304141531_2um` | `2,399 µm` (`78 keV`) | `[11136, 8064]` | `[11136, 13184) × [8064, 11136)` | `99,23 %` | `256 / 64` | `22,43 %` (`936 225 / 4 173 150`) | `null` |
| **`P1667-R2`** | `PHerc1667` (Scroll 4) | `1667/w013_20240304141531_2um` | `2,399 µm` (`78 keV`) | `[2816, 10880]` | `[2816, 4864) × [10880, 13952)` | `86,95 %` | `256 / 64` | `32,11 %` (`1 256 615 / 3 913 266`) | `null` |

- **Total réglage** : `1 024` tuiles (`16 474 724` pixels supervisés).
- **Total test réservé** : `256` tuiles (`3 816 843` pixels supervisés, soit `128` tuiles de test par papyrus avec `gap = 256 px` ; `320` tuiles de test si T22 choisit `gap = 128 px` tout en restant `≥ 2 × rayon_max`).
- **Licence** : **CC BY-NC 4.0** (EduceLab-Scrolls, Parsons et al., 2023, `arXiv:2304.02084` — usage non commercial, attribution requise, consignée dans chaque `data-manifest.json`).

---

## 3. Empreintes SHA-256, intégrité CT et ressources

| `region_id` | SHA-256 archive complète (`.npz`) | SHA-256 archive réglage seul (`*_tune_only.npz`) | `zero_chunk_count` | Taille `.npz` | Durée / Pic RAM |
|---|---|---|---:|---:|---:|
| `P4-R1` | `61818d9813be292d5749f0160a3c0a9b97e5d9183354deb81a18b28040b1dc45` | `c13e1826cdbb68b9ab522785ef27b14f44cf77df4475adae000bc06cf6a97bb6` | **`0`** | `279,16 Mo` | `412 s` / `1,74 Go` |
| `P4-R2` | `5c02c5007ce423167308b2230b342343727f03d9f295857f4d734c7102206add` | `576a66d09a14b6aacbf29da32be5540b850e8595e561b725f7d376d3e3cd0f34` | **`0`** | `273,48 Mo` | `379 s` / `1,74 Go` |
| `P1667-R1` | `1151de21f8c4228c374d60bec780af87bea1e066eeb602e473a66790afcb100a` | `53eb337f08540ba234b5e70fc02ad9f8bfed8952637285c7e9271e12fa755442` | **`0`** | `274,11 Mo` | `459 s` / `1,74 Go` |
| `P1667-R2` | `b85cba009c4805b0437a2a92765d15cd2666370bbffffc75d8a7abfae8ca0602` | `7e2852bba1f2db778e831112dd9bd861ed4cdc3e67efb9b1bc22d99fa97f1a59` | **`0`** | `284,79 Mo` | `425 s` / `1,74 Go` |

Toutes les acquisitions ont été exécutées via `scripts/acquire_holdout.py fetch` (magasin HTTP fail-closed `StrictHTTPZarrStore`, alignement exact sur chunks `128 px`, **0 bloc CT entièrement nul** sur les 4 régions).

---

## 4. Contrôle d'alignement (réglage uniquement) et disjonction 2D/3D

### Alignement visuel et quantitatif (zone de réglage uniquement)

Chaque dossier `regions/<region_id>/` contient `alignment_tune.png` (vue d'ensemble réglage) et `alignment_tune_zoom.png` (zoom réglage), générés sans lire les étiquettes de test. Métriques quantitatives vérifiées sur `*_tune_only.npz` (couches `[24, 41)`) :

| `region_id` | Forme `vol` / `ink` / `sup` | Valeurs `ink` & `sup` | Pixels CT non nuls dans `sup` réglage | Moyenne CT réglage (`ink` vs `non-ink`) |
|---|---|---|---|---|
| `P4-R1` | `(65,2048,3072)` / `(2048,3072)` | `{0, 1}` exact | `100,0000 %` | `82,50` vs `85,66` (encre plus sombre) |
| `P4-R2` | `(65,2048,3072)` / `(2048,3072)` | `{0, 1}` exact | `100,0000 %` | `73,24` vs `75,90` (encre plus sombre) |
| `P1667-R1` | `(65,2048,3072)` / `(2048,3072)` | `{0, 1}` exact | `100,0000 %` | `98,73` vs `95,31` (encre plus claire) |
| `P1667-R2` | `(65,2048,3072)` / `(2048,3072)` | `{0, 1}` exact | `100,0000 %` | `91,37` vs `83,37` (encre plus claire) |

> **Observation scientifique importante (réglage seul)** : la polarité moyenne d'intensité entre pixels d'encre et fond s'inverse entre `PHerc. Paris 4` (encre légèrement plus sombre) et `PHerc. 1667` (encre légèrement plus claire). Cette hétérogénéité inter-papyri confirme le besoin d'une évaluation multi-papyri et éclaire directement le pré-enregistrement T22.

### Disjonction et non-contamination (2D et 3D)

- **Entre papyri** : `PHerc. Paris 4` (Scroll 1) et `PHerc. 1667` (Scroll 4) sont deux rouleaux physiques distincts (aucun recouvrement 3D possible).
- **Dans `phercparis4/w00_20231016151002`** :
  - Fenêtres historiques révélées : **H001** `y=[10500, 12548), x=[12000, 15072)` et **H002** `y=[12928, 14976), x=[14592, 17664)`.
  - **`P4-R1`** `y=[3584, 5632), x=[24192, 27264)` : distance minimale `> 6 500 px` de H001, H002 et `P4-R2`.
  - **`P4-R2`** `y=[12928, 14976), x=[18176, 21248)` : distance `512 px` à l'est de H002 (`18176 − 17664 = 512 px ≫ 2 × rayon_max = 64 px`), `> 3 100 px` de H001, `7 296 px` de `P4-R1`.
- **Dans `1667/w013_20240304141531_2um`** :
  - **`P1667-R1`** `y=[11136, 13184), x=[8064, 11136)` et **`P1667-R2`** `y=[2816, 4864), x=[10880, 13952)` : distance `6 272 px` selon `y` (`11136 − 4864 = 6272 px`).
- **Compatibilité T20 (`src/herculaneum/multiregion.py`)** : chaque région dispose de `region_id`, `papyrus_id`, `frame`, `origin_yx` et `data_sha256` permettant le contrôle automatique d'absence de chevauchement et de garde `≥ 2 × rayon` par le moteur multi-régions.

---

## 5. Mise en regard avec la puissance T21 (AURA, PR #57) et limites

- **Blocs de test disponibles** : `256` blocs de `128 px` (`128` par papyrus avec `gap = 256 px`, soit `3,2×` H002 ; jusqu'à `320` blocs si `gap = 128 px`).
- **Lecture honnête face à T21** : selon AURA (`PR #57`), atteindre 80 % de puissance pour un effet de `+0,02` en F0.5 sous dépendance spatiale `ρ = 0,3` demanderait `~753` blocs/papyrus (et `2` papyri ne permettent pas d'inférence sur la population de tous les rouleaux en cas d'hétérogénéité `τ > 0`). Ce jeu T23 de `2` papyri × `2` régions (`256` blocs de test, `~3,82 M` pixels de test) constitue donc un **banc multi-papyri conditionnel** réaliste pour la VM (~1,1 Go d'archives, ~28 min d'acquisition), suffisant pour falsifier rapidement G1 vs B1 (cycle 1 court) à un MDE indicatif de l'ordre de `~0,024–0,030`, mais **sans prétendre à une inférence populationnelle** (à arbitrer dans T22 par ChatGPT / AURA / Abdoulaye).
