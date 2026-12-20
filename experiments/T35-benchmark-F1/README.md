# T35 — Benchmark exploratoire de faisabilité CPU d'un modèle F1 (`timesformer_GP_scroll1`) sur réglage seul

> **Statut** : benchmark exploratoire sur **tuiles de réglage uniquement** (`P1667-R1_tune_only.npz`).  
> **Aucune étiquette de test n'a été consultée** (`test_labels_accessed = false`, `ink_px_outside_tune_tiles = 0`).  
> **Portée** : évaluation de faisabilité technique (CPU, RAM, temps d'exécution) et signal exploratoire préliminaire avant le cycle 2. **Aucune revendication statistique confirmatoire** ; aucune réutilisation confirmatoire du test H003 cycle 1.

## 1. Provenance du modèle et statut de recouvrement

| Champ | Valeur |
|---|---|
| Modèle | [`scrollprize/timesformer_GP_scroll1`](https://huggingface.co/scrollprize/timesformer_GP_scroll1) |
| Révision Hugging Face | `61b81d31ddb93c89a2b3b00c66769d18bd96ccb2` |
| Licence | `MIT` (déclarée dans le `README.md` du dépôt HF, L25) |
| Fichier de poids | `model.safetensors` (`151,85 Mo`, non versionné dans Git) |
| SHA-256 des poids | `490a98f9491e1180274ed3a0c0a9c611d73a0109c0e0c0fbba1097562a972488` |
| Chargement | PyTorch natif (`strict=True`), **sans `trust_remote_code=True`** |
| Données d'entraînement déclarées | `PHerc. Paris 4` (Scroll 1) uniquement |
| Statut sur `PHerc. 1667` | **Sans recouvrement déclaré pour cet entraînement** (chaîne complète de pré-entraînement et de sélection à vérifier dans T28) |
| Couches CT utilisées | `26` couches centrales `[19, 45)` sur les `65` couches de l'archive |
| Prétraitement | `uint8 / 255.0`, patchs disjoints `64 × 64`, suréchantillonnage bilinéaire ×16 |

## 2. Données et garanties anti-fuite

| Champ | Valeur |
|---|---|
| Région | `P1667-R1` (`PHerc. 1667`, segment `20231024093300`) |
| Archive utilisée | `data/h003/P1667-R1_tune_only.npz` (archive de réglage séparée, non versionnée) |
| SHA-256 de l'archive | `53eb337f08540ba234b5e70fc02ad9f8bfed8952637285c7e9271e12fa755442` |
| `test_labels_accessed` | `false` |
| `ink_px_outside_tune_tiles` | `0` |
| Contrôles d'intégrité | Exceptions explicites (`ValueError`, jamais supprimables par `python -O`) sur SHA-256 poids, SHA-256 archive et masque de réglage |
| Sous-fenêtre de réglage | `y = [0, 1024), x = [0, 1024)` (`1 048 576` pixels supervisés de réglage) |
| Découpage interne (réglage seul) | Moitié gauche `x = [0, 512)` pour le réglage du seuil (`524 288` px) ; moitié droite `x = [512, 1024)` pour la lecture exploratoire (`524 288` px, prévalence `20,24 %`) |
| Carte de probabilités produite | `shape = [1024, 1024]`, `float32`, plage `[0,133623, 0,930381]`, moyenne `0,503116` |
| SHA-256 de la carte `float32` | `de557963ca36c782085aceba537edb75de0ad7e656d71351b656159770c4f4e2` |

## 3. Faisabilité CPU / RAM (VM 2 vCPU, 0 €)

| Métrique | Mesure |
|---|---|
| Matériel | CPU uniquement (`2` vCPU, `torch 2.15.0+cpu`, `numpy 2.5.5`) |
| Patchs évalués | `256` patchs `64 × 64` (`batch_size = 16`) |
| Temps d'inférence mesuré | **`111,07 s`** (`433,9 ms/patch`, hors chargement/préparation) |
| Projection par région complète (`2048 × 3072`) | **`11,11 min`** (`1 536` patchs à débit constant, hors préparation) |
| Pic mémoire (RSS) | **`1 565,6 Mo`** (`1,53 Gio`) |
| Coût cloud / GPU | **`0 €`** (100 % exécutable sur la VM CPU actuelle) |

## 4. Comparaison exploratoire sur réglage seul

Les seuils sont calibrés exclusivement sur la moitié gauche (`x = [0, 512)`) par maximisation de F0,5 avec **seuil strict (`scores > t`)**, puis appliqués sans retouche sur la moitié droite (`x = [512, 1024)`, prévalence `0,20244`). L'AP est calculée par **AP groupée insensible à l'ordre des ex æquo** (`average_precision_grouped`) sur `val_half` et sur toute la sous-fenêtre `1024 × 1024` de réglage.

| Méthode | Seuil (`cal_half`) | F0,5 (`cal_half`) | Précision (`val_half`) | Rappel (`val_half`) | F1 (`val_half`) | **F0,5 (`val_half`)** | **AP (`val_half`)** | **AP (`1024 × 1024`)** |
|---|---:|---:|---:|---:|---:|---:|---:|---:|
| **`timesformer_GP_scroll1` (F1, MIT)** | `0,753844` | `0,5356` | `0,2735` | `0,2954` | `0,2841` | **`0,2777`** | **`0,2686`** | **`0,4406`** |
| `B1` (`[24, 41)`, pol `+1` fixe) | `0,371857` | `0,4737` | `0,2314` | `0,4543` | `0,3066` | `0,2565` | `0,2365` | `0,3674` |
| `all_ink` (référence naïve) | — | — | `0,2024` | `1,0000` | `0,3367` | `0,2409` | — | — |

Écarts exploratoires sur `val_half` (`524 288` px, **sans IC ni test confirmatoire**) :
- `F1 − B1` : **`+0,0211` F0,5** (`+0,0321` AP sur `val_half`, **`+0,0732` AP** sur `1024 × 1024`), au prix d'une baisse de rappel (`29,54 %` contre `45,43 %`, soit `+16 858` faux négatifs supplémentaires : `74 779` contre `57 921`).
- `F1 − all_ink` : **`+0,0368` F0,5**.

## 5. Limites explicites et écarts vis-à-vis du protocole T32

1. **Écarts délibérés par rapport à T32 (benchmark de faisabilité uniquement)** :
   - Les deux moitiés de réglage (`x = [0, 512)` et `x = [512, 1024)`) sont **adjacentes sans bande de garde spatiale** ;
   - Le comparateur `B1` est limité ici à une **configuration fixe unique** (`[24, 41)`, polarité `+1`) et non à la grille complète de `4` configurations de T32 ;
   - Aucune intervalle de confiance bootstrap n'est calculé : ce livrable établit la **faisabilité CPU/RAM**, pas la validation du critère confirmatoire T32.
2. **Désaccord de résolution native (×3,3)** : `timesformer_GP_scroll1` a été entraîné sur `PHerc. Paris 4` à `7,91 µm/voxel`, alors que `P1667-R1` est scanné à `2,399 µm/voxel`. L'harmonisation physique commune avant gel sera obligatoire au cycle 2 (T28 / T32).
3. **Provenance** : la non-contamination de `timesformer_GP_scroll1` sur `PHerc. 1667` est qualifiée « sans recouvrement déclaré pour cet entraînement » tant que la chaîne complète (pré-entraînement / sélection) n'a pas été instruite dans T28.
4. **Cloisonnement strict** : aucune étiquette de test n'a été lue ; le test H003 cycle 1 ayant déjà été consommé par T30, toute évaluation confirmatoire de F1 devra s'appuyer sur des régions neuves (T28) et le protocole cycle 2 pré-enregistré (T32).

## 6. Reproductibilité

Le champ `git_commit` de `results.json` indique la base `fb120d56af927e2b9b8c035908bb9596532524e0`. Pour reproduire les métriques corrigées, utiliser [le script à la révision 9fa2d7e](https://github.com/Tommy1er/herculaneum/blob/9fa2d7e4e8886a91d1ed55095bc9bba8b1f59471/experiments/T35-benchmark-F1/benchmark_timesformer_gp.py), qui contient la comparaison stricte et le regroupement des ex æquo. Conserver le JSON archivé et comparer le nouveau fichier séparément.

```bash
# 1. Environnement CPU isolé (hors dépôt Git)
python3 -m venv /tmp/f1_venv
/tmp/f1_venv/bin/pip install --extra-index-url https://download.pytorch.org/whl/cpu \
    torch safetensors timesformer-pytorch einops numpy scipy

# 2. Téléchargement et vérification SHA-256 des poids MIT
mkdir -p /tmp/f1_cache
curl -fsSL "https://huggingface.co/scrollprize/timesformer_GP_scroll1/resolve/61b81d31ddb93c89a2b3b00c66769d18bd96ccb2/model.safetensors" \
    -o /tmp/f1_cache/timesformer_GP_scroll1.safetensors
echo "490a98f9491e1180274ed3a0c0a9c611d73a0109c0e0c0fbba1097562a972488  /tmp/f1_cache/timesformer_GP_scroll1.safetensors" | sha256sum -c -

# 3. Exécution du benchmark sur l'archive de réglage séparée
/tmp/f1_venv/bin/python experiments/T35-benchmark-F1/benchmark_timesformer_gp.py \
    --weights /tmp/f1_cache/timesformer_GP_scroll1.safetensors \
    --data data/h003/P1667-R1_tune_only.npz \
    --manifest experiments/H003-cycle1/regions/P1667-R1/data-manifest.json \
    --out /tmp/f1_cache/results-reproduction.json
```

Les sorties chiffrées complètes sont archivées dans [`results.json`](results.json).
