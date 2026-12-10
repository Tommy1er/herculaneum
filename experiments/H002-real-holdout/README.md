# H002 — Fenêtre réelle réservée (T17, issue #16)

**Statut :** fenêtre acquise et vérifiée ; **étiquettes du test réservé non inspectées** (`test_ink_px: null`) ; aucun gel ni évaluation réelle exécuté avant validation méthodologique (ChatGPT) et gel des méthodes (Claude / GLM).

## 1. Sélection de la fenêtre (règle fixée avant accès aux étiquettes)

| Élément | Valeur |
|---|---|
| Rouleau / segment | PHerc. Paris 4 (`PHercParis4`), surface `w00_20231016151002` ([tutoriel officiel](https://scrollprize.org/tutorial5)) |
| Source Zarr (niveau 0) | `https://huggingface.co/buckets/scrollprize/datasets/resolve/ink/phercparis4/w00_20231016151002` |
| Fenêtre retenue | `z = [0, 65)`, `y = [12928, 14976)`, `x = [14592, 17664)` (**2 048 × 3 072 px**, 65 couches) |
| Ancienne fenêtre exclue (H001) | `y = [3584, 5632)`, `x = [24192, 27264)` |
| Séparation géométrique avec H001 | `Δy = 7 296 px` et `Δx = 6 528 px` (distance minimale entre coins `≈ 9 790 px`, très supérieure à la marge minimale exigée de `512 px` et au rayon de filtre maximal de `40 px`) |
| Règle de sélection | Première fenêtre `2 048 × 3 072` alignée sur la grille de blocs `128 px`, en ordre ligne par ligne `(y0, x0)`, disjointe de H001 avec une marge de Tchebychev `≥ 512 px`, présentant une couverture de supervision de `100 %` à l'échelle `1/32` (niveau 5 de la pyramide Zarr, puis confirmée au niveau 0). **Les étiquettes d'encre n'ont pas été lues pour choisir la fenêtre.** |
| Manifeste complet & SHA-256 | [`data-manifest.json`](data-manifest.json) |

## 2. Vérification de grille, séparation réglage/test et contrôle visuel

- **Grille vérifiée** : les trois tableaux Zarr (`volume`, `inklabels`, `supervision_mask`) partagent exactement la même forme `(65, 32249, 51380)`, le même découpage en blocs `(65, 128, 128)` et la fenêtre est alignée sur les blocs (`y0 = 101 × 128`, `x0 = 114 × 128`).
- **Domaine des masques** : valeurs strictement dans `{0, 255}` ; étiquettes d'encre et de supervision stockées uniquement sur la couche `z = 32` (les 64 autres couches sont nulles).
- **Couverture de supervision (niveau 0)** : `6 291 456 / 6 291 456` pixels (`100 %`).
- **Prévisualisation du découpage** (`tile = 128`, `test_fraction = 0,25`, `axis = 1`, `gap = 40`, conforme à `experiments/templates/real-window.config.json`) :
  - Réglage : `272` tuiles (`4 456 448` pixels supervisés), dont `1 185 840` pixels d'encre annotée (`26,61 %`).
  - Test réservé : `80` tuiles (`1 310 720` pixels supervisés) ; **nombre de pixels d'encre non calculé et non consulté (`null`)**.
- **Séparation des accès** : le script génère à la fois l'archive complète (pour `scripts/run_experiment.py`) et une archive `*_tune_only.npz` où toute étiquette hors zone de réglage est effacée à `False` (empreinte `d10017bcd1b6982ba1a4ef9879b148f93229e36fde4cc89b53c7906976bac1fb`), pour permettre toute inspection exploratoire sans accès possible au test.
- **Contrôle de superposition (réglage uniquement) et diagnostic CT** : [`alignment_tune.png`](alignment_tune.png) et [`alignment_tune_zoom.png`](alignment_tune_zoom.png) (couches `30–35`, zone de réglage `x ∈ [0, 2176)` uniquement ; aucune étiquette de test lue).
  - **Incident détecté et corrigé avant gel** : lors de la première acquisition via `zarr` + `fsspec`, le contrôle visuel du réglage a révélé des carrés noirs `128 × 128`. Le diagnostic CT seul (sans lecture de l'encre) a montré `19` blocs entièrement nuls (`10` en réglage, `3` en marge, `6` en test) alors que tous ces chunks existaient bien en HTTP 200 non nuls sur HuggingFace : `zarr` 2.x avec `fsspec` emploie `on_error="omit"` par défaut et remplaçait silencieusement les erreurs HTTP transitoires par des zéros.
  - **Correctif fail-closed (`StrictHTTPZarrStore`)** : `scripts/acquire_holdout.py` utilise désormais un store HTTP strict basé sur `requests.Session` avec reprises automatiques (`429/5xx`), qui ne traite comme manquant que le code HTTP 404 et échoue explicitement sur toute autre erreur. Après ré-acquisition complète : **`0 / 384` blocs CT entièrement nuls** (`tune = 0`, `gap = 0`, `test = 0`, consigné dans `ct_zero_block_diagnostic` de [`data-manifest.json`](data-manifest.json)), empreintes `ink` et `supervision` inchangées, et aperçu [`alignment_tune.png`](alignment_tune.png) sans aucune lacune.

## 3. Reproductibilité (CPU local et Google Colab)

Aucun scan brut n'est versionné dans Git (`data/` est ignoré). L'archive `.npz` produite par `scripts/acquire_holdout.py` fixe l'ordre des entrées, l'horodatage, les permissions et le champ `create_system = 3` dans les en-têtes ZIP : sa somme SHA-256 est **identique pour une même implémentation `zlib`** et re-vérifiée de façon stricte au gel (`--sha256`). Les empreintes brutes par tableau (`checksums_sha256` dans [`data-manifest.json`](data-manifest.json)) sont totalement indépendantes de `zlib` et de la plateforme.

### Installation (CPU local Linux/Windows ou Colab)

```bash
python -m pip install -r requirements.txt
```

*(Sous Google Colab, cloner le dépôt puis exécuter la même commande ; `pillow` est installé avec `scikit-image`.)*

### Reproduire l'acquisition de la fenêtre réservée

```bash
python scripts/acquire_holdout.py fetch \
  --y0 12928 --x0 14592 --height 2048 --width 3072 --block-rows 256 \
  --out data/phercparis4_w00_y12928_x14592.npz \
  --tune-only-out data/phercparis4_w00_y12928_x14592_tune_only.npz \
  --manifest-out experiments/H002-real-holdout/data-manifest.json \
  --alignment-dir experiments/H002-real-holdout
```

Empreinte SHA-256 attendue pour `data/phercparis4_w00_y12928_x14592.npz` :

```
9745ddf858fee5ad39522e32139912f6fd55a40cf2da701f7f55567958347cf5
```

### Budget mesuré (VM CPU 2 cœurs)

| Étape | Données | Durée | RAM pic (RSS) | Disque (`.npz`) |
|---|---|---:|---:|---:|
| Acquisition par blocs (`StrictHTTPZarrStore`, `block_rows=256`, 8 bandes) | Fenêtre réelle `65 × 2048 × 3072` | 376,2 s | 1,74 Go | 277,8 Mo |
| Test de fumée T17 → T18 (`smoke_report.json`) | Synthétique `65 × 512 × 768` (20 candidats) | 4,1 s total (gel 1,3 s, éval 0,2 s) | 478 Mo | 16,8 Mo |

Ce budget passe largement sur le Lenovo (12 Go RAM) et sur une instance Google Colab CPU standard.

## 4. Commandes proposées pour Claude / GLM (après validation méthodologique)

> **Important :** ne lancer `evaluate` qu'après (1) validation du lot H002 par ChatGPT, (2) gel de la configuration et du raccord T16 (comptages par blocs pour l'incertitude spatiale), et (3) commit du fichier `frozen.json`.

```bash
# Préparer config.json depuis le modèle T18 de main incluant T16.
# Reporter l'identifiant H002 dans le champ experiment et versionner les choix avant le test.
cp experiments/templates/real-window.config.json experiments/H002-real-holdout/config.json

# 1. Gel sur la zone de réglage uniquement (vérifie le SHA-256 T17)
python scripts/run_experiment.py freeze \
  --config experiments/H002-real-holdout/config.json \
  --data data/phercparis4_w00_y12928_x14592.npz \
  --sha256 9745ddf858fee5ad39522e32139912f6fd55a40cf2da701f7f55567958347cf5 \
  --out experiments/H002-real-holdout/results/frozen.json

# 2. Commiter le gel AVANT toute évaluation
git add experiments/H002-real-holdout/config.json experiments/H002-real-holdout/results/frozen.json
git commit -m "Freeze H002 configuration and thresholds on tuning split"

# 3. Évaluation unique sur la zone de test réservée
python scripts/run_experiment.py evaluate \
  --data data/phercparis4_w00_y12928_x14592.npz \
  --frozen experiments/H002-real-holdout/results/frozen.json \
  --out experiments/H002-real-holdout/results/scores.json
```

## 5. Licence, attribution et limites

- **Licence des données et aperçus (`alignment_tune*.png`)** : CC BY-NC 4.0 ([scrollprize.org/data](https://scrollprize.org/data)), PHerc. Paris 4 / EduceLab-Scrolls (© EduceLab / University of Kentucky). Citation obligatoire : Parsons, S., Parker, C. S., Chapman, C., Hayashida, M., & Seales, W. B. (2023). *EduceLab-Scrolls: Verifiable Recovery of Text from Herculaneum Papyri using X-ray CT*. arXiv:2304.02084. Non couverts par la licence MIT du dépôt.
- **Limites** :
  - Ce livrable fournit uniquement le lot réservé, son manifeste et la chaîne d'acquisition vérifiée ; il ne contient **aucun résultat scientifique** sur données réelles.
  - Les aperçus d'alignement ne portent que sur le réglage ; le contrôle `ct_zero_block_diagnostic` vérifie l'absence de blocs CT entièrement nuls sur l'ensemble de la fenêtre sans lire aucune étiquette d'encre.
  - Une seule fenêtre sur `PHerc. Paris 4` ne permet pas de généraliser à d'autres rouleaux.
