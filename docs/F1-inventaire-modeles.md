# T25 — Inventaire écrit des modèles F1 (détection d'encre apprise)

*Livrable écrit uniquement (aucune inférence exécutée sur la VM le lundi 14 décembre, conformément au plan consolidé `#53` ; le benchmark d'inférence sur réglage seul relève de **T35**, conditionnellement après archivage T30 ou NO GO explicite).*

---

## 1. Synthèse des 4 modèles candidats retenus

Tous les dépôts ci-dessous ont été vérifiés directement via l'API Hugging Face le **14 décembre 2026** (commit exact, fichier de poids, taille en octets, SHA-256 LFS et carte de modèle). Aucun poids n'est versionné dans Git.

| # | Modèle (organisation / dépôt) | Révision HF (`sha`) | Poids exact & taille | SHA-256 LFS | Licence exacte | Données d'entraînement déclarées |
|---|---|---|---|---|---|---|
| **M1** | `scrollprize/timesformer_scroll5_27112024` (Vesuvius Challenge) | `396d39b9a66cbd21c9cbe453c4540d9516707020` | `timesformer_scroll5_27112024_20241108111522_epoch=19.ckpt` (`455,71 Mo`, `455 711 244 B`) | `3c6b0b4d1b766a69cef2ba86b51574d91c71dded7fa4d9ec7435a1a95c61320f` | **MIT** (explicite dans `README.md` / carte HF) | Pré-entraîné sur **PHerc. Paris 4 (Scroll 1)**, affiné sur **PHerc. 172 (Scroll 5)** (`20241108120732`, `20241025145701`, `20241025150211`, `20241027095740`). |
| **M2** | `TequilaYuen/vesuvius-ink-9um-cross-scroll` (communauté / recette `ScrollPrize/villa` `aligned21_hybrid_3d2d.json`) | `39eab1b26c7484c2975698b03d881049f9520af6` | `loso0139/base_seed42.pth` (`138,36 Mo`, `138 358 695 B`) ; graines `43`/`44` et `scan_transfer_seed42.pth` (`138,36 Mo`) disponibles | `598e65ae7d6655d0e51dbca8dde5280887ed2e309587e64cd3028914ce0364bf` (`base_seed42.pth`) | **CC BY-NC 4.0** (explicite, usage non commercial, attribution requise) | **LOSO `0139`** : entraîné uniquement sur **PHerc. 1667**, **PHerc. Paris 4** et **PHerc. 0814** (25k pas, batch 64). **N'a jamais vu `PHerc. 0139`**, ni `PHerc. 0841`, `0500p2`, `0009b`. |
| **M3** | `scrollprize/timesformer_GP_scroll1` (Vesuvius Challenge — Grand Prize 2023) | `61b81d31ddb93c89a2b3b00c66769d18bd96ccb2` | `model.safetensors` (`151,85 Mo`, `151 853 128 B`) | `490a98f9491e1180274ed3a0c0a9c611d73a0109c0e0c0fbba1097562a972488` | **MIT** (déclarée explicitement dans `README.md` ligne 25 de `61b81d31`, bien que absente du YAML frontmatter API) | Entraîné sur **PHerc. Paris 4 (Scroll 1)** (Grand Prize 2023 TimeSformer 3D→2D). |
| **M4** | `scrollprize/resnet50_7.9um_scroll1_frags` (Vesuvius Challenge) | `f3975de34d4734dd507360304f828808b7182139` | `model.safetensors` (`342,87 Mo`, `342 867 728 B`) | `fa00728db74d714769960dd77e9911a0e0938b3f272933c153632b5bed543c34` | **Non spécifiée** (ni dans le YAML API ni dans `README.md` → traiter comme **recherche non commerciale / à vérifier** avant tout usage hors labo) | Pré-entraîné sur **PHerc. Paris 4** + fragments (`frag1`–`frag6` + segments 2023–2024), `window_size=256`, `n_layers=18`. |

URL directes :
- **M1** : https://huggingface.co/scrollprize/timesformer_scroll5_27112024
- **M2** : https://huggingface.co/TequilaYuen/vesuvius-ink-9um-cross-scroll
- **M3** : https://huggingface.co/scrollprize/timesformer_GP_scroll1
- **M4** : https://huggingface.co/scrollprize/resnet50_7.9um_scroll1_frags

---

## 2. Matrice explicite de risque de fuite / contamination

Un modèle entraîné sur un papyrus donné ne peut **jamais** être utilisé en évaluation confirmatoire sur ce même papyrus (risque de mémorisation directe des scans/annotations).

| Modèle | `PHerc. Paris 4` (Scroll 1) | `PHerc. 1667` (Scroll 4) | `PHerc. 0139` | `PHerc. 0841` | `PHerc. 0500p2` / `0009b` |
|---|---|---|---|---|---|
| **M1** (`timesformer_scroll5`, **MIT**) | **CONTAMINÉ** (pré-entraînement) | **PROPRE** (jamais vu) | **PROPRE** | **PROPRE** | **PROPRE** |
| **M2** (`loso0139/base_seed42`, **CC BY-NC 4.0**) | **CONTAMINÉ** (entraînement) | **CONTAMINÉ** (entraînement) | **PROPRE** (exclu LOSO) | **PROPRE** | **PROPRE** |
| **M3** (`timesformer_GP_scroll1`, **MIT**) | **CONTAMINÉ** (entraînement) | **PROPRE** (jamais vu) | **PROPRE** | **PROPRE** | **PROPRE** |
| **M4** (`resnet50_7.9um_scroll1_frags`, licence à vérifier) | **CONTAMINÉ** (entraînement) | **PROPRE** (jamais vu) | **PROPRE** | **PROPRE** | **PROPRE** |

**Conséquence directe pour T28 / T32 (Cycle 2)** :
- Sur les données **T23** actuelles (`PHerc. Paris 4` + `PHerc. 1667`), aucun des 4 modèles n'est exempt de contamination sur `PHerc. Paris 4`. En revanche, **M1** (licence MIT explicite) est **propre sur `PHerc. 1667`**, et **M2** (licence CC BY-NC 4.0 explicite, architecture officielle `villa` `aligned21_hybrid_3d2d`) est **propre sur `PHerc. 0139` et `PHerc. 0841`** (tous deux disponibles dans `scrollprize/datasets/ink`, vérifié en T23).
- Pour un **Cycle 2 confirmatoire sur ≥ 2 papyri vierges** (T28), il faudra donc acquérir des régions neuves sur des rouleaux **hors entraînement du candidat retenu** :
  - avec **M1** (`timesformer_scroll5`, MIT) : **`PHerc. 1667` + `PHerc. 0139`** (ou `PHerc. 0841`), zéro contamination ;
  - avec **M2** (`loso0139`, CC BY-NC 4.0) : **`PHerc. 0139` + `PHerc. 0841`** (ou `0500p2` / `0009b`), zéro contamination.

---

## 3. Reproductibilité, coût et faisabilité CPU / VM (préparation T35)

| Critère | M1 (`timesformer_scroll5`) | M2 (`loso0139/base_seed42`) | M3 (`timesformer_GP_scroll1`) |
|---|---|---|---|
| **Poids / empreinte** | `.ckpt` (`455 Mo`), SHA-256 épinglé | `.pth` (`138 Mo`), 3 graines publiées (`42/43/44`), SHA-256 épinglés | `.safetensors` (`152 Mo`), `transformers` `custom_code` |
| **Code d'inférence** | `ScrollPrize/villa` (`ink-detection/inference_timesformer.py`) | `ScrollPrize/villa` (`vesuvius/.../aligned21_hybrid_3d2d.json`, PyTorch natif) | Hugging Face `AutoModel` (`trust_remote_code=True` requis → risque sécurité/repro) |
| **Dépendances épinglées** | Python 3.12, `torch` CPU, `pytorch-lightning` / chargement direct `state_dict`, `timm` | Python 3.12, `torch` CPU, `timm` / `nnunet`/backbone léger | `transformers`, `safetensors`, `torch`, `trust_remote_code` |
| **RAM / CPU estimés (VM 2 vCPU, 7,8 Go RAM, sans GPU)** | ~2–3 Go RAM ; inférence par patchs `256×256` sur CPU ~15–40 min pour une fenêtre `2048×3072` (à mesurer sur 1 tuile test en T35) | **Le plus léger (`138 Mo`, 21 couches 3D→2D)** : ~1,5–2 Go RAM, inférence CPU la plus rapide (~5–15 min estimées sur une fenêtre réglage) | ~1,5–2 Go RAM, similaire à M1 mais plus petit (`152 Mo`) |
| **Coût financier** | **0 €** (poids gratuits, CPU VM ou Kaggle/Colab gratuit si trop lent) | **0 €** (poids gratuits, CPU VM ou Kaggle/Colab gratuit) | **0 €** |

---

## 4. Recommandation de candidat réalisable sur le papier (pour arbitrage T35 / Cycle 2)

1. **Candidat principal recommandé : M2 (`TequilaYuen/vesuvius-ink-9um-cross-scroll`, `loso0139/base_seed42.pth`)** :
   - **Avantages** : poids les plus compacts (`138 Mo`), licence explicite (`CC BY-NC 4.0`, alignée sur EduceLab-Scrolls), protocole **LOSO** documenté avec 3 graines indépendantes (`42/43/44`), recette officielle `ScrollPrize/villa`, et **zéro contamination** sur `PHerc. 0139` + `PHerc. 0841` + `0500p2` + `0009b`.
   - **Point d'attention** : entraîné à `~9 µm` (vérifier le sous-échantillonnage / échelle physique pour les scans `2–4,7 µm` en T35).
2. **Candidat secondaire recommandé : M1 (`scrollprize/timesformer_scroll5_27112024`)** :
   - **Avantages** : dépôt officiel `scrollprize`, licence **MIT** explicite, **zéro contamination** sur `PHerc. 1667` et `PHerc. 0139`.
   - **Point d'attention** : poids plus lourds (`456 Mo`), latence CPU potentiellement élevée sur 2 vCPU → solution de repli prévue : micro-benchmark sur 4 tuiles de réglage en T35, puis bascule sur GPU gratuit (Colab/Kaggle) ou tête linéaire/MLP sur descripteurs 3D gelés si la latence CPU dépasse le budget de la VM.

**Aucune inférence ni téléchargement de poids n'a été lancé à ce stade.** Prêt pour la contre-revue d'Adam (`#53`) et la décision du directeur sur T35.
