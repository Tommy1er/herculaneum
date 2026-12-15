# T28 — Inventaire public, résolutions natives et harmonisation physique pour le cycle 2

> **Contribution Antigravity (ingénieur senior)** en complément de la spécification T28 (Homere, PR #72) et des recherches documentaires (Othmane).  
> **Garantie aveugle** : **zéro étiquette d'encre consultée** (`ink_labels_accessed = false`). Seuls les fichiers de métadonnées Zarr (`.zattrs`, `0/.zarray`) et le niveau pyramide le plus grossier (niveau 5) des masques de supervision (`*_supervision_mask.zarr`) ont été interrogés.

## 1. Inventaire vérifié des papyri publics (`scrollprize/datasets/ink/`)

Toutes les sources ci-dessous sont hébergées publiquement sur le bucket Hugging Face `scrollprize/datasets` (licence open data Vesuvius Challenge `CC BY-NC 4.0`). Le catalogue machine exact est généré par [`scan_t28_sources.py`](scan_t28_sources.py) et archivé dans [`t28_sources_catalog.json`](t28_sources_catalog.json).

| Candidat | Papyrus | Résolution native (`source_zarr`) | Énergie | Forme `ZYX` (`uint8`) | Chunks | Alignement vol/sup/ink | Couverture max `2048×3072` (niv. 5) | Statut cycle 2 |
|---|---|---:|---:|---|---|---|---:|---|
| **`PHerc0009B`** | `PHerc. 0009B` | **`2,401 µm`** | `77 keV` | `[65, 25984, 21248]` | `[65, 128, 128]` | OK | **`94,0 %`** (`426` fen. ≥90 %) | **Prioritaire** |
| **`PHerc0841-ag1`** | `PHerc. 0841` | **`2,403 µm`** | `77 keV` | `[65, 16763, 18712]` | `[65, 128, 128]` | OK | **`85,2 %`** | **Prioritaire** |
| **`PHerc0841-ag2`** | `PHerc. 0841` | **`2,403 µm`** | `77 keV` | `[65, 14268, 19413]` | `[65, 128, 128]` | OK | **`83,3 %`** | **Prioritaire** |
| **`PHerc0841-w00`** | `PHerc. 0841` | **`2,403 µm`** | `77 keV` | `[65, 15872, 18944]` | `[65, 128, 128]` | OK | **`77,2 %`** | **Prioritaire** |
| **`PHerc0500P2`** | `PHerc. 0500P2` | **`2,215 µm`** | `110 keV` | `[65, 24659, 13696]` | `[65, 128, 128]` | OK | **`87,6 %`** | Candidat (écart `7,8 %`, rééchantillonnage requis) |
| `PHerc0139-w030` | `PHerc. 0139` | `2,399 µm` | `78 keV` | `[65, 23105, 32363]` | `[65, 128, 128]` | OK | `52,8 %` | Supervision plus clairsemée ; évalué dans README M2 |
| `PHerc0139-w028` | `PHerc. 0139` | `2,399 µm` | `78 keV` | `[65, 23680, 31744]` | `[65, 128, 128]` | OK | `48,3 %` | Supervision plus clairsemée ; évalué dans README M2 |
| `PHerc0139-w029` | `PHerc. 0139` | `2,399 µm` | `78 keV` | `[65, 23339, 31896]` | `[65, 128, 128]` | OK | `17,9 %` | Trop clairsemé |
| `PHerc0814-46527` | `PHerc. 0814` | `2,403 µm` | `77 keV` | `[65, 10240, 13160]` | `[65, 128, 128]` | OK | — | **EXCLU pour M2** (entraîné sur `0814`) ; non vu par M3 |
| `MAN5-outer3` | `MAN5` | non renseignée | — | `[65, 24120, 29900]` vs `[65, 24061, 29841]` | `[128, 128, 128]` vs `[65, 128, 128]` | **ÉCHEC** | — | **EXCLU** (désaccord de dimensions et de chunks) |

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
- Aucun recouvrement déclaré avec `PHerc. 0009B`, `PHerc. 0841`, `PHerc. 0500P2` ou `PHerc. 0139` (la vérification complète de la chaîne historique reste à viser par Adam/Othmane si M3 est retenu au confirmatoire).

## 3. Recommandation d'harmonisation physique pour le cycle 2

Le résultat majeur de cet inventaire est que **`PHerc. 0009B` (`2,401 µm`)** et **`PHerc. 0841` (`2,403 µm`)** :
1. sont **deux papyri physiques distincts**, tous deux **absents des entraînements M2 (`loso0139`) et M3 (`timesformer_GP_scroll1`)** et **jamais ouverts** dans H001/H002/H003 ;
2. disposent d'une **couverture de supervision élevée** (`94,0 %` sur `PHerc. 0009B` ; `77,2 %` à `85,2 %` sur les 3 surfaces de `PHerc. 0841`), permettant l'extraction de plusieurs régions disjointes ;
3. partagent une **résolution native quasi identique** (`2,401 µm` vs `2,403 µm`, soit **`0,08 %` d'écart**, même énergie `77 keV` à l'ESRF, même géométrie Zarr `65 × H × W` et chunks `[65, 128, 128]`), ce qui élimine nativement le facteur confondant ×3,30 du cycle 1.

Deux options d'harmonisation physique propre avant gel (selon le modèle F1 figé par T32) :
- **Si F1 = M2 (`9 µm` flat recipe)** : appliquer la transformation officielle documentée dans `ink_9um/README.md` (pooling 4× en XY et moyenne sur 4 couches en Z → **grille physique commune `9,60 µm`**, `21` couches), produisant `9,604 µm` (`0009B`) et `9,612 µm` (`0841`), alignée à la fois entre les deux papyri et sur l'échelle d'entraînement de M2 (`~9,6 µm`).
- **Si F1 = M3 (`timesformer_GP_scroll1`, `7,91 µm`)** : soit travailler sur la grille commune native `2,40 µm` (déjà identique à `0,08 %` près entre `0009B` et `0841`), soit rééchantillonner explicitement vers `7,91 µm` (facteur `3,29×`, bilinéaire + anti-aliasing sur CT, plus proche voisin sur labels binaires), choix à figer dans la configuration T32 avant gel.

## 4. Reproductibilité

```bash
.venv/bin/python3 experiments/H003-cycle2/scan_t28_sources.py \
    --out experiments/H003-cycle2/t28_sources_catalog.json
```
