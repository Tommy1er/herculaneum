# T28 — Preuve géométrique directe 3D CT (S3) ↔ rendu HF65 sur les 4 fenêtres candidates du cycle 2

> **Exécution du mandat P0 Antigravity (Issue #53, point de direction du 17 décembre 2026)** — strictement **label-free** (`ink_labels_accessed = false`, `supervision_accessed = false`), en mode **fail-closed (`StrictHTTPZarrStore`)**.  
> Données complètes : [`t28_4windows_ct_geometry.json`](t28_4windows_ct_geometry.json) · Script reproductible : [`../verify_ct_render_geometry.py`](../verify_ct_render_geometry.py) (SHA-256 `3a814c4097d9c76555d1d20ba6595342c88e8b5b09fea573b3640d52936b0a00`, exécuté sur `main@5af2325`) · Coût mesuré : **`17,3 s` CPU**, pic RSS **`152,7 Mo`**, **`0 €`**.

## 1. Méthode de preuve directe (zéro hypothèse de métadonnée, zéro étiquette)

Pour chacune des **4 fenêtres candidates** (`P0009B-R1`, `P0009B-R2`, `P0841-R1`, `P0841-R2`, soit **12 sous-ROI intérieures `32 × 32`** au total, 3 par fenêtre) :
1. Les coordonnées 3D de la surface `P(y, x) = (X, Y, Z)` sont interpolées depuis `x.tif`, `y.tif`, `z.tif` (`tifxyz`), et la normale unitaire locale est calculée par `n = normalize(∂P/∂x × ∂P/∂y)`.
2. Le **volume 3D CT brut sur S3** (`20260319104112-2.401um-0.3m-77keV-masked.zarr/0` pour `PHerc. 0009B` ; `20260319124803-2.403um-0.2m-77keV-masked.zarr/0` pour `PHerc. 0841`) est échantillonné par interpolation trilinéaire le long de la normale `P(y, x) + k · n` pour `k ∈ [-12, +12]` (`25` plans).
3. Le bloc échantillonné dans le CT 3D brut est corrélé directement au rendu **HF65** centré sur `z = 32` (`HF65[20:45]`), en testant l'orientation (`+n` vs `-n`), le décalage axial `dz ∈ [-8, +8]` voxels et le facteur de pas axial (`0,5×`, `1,0×`, `2,0×`).

## 2. Résultats vérifiés sur les 4 fenêtres (12 / 12 sous-ROI concordantes)

| Fenêtre | Papyrus | Décalage origine `tifxyz` (px niv. 0) | Jacobien `(dP/dx ; dP/dy)` (vx / px) | **Corrélation 3D S3 ↔ HF65 (moy. 3 sous-ROI)** | **Corrélation plan `z = 32` vs `k = 0`** | **`dz` optimal (3 sous-ROI)** | **Orientation `sign` (3 sous-ROI)** | Pas axial `sub0` (`0,5× / 1,0× / 2,0×`) |
|---|---|---:|---|---:|---:|---|---|---|
| **`P0009B-R1`** | `PHerc. 0009B` | `20` *(1 cellule `tifxyz`)* | `(0,9625 ; 1,0051)` | **`0,9906`** | **`0,9830`** | **`[0, 0, 0]`** | **`[+1, +1, +1]`** | `0,7747` / **`0,9895`** / `0,2768` |
| **`P0009B-R2`** | `PHerc. 0009B` | `20` *(1 cellule `tifxyz`)* | `(0,9913 ; 1,0073)` | **`0,9720`** | **`0,9491`** | **`[0, 0, 0]`** | **`[+1, +1, +1]`** | `0,6700` / **`0,9878`** / `0,5408` |
| **`P0841-R1`** | `PHerc. 0841` (`ag1`) | `0` | `(0,9794 ; 0,9917)` | **`0,9654`** | **`0,9480`** | **`[0, 0, 0]`** | **`[+1, +1, +1]`** | `0,4910` / **`0,9808`** / `0,2503` |
| **`P0841-R2`** | `PHerc. 0841` (`ag2`) | `0` | `(0,9919 ; 0,9935)` | **`0,9937`** | **`0,9835`** | **`[0, 0, 0]`** | **`[+1, +1, +1]`** | `0,8339` / **`0,9973`** / `0,2379` |

## 3. Décisions géométriques établies pour le cycle 2

1. **Centrage Z tranché définitivement (`dz = 0` sur 12/12 sous-ROI)** : sur les **4 fenêtres**, le plan nominal **`z = 32`** du rendu HF65 correspond exactement (`dz = 0` voxel, `r = 0,948 – 0,984`) à la surface géométrique 3D `tifxyz` dans les volumes CT bruts S3. Les maxima d'intensité moyenne `z = 53/56/64` signalés en #90 appartiennent bien à des feuillets voisins ; **aucun recentrage vers `z = 56/64` ne doit être effectué**, il faut conserver le centrage nominal sur `z = 32`.
2. **Orientation axiale homogène (`+n` sur 12/12 sous-ROI)** : les 4 fenêtres et les 2 papyri partagent exactement la même orientation `+n = normalize(∂P/∂x × ∂P/∂y)` (aucune inversion de sens Z entre `0009B` et `0841`).
3. **Pas axial et XY vérifiés directement dans le CT 3D brut** : le pas axial de `1,0` voxel S3 (`2,401 µm` sur `0009B`, `2,403 µm` sur `0841`) domine nettement `0,5×` (`r = 0,981 – 0,997` vs `0,491 – 0,834`), et le jacobien XY vaut `0,963 – 1,007` voxel/px sur les 4 fenêtres (incluant `P0009B-R2`, non mesurée dans #90).
4. **Décalage d'origine `tifxyz` sur `PHerc. 0009B`** : la grille `tifxyz` de `PHerc. 0009B` présente un décalage constant d'exactement **`20 px` (`1` cellule `tifxyz`, `1 / 0,05`)** en `y` et `x` par rapport au canevas HF65 (`0 px` sur `PHerc. 0841`). Cela n'affecte ni l'alignement `vol == sup == ink` interne au HF65, ni la séparation 3D `P0009B-R1` ↔ `P0009B-R2` déjà établie à `3,27 mm` (`1 360,05` unités, PR #89).

## 4. Reproductibilité

```bash
PYTHONPATH=src .venv/bin/python3 experiments/H003-cycle2/verify_ct_render_geometry.py \
    --out experiments/H003-cycle2/results/t28_4windows_ct_geometry.json
```
