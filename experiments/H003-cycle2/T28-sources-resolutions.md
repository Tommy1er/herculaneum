# T28 — Inventaire public, résolutions natives et harmonisation physique pour le cycle 2

> **Contribution Antigravity (ingénieur senior)** en complément de la spécification T28 (Homere, PR #72) et des recherches documentaires (Othmane).  
> **Garantie aveugle & fail-closed** : **zéro étiquette d'encre consultée** (`ink_labels_accessed = false`). Seuls les fichiers de métadonnées Zarr (`.zattrs`, `0/.zarray`, `2/.zarray`) et le niveau pyramide 5 des masques de supervision (`*_supervision_mask.zarr`) ont été lus via `StrictHTTPZarrStore` (`open_strict_http_zarr`, sans remplissage silencieux par zéros en cas d'erreur HTTP).

## 1. Inventaire vérifié des papyri publics (`scrollprize/datasets/ink/`)

Toutes les sources ci-dessous sont hébergées publiquement sur le bucket Hugging Face `scrollprize/datasets` (licence open data Vesuvius Challenge `CC BY-NC 4.0`). Le tableau ci-dessous est aligné à la décimale près sur le catalogue généré par [`scan_t28_sources.py`](scan_t28_sources.py) et archivé dans [`t28_sources_catalog.json`](t28_sources_catalog.json).

| Candidat | Papyrus | Résolution native (`source_zarr`) | Énergie | Forme niv. 0 `ZYX` (`uint8`) | Forme niv. 2 `ZYX` | Alignement vol/sup/ink | Max glissant `2048×3072` (niv. 5) | Fenêtres **disjointes** (garde 512 px, niv. 5) `≥90 % / ≥80 %` | Statut cycle 2 |
|---|---|---:|---:|---|---|---|---:|---:|---|
| **`PHerc0009B`** | `PHerc. 0009B` | **`2,401 µm`** | `77 keV` | `[65, 25984, 21248]` | `[17, 6496, 5312]` | OK | **`95,57 %`** | **`2` / `2`** | **Prioritaire** |
| **`PHerc0841-ag1`** | `PHerc. 0841` | **`2,403 µm`** | `77 keV` | `[65, 16763, 18712]` | `[17, 4191, 4678]` | OK | **`85,19 %`** | **`0` / `1`** | **Prioritaire** (à vérifier au niv. 0) |
| **`PHerc0841-ag2`** | `PHerc. 0841` | **`2,403 µm`** | `77 keV` | `[65, 14268, 19413]` | `[17, 3567, 4854]` | OK | **`83,25 %`** | **`0` / `1`** | **Prioritaire** (contrôle inter-surfaces requis) |
| **`PHerc0841-w00`** | `PHerc. 0841` | **`2,403 µm`** | `77 keV` | `[65, 15872, 18944]` | `[17, 3968, 4736]` | OK | **`77,23 %`** | `0` / `0` | Complément possible (seuil descriptif) |
| **`PHerc0500P2`** | `PHerc. 0500P2` | **`2,215 µm`** | `110 keV` | `[65, 24659, 13696]` | `[17, 6165, 3424]` | OK | **`87,61 %`** | **`0` / `1`** | Candidat (écart `7,8 %`, rééchantillonnage requis) |
| `PHerc0139-w030` | `PHerc. 0139` | `2,399 µm` | `78 keV` | `[65, 23105, 32363]` | `[17, 5777, 8091]` | OK | `52,75 %` | `0` / `0` | Supervision clairsemée ; évalué dans README M2 |
| `PHerc0139-w028` | `PHerc. 0139` | `2,399 µm` | `78 keV` | `[65, 23680, 31744]` | `[17, 5920, 7936]` | OK | `48,27 %` | `0` / `0` | Supervision clairsemée ; évalué dans README M2 |
| `PHerc0139-w029` | `PHerc. 0139` | `2,399 µm` | `78 keV` | `[65, 23339, 31896]` | `[17, 5835, 7974]` | OK | `17,89 %` | `0` / `0` | Trop clairsemé |
| `PHerc0814-46527` | `PHerc. 0814` | `2,403 µm` | `77 keV` | `[65, 10240, 13160]` | `[17, 2560, 3290]` | OK | `68,62 %` | `0` / `0` | **EXCLU pour M2** (entraîné sur `0814`) ; non vu par M3 |
| `MAN5-outer3` | `MAN5` | non renseignée | — | `[65, 24120, 29900]` vs `[65, 24061, 29841]` | `[17, 6030, 7475]` | **ÉCHEC** | `69,12 %` | `0` / `0` | **EXCLU** (désaccord de dimensions et de chunks) |

> **Avertissement de capacité (niveau 5 vs niveau 0)** : les décomptes gloutons de fenêtres disjointes (`garde = 512 px` au niveau 0, seuils descriptifs `90 %` et `80 %`) sont calculés sur la projection niveau 5 (`32×` sous-échantillonnée) et ne constituent qu'une **pré-sélection indicative**. Avant tout dimensionnement statistique du cycle 2, il faudra vérifier au **niveau 0** les coordonnées exactes, les marges, l'absence de recouvrement spatial 3D entre surfaces d'un même papyrus (`PHerc0841-ag1/ag2/w00`) et le nombre réel de blocs supervisés par split.

Les deux papyri déjà consommés au cycle 1 (`PHerc. Paris 4`, `7,91 µm`, et `PHerc. 1667`, `2,399 µm`) sont exclus du confirmatoire cycle 2.

## 2. Faits de provenance vérifiés sur M2 et M3

### M2 — `TequilaYuen/vesuvius-ink-9um-cross-scroll` (rev `39eab1b26c7484c2975698b03d881049f9520af6`, CC BY-NC 4.0)
Vérification directe de `configs/loso0139_base.json` et `README.md` :
- **Backbone** : `vesuvius_unet_3d_stem_2d` (`autoconfigure: true`), **entraîné from scratch** (aucun backbone externe pré-entraîné).
- **Jeux d'entraînement `loso0139/base_seed42.pth`** : exclusivement `PHerc. 0814` (`46527`), `PHerc. 1667` (`w013/018/023/028/029/031`) et `PHerc. Paris 4` (`w00/01/02/03/05/06/07/09`).
- **Sélection du checkpoint (`PHerc. 0139`)** : le `README.md` indique explicitement que chaque checkpoint `loso0139/*.pth` (sauf `78k_steps`) correspond au **dernier pas fixe (`step 24999`)** d'un entraînement de `25 000` itérations — aucun early-stopping sur `0139`. Toutefois, `0139` a été évalué dans le README de l'auteur (et `0841` a été évalué sur les modèles `production/` comme rouleau jamais vu, jamais utilisé pour entraîner ni sélectionner `loso0139`).
- **`PHerc. 0009B` et `PHerc. 0500P2`** : absents de toute la configuration, du README et de la PR amont `ScrollPrize/villa#2512`.

### M3 — `scrollprize/timesformer_GP_scroll1` (rev `61b81d31ddb93c89a2b3b00c66769d18bd96ccb2`, MIT)
- Entraîné exclusivement sur `PHerc. Paris 4` (Scroll 1, Grand Prize 2023, `7,91 µm`).
- Sans recouvrement déclaré pour cet entraînement avec `PHerc. 0009B`, `PHerc. 0841`, `PHerc. 0500P2` ou `PHerc. 0139` (la vérification complète de la chaîne historique reste à viser par Adam/Othmane si M3 est retenu au confirmatoire).

## 3. Contrainte de profondeur Z et harmonisation physique pour le cycle 2

Le couple **`PHerc. 0009B` (`2,401 µm`) + `PHerc. 0841` (`2,403 µm`)** partage une résolution native quasi identique (`0,08 %` d'écart, même énergie `77 keV` à l'ESRF, même géométrie Zarr `65 × H × W` et chunks `[65, 128, 128]`), ce qui élimine nativement le facteur confondant ×3,30 du cycle 1.

En revanche, l'inspection directe du niveau 2 et de la fonction officielle `centered_slice` (`prepare_9um_isotropic_input.py`) impose une **distinction technique stricte entre M2 et M3** :

1. **Incompatibilité de profondeur du bucket HF `ink/` avec la recette M2 officielle (`prepare_9um_isotropic_input.py`)** :
   - Les volumes du bucket HF `scrollprize/datasets/ink/` ne comptent que **`65` couches au niveau 0** et **`17` couches au niveau 2** (`level2_shape_zyx = [17, H/4, W/4]`, `scale = [1.0, 4.0, 4.0]` dans `.zattrs`).
   - La fonction officielle `centered_slice` de `villa` **refuse `65` et `83` couches** et exige **`≥ 84` couches** (au niveau 2) pour produire les `21` plans isotropes à `~9,6 µm` par moyenne par groupes disjoints de `4` couches (`65 // 4 = 16` couches complètes seulement). **Aucun remplissage artificiel (padding) ne doit être présenté comme équivalent.**
   - **Vérification S3 (`vesuvius-challenge-open-data.s3.amazonaws.com`)** : les segments publics S3 de `PHerc0009B` et `PHerc0841` disposent bien de **`109` couches aux niveaux 0 et 2** (`chunks = [109, 128, 128]`, donc `≥ 84` ✓), mais leurs **dimensions de canevas XY diffèrent** de celles du bucket HF `ink/` (ex. `PHerc0841/w00` : `[109, 16460, 18560]` sur S3 vs `[65, 15872, 18944]` sur HF `ink/`). Utiliser M2 sur `0009B`/`0841` impose donc un transfert géométrique explicite des étiquettes (`tifxyz_label_transfer`) sur les volumes S3 à `109` couches avant toute acquisition.
2. **Compatibilité directe du bucket HF `ink/` avec M3 (`timesformer_GP_scroll1`, `26` couches)** :
   - M3 consomme `26` couches centrales (`[19, 45)` sur `65`), sans incompatibilité de profondeur, avec alignement pixel-à-pixel `vol == sup == ink` déjà vérifié sur `PHerc. 0009B` (`2,401 µm`) et `PHerc. 0841` (`2,403 µm`).
   - Harmonisation physique commune à figer dans T32 avant gel : soit grille commune native `2,40 µm` (déjà identique à `0,08 %` près entre `0009B` et `0841`), soit rééchantillonnage physique explicite vers `7,91 µm` (facteur `3,29×`, bilinéaire + anti-aliasing sur CT, plus proche voisin sur labels binaires).

## 4. Reproductibilité

```bash
PYTHONPATH=src .venv/bin/python3 experiments/H003-cycle2/scan_t28_sources.py \
    --out experiments/H003-cycle2/t28_sources_catalog.json
```
