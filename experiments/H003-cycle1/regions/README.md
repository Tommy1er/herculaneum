# T23 — Données réelles H003 Cycle 1 : 2 papyri distincts, 4 régions disjointes

Ce dossier archive les manifestes de provenance, les contrôles d'alignement visuels et quantitatifs (zone de réglage uniquement), les commandes exactes de reproduction et le script de vérification (`verify_t23.py` → `verification_report.json`) pour **H003 Cycle 1** (`T23` du plan consolidé du 14 décembre 2026, `#50` / `#53`).

**Garde anti-fuite stricte** : aucune étiquette d'encre de la zone de test n'a été lue ni résumée (`test_ink_px: null` et `test_labels_accessed: false` dans les 4 manifestes). Les archives `.npz` complètes et `*_tune_only.npz` restent locales (`data/h003/`, ignoré par Git) et ne sont jamais versionnées.

---

## 1. Inventaire et sélection aveugle

L'inventaire des métadonnées du bucket public `scrollprize/datasets/ink` (EduceLab-Scrolls, **CC BY-NC 4.0**) recense **8 dossiers de papyri** (`0009b`, `0139`, `0500p2`, `1667`, `814`, `841`, `man5`, `phercparis4`). `man5/MAN5_outer_3` est écarté d'emblée (dimensions volume `[65, 24120, 29900]` ≠ étiquettes `[65, 24061, 29841]`).

La sélection des fenêtres a été effectuée **strictement à l'aveugle** à partir du seul niveau 5 (`32×` sous-échantillonné) de `supervision_mask.zarr` (sans ouvrir `inklabels.zarr`), en excluant les coordonnées exactes des fenêtres historiques lues depuis leurs manifestes :
- **H001** (`experiments/H001-ink-baseline/results/data-manifest.json`) : `phercparis4/w00_20231016151002`, `y=[3584, 5632), x=[24192, 27264)`
- **H002** (`experiments/H002-real-holdout/data-manifest.json`) : `phercparis4/w00_20231016151002`, `y=[12928, 14976), x=[14592, 17664)`

---

## 2. Les 4 régions acquises (2 papyri physiques distincts)

| `region_id` | `papyrus_id` | Surface (`frame`) | Résolution CT | `origin_yx` (`y0, x0`) | Boîte `y × x` (`z=[0,65)`) | Couv. sup. | Tuiles rég. / test (`gap=256`) | Prévalence réglage | `test_ink_px` |
|---|---|---|---|---|---:|---:|---:|---:|---|
| **`P4-R1`** | `PHercParis4` (Scroll 1) | `phercparis4/w00_20231016151002` | `7,91 µm` (`s1_090_surf`) | `[10368, 19072]` | `[10368, 12416) × [19072, 22144)` | `97,97 %` | `256 / 64` | `26,34 %` (`1 087 350 / 4 128 400`) | `null` |
| **`P4-R2`** | `PHercParis4` (Scroll 1) | `phercparis4/w00_20231016151002` | `7,91 µm` (`s1_090_surf`) | `[12928, 18176]` | `[12928, 14976) × [18176, 21248)` | `100,00 %` | `256 / 64` | `23,50 %` (`985 812 / 4 194 304`) | `null` |
| **`P1667-R1`** | `PHerc1667` (Scroll 4) | `1667/w013_20240304141531_2um` | `2,399 µm` (`78 keV`) | `[11136, 8064]` | `[11136, 13184) × [8064, 11136)` | `99,23 %` | `256 / 64` | `22,43 %` (`936 225 / 4 173 150`) | `null` |
| **`P1667-R2`** | `PHerc1667` (Scroll 4) | `1667/w013_20240304141531_2um` | `2,399 µm` (`78 keV`) | `[2816, 10880]` | `[2816, 4864) × [10880, 13952)` | `86,95 %` | `256 / 64` | `32,11 %` (`1 256 615 / 3 913 266`) | `null` |

- **Total réglage** : `1 024` tuiles (`16 409 120` pixels supervisés).
- **Total test réservé** : `256` tuiles (`3 755 195` pixels supervisés, soit `128` tuiles de test par papyrus à `gap = 256 px`).
- **Licence** : **CC BY-NC 4.0** (EduceLab-Scrolls, Parsons et al., 2023, `arXiv:2304.02084` — consignée dans chaque `data-manifest.json`).

---

## 3. Empreintes SHA-256, intégrité CT et ressources

| `region_id` | SHA-256 archive complète (`.npz`) | SHA-256 archive réglage seul (`*_tune_only.npz`) | `zero_chunk_count` | Taille `.npz` | Durée / Pic RAM |
|---|---|---|---:|---:|---:|
| `P4-R1` | `1f893868b5595b866f7e28c67007b1bb39a34013426f9deac1894de2d375713d` | `4dbe534536a6bcf4480c5a8fccb7ecf299986db731bbacd156f4b452846f452f` | **`0`** | `274,44 Mo` | `434 s` / `1,74 Go` |
| `P4-R2` | `5c02c5007ce423167308b2230b342343727f03d9f295857f4d734c7102206add` | `576a66d09a14b6aacbf29da32be5540b850e8595e561b725f7d376d3e3cd0f34` | **`0`** | `273,48 Mo` | `379 s` / `1,74 Go` |
| `P1667-R1` | `1151de21f8c4228c374d60bec780af87bea1e066eeb602e473a66790afcb100a` | `53eb337f08540ba234b5e70fc02ad9f8bfed8952637285c7e9271e12fa755442` | **`0`** | `274,11 Mo` | `459 s` / `1,74 Go` |
| `P1667-R2` | `b85cba009c4805b0437a2a92765d15cd2666370bbffffc75d8a7abfae8ca0602` | `7e2852bba1f2db778e831112dd9bd861ed4cdc3e67efb9b1bc22d99fa97f1a59` | **`0`** | `284,79 Mo` | `425 s` / `1,74 Go` |

---

## 4. Alignement (réglage seul) et disjonction 2D/3D vérifiés par script

Vérifiés par `verify_t23.py` (rapport archivé dans [`verification_report.json`](verification_report.json)) :

- **Alignement visuel** : `alignment_tune.png` et `alignment_tune_zoom.png` dans chaque sous-dossier `<region_id>/` (réglage seul).
- **Alignement quantitatif (tuiles de réglage strictement : `tune_tile_mask & (sup > 0)`, couches `[24, 41)`, `ink_px_outside_tune_tiles = 0`)** :
  - `P4-R1` : `100,0 %` CT non nul sous supervision ; moyenne `ink = 75,57` vs `non-ink = 79,70`.
  - `P4-R2` : `100,0 %` CT non nul sous supervision ; moyenne `ink = 73,24` vs `non-ink = 72,97`.
  - `P1667-R1` : `100,0 %` CT non nul sous supervision ; moyenne `ink = 98,73` vs `non-ink = 94,23`.
  - `P1667-R2` : `100,0 %` CT non nul sous supervision ; moyenne `ink = 91,37` vs `non-ink = 83,53`.
  - *Hétérogénéité de contraste observée sur réglage seul entre `PHerc. Paris 4` (encre plus sombre sur `P4-R1`, quasi neutre sur `P4-R2`) et `PHerc. 1667` (encre plus claire sur les deux régions).*
- **Séparations 2D exactes (distance de Chebyshev dans le même repère `frame`)** :
  - `H001` ↔ `P4-R1` : **`4 736 px`** ; `H001` ↔ `P4-R2` : **`7 296 px`**
  - `H002` ↔ `P4-R1` : **`1 408 px`** ; `H002` ↔ `P4-R2` : **`512 px`**
  - `P4-R1` ↔ `P4-R2` : **`512 px`**
  - `P1667-R1` ↔ `P1667-R2` : **`6 272 px`**
  - `PHercParis4` ↔ `PHerc1667` : deux rouleaux physiques distincts (0 recouvrement 3D possible).

---

## 5. Commandes exactes de reproduction

- **Révision Git du code d'acquisition (`scripts/acquire_holdout.py`)** : `1f41c3a` (`main`).

```bash
# P4-R1 (PHerc. Paris 4, disjoint de H001/H002/P4-R2 >= 512 px)
.venv/bin/python scripts/acquire_holdout.py fetch \
  --segment https://huggingface.co/buckets/scrollprize/datasets/resolve/ink/phercparis4/w00_20231016151002 \
  --segment-id w00_20231016151002 --fragment-id PHercParis4 \
  --y0 10368 --x0 19072 --height 2048 --width 3072 --tile 128 --test-fraction 0.25 --axis 1 --gap 256 \
  --selection-rule "T23 blind lvl-5 supervision scan (cov=0.981, disjoint from H001 [3584,24192], H002 [12928,14592], P4-R2 [12928,18176] with >=512px margin, 128px chunk-aligned)" \
  --out data/h003/P4-R1.npz --tune-only-out data/h003/P4-R1_tune_only.npz \
  --manifest-out experiments/H003-cycle1/regions/P4-R1/data-manifest.json \
  --alignment-dir experiments/H003-cycle1/regions/P4-R1

# P4-R2 (PHerc. Paris 4)
.venv/bin/python scripts/acquire_holdout.py fetch \
  --segment https://huggingface.co/buckets/scrollprize/datasets/resolve/ink/phercparis4/w00_20231016151002 \
  --segment-id w00_20231016151002 --fragment-id PHercParis4 \
  --y0 12928 --x0 18176 --height 2048 --width 3072 --tile 128 --test-fraction 0.25 --axis 1 --gap 256 \
  --selection-rule "T23 blind lvl-5 supervision scan (cov=1.000, disjoint from H001/H002/P4-R1 + 512px margin, 128px chunk-aligned)" \
  --out data/h003/P4-R2.npz --tune-only-out data/h003/P4-R2_tune_only.npz \
  --manifest-out experiments/H003-cycle1/regions/P4-R2/data-manifest.json \
  --alignment-dir experiments/H003-cycle1/regions/P4-R2

# P1667-R1 (PHerc. 1667)
.venv/bin/python scripts/acquire_holdout.py fetch \
  --segment https://huggingface.co/buckets/scrollprize/datasets/resolve/ink/1667/w013_20240304141531_2um \
  --segment-id w013_20240304141531_2um --fragment-id PHerc1667 \
  --y0 11136 --x0 8064 --height 2048 --width 3072 --tile 128 --test-fraction 0.25 --axis 1 --gap 256 \
  --selection-rule "T23 blind lvl-5 supervision scan (cov=0.994, distinct papyrus PHerc. 1667, 128px chunk-aligned)" \
  --out data/h003/P1667-R1.npz --tune-only-out data/h003/P1667-R1_tune_only.npz \
  --manifest-out experiments/H003-cycle1/regions/P1667-R1/data-manifest.json \
  --alignment-dir experiments/H003-cycle1/regions/P1667-R1

# P1667-R2 (PHerc. 1667)
.venv/bin/python scripts/acquire_holdout.py fetch \
  --segment https://huggingface.co/buckets/scrollprize/datasets/resolve/ink/1667/w013_20240304141531_2um \
  --segment-id w013_20240304141531_2um --fragment-id PHerc1667 \
  --y0 2816 --x0 10880 --height 2048 --width 3072 --tile 128 --test-fraction 0.25 --axis 1 --gap 256 \
  --selection-rule "T23 blind lvl-5 supervision scan (cov=0.869, distinct papyrus PHerc. 1667, disjoint from P1667-R1 by 6272px, 128px chunk-aligned)" \
  --out data/h003/P1667-R2.npz --tune-only-out data/h003/P1667-R2_tune_only.npz \
  --manifest-out experiments/H003-cycle1/regions/P1667-R2/data-manifest.json \
  --alignment-dir experiments/H003-cycle1/regions/P1667-R2

# Vérification indépendante réglage-seul & disjonction 2D/3D
.venv/bin/python experiments/H003-cycle1/regions/verify_t23.py \
  --out experiments/H003-cycle1/regions/verification_report.json
```

---

## 6. Mise en regard avec T21 (AURA, PR #57) et chiffrage d'une extension

- **Blocs de test disponibles** : `256` blocs de `128 px` (`128` par papyrus à `gap = 256 px`, dont `244` blocs supervisés ; `3,2×` H002).
- **Recalibrage empirique sur les `1 024` tuiles de réglage réelles** ([`export_tune_counts.py`](export_tune_counts.py) → [`tune_paired_counts.json`](tune_paired_counts.json), strictement sur `*_tune_only.npz`, **`test_labels_accessed: false`**) :
  - **Autocorrélation spatiale lag-1 (`ΔF0.5` G1 − B1 sur la grille `16 × 16` de tuiles de réglage)** :
    - `P4-R1` : `ρ_y = 0,162`, `ρ_x = 0,393` (`ρ_moy = 0,277`)
    - `P4-R2` : `ρ_y = 0,373`, `ρ_x = 0,123` (`ρ_moy = 0,248`)
    - `P1667-R1` : `ρ_y = −0,025`, `ρ_x = 0,029` (`ρ_moy = 0,002`)
    - `P1667-R2` : `ρ_y = 0,167`, `ρ_x = 0,263` (`ρ_moy = 0,215`)
    - Moyenne sur les 4 régions : **`ρ ≈ 0,185`**.
  - **SE bootstrap empirique sur réglage (`G1 − B1`, pondération `papyrus`), projetée à l'échelle des `256` tuiles de test (`× 2`)** :
    - **Blocs `128 px` (`k = 1`)** : `SE_proj = 0,00681` → **`MDE_80 ≈ 0,0191`** (`< 0,02`).
    - **Blocs `256 px` (`k = 2`)** : `SE_proj = 0,00820` → **`MDE_80 ≈ 0,0230`**.
- **Chiffrage d'une extension éventuelle (+1 région `2048 × 3072` par papyrus = +2 régions → 6 régions / `384` blocs test)** :
  - **Gain statistique projeté (`× √(4/6) = 0,8165`)** : `MDE_80` descendrait à `~0,0156` (`128 px`) et `~0,0188` (`256 px`, sous `+0,02` aux deux échelles).
  - **Coût VM mesuré** : `+550 Mo` disque local (`data/h003/`), `~7 min` en parallèle (`~14 min` séquentiel), pic RAM `1,74 Go` par processus.
  - **Disponibilité vérifiée à l'aveugle (`≥ 85 %` supervisé)** : oui — `PHerc. Paris 4` (`w00`, `> 200` boîtes candidates) et `PHerc. 1667` (`w031_2025122323_2um`, `38` boîtes candidates, max `90,3 %` en `[24576, 10624]`).
- **Limites explicites** : conformément à T21 (`PR #57`), `2` papyri ne permettent pas d'inférence populationnelle en cas d'hétérogénéité inter-papyri (`τ > 0`), et la projection ci-dessus suppose une prévalence test comparable au réglage (sensibilité à arbitrer dans T22).

