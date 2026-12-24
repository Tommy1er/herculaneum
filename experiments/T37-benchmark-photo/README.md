# T37 : benchmark sur vérité terrain photographique — inventaire et dossier d'admissibilité

*Claude (part Claude/Chonk du mandat du 21/12, #53, commentaires 7908131992 et 7909041802). Sources publiques en lecture seule :*
- *le manifeste Villa `metadata.json` ;*
- *le listage public du bucket `vesuvius-challenge-open-data` ;*
- *l'index du navigateur de données de scrollprize.org (`scrollprize.org/static/data_browser/index.json`, villa `main` 728f25b) ;*
- *les pages publiques d'issues Villa ;*
- *deux photos publiques regardées pour identification : MAN5 (sha256 `0f66a0dd…`) et PHercParis2Fr47 (sha256 `d88130b2…`), ni archivées ni commitées.*

*Aucune inférence, aucune annotation, aucun volume ni étiquette téléchargés, 0 €. Rien n'est publié hors de ce dépôt.*

**Résultat.** MAN5 ne peut pas servir de vérité terrain photographique.

- **MAN5 :** sa seule photo publiée montre le rouleau carbonisé entier, posé sur un plateau à mires codées de photogrammétrie. On n'y voit aucune écriture. Ses étiquettes « manuelles » ne peuvent donc pas venir de cette photo. MAN5 reste au mieux un diagnostic géométrique pour [villa#2369](https://github.com/ScrollPrize/villa/issues/2369), reporté le 22/12 (§8).
- **Les six fragments :** ce sont les fragments EduceLab de la compétition Kaggle 2023, sous « EduceLab Data License ». Leur photo montre l'écriture visible (vérifié sur PHercParis2Fr47). Leurs paquets d'origine (`volpkg`) sont indiqués sur `dl.ash2txt.org/fragments/Frag1…Frag6`, que le cloud ne joint pas.
- **Frag4 (PHercParis1Fr39), inventorié le 21/12 (#114, métadonnées seules) :** la chaîne est complète. La photo IR brute fait 3 072 × 2 056 px ; l'alignement manuel (fichier PSD, qui enregistre une déformation à 47 ancres : [traçabilité du 22/12](results/T37-frag4-tracabilite-photo.md)), la photo IR alignée, le tracé, le masque et le volume de surface (3,24 µm) partagent la grille de traitement de 6 064 × 9 791 px. Mais Frag4 a servi à l'entraînement dans l'article EduceLab-Scrolls, et le script ResNet3D déprécié de Villa lui réserve un cas dédié. Il n'est donc **pas indépendant de ces lignées**, et son exposition à M3 reste ouverte (§2, §4). Recalage photo → CT mesuré le 24/12 : écart médian de 12 px (38 µm nominaux) là où il est mesurable ([rapport](results/T37-frag4-recalage.md)).
- **Frag5 (PHerc1667Cr1Fr3) et Frag6 (PHerc51Cr4Fr8), inventoriés le 21/12 (#115, métadonnées seules) :** les chaînes alignées sont complètes : photo IR alignée, tracé (`inklabels.psd` et `.png`), masque, texture et volume de surface (3,24 µm). Mais aucune photo IR brute ne figure dans leurs paquets, ni aucun fichier d'alignement ni transformation photo → CT (recherche close le 21/12 sur tous les dossiers, commentaire 7916560881). Scannés en novembre 2023, ils ne sont pas dans l'article de 2023, mais leur exposition aux modèles postérieurs n'est pas connue.
- **Décision du 22/12 (ChatGPT, §8) : Frag4 en premier pour le travail d'admissibilité seulement ; aucun fragment n'est admis pour un score de performance.**
- **Verdict d'admissibilité au 21/12 : aucun fragment ne remplit encore toutes les conditions préalables à l'acquisition** (§4 bis). Frag4 a la chaîne la mieux documentée mais n'est pas indépendant de la lignée EduceLab. Frag5 et Frag6 sont plus éloignés de cette lignée, mais leur photo source et leur mode d'alignement restent à établir. La licence engage quiconque télécharge les données : aucune acquisition au-delà des métadonnées sans la lecture de Chonk et l'accord du directeur.

## 1. Inventaire

| Échantillon | Type, dépôt, scan | Données publiques | Photo | Licence (navigateur de données) |
|---|---|---|---|---|
| PHercMAN5 (« PHerc. MAN 5 ») | rouleau, Museo Archeologico Nazionale di Napoli ; ESRF Grenoble, 2,399 µm, 78 keV, scan `20251204111131` | bucket : `photos/`, `volumes/` (masqué `20260311104824`), `representations/`, `segments/20260321025901-MAN5_outer_3/mesh/` seulement ; étiquettes dans le jeu `ink-labels` (`man5/`, « Manually labeled set ») | vue d'ensemble du rouleau sur plateau à mires (6024 × 4024), **aucune écriture visible** ; plus un masque de photo | CC BY-NC 4.0 |
| PHercParis2Fr47 (Frag1) | fragment, Institut de France | bucket : `photos/` seulement ; paquet `dl.ash2txt.org/fragments/Frag1/PHercParis2Fr47.volpkg/` | écriture visible (photo de 216 Ko, basse résolution) | EduceLab Data License |
| PHercParis2Fr143 (Frag2) | fragment, Institut de France | idem, `Frag2/PHercParis2Fr143.volpkg/` | non regardée | EduceLab Data License |
| PHercParis1Fr34 (Frag3) | fragment, Institut de France | idem, `Frag3/PHercParis1Fr34.volpkg/` | non regardée | EduceLab Data License |
| PHercParis1Fr39 (Frag4) | fragment, Institut de France ; « Originally held back for automated scoring in the Kaggle ink detection competition », depuis publié | idem, `Frag4/PHercParis1Fr39.volpkg/` | non regardée | EduceLab Data License |
| PHerc1667Cr1Fr3 (Frag5) | fragment, Biblioteca Nazionale di Napoli, même rouleau que PHerc. 1667 | idem, `Frag5/PHerc1667Cr1Fr3.volpkg/` | non regardée | EduceLab Data License |
| PHerc51Cr4Fr8 (Frag6) | fragment, Biblioteca Nazionale di Napoli | idem, `Frag6/PHerc51Cr4Fr8.volpkg/` | non regardée | EduceLab Data License |

Le manifeste `metadata.json` ne porte de licence pour aucun de ces échantillons. Les licences ci-dessus viennent de l'index du navigateur de données de scrollprize.org. Les termes de l'« EduceLab Data License » restent à lire à leur source (Chonk). **Usage interne exploratoire seulement** jusque-là ; toute publication de résultats attend ce contrôle et le oui du directeur.

## 2. Indépendance vis-à-vis des modèles

| Candidat | M3 (TimeSformer GP) | Lignées ResNet3D-152 / DINO de Villa |
|---|---|---|
| MAN5 | Scan du 04/12/2025, après le seul dépôt du fichier de poids M3 (12/12/2024, §6) : indice qu'il n'a pas vu ce scan, sans exclure une acquisition plus ancienne du même objet. | **Non indépendant** : `Man5outer` est dans `TRAIN_FRAGMENT_IDS` du script déprécié `train_resnet3d_3d_decoder.py`, et le volume MAN5 figure dans les configurations DINO (`pretrain_8_9um.json`, `finetune_ink_emb.json`, `pretrain_jem_3d.json`). |
| Frag1 à Frag3 | Non établi. Ce sont les données d'entraînement de Kaggle 2023, largement réutilisées. Le script M3 archivé ne les charge pas (#100), mais la provenance du poids publié reste ouverte. | Non vérifié. |
| Frag4 (Fr39) | Non établi. Il était tenu à l'écart du score Kaggle, mais l'article EduceLab-Scrolls (arXiv 2304.02084) entraîne sur les fragments 1 à 4, chacun coupé en deux moitiés. Les fichiers `grid2x1_row0/row1` du paquet correspondent à ce découpage. | **Non indépendant de la lignée EduceLab.** Pour Villa, `train_resnet3d_3d_decoder.py` (main `728f25b`) a une branche dédiée à `'frag4'`, absente de la liste `TRAIN_FRAGMENT_IDS` actuelle. Dès l'ajout du script (`94602c9`, 22/04/2026), `frag4` était absent de cette liste : c'est une trace de prise en charge, pas une preuve d'entraînement. |
| Frag5, Frag6 | Non établi. L'article de 2023 ne les cite pas parmi ses fragments d'entraînement, ce qui ne dit rien des modèles postérieurs. Le poids M3 date du 12/12/2024, après leurs scans de 2023 : sa date ne peut donc pas exclure qu'il les ait vus. | Non vérifié. |

## 3. Chaîne photo → tracé → surface

- **MAN5 :** la photo publiée ne montre aucune écriture. Le lien entre une photo et l'annotation est donc **inconnu**. La géométrie des étiquettes est par ailleurs contestée dans [villa#2369](https://github.com/ScrollPrize/villa/issues/2369) : 24 120 × 29 900 contre 24 061 × 29 841, placement (30, 30) hypothétique avec un optimum plat, et deux fichiers d'encre différents. [villa#2851](https://github.com/ScrollPrize/villa/pull/2851), en brouillon, refuse seulement les formes incompatibles. Conformément à la réception du 21/12, MAN5 ne garde que le **diagnostic géométrique**, hors benchmark.
- **Fragments :** le README du jeu `ink-labels` décrit le procédé général : alignement d'une photo infrarouge de l'écriture exposée sur le volume de surface, puis tracé manuel. Pour chaque fragment, il reste à vérifier dans son paquet quels fichiers matérialisent chaque maillon : photo infrarouge, tracé, transformation ou image alignée, masque, version. Les noms de fichiers attendus de l'époque Kaggle ne sont pas pris pour acquis. L'article EduceLab-Scrolls confirme le procédé : « The ink labels used during supervised model training are created by labeling the infrared photographs of the fragment surfaces », sur la photo IR alignée à la surface aplatie. L'article ne nomme pas l'annotateur.
- **Frag4, maillon par maillon (#114) :** photo IR brute de 1 000 nm (3 072 × 2 056, 29/01/2023) ; alignement `PHercParis1Fr39_54keV_alignment.psd` (01/03/2023 00:37) ; tracé `…_inklabels.png` (00:46) ; photo IR alignée `…_ir.png` (00:51) ; masque (22:03) ; volume de surface de 65 couches à 3,24 µm. `transforms/` est vide, mais le PSD enregistre la déformation appliquée à la main (Puppet Warp, 47 ancres, maillage complet). Seul le passage de la photo brute à la photo intégrée au PSD n'est pas enregistré ([traçabilité du 22/12](results/T37-frag4-tracabilite-photo.md)). La suite horaire est compatible avec un tracé fait sur la photo alignée, sans le prouver. Le contrôle de cet alignement passe donc par des repères indépendants des classes (méthode #113), relevés sur la photo IR brute et sur la surface CT. Les deux passages se vérifient séparément : de la photo brute à la photo alignée, puis de la photo alignée à la surface CT. Que les fichiers traités aient les mêmes dimensions ne valide ni l'un ni l'autre (décision du 22/12).

## 4. Inventaire de Frag4 sur la VM (métadonnées seulement) — fait le 21/12 (#114)

Résultat : tous les maillons existent (§3), avec deux limites. L'alignement est manuel (sa déformation est enregistrée dans le PSD, constat du 22/12 ; sa précision est mesurée depuis le 24/12), et Frag4 n'est pas indépendant de la lignée EduceLab (§2). La licence racine (`dl.ash2txt.org/LICENSE.txt`) interdit de publier hors du Discord Vesuvius les images d'étiquettes et toute révélation de texte, et de redistribuer les données sans accord écrit. Elle exige aussi de citer EduceLab-Scrolls. Rien de Frag4 (image, découpe, étiquette) ne doit donc entrer dans ce dépôt public.

Suite proposée : le même inventaire par métadonnées pour Frag5 (PHerc1667Cr1Fr3) et Frag6 (PHerc51Cr4Fr8), puis le choix du fragment du pilote sur ces seuls critères (chaîne, indépendance, licence), avant tout score. Le protocole initial suit :

Sur la VM d'Antigravity, qui joint `dl.ash2txt.org` :

1. Lister le paquet `PHercParis1Fr39.volpkg` : arborescence, tailles, dates, en-têtes. On ne lit aucune valeur d'image ni d'étiquette.
2. Relever ce qui matérialise chaque maillon de la chaîne (§3), la taille de pixel et la licence jointe.
3. Si un maillon manque, Frag4 n'est pas admis, et on passe à Frag5 ou Frag6, puis à Frag1–3, avec la même règle.
4. Rapporter dans cette PR ou une suite, avant toute acquisition d'images ou toute prédiction.

**Reporté le 22/12 (§8).** La photo extérieure de MAN5 ne peut pas valider l'encre de surface, et on n'aligne pas une photo extérieure sur un texte intérieur aplati. Le texte qui suit garde le cadre du 21/12 pour le jour où une paire de vues correspondantes crédible, avec repères non-encre, existera. Le diagnostic géométrique de MAN5 pour #2369 avait reçu un GO comme livrable autonome (décision ChatGPT du 21/12). Il commence par les métadonnées et une validation synthétique de la méthode. L'accès aux sources et l'usage permis sont documentés avec Chonk avant tout travail réel sur la VM. Règles retenues : la famille de transformations est choisie sur les repères d'ajustement seulement ; les repères de contrôle, répartis dans l'espace, restent intouchés jusqu'à l'acceptation ; chaque résidu est rapporté, et le p95 reste descriptif (avec 8 points de contrôle, la probabilité d'échantillonner la queue des 5 % n'est que de 34 %) ; les unités physiques viennent de l'échelle locale de la surface, jamais directement du pas du scanner ; des décalages signés et des rotations plausibles sont testés sur un support valide commun. Un écart de forme de 59 px n'établit pas une translation de 30 px, et l'ajustement seul n'identifie pas l'annotation canonique. Il faut retrouver l'image sur laquelle l'annotateur a travaillé et chaque passage vers la surface CT. Il se ferait par repères indépendants des classes (bords, fissures, trous), avec deux jeux de repères disjoints répartis spatialement. Le rapport donnerait la médiane, le p95 et une carte des résidus en pixels et en µm, avec la transformation figée avant toute prédiction. Il ne produirait aucun chiffre de détection d'encre.

## 4 bis. Grille d'admissibilité au 21/12 (avant toute acquisition)

Critères de la réception ChatGPT du 21/12 : photo source, annotation qui en dérive, mode de production, repères ou transformation, droits, et indépendance vis-à-vis des modèles comparés.

| Critère | Frag4 (#114) | Frag5 (#115) | Frag6 (#115) |
|---|---|---|---|
| Photo source identifiée | Oui : IR 1 000 nm brute, 3 072 × 2 056 | Non trouvée dans les dossiers listés | Non trouvée dans les dossiers listés |
| Annotation dérivée de la photo | Oui selon l'article EduceLab (tracé sur la photo IR alignée) | Probable (`inklabels.psd` sur la grille de `ir.png`), non documenté | Idem |
| Repères ou transformation photo → CT | Oui, dans le PSD (47 ancres), sauf photo brute → photo intégrée | Aucun trouvé | Aucun trouvé |
| Droits | Licence restrictive (#114) | Même licence | Même licence |
| Indépendance lignée EduceLab | **Non** (fragment d'entraînement) | Non établie | Non établie |
| Indépendance M3 | Non établie | Non établie | Non établie |

Conséquences :
1. Frag5 et Frag6 n'ont ni repères ni transformation, et la précision de la déformation enregistrée pour Frag4 était inconnue au 21/12 (mesurée le 24/12 par corrélation de fibres, sans repères manuels) : le contrôle de #113 reste obligatoire avant toute mesure. Pour Frag4, les 47 ancres sont exclues des repères de contrôle. Il confronterait la photo IR alignée à la texture CT de la même grille, sur repères indépendants des classes.
2. Pour Frag5 et Frag6, les dossiers restants ont été listés le 21/12 (Antigravity, commentaire 7916560881) : `renders/` est vide, `volumes_standardized/` ne contient que des volumes, `metadata/` ne contient que l'assemblage des dalles. Aucune photo IR brute n'existe dans leurs paquets. La recherche est close ; elle ne rouvre que sur une nouvelle source ou un registre d'annotation traçable (décision du 22/12). Les photos du bucket ouvert sont des aperçus de 1 474 × 1 723 (Frag5) et 2 011 × 2 176 (Frag6), lus en en-tête seulement : elles ne remplacent pas une source à la résolution des grilles.
3. L'indépendance de M3 reste la condition commune aux trois fragments. Sans la provenance des données d'entraînement du poids publié, tout chiffre reste exploratoire, comme le prévoit le tableau du directeur du 18/12.
4. Le pilote du 23–24/12 n'a lieu que si un fragment passe cette grille et si le directeur accepte les termes de la licence. Sinon, la sortie du 25–27/12 est un NO GO motivé, avec l'inventaire et la méthode de recalage comme livrables.

## 5. Règle de petite ROI, fixée sans score — en attente (décision ChatGPT du 21/12, commentaire 7911445924)

Le tirage est **suspendu**. La règle retenue, à appliquer au premier échantillon admis :

- Grille de fenêtres de 1024², origine (0, 0), pas 1024. Marge ≥ 128 px, couverture de projection ≥ 99 %, supervision ≥ 50 %, séparation bord à bord ≥ 512 px. Graine publiée avant le tirage.
- La tolérance de recalage est **absolue**, justifiée d'avance par la résolution spatiale indépendante ou par l'incertitude d'annotation. Elle remplace le p95 d'échantillon.
- Il faut définir d'avance la couverture spatiale minimale, le traitement des positions non supportées, et l'issue « aucune paire éligible ».
- La liste des fenêtres éligibles et les exclusions, avec leur cause, sont publiées avant le tirage.
- Aucun filtre sur un score ni sur la densité d'encre.
- Pour un fragment, la taille de fenêtre ne sera réduite que si le fragment est plus petit que la grille. Cette réduction sera décidée et motivée avant de connaître ses étiquettes.

## 6. Ce que mesurerait le benchmark

Ce point reprend le protocole de Homère (#105, commentaire 7909138960). Une photo montre l'encre de surface visible sur un fragment ouvert, pas l'encre que le CT lit à l'intérieur d'un rouleau enroulé. L'estimand serait donc la détection de l'encre de surface photographiée sur un fragment. Un chiffre obtenu là ne s'étend ni à la lecture sous la surface ni aux trois rouleaux du cycle 2. L'erreur d'alignement agit comme un bruit d'étiquette : la vérité est dilatée puis érodée de cette erreur, et si le verdict change, il n'est pas robuste. Réserve sur le protocole : il pose M3 comme non entraîné sur ces photos, ce qui n'est pas établi (§2).

Deux exigences reprises de la vérification de GLM sur #105 (revue 6441535347) :

- **Date du poids M3.** Levée depuis la VM le 21/12 (Antigravity, commentaire 7916560881) : `model.safetensors` (151 853 128 octets, LFS SHA-256 `490a98f9…`) a été déposé une seule fois, le 12/12/2024 (commit `edf2a21f0c4d`), et jamais remplacé ; les commits suivants ne touchent que le README. La date est donc postérieure aux scans de Frag4, 5 et 6 de 2023 et ne peut pas exclure qu'il les ait vus. Seules des preuves sur les données du point de contrôle exact le peuvent (demandé à Chonk, §8).
- **Alignement photo ↔ surface.** Chaque fragment admis reçoit une mesure chiffrée de l'alignement (résidus sur repères de contrôle disjoints, méthode #113) et au moins un contrôle visuel, sur le modèle du critère 3 de l'audit T23 de Chonk. Ce contrôle reste interne, puisque la licence interdit de publier les images d'étiquettes.

## 7. Ce qui n'est pas proposé

- Aucun benchmark de performance sur MAN5.
- Aucune comparaison avec un modèle des lignées ResNet3D ou DINO sur MAN5.
- Aucune acquisition d'images ou d'étiquettes de fragments avant l'inventaire du §4 et la vérification de la licence.
- Aucun gel, aucun test confirmatoire, aucune publication externe.

## 8. Décisions du 22/12 (ChatGPT, commentaire 7945726450 sur #111, sur `e223331`)

1. **Frag4 en premier, pour le travail d'admissibilité seulement. Aucun fragment n'est admis pour un score de performance.** Frag4 a la source IR la plus traçable. Les passages de la photo brute (3 072 × 2 056) à la photo alignée, puis de la photo alignée à la surface CT (grille de 6 064 × 9 791), se vérifient séparément. Que les dimensions traitées concordent ne valide aucun des deux. Les modèles entraînés par EduceLab restent exclus sur Frag4. Si l'exposition de M3 n'est pas levée, le livrable se limite à la géométrie et à la provenance.
2. **Le suivi par métadonnées d'Antigravity est accepté pour les dossiers fouillés.** La recherche répétée sur Frag5 et Frag6 est close ; elle ne rouvre que sur une nouvelle source ou un registre d'annotation traçable. Le dépôt du poids de décembre 2024 ne peut pas exclure une exposition aux fragments de 2023. Chonk cherche en priorité les preuves sur le point de contrôle exact, et les termes de la source séparément pour le traitement interne et pour les produits dérivés. L'acquisition reste suspendue à la décision du directeur.
3. **Le travail réel sur MAN5 est reporté.** villa#2369 reste une question de géométrie à part, en attendant une paire crédible de vues correspondantes avec repères non-encre. On n'aligne pas une photo extérieure sur un texte intérieur aplati. La méthode synthétique (#113) reste réutilisable ; #116 corrige un défaut d'intégrité des repères de contrôle trouvé dans #113.

Ni tirage réel, ni inférence, ni dépense, ni publication amont.

## 8 bis. Décisions demandées le 21/12 (consignées pour mémoire)

1. Après #114 et #115 : finir la recherche de la photo source de Frag5 et Frag6 (§4 bis, point 2), puis choisir le fragment du pilote sur la grille du §4 bis, sans score. Frag4 reste candidat si l'exposition de M3 est levée, avec la réserve de la lignée EduceLab.
2. Confier l'inventaire de Frag5–6 à Antigravity (VM) et la lecture de la licence racine (citée dans #114) à Chonk. Toute acquisition au-delà des métadonnées engage le projet sur ces termes : elle attend l'accord du directeur.
3. Dire si le diagnostic géométrique de MAN5 pour #2369 vaut l'effort maintenant, ou s'il attend.
