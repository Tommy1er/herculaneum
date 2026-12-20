# T28 — Matrice de contamination M3 (`timesformer_GP_scroll1`)

*Intérim Othmane, par Claude, sur le mandat du 17 décembre (#53, « Othmane / Claude (intérim si quota) : matrice de contamination M3, poids exacts, entraînement/validation/sélection du checkpoint et backbone, catalogue amont / supervision auto_grown »). Grille de colonnes reprise de [T28-contamination-harmonization.md](T28-contamination-harmonization.md) (Homere). Lecture de sources uniquement : aucune inférence, aucun téléchargement de poids, aucune étiquette d'encre lue.*

**Résultat.** Le code d'entraînement archivé n'utilise que des segments de PHerc. Paris 4 (Scroll 1), pour l'entraînement comme pour la validation, et ne charge aucun poids préalable. Cela ne suffit pas à rendre M3 admissible sur PHerc. 0009B, 0841 et 0500P2 : rien ne relie le poids publié à cette version du script, et l'époque publiée a été choisie hors script selon un critère inconnu. La règle du [README du cycle 2](README.md) (« toute provenance incertaine exclut le couple poids/papyrus du volet confirmatoire ») laisse donc ces trois couples incertains, à exclure tant que deux points indépendants ne sont pas levés :

1. **Provenance du poids publié** : données d'entraînement, de validation et de sélection réellement utilisées pour `model.safetensors`.
2. **Origine des pseudo-étiquettes** : les étiquettes d'encre de ces papyri sont des pseudo-étiquettes, et le catalogue amont range à côté d'elles des prédictions de modèles nommés `canonical_*` dont l'origine n'est pas documentée. Si ces modèles descendent de M3, la comparaison F1 contre B1 serait biaisée en faveur de M3.

Lever le second point ne suffit pas sans le premier.

## 1. Poids exact

| Élément | Valeur | Source |
|---|---|---|
| Dépôt | `scrollprize/timesformer_GP_scroll1` | [inventaire T25](../../docs/F1-inventaire-modeles.md) |
| Révision | `61b81d31ddb93c89a2b3b00c66769d18bd96ccb2` | inventaire T25 (14/12) |
| Fichier | `model.safetensors`, `151 853 128 B` | inventaire T25 ; taille recontrôlée le 18/12 via l'API HF |
| SHA-256 | `490a98f9491e1180274ed3a0c0a9c611d73a0109c0e0c0fbba1097562a972488` | inventaire T25, poids utilisés dans #92 (`strict=True`) |
| Dernière mise à jour du dépôt | 17 décembre 2024 | API HF, lue le 18/12/2026 |
| Carte du modèle | 12 époques, « old script `train_timesformer_og.py` », 4×H100, 8 h ; aucune section sur les données d'entraînement | `README.md` du dépôt HF |

## 2. Chaîne d'entraînement relue

Le code archivé de la solution Grand Prize est dans `ScrollPrize/villa`, dossier `deprecated/ink-detection`, au commit `a546cf25691a1349053e6cca87c2fa86c13c1dac`. Le script `m3_provenance.py` relit ce code sans l'exécuter et archive son constat dans [`results/m3_training_provenance.json`](results/m3_training_provenance.json) (empreintes des fichiers lus incluses).

- **Segments d'entraînement** : 17 identifiants, valeur par défaut de `get_train_valid_dataset` dans `train_timesformer_og.py` (SHA-256 `c0bab7da…`). D'après `download.sh` (SHA-256 `c8bb4d81…`), les 17 viennent de `full-scrolls/Scroll1/PHercParis4.volpkg`, sauf `recto`, qui vient de `stephen-parsons-uploads/recto/Scroll1_part_1_wrap_recto…`, donc aussi de Scroll 1.
- **Validation** : un seul pli, `20231210121321` (Scroll 1). Il figure aussi dans la liste d'entraînement, mais `worker_function` envoie ses tuiles uniquement au jeu de validation (`fragment_id == CFG.valid_id`).
- **Étiquettes** : `all_labels/` contient 46 fichiers. 35 correspondent à un segment que `download.sh` prend dans Scroll 1. Les 11 autres n'ont pas de source dans `download.sh`, et aucun d'eux ne figure dans la liste d'entraînement. Le README archivé décrit environ 15 tours d'expansion et de nettoyage des étiquettes.
- **Backbone** : `TimeSformer` de `timesformer-pytorch` (`dim=512`, `depth=8`, `heads=6`, `num_frames=26`, `patch_size=16`). Aucun appel de chargement de poids (`load_state_dict`, `load_from_checkpoint`, `torch.load`, `from_pretrained`) dans le script : initialisation aléatoire. Les noms `exp_name = 'pretraining_all'` et `timesformer_big6_finetune` restent des libellés de journalisation, sans chargement associé dans le code.
- **Sélection du checkpoint** : `ModelCheckpoint(monitor='train/total_loss', mode='min', save_top_k=CFG.epochs)` avec `CFG.epochs = 30` et `max_epochs=20` : comme `save_top_k = 30 ≥ max_epochs = 20`, toutes les époques sont gardées. La carte annonce 12 époques. Le choix de l'époque publiée s'est donc fait hors du script, selon un critère non documenté. Les seules données vues par ce script sont celles de Scroll 1.

**Limite (point ouvert n° 1).** Rien ne prouve que le poids publié vient exactement de cette version du script. La carte nomme le même script, mais le nombre d'époques diffère. Indice concordant, déduit des noms de surfaces : la dernière mise à jour du dépôt de poids (17/12/2024) précède les surfaces du cycle 2 (`auto_grown_20250919…` pour 0009B, `auto_grown_20260220…` pour 0841). Ces surfaces-là n'ont donc pas pu servir à l'entraîner. Cela n'exclut ni d'autres surfaces plus anciennes des mêmes papyri, ni leurs scans CT bruts, ni une sélection externe de l'époque publiée sur ces données : l'indice ne lève pas l'incertitude. Autre écart relevé par la contre-expertise GLM (#100) : le dépôt de poids embarque sa propre implémentation (`timesformer_model.py`, `timesformer_config.py`) alors que le script archivé importe le paquet `timesformer-pytorch`. L'identité d'architecture entre les deux n'est pas établie, ce qui renforce le verdict « incertain ».

## 3. Matrice M3 × papyrus

Cellules : **C** contaminé, **A** admissible (source jointe), **?** incertain, à exclure tant que non levé.

| Papyrus | Pré-entraînement backbone | Entraînement | Validation | Sélection checkpoint | Évaluations déjà consultées | Indépendance de la supervision | Verdict M3 |
|---|---|---|---|---|---|---|---|
| PHerc. Paris 4 | A (aucun) | **C** (17/17 segments) | **C** (`20231210121321`) | **C** | C (H001-H003) | sans objet | **EXCLU** |
| PHerc. 1667 | A* | A* (absent du script) | A* | ? | **C** : réglage P1667-R1 consulté avec M3 (#83, #88, #92 ; F0,5 0,2777) | sans objet | **EXCLU du confirmatoire** (déjà consulté) |
| PHerc. 0009B | A* | A* | A* | **?** | A : aucune inférence M3 trouvée dans le dépôt à `ed6e8aa` ; #95 et #89 sans étiquettes d'encre | **? CRITIQUE** | **incertain, exclu tant que les points 1 et 2 ne sont pas levés** |
| PHerc. 0841 | A* | A* | A* | **?** | A (idem) | **? CRITIQUE** | **incertain, exclu tant que les points 1 et 2 ne sont pas levés** |
| PHerc. 0500P2 | A* | A* | A* | **?** | A (idem) | **?** (non inspecté) | **incertain, exclu tant que les points 1 et 2 ne sont pas levés** |

A* : admissible **pour le script archivé** (§2), qui ne voit que Scroll 1 et n'hérite d'aucun poids. Ce n'est pas établi pour le poids publié : tant que le point n° 1 reste ouvert, A* compte comme ? au sens du README du cycle 2. Sélection checkpoint ? : l'époque publiée (12) a été choisie hors script, selon un critère et sur des données non documentés.

## 4. Point ouvert n° 2 : origine des pseudo-étiquettes

- Le README amont du jeu `ink-labels` ([copie dans villa](https://github.com/ScrollPrize/villa/blob/a546cf25691a1349053e6cca87c2fa86c13c1dac/scrollprize.org/static/data/datasets/ink-labels-README.md), SHA-256 `4235f6d3…`) indique que, pour les rouleaux, les étiquettes commencent par des traits annotés à la main puis sont « refined through iterative pseudo-labeling ».
- Dans le catalogue `scrollprize/datasets`, chaque surface du cycle 2 relue porte un dossier `preds/`. Pour les deux surfaces de 0841, il contient `…_canonical_2um_20250807020208.tif`, `…_canonical_030726_reverse_070326.tif` et `ps48_640_640_smooth_0.1_…_ckpt_130000_forward_210326.tif` (listés le 18/12). Les étiquettes y existent en deux versions (`_inklabels` et `_inklabels_v2`, de même pour `supervision_mask`), avec un `validation_mask_v2`. Le catalogue T28 utilise la version sans suffixe.
- Le mot « canonical » désigne, dans le README archivé de la solution Grand Prize, le TimeSformer de cette solution. C'est une coïncidence de nom, pas une preuve de filiation. Aucune source lue ne dit quel modèle a produit ces pseudo-étiquettes.

**Conséquence.** Si les étiquettes de 0009B, 0841 ou 0500P2 ont été produites ou affinées avec M3 ou un modèle dérivé de lui, mesurer M3 contre ces étiquettes favorise M3 par construction. Le contraste apparié F1 − B1 serait alors biaisé, même sans aucun recouvrement d'entraînement. Ce point s'ajoute au biais de sélection déjà mesuré par Homere (#53, fenêtres 11 à 35 fois plus riches en supervision).

## 5. Pour lever les points ouverts

Point n° 1 (poids publié) :

1. Obtenir de la source amont le script, la commande et les données exactes qui ont produit `model.safetensors` (révision `61b81d31…`), ainsi que le critère et les données ayant fixé l'époque publiée. Une demande aux mainteneurs serait une publication externe : elle attend le oui d'Abdoulaye.
2. À défaut, déclarer M3 hors du volet confirmatoire sur ces trois papyri.

Point n° 2 (pseudo-étiquettes) :

1. Obtenir de la source amont le modèle et la révision qui ont produit chaque version d'étiquettes utilisée, pour chaque surface du cycle 2. Même condition : le oui d'Abdoulaye.
2. En attendant, sur la VM, lire les en-têtes et métadonnées des fichiers `preds/` et des étiquettes (sans lire les valeurs d'encre des tuiles réservées) pour chercher une trace du modèle générateur.
3. Fixer avant tout gel la version d'étiquettes (`_inklabels` ou `_inklabels_v2`) et la justifier sans regarder les scores.
4. Si la filiation reste inconnue, déclarer la portée : « mesure contre des pseudo-étiquettes d'origine non documentée », et ne pas présenter le résultat comme confirmatoire.

## 6. Reproduire

```bash
python experiments/H003-cycle2/m3_provenance.py --villa /chemin/vers/villa \
    --out experiments/H003-cycle2/results/m3_training_provenance.json
```

Code retour 1 si un identifiant d'entraînement ou de validation n'a pas de source dans `download.sh`. Tests : `tests/test_m3_provenance.py`.
