# T28 — Vérification aveugle niveau 0 et séparation 3D des 4 fenêtres candidates M3 (`PHerc. 0009B` + `PHerc. 0841`)

> **Réponse directe à la PR #87 (`T32-fenetres-M3.md`)** — exécutée en mode **fail-closed (`StrictHTTPZarrStore`)** et **strictement aveugle** (**zéro étiquette d'encre consultée**, `ink_labels_accessed = false`).  
> Les sorties chiffrées complètes sont archivées dans [`t28_level0_verification.json`](t28_level0_verification.json) et reproduites par [`../verify_t28_level0.py`](../verify_t28_level0.py).

## 1. Supervision exacte au niveau 0 et capacité en blocs par split

Chaque fenêtre `2048 × 3072` est alignée sur la grille de chunks Zarr `128 × 128` (`y0, x0, h, w` multiples de `128`). La supervision est lue directement au niveau 0 sur le plan central `z = 32` de `*_supervision_mask.zarr/0`. Le découpage spatial évalué suit la convention H003 (`tile = 128`, `test_fraction = 0,25`, `axis = 1`, `gap = 256` : `256` tuiles réglage / `64` tuiles test par fenêtre).

| Fenêtre | Papyrus | ROI niveau 0 `[y0, x0, y1, x1)` (aligné 128 px) | Sup. totale | **Réglage (`tune`)** | Blocs réglage `128 / 256` | **Test réservé (`test`)** | Blocs test `128 / 256` |
|---|---|---|---:|---:|---:|---:|---:|
| **`P0009B-R1`** | `PHerc. 0009B` | `[18816, 6912, 20864, 9984)` | **`94,95 %`** | `98,20 %` (`4 118 655` px) | `256` / `64` | `88,94 %` (`932 587` px) | **`60` / `16`** |
| **`P0009B-R2`** | `PHerc. 0009B` | `[18944, 11520, 20992, 14592)` | **`94,55 %`** | `94,52 %` (`3 964 415` px) | `255` / `64` | `94,18 %` (`987 577` px) | **`63` / `16`** |
| **`P0841-R1`** | `PHerc. 0841` (`ag1`) | `[2560, 9600, 4608, 12672)` | **`85,09 %`** | `86,78 %` (`3 639 633` px) | `235` / `61` | `77,32 %` (`810 792` px) | **`52` / `14`** |
| **`P0841-R2`** | `PHerc. 0841` (`ag2`) | `[4992, 9600, 7040, 12672)` | **`83,01 %`** | `83,25 %` (`3 491 936` px) | `225` / `59` | `78,61 %` (`824 234` px) | **`53` / `14`** |
| **Total (4 fenêtres / 2 papyri)** | — | — | — | **`15 214 639` px** | **`971` / `248`** | **`3 555 190` px** | **`228` / `60`** |

- **Écart 2D intra-repère `P0009B-R1` ↔ `P0009B-R2`** : **`1 536 px`** sur l'axe `x` (`≥ 3 × 512 px` de garde).

## 2. Contrôles de séparation physique 3D (`cKDTree`, marge contexte `64 px`)

1. **`P0841-R1` (`ag1`) ↔ `P0841-R2` (`ag2`)** (nuages `x.tif/y.tif/z.tif`, repère 3D réel `2,403 µm` confirmé par les bornes S3 dans la PR #90) :
   - Distance euclidienne 3D **minimale = `2 414,84` unités 3D** (`p01 = 2 468,40`, médiane `3 475,73`), soit **`5 802,9 µm` (`~5,80 mm`)**.
2. **`P0009B-R1` ↔ `P0009B-R2`** (nuages `x.tif/y.tif/z.tif` sur la surface `auto_grown_20250919055754487_inp_hr_2um`, `17 710` points par fenêtre avec marge `64 px`, repère `2,401 µm`) :
   - Distance euclidienne 3D **minimale = `1 360,05` unités 3D** (`p01 = 1 401,47`, médiane `2 909,85`), soit **`3 265,5 µm` (`~3,27 mm`)** — aucun recouvrement 3D par repliement de surface (`> 21×` l'épaisseur de la dalle de `154 µm`).

**Conclusion technique** : les **4 fenêtres** (`P0009B-R1`, `P0009B-R2`, `P0841-R1`, `P0841-R2`) sont toutes vérifiées au niveau 0, alignées sur chunks `128 px`, et **strictement disjointes dans l'espace physique 3D** (`≥ 3,27 mm` sur `0009B`, `≥ 5,80 mm` sur `0841`), sans aucun accès aux étiquettes d'encre. Elles sont prêtes pour le dimensionnement T32 et une acquisition aveugle dès validation de la configuration cycle 2.

## 3. Reproductibilité

```bash
PYTHONPATH=src .venv/bin/python3 experiments/H003-cycle2/verify_t28_level0.py \
    --out experiments/H003-cycle2/results/t28_level0_verification.json
```
