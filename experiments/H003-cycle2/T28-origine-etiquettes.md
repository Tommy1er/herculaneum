# T28 — Origine des étiquettes d'encre de 0009B, 0841 et 0500P2

Intérim Claude, 18 décembre 2026, sur l'arbitrage d'Abdoulaye du même jour. Ce document complète la matrice de contamination M3 (PR #100, point ouvert n° 2). Il ne consomme aucun test et ne lit aucune valeur d'encre : seules des métadonnées et de la documentation publiques ont été lues.

## Résultat

L'origine des étiquettes reste indéterminée. Les sources publiques montrent un contrôle qualité en septembre 2026 contre une prédiction d'encre dite « indépendante », mais elles ne disent ni qui a produit les étiquettes, ni avec quel modèle elles ont été étendues ou corrigées, ni s'il y a eu une validation humaine indépendante. Aucune réponse publique à cette question n'a été trouvée. Selon le tableau d'arbitrage, les trois surfaces relèvent donc de la ligne « origine indéterminée » : évaluation exploratoire possible, pas de conclusion confirmatoire. La question à ScrollPrize, reproduite plus bas, a été publiée le 18/12/2026 à 11:48 UTC sur validation d'Abdoulaye : [ScrollPrize/villa#3057](https://github.com/ScrollPrize/villa/issues/3057). L'incertitude demeure jusqu'à une réponse probante.

## Tableau d'arbitrage (Abdoulaye, 18 décembre)

| Origine des annotations | Conséquence |
|---|---|
| Humaines indépendantes | poursuite envisageable |
| Assistées par modèle puis validées indépendamment | analyse du processus de validation nécessaire |
| Générées par M3 sans validation indépendante | comparaison circulaire, impropre |
| Origine indéterminée | évaluation exploratoire possible, mais pas de conclusion confirmatoire |

Deux contaminations sont distinguées : celle de l'entraînement (point ouvert n° 1 de #100) et celle de l'annotation, quand les étiquettes ont été produites ou assistées par M3 ou un modèle apparenté. La seconde ferait mesurer au modèle la reproduction de ses propres prédictions.

## Sources lues

1. **Manifeste Open Data** `https://vesuvius-challenge-open-data.s3.us-east-1.amazonaws.com/metadata.json` (gzip, ETag `c9755b9dc8571458e4f3fb64e9240409`, Last-Modified 15/12/2026 13:36:35 GMT, sha256 du fichier brut `dc0c20d857fe1befe724535804ea6de2ae49e41bd6439337a9b67768246637db`), lu le 18/12/2026.
2. **README des étiquettes** (`scrollprize.org/data/datasets/ink-labels-README.md`, copie locale de villa `a546cf2`) et page « Curated Datasets » de scrollprize.org.
3. **Documentation villa** à `a546cf25691a1349053e6cca87c2fa86c13c1dac` : `docs/37_2026_open_problems.md`, `docs/07_tutorial5.md`, `docs/34_prizes.md`, `vesuvius/docs/dino_guided_ink_reproduction.md`.
4. **Bucket Hugging Face** `scrollprize/datasets`, dossiers `ink/0009b`, `ink/841`, `ink/0500p2` : noms de fichiers et `.zattrs` seulement.
5. **Recherche web** sur scrollprize.org, Hugging Face et GitHub.

## Constats

### Entrées du manifeste (jeu d'étiquettes `20260918`)

| Surface | Segment | Acceptée le | Méthode de revue (citée) | `annotated_on` |
|---|---|---|---|---|
| 0009B | `20250919125754-auto_grown_20250919055754487_inp_hr` | 21/09/2026 | « realigned against the independent ink prediction, then the labels and the prediction compared in Neuroglancer » | `unknown` |
| 0841 | `20260220214732-auto_grown_20260220144552896` | 21/09/2026 | idem | `unknown` |
| 0841 | `20260221022814-auto_grown_20260220174252405` | 22/09/2026 | « transferred onto the re-ingested segment, aligned to the independent ink prediction, then the seam fill and the labels compared against it » | `unknown` |
| 0500P2 | `20250825181859--1` | 21/09/2026 | « realigned against the independent ink prediction… » ; décalage mesuré (+32,4 ; +34,0) | `unknown` |

Points communs : schéma `ink-republish/1`, `supersedes: null`, niveau de publication `testing`, copie depuis `ink-labels-reviewed-20260918`. La source déclarée est `s3://philodemos/datasets/ink/ink_030927/…` avec les rasters `*_inklabels_v2.tif`, `*_supervision_mask_v2.tif`, `*_validation_mask_v2.tif`. Aucun champ ne nomme l'auteur des étiquettes, le modèle qui les a produites ou étendues, ni la « independent ink prediction ».

### Modèle de contrôle probable (inférence)

Le manifeste liste, pour ces mêmes segments, une inférence `20260417190342-new_canon_autoresearch_recipe` (ResNet3D-152, décodeur 3D) exécutée les 14, 15 et 22/09/2026, juste avant l'acceptation des étiquettes. C'est vraisemblablement la « prédiction indépendante » du contrôle, mais le manifeste ne le dit pas. Ce contrôle mesure l'accord entre étiquettes et prédiction. Le manifeste publie, par segment, les champs `recall_at_128` et `dice_at_128` (seuil 128 en niveaux de gris sur la prédiction ; d'après les notes de revue, le rappel se lit comme la part des pixels étiquetés que la prédiction voit aussi ; le manifeste ne précise pas le support du Dice) :

| Surface | Segment | `recall_at_128` | `dice_at_128` |
|---|---|---|---|
| 0009B | `20250919125754-…_inp_hr` | 0,841 | 0,832 |
| 0841 | `20260220214732-…` | 0,890 | 0,832 |
| 0841 | `20260221022814-…` | 0,346 | non publié |
| 0500P2 | `20250825181859--1` | 0,850 | 0,837 |

Pour 0841 `20260221022814`, la note de revue explique le faible rappel par des lettres « aggressively completed, iteration by iteration » et juge le rappel « the wrong ruler » pour cette entrée. Ces chiffres sont ceux du manifeste, non recalculés ici. Un accord global par segment ne certifie pas l'alignement sur chaque fenêtre ; il ne dit rien non plus de l'indépendance des étiquettes.

### M3 dans le manifeste (inférence)

Le seul TimeSformer de 2023 du manifeste est `20230702185753`, identifiant `timesformer_GP_scroll1`, déclaré compatible avec PHercParis4 seulement. Il correspond probablement à M3 TimeSformer GP. Le manifeste ne le relie à aucune étiquette, mais l'absence de lien ne prouve pas qu'il n'ait pas servi.

### Documentation

- README : les étiquettes de rouleaux « begin as hand-annotated ink strokes and are refined through iterative pseudo-labeling ». Aucun modèle n'est nommé et aucune validation humaine n'est décrite.
- `docs/37_2026_open_problems.md` décrit une boucle de pseudo-étiquettes « created from model output and human review ». Les itérations documentées (PHerc. 1667) utilisent ResNet3D-50 et un U-Net 2D, pas TimeSformer.
- `vesuvius/docs/dino_guided_ink_reproduction.md` : 0500P2, 0841 et 0009B ont servi à entraîner d'autres modèles (enseignant DINO). Cela ne dit rien de leur origine.
- `docs/34_prizes.md` demande, en cas de pseudo-étiquetage, la publication des jeux et des poids à chaque étape. Aucune publication de ce type n'a été trouvée pour ces trois surfaces.

### Versions d'étiquettes (à fixer avant tout gel)

Le catalogue T28 (`t28_sources_catalog.json`) pointe vers les fichiers sans suffixe ou `_2um` du bucket Hugging Face. Le jeu republié `20260918` part des fichiers `_v2`. Le dossier 0009B du bucket contient au moins trois variantes (`_inp_hr_2um_inklabels`, `_inp_hr_inklabels`, `_inp_hr_inklabels_v2`). Leurs `.zattrs` ne portent aucune provenance. La différence entre versions n'est documentée nulle part.

### Réponse publique

Aucune réponse publique n'a été trouvée sur l'origine de ces étiquettes, les modèles utilisés, une validation humaine indépendante ou la traçabilité manuel / automatique. Recherche du 18/12/2026 : README, pages scrollprize.org, docs villa, cartes de modèles Hugging Face liées. Discord n'a pas été consulté (non accessible depuis le nuage).

## Retour d'Antigravity (VM, 18 décembre, métadonnées seules)

Commentaire sur #101 du 18/12 11:16. Aucun pixel d'encre décodé (arbres HF/S3, `.zattrs`, en-têtes TIFF, en-tête `safetensors`). Constats rapportés :

- **Aucune provenance dans les fichiers.** Les TIFF d'étiquettes (`_inklabels`, `_inklabels_v2`) ne portent que `Software = "tifffile.py"`, les `.zattrs` et les `zarr.json` du jeu `20260918` que la géométrie. Les prédictions `preds/*.tif` ne portent que `Software = "inference_ome_zarr.py"`, sans nom de checkpoint.
- **Chronologie des fichiers (`mtime` du bucket HF).** Étiquettes v1 : 07/03/2026 12:42–12:48. Prédictions `canonical_*` : 07/03 16:20 et 08/03. Prédictions `ps48_640_640_smooth_0.1_*_ckpt_130000_forward_210326` (0841) : 21/03. Étiquettes, supervision et validation `_v2` : 24/03 18:09–18:14.
- **Aucune trace de M3.** Les prédictions S3 listées pour 0841-ag1 sont `new_canon_autoresearch_recipe`, `ink9um-hybrid3d2d-s43-20k`, `reader-v3`, `argus-v3` et `reader-v4`. `timesformer_GP_scroll1` n'y figure pas.
- **Source `ink_030927` introuvable** sur S3 et sur le bucket HF.
- **Poids M3** (`timesformer_GP_scroll1.safetensors`) : en-tête `{"format": "pt"}` seulement, sans époque ni jeu d'entraînement.

**Lecture (inférence).** Les étiquettes v2, celles du jeu républié, datent de trois jours après une passe de prédiction `ps48 … ckpt_130000` sur 0841. C'est compatible avec une révision assistée par modèle, mais une date ne prouve pas l'usage. Rien ne relie M3 à ces étiquettes, sans l'exclure pour autant. L'incertitude persiste : la ligne « origine indéterminée » du tableau s'applique toujours, et la question reste nécessaire. Elle est précisée au point 4 ci-dessous.

## Coordination demandée

- **Antigravity (fait, voir plus haut) :** sur la VM, métadonnées seules pour les fichiers d'étiquettes et de prédiction du cycle 2 de ces trois surfaces : balises TIFF, fichiers compagnons, listes de fichiers, et la source `ink_030927` si elle est accessible. Aucune valeur d'encre des tuiles réservées.
- **GLM (fait) :** contre-expertise indépendante de #100, favorable sans réserve bloquante sur `54d7a5c` (18/12 11:21). Elle confirme le verdict « incertain, exclu du confirmatoire » pour 0009B, 0841 et 0500P2. Elle porte sur l'entraînement du poids, pas sur l'origine des étiquettes. #100 est fusionnée (`0e852c7`), et ses deux suggestions sont reprises dans `T28-contamination-M3.md`.

Si l'une de ces deux vérifications lève l'incertitude, la question devient inutile ou se raccourcit.

## Projet de question à ScrollPrize

> **Statut : publiée.** Autorisée par Abdoulaye et publiée sous le compte Tommy1er le 18/12/2026 à 11:48 UTC, texte inchangé : [ScrollPrize/villa#3057](https://github.com/ScrollPrize/villa/issues/3057). Avant publication, aucune issue villa ne posait déjà cette question. Pas de relance tant qu'aucune réponse n'est venue ; les trois surfaces restent en « origine indéterminée ».

```text
Subject: Provenance of the ink labels for PHerc. 0009B, 0841 and 0500P2 (label set 20260918)

Hi all,

We are preparing a held-out evaluation of ink-detection models and want to rule out a circular comparison before we use these labels. The labels concerned are label set 20260918 for:

- PHerc0009B, segment 20250919125754-auto_grown_20250919055754487_inp_hr
- PHerc0841, segments 20260220214732-auto_grown_20260220144552896 and 20260221022814-auto_grown_20260220174252405
- PHerc0500P2, segment 20250825181859--1

The Open Data metadata gives annotated_on "unknown" and a September 2026 review "against the independent ink prediction". The README says that scroll labels "begin as hand-annotated ink strokes and are refined through iterative pseudo-labeling". Could you tell us:

1. Origin: were these labels hand-annotated, generated from model predictions, or both?
2. Models: which models, if any, were used to generate, extend or correct them? In particular, was the 2023 Grand Prize TimeSformer (timesformer_GP_scroll1) or a model derived from it involved? And which model is "the independent ink prediction" used in the review?
3. Validation: was there human validation independent of those models, and how was it done?
4. Traceability: is there a record that separates manually annotated regions from model-generated ones? For example, what changed between the _inklabels files (March 7, 2026) and the _inklabels_v2 files (March 24, 2026), and were the ps48_640_640 ckpt_130000 predictions of March 21 used for that revision?

Thanks a lot for the datasets and for any pointers.
```

## Conséquences en attendant la réponse

- Aucun gel ni test confirmatoire sur 0009B, 0841 et 0500P2.
- La portée de l'expérience n'est pas réduite pour contourner la question. La décision suivra le tableau d'arbitrage une fois l'origine connue.
- Les travaux techniques qui ne dépendent pas de la réponse continuent.
