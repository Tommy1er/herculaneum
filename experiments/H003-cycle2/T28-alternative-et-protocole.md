# T28 : alternative indépendante et protocole d'annotation à l'aveugle (proposition)

*Intérim Adam, par Claude, sur le mandat du 18/12 (#53, ligne Adam/Othmane : « identifier alternative réellement indépendante ou petit protocole d'annotation humaine aveugle à soumettre au directeur, sans acquisition lourde ni annotation des tuiles réservées »). Lecture de sources uniquement : aucune inférence, aucun téléchargement de poids, aucune étiquette d'encre lue, rien lancé. Décisions consignées le 19/12.*

## Décisions du 19/12

Le 19/12 à 20:35 UTC, Abdoulaye a laissé le choix à Claude sous son GO permanent : « à toi de choisir ce qui te semble pertinent et cohérent ». Choix retenus, motivés sans aucun score :

1. **Voie A retenue, en volet séparé et exploratoire.** Elle ne remplace pas 0009B, 0841 et 0500P2 et n'entre pas dans le volet confirmatoire. Première étape : instruire la chaîne photo → tracé → surface de MAN5 (voir villa#2369) puis des fragments, sans rien télécharger ni inférer avant une décision documentée.
2. **Voie B reportée.** Elle demande de vrais annotateurs humains, pas des agents. Le protocole reste écrit ci-dessous comme option. Aucune annotation n'est lancée.
3. **Version d'étiquettes du cycle 2 : `_v2`**, fixée sans regarder aucun score. C'est la version acceptée par la revue Villa de septembre 2026, avec la limite « origine indéterminée ».
4. **Verrou GO.** Les évaluations exploratoires et historiques ne passent pas toutes par le verrou. Tout futur gel confirmatoire doit porter `"go_lock": "required"` (verrou lié au chemin de scoring depuis #102). Les deux tests de #104 restent en échec attendu sur un gel non lié ; leur auteur peut les adapter à cette règle.

Ce qui ne change pas : aucun gel ni test confirmatoire sur les trois papyri tant que ScrollPrize/villa#3057 et le point n° 1 (poids M3) restent ouverts. Aucune publication externe.

**Résultat.** La question publiée en [ScrollPrize/villa#3057](https://github.com/ScrollPrize/villa/issues/3057) reste la seule voie qui lèverait l'incertitude sur les étiquettes de 0009B, 0841 et 0500P2 telles qu'elles sont. Deux voies ne dépendent pas de sa réponse :

- **A. Des surfaces à vérité terrain photographique.** Le manifeste Villa liste des échantillons photographiés. Pour eux, la documentation dit que les étiquettes viennent d'une photo infrarouge alignée puis tracée à la main. Si la chaîne photo → tracé → surface est documentée pour une surface donnée, ses étiquettes seraient indépendantes de tout modèle d'encre. Ce n'est pas encore établi, et les données ne sont pas comparables aux trois rouleaux.
- **B. Un petit contrôle humain à l'aveugle sur les trois surfaces.** Il ne prouve pas l'origine des étiquettes. Il mesure si elles se comportent comme des étiquettes humaines indépendantes sur des fenêtres non réservées.

Aucune des deux ne change d'elle-même le périmètre du cycle 2. Le choix revient au directeur.

## 1. Chaîne de poids et versions d'étiquettes : état

- **Poids M3** : inchangé depuis [T28-contamination-M3.md](T28-contamination-M3.md) §1. SHA-256 `490a98f9…a972488`, script archivé limité à Scroll 1, époque publiée choisie hors script. Le point ouvert n° 1 (données réelles d'entraînement et de sélection du poids publié) n'a pas de nouvelle source.
- **Versions d'étiquettes** : le jeu republié `20260918` part des fichiers `_v2` (champ `copy_info` du manifeste). Le catalogue T28 pointe vers les fichiers sans suffixe ou `_2um`. Le bucket 0009B contient au moins trois variantes. Leurs `.zattrs` ne portent aucune provenance ([T28-origine-etiquettes.md](T28-origine-etiquettes.md), « Versions d'étiquettes »). Aucune source lisible depuis l'environnement cloud ne documente la différence entre versions. La lecture des en-têtes et métadonnées des fichiers sur la VM, prévue au §5 de T28-contamination-M3, reste à faire. Elle ne lit pas les valeurs d'encre.

**Conséquence.** La version d'étiquettes doit être fixée avant tout gel, sans regarder de score. La proposition reste `_v2`, la version que la revue de septembre 2026 a acceptée, avec la limite « origine indéterminée ».

## 2. Voie A : surfaces à vérité terrain photographique

Sources :

- `scrollprize.org/static/data/datasets/ink-labels-README.md` (villa `a546cf2`) : « For detached fragments, labels are produced by aligning an infrared photo of the exposed writing to the surface volume and manually tracing the ink ». Le même fichier décrit `man5/` comme « Manually labeled set ».
- Le manifeste liste des photos (`photo`, et `photo-mask` pour MAN5) pour `PHercMAN5`, `PHercParis2Fr47`, `PHercParis2Fr143`, `PHercParis1Fr34`, `PHercParis1Fr39`, `PHerc1667Cr1Fr3` et `PHerc51Cr4Fr8`. Pour MAN5, il liste aussi un volume, une surface `MAN5_outer_3` et sa mise à plat.

Ce que cette voie peut apporter : une étiquette qui ne vient d'aucun modèle d'encre. Ce n'est pas acquis. Le README décrit les fragments en général. Pour chaque surface, il reste à relier une photo précisément identifiée, son tracé manuel, la transformation vers la surface, la supervision et la version de l'archive. Tant que cette chaîne n'est pas documentée, le circuit M3 → étiquettes → score de M3 n'est pas exclu.

Ce qu'elle ne règle pas (à vérifier avant toute proposition de test) :

1. Le manifeste ne liste pas d'étiquettes d'encre pour ces fragments, seulement les photos. Il faut trouver le jeu d'étiquettes alignées correspondant ou le produire, ce qui demande un alignement manuel.
2. Rien n'établit que M3 n'a jamais vu ces fragments. Le script archivé n'en charge aucun, mais la provenance du poids publié reste ouverte (point n° 1). Le libellé `pretraining_all` du script n'est relié à aucun chargement, ce qui ne prouve rien dans un sens ou dans l'autre.
3. Un fragment détaché n'est pas un rouleau enroulé : surface exposée, géométrie et contexte CT différents. Un résultat sur fragment ne vaut pas pour 0009B, 0841 ou 0500P2.

Usage proposé : volet séparé, présenté comme tel, jamais en remplacement silencieux des trois surfaces. Cela respecterait la consigne du 18/12 de ne pas réduire artificiellement la portée.

### Constat du 19/12 sur la lignée ResNet3D (inférence)

Dans villa `a546cf2`, le script `deprecated/ink-detection/train_resnet3d_3d_decoder.py` entraîne un ResNet-152 à décodeur 3D (`exp_name = 'pretraining_all_3d_decoder_v2'`, points de contrôle `r152_3ddec_v2_…`). Sa liste `TRAIN_FRAGMENT_IDS` contient les deux surfaces de 0841 (`auto_grown_20260220174252405`, `auto_grown_20260220144552896`), celle de 0009B (`auto_grown_20250919055754487_inp_hr`), `500p2a` et `Man5outer`.

Le manifeste désigne comme inférence de ces segments un ResNet3D-152 à décodeur 3D (`20260417190342-new_canon_autoresearch_recipe`), exécuté juste avant la revue de septembre ([T28-origine-etiquettes.md](T28-origine-etiquettes.md)). Si c'est bien cette lignée qui a fourni la « independent ink prediction », la revue a comparé les étiquettes à un modèle entraîné sur elles. Le tableau rappel/Dice mesurerait alors un ajustement, pas une indépendance. Ni le script (déprécié) ni le manifeste ne prouvent ce lien : c'est une inférence, qui renforce la classe « origine indéterminée » sans la changer.

Conséquence pour la voie A : MAN5 figure dans cette lignée ResNet3D, et aussi dans les configurations DINO de Villa (`dinovol/dinovol_2/configs/pretrain_8_9um.json`, `finetune_ink_emb.json`, [pretrain_jem_3d.json](https://github.com/ScrollPrize/villa/blob/74bf58504080f6271119710e64cfafa89ef312b3/dinovol/dinovol_2/configs/pretrain_jem_3d.json)). Tout comparateur de ces lignées demande donc une vérification propre ; cela ne dit rien de M3. Ses étiquettes sont décrites comme manuelles (« Manually labeled set »). Le volume de MAN5 est daté du 11/03/2026 (`20260311104824`), après la dernière mise à jour du dépôt de poids M3 (17/12/2024, [T28-contamination-M3.md](T28-contamination-M3.md) §1). C'est un indice que le poids publié n'a pas vu ce scan précis. Cela n'exclut pas une acquisition plus ancienne du même objet.

**MAN5_outer_3 : géométrie non résolue (ScrollPrize/villa#2369, ouverte).** Le segment, sa grille TIFXYZ et `front_inklabels` mesurent 24 120 × 29 900. Les trois masques préfixés `MAN5_outer_3_*` et les `registered_flat` mesurent 24 061 × 29 841. Les 59 pixels d'écart ne donnent pas l'origine. Le placement à (30, 30) est une hypothèse, avec un optimum d'accord très plat (IoU ≥ 0,48 sur environ ±16 px au niveau 0). Les deux fichiers d'encre diffèrent aussi par leur contenu, et l'issue demande lequel est canonique. Le refus de formes incompatibles relève déjà de [villa#2851](https://github.com/ScrollPrize/villa/pull/2851) ; on ne le duplique pas, et on n'adopte pas `front_inklabels` pour sa seule taille.

**Constat du 21/12 (T37, #111) :** la seule photo publiée de MAN5 montre le rouleau carbonisé entier sur un plateau à mires de photogrammétrie, sans écriture visible. Ses étiquettes manuelles ne peuvent pas en dériver. La voie A passe donc aux fragments EduceLab (Frag4 d'abord).

**Statut de MAN5 :** diagnostic géométrique seulement, pas benchmark. Sans correspondance traçable photo → tracé → surface, MAN5 reste un diagnostic de recalage, hors benchmark de performance. Livrable utile à #2369 si les sources existent : estimer le recalage à partir de repères photo/CT indépendants des classes, le vérifier sur des repères distincts répartis dans l'espace, rapporter l'erreur médiane, le p95 et une carte des résidus en pixels et en µm, puis figer la transformation avant toute prédiction. Les fragments de Paris 1 et Paris 2 ont été scannés plus tôt ; leur exclusion de la lignée M3 n'est pas établie.

## 3. Voie B : protocole d'annotation humaine à l'aveugle (projet)

Le protocole est petit, sans acquisition et sans annotation des tuiles réservées.

**Question posée.** Sur des fenêtres non réservées, les étiquettes `_v2` s'accordent-elles avec des annotations humaines faites sans voir aucune prédiction, au même niveau que deux humains entre eux ?

**Matériel.**

- Les trois surfaces du cycle 2 et leurs rendus de couches CT. Les fichiers `preds/`, les étiquettes et les masques de supervision ne sont jamais montrés aux annotateurs.
- Fenêtres : par exemple 4 par surface, de 512 × 512 pixels au niveau 0. Elles sont tirées avec une graine publiée parmi les positions situées hors de la bande réservée et hors de toute fenêtre de réglage déjà utilisée pour un choix.
- La bande réservée du futur gel est fixée **avant** le tirage. Les coordonnées et leur empreinte sont commitées sur `main` avant la première annotation.

**Annotateurs.** Deux personnes, chacune seule. Elles ne voient ni les étiquettes publiées, ni une prédiction, ni le travail de l'autre. Les fenêtres leur sont présentées dans un ordre aléatoire distinct. Une classe « incertain » est permise. Qui annote est une décision du directeur. Aucun recrutement payé.

**Garde contre les fuites.**

1. Aucune inférence de M3, ni d'aucun autre modèle, sur ces fenêtres avant la clôture des annotations.
2. Chaque annotation est commitée avec son empreinte avant tout calcul de comparaison.
3. Aucune comparaison avec une prédiction de modèle dans ce protocole.

**Mesures fixées d'avance.**

- Support commun des trois Dice : l'intersection du masque de supervision `_v2` (jamais montré aux annotateurs) et des pixels que les deux annotateurs ont marqués comme certains. Hors masque, un zéro d'étiquette ne signifie pas absence d'encre (`src/herculaneum/holdout.py`, l. 694–696). Une fenêtre dont ce support tombe sous un minimum fixé d'avance est exclue et remplacée par la suivante du tirage.
- Dice entre les deux annotateurs (H–H) sur ce support.
- Dice de chaque annotateur avec les étiquettes `_v2` (H–E), sur le même support.
- L'écart Δ = H–H moyen − H–E moyen, par surface. L'intervalle est calculé par bootstrap par fenêtre.

**Lecture, à faire valider par le directeur avant toute annotation.** Elle reprend son tableau du 18/12 :

| Observation | Lecture proposée |
|---|---|
| H–E comparable à H–H (Δ sous un seuil fixé d'avance) | Les étiquettes se comportent comme des étiquettes humaines sur ces fenêtres. Ligne « assistées puis validées : analyser la validation », pas « indépendantes ». |
| H–E nettement sous H–H | Désaccord à expliquer, origine indéterminée. Omissions, décalage ou convention de tracé produisent le même effet qu'une origine modèle : le protocole n'identifie aucune filiation avec M3. Maintien en exploratoire par précaution. |
| H–H lui-même faible | Le CT seul ne permet pas d'annoter ces surfaces. Le protocole ne tranche pas. On reste en « origine indéterminée ». |

Les seuils et le nombre de fenêtres sont des propositions à fixer par le directeur. Repère publié, à conditions différentes : deux annotations indépendantes d'une spire de PHerc. 0139 s'accordent à Dice 0,9479 (manifeste, note de publication). Ce chiffre ne sert pas de seuil.

**Limites.**

- Le protocole ne dit rien de l'origine réelle des étiquettes, ni de la provenance du poids M3 (point n° 1).
- Annoter à partir du même CT que celui que voit le modèle mesure une visibilité humaine, pas une vérité terrain.
- Le style d'annotation compte. Pour 0841 `20260221022814`, la revue Villa décrit des lettres « aggressively completed », ce qui abaisse mécaniquement H–E.
- Les fenêtres sont peu nombreuses : la conclusion vaut pour ces fenêtres, pas pour toute la surface.

## 4. Décisions demandées au directeur

1. Voie A, voie B, les deux, ou attendre la réponse à #3057.
2. Pour B : qui annote, combien de fenêtres et quels seuils de lecture, fixés avant le tirage.
3. La version d'étiquettes du cycle 2 (`_v2` proposée), fixée sans score.

Ces décisions sont prises le 19/12 (voir « Décisions du 19/12 »). Rien n'est lancé. Aucun gel ni test confirmatoire n'en dépend tant que #3057 et le point n° 1 restent ouverts.
