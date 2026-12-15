# T35 — Benchmark exploratoire de faisabilité CPU d'un modèle F1 (`timesformer_GP_scroll1`) sur réglage seul

> **Statut** : benchmark exploratoire sur **tuiles de réglage uniquement** (`P1667-R1_tune_only.npz`).  
> **Aucune étiquette de test n'a été consultée** (`test_labels_accessed = false`, `ink_px_outside_tune_tiles = 0`).  
> **Portée** : évaluation de faisabilité technique (CPU, RAM, temps d'exécution) et signal exploratoire préliminaire avant le cycle 2. **Aucune revendication statistique confirmatoire** ; aucune réutilisation confirmatoire du test H003 cycle 1.

## 1. Provenance du modèle et absence de contamination

| Champ | Valeur |
|---|---|
| Modèle | [`scrollprize/timesformer_GP_scroll1`](https://huggingface.co/scrollprize/timesformer_GP_scroll1) |
| Révision Hugging Face | `61b81d31ddb93c89a2b3b00c66769d18bd96ccb2` |
| Licence | `MIT` (déclarée dans le `README.md` du dépôt HF, L25) |
| Fichier de poids | `model.safetensors` (`151,85 Mo`, non versionné dans Git) |
| SHA-256 des poids | `490a98f9491e1180274ed3a0c0a9c611d73a0109c0e0c0fbba1097562a972488` |
| Chargement | PyTorch natif (`strict=True`), **sans `trust_remote_code=True`** |
| Données d'entraînement | `PHerc. Paris 4` (Scroll 1) uniquement |
| Contamination sur `PHerc. 1667` | **AUCUNE** (rouleau physique distinct, jamais vu à l'entraînement) |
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
| Sous-fenêtre de réglage | `y = [0, 1024), x = [0, 1024)` (`1 048 576` pixels supervisés de réglage) |
| Découpage interne (réglage seul) | Moitié gauche `x = [0, 512)` pour le réglage du seuil (`524 288` px) ; moitié droite `x = [512, 1024)` pour la lecture exploratoire (`524 288` px, prévalence `20,24 %`) |
| Carte de probabilités produite | `shape = [1024, 1024]`, `float32`, plage `[0,133623, 0,930381]`, moyenne `0,503116` |
| SHA-256 de la carte `float32` | `de557963ca36c782085aceba537edb75de0ad7e656d71351b656159770c4f4e2` |

## 3. Faisabilité CPU / RAM (VM 2 vCPU, 0 €)

| Métrique | Mesure |
|---|---|
| Matériel | CPU uniquement (`2` vCPU, `torch 2.15.0+cpu`, `numpy 2.5.5`) |
| Patchs évalués | `256` patchs `64 × 64` (`batch_size = 16`) |
| Temps d'inférence mesuré | **`111,07 s`** (`433,9 ms/patch`) |
| Projection par région complète (`2048 × 3072`) | **`11,11 min`** (`1 536` patchs) |
| Pic mémoire (RSS) | **`1 560,8 Mo`** (`1,56 Gio`) |
| Coût cloud / GPU | **`0 €`** (100 % exécutable sur la VM CPU actuelle) |

## 4. Comparaison exploratoire sur réglage seul

Les seuils sont calibrés exclusivement sur la moitié gauche (`x = [0, 512)`) par maximisation de F0,5, puis appliqués sans retouche sur la moitié droite (`x = [512, 1024)`, prévalence `0,20244`). L'AP (`average precision`) est rapportée à la fois sur la moitié droite (`val_half`) et sur toute la sous-fenêtre `1024 × 1024` de réglage.

| Méthode | Seuil (`cal_half`) | F0,5 (`cal_half`) | Précision (`val_half`) | Rappel (`val_half`) | F1 (`val_half`) | **F0,5 (`val_half`)** | **AP (`val_half`)** | **AP (`1024 × 1024`)** |
|---|---:|---:|---:|---:|---:|---:|---:|---:|
| **`timesformer_GP_scroll1` (F1, MIT)** | `0,753844` | `0,5356` | `0,2735` | `0,2954` | `0,2841` | **`0,2777`** | **`0,2685`** | **`0,4406`** |
| `B1` (`[24, 41)`, pol `+1`) | `0,378777` | `0,4737` | `0,2329` | `0,4256` | `0,3010` | `0,2561` | `0,2363` | `0,3672` |
| `all_ink` (référence naïve) | — | — | `0,2024` | `1,0000` | `0,3367` | `0,2409` | — | — |

Écarts exploratoires sur `val_half` (`524 288` px, **sans IC ni test confirmatoire**) :
- `F1 − B1` : **`+0,0216` F0,5** (`+0,0323` AP sur `val_half`, **`+0,0734` AP** sur `1024 × 1024`)
- `F1 − all_ink` : **`+0,0368` F0,5**

## 5. Limites explicites

1. **Exploratoire uniquement** : mesure effectuée sur une seule sous-fenêtre `1024 × 1024` de tuiles de réglage (`P1667-R1_tune_only.npz`), sans bootstrap ni prétention confirmatoire.
2. **Désaccord de résolution native (×3,3)** : `timesformer_GP_scroll1` a été entraîné sur `PHerc. Paris 4` à `7,91 µm/voxel`, alors que `P1667-R1` est scanné à `2,399 µm/voxel`. Le modèle surpasse tout de même `B1` et `all_ink` sans aucun rééchantillonnage spatial ; un test exploratoire de rééchantillonnage physique pourra être étudié au cycle 2 si pré-enregistré.
3. **Cloisonnement strict** : aucune étiquette de test n'a été lue ; le test H003 cycle 1 ayant déjà été consommé par T30, toute évaluation confirmatoire de F1 devra s'appuyer sur des régions neuves (T28) et un protocole cycle 2 pré-enregistré (T32).

## 6. Reproductibilité

Hash Git de base lors de l'exécution : `c202dccbbcf7e62b91687a6d4c74fde30bd266d9`.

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
PYTHONPATH=src /tmp/f1_venv/bin/python3 experiments/T35-benchmark-F1/benchmark_timesformer_gp.py
```

Les sorties chiffrées complètes sont archivées dans [`results.json`](results.json).
