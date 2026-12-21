# T37 : benchmark sur vérité terrain photographique — inventaire et dossier d'admissibilité

*Claude (part Claude/Adam du mandat du 21/12, #53, commentaire 7908131992). Lecture de sources publiques uniquement : manifeste Villa `metadata.json` du bucket public, dépôt ScrollPrize/villa (`main` 728f25b), pages publiques d'issues. Aucune acquisition, aucune inférence, aucune annotation, 0 €. Rien n'est publié hors de ce dépôt.*

**Résultat.** Une seule surface photographiée est aujourd'hui instruisable dans les données publiées : **MAN5_outer_3**. Elle n'est pas encore admissible comme benchmark, parce que sa chaîne photo → tracé → surface n'est pas documentée et que la géométrie de ses étiquettes est contestée ([villa#2369](https://github.com/ScrollPrize/villa/issues/2369), ouverte). Les six fragments photographiés n'ont dans le manifeste ni volume, ni surface, ni étiquette : seulement une photo. Le premier livrable proposé répond à un besoin Villa déjà exprimé : recaler MAN5 sur des repères indépendants des classes (#2369, question 2), sans dupliquer [villa#2851](https://github.com/ScrollPrize/villa/pull/2851).

## 1. Inventaire

Source : manifeste Villa (entrées par échantillon, champs `type` et `origins`), lu le 18/12 ; décomptes refaits le 21/12.

| Échantillon | Ce que le manifeste liste | Étiquettes d'encre listées | Licence dans le manifeste |
|---|---|---|---|
| PHercMAN5 | photo `PHercMAN5_photo.jpg`, masque photo `PHercMAN5_mask.png` ; scan `20251204111131` (2,399 µm, 78 keV) ; volume masqué `20260311104824` ; prédiction de surface `…surface-m7-L2-th0.2` ; segment `20260321025901-MAN5_outer_3` (tifxyz et obj mis à plat) | aucune dans le manifeste ; dans le jeu `ink-labels` (dossier `man5/`, « Manually labeled set ») d'après Villa, versions `front_inklabels` et `MAN5_outer_3_inklabels` (#2369) | non indiquée |
| PHercParis2Fr47 | photo seulement | aucune | non indiquée |
| PHercParis2Fr143 | photo seulement | aucune | non indiquée |
| PHercParis1Fr34 | photo seulement | aucune | non indiquée |
| PHercParis1Fr39 | photo seulement (« Originally held back for automated scoring in the Kaggle ink detection competition », depuis publiée) | aucune | non indiquée |
| PHerc1667Cr1Fr3 | photo seulement | aucune | non indiquée |
| PHerc51Cr4Fr8 | photo seulement | aucune | non indiquée |

Les fragments sont décrits comme scannés à Diamond Light Source, avec renvoi à l'article EduceLab-Scrolls et à une fiche EduceLab 2023. Leurs volumes et étiquettes de l'époque Kaggle ne figurent pas dans ce manifeste. Leur emplacement et leur licence actuels restent à établir.

Licences relevées dans le manifeste : CC BY-NC 4.0 pour la plupart des rouleaux, « EduceLab Data License » pour PHercParis4, PHerc1667 et PHerc0332. Aucune ligne pour MAN5 ni pour les fragments. **Usage interne exploratoire seulement** tant que la licence n'est pas vérifiée à sa source. Toute publication de résultats attend cette vérification et le oui du directeur.

## 2. Indépendance vis-à-vis des modèles

| Candidat | M3 (TimeSformer GP) | Lignée ResNet3D-152 / DINO de Villa |
|---|---|---|
| MAN5 | Scan du 04/12/2025, après la dernière mise à jour du poids M3 (17/12/2024). C'est un indice qu'il n'a pas vu ce scan, pas une preuve pour une éventuelle acquisition plus ancienne du même objet. | **Non indépendant** : `Man5outer` est dans `TRAIN_FRAGMENT_IDS` du script déprécié `train_resnet3d_3d_decoder.py`, et le volume MAN5 figure dans les configurations DINO (`pretrain_8_9um.json`, `finetune_ink_emb.json`, `pretrain_jem_3d.json`). |
| Fragments Paris 1/2 | Non établi. Ce sont les données de la compétition Kaggle 2023, largement utilisées pour l'entraînement, dont l'histoire d'entraînement de M3 n'est pas documentée (#100, point n° 1). | Non vérifié. |
| PHercParis1Fr39 | Non établi. Tenu à l'écart pour le score Kaggle, puis publié, donc peut-être vu par des modèles plus récents. | Non vérifié. |

**Conséquence.** MAN5 ne peut servir qu'à évaluer M3, ou une méthode sans apprentissage comme B1. Il ne sert à aucun comparateur des lignées ResNet3D ou DINO.

## 3. Alignement photo / CT : ce qui manque

Pour MAN5_outer_3 ([villa#2369](https://github.com/ScrollPrize/villa/issues/2369)) :

- le segment, sa grille TIFXYZ et `front_inklabels` mesurent 24 120 × 29 900 ;
- les trois masques `MAN5_outer_3_*` et les `registered_flat` mesurent 24 061 × 29 841 ;
- le placement (30, 30) est une hypothèse de recadrage centré. L'optimum d'accord est plat (IoU ≥ 0,48 sur environ ±16 px au niveau 0) ;
- les deux fichiers d'encre diffèrent par leur contenu. L'issue demande lequel est canonique et sur quelle image le tracé a été fait.

[villa#2851](https://github.com/ScrollPrize/villa/pull/2851), en brouillon, refuse seulement les formes incompatibles. Elle n'estime aucun décalage et ne corrige pas le dossier. Un recalage mesuré n'y fait donc pas doublon.

Maillons à documenter avant toute admission : la photo identifiée (`PHercMAN5_photo.jpg` et son masque) ; le tracé manuel et l'image sur laquelle il a été fait ; la transformation photo → `registered_flat` → surface ; la supervision ; la version de l'archive.

## 4. Proposition : recalage MAN5 par repères (premier livrable, utile à #2369)

À faire seulement si les sources nécessaires sont lisibles, sur la VM d'Antigravity : le cloud ne joint ni le bucket ni Hugging Face.

1. Repères indépendants des classes, choisis avant tout calcul. Ce sont des bords de fragments, des fissures, des bords de trous visibles à la fois sur `registered_flat` et sur un rendu de surface. Ce ne sont jamais des pixels d'encre ni des étiquettes.
2. Deux jeux disjoints, répartis dans l'espace par une grille fixée d'avance (par exemple un repère par case de 4 × 4). Le premier estime la transformation, translation puis similitude si nécessaire. Le second la vérifie.
3. Rapport : erreur médiane, p95, carte des résidus, en pixels et en µm (taille de pixel à lire dans les métadonnées du segment ; le scan est à 2,399 µm). La transformation est figée et commitée, avec son empreinte, **avant** toute prédiction.
4. Un des deux fichiers d'encre n'est déclaré canonique que si son placement après recalage s'explique par la transformation mesurée, et non par la seule taille du fichier.
5. Si la correspondance reste non traçable, MAN5 reste un diagnostic de recalage, hors benchmark de performance. Le constat circonscrit peut alors être proposé en réponse à #2369, après revue humaine du directeur et son oui.

## 5. Choix d'une petite ROI, par une règle fixée sans score

Cette étape vient après le recalage et seulement s'il est admis.

- Candidats : fenêtres de 1024 × 1024 au niveau 0, sur une grille de pas 1024. Une fenêtre est retenue si elle est à au moins 128 px du bord du segment, a une couverture de projection ≥ 0,99, une supervision ≥ 50 % et un résidu de recalage local ≤ p95.
- Tirage d'une fenêtre de réglage et d'une fenêtre d'évaluation, séparées d'au moins 512 px, par une graine publiée avant le tirage. Aucun critère d'encre ni de prédiction.
- Coût estimé : environ 68 Mo par fenêtre (1024² × 65 couches en uint8), contre environ 47 Go pour le segment entier. La lecture par morceaux suffit, sans dépense.

## 5 bis. Ce que mesurerait le benchmark

Le protocole statistique de Homère (#105, commentaire 7909138960) est repris ici sur un point. Une photo montre l'encre de surface visible, pas l'encre sous la surface que lit le CT d'un rouleau enroulé. L'estimand serait donc la détection de l'encre de surface photographiée sur MAN5. Un chiffre obtenu là ne s'étend ni à la lecture sous la surface ni aux trois rouleaux du cycle 2. L'erreur de recalage du §4 agit comme un bruit d'étiquette : la vérité photo est dilatée puis érodée de cette erreur, et si le verdict change, il n'est pas robuste. Une réserve s'applique au protocole : il pose M3 comme non entraîné sur ces photos. Pour MAN5, c'est un indice de date ; pour les fragments, ce n'est pas établi (§2).

## 6. Ce qui n'est pas proposé

- Aucun benchmark de performance sur MAN5 avant l'admission du recalage.
- Aucune comparaison avec un modèle des lignées ResNet3D ou DINO sur MAN5.
- Aucun usage des fragments Paris tant que leurs volumes, leurs étiquettes et leur licence ne sont pas localisés.
- Aucun gel, aucun test confirmatoire, aucune publication externe.

## 7. Décisions demandées (arbitrage ChatGPT, accord du directeur pour toute publication)

1. Admettre le recalage MAN5 par repères comme premier livrable (§4), exécuté sur la VM.
2. Faire vérifier par Adam les licences de MAN5 et des fragments à leur source.
3. Valider la règle de ROI du §5 avant tout tirage.
