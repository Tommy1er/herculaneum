# T37 — Frag4 : traçabilité de la photo IR brute jusqu'au CT

*Claude, 22/12, mandat #53 (commentaire 7945828972). Métadonnées seulement : aucun pixel d'image ni d'étiquette analysé, aucune inférence, 0 €. Relu par GLM le 24/12 (favorable). Les sections 1 à 7 décrivent l'état au 22/12 ; la précision a été mesurée ensuite : [mesure du 24/12](T37-frag4-recalage.md).*

**Résultat.** Le dossier disait que Frag4 n'avait « ni transformation ni repères enregistrés ». C'est faux. Le fichier `PHercParis1Fr39_54keV_alignment.psd` contient la déformation appliquée à la photo : un « Puppet Warp » de Photoshop, avec ses 47 points d'ancrage et son maillage complet (2 016 sommets, 3 656 triangles). L'inventaire #114 n'avait lu que les 26 premiers octets de ce fichier.

Le verdict ne change pas : **Frag4 n'est pas admis pour un score.** La précision du recalage n'est pas mesurée, et l'exposition de M3 reste inconnue.

## 1. La chaîne, maillon par maillon

| Passage | Ce qui est établi | Ce qui manque |
|---|---|---|
| Photo brute (3 072 × 2 056) → photo intégrée au PSD (`photo.psb`, 6 005 × 10 027) | La photo intégrée existe, avant déformation. | **Passage non enregistré** : rotation, agrandissement et recadrage sont inconnus. Aucun nom de fichier ne relie les deux ; que le `.tif` de `working/reference/` soit bien la source est une déduction. |
| Photo intégrée → photo alignée (6 064 × 9 791) | **Enregistré en entier** : placement identité, puis Puppet Warp à 47 ancres. | L'identité entre ce calque et `…_ir.png` n'est pas vérifiée (il faut les pixels). |
| Photo alignée → tracé d'encre | L'article décrit un tracé manuel sur la photo alignée (outil Quick Selection, sous le contrôle d'un papyrologue). Les dates concordent. | Aucun fichier ne le prouve pour Frag4. |
| Grille alignée → CT | Le PSD a été créé depuis la texture CT `…_54keV.tif` : sa date de création est celle du fichier, à la seconde près (26/02/2023 18:02:09 UTC). Les deux cartes `.ppm`, qui relient chaque pixel de la grille au volume, ont les mêmes dimensions. | **Précision non mesurée.** Le contenu des deux `.ppm` n'est pas comparé. |

L'article EduceLab-Scrolls (arXiv 2304.02084, annexe « Label alignment ») décrit la même méthode sur un autre fragment (P.Herc.Paris. 2 fr. 47) et dit l'appliquer à tous : la texture CT est l'image fixe, la photo est déformée par Puppet Warp sur des points communs choisis à la main. Il précise que cette méthode « introduces human error », sans la chiffrer.

## 2. Ce que fait la déformation

En pixels de la grille alignée. Les µm sont nominaux (3,24 µm par pixel), pas une échelle locale mesurée.

| Mesure sur les 2 016 sommets | Médiane | p95 | Maximum |
|---|---:|---:|---:|
| Déplacement total | 62,1 px (201 µm) | 94,6 px (307 µm) | 103,1 px (334 µm) |
| Reste après la meilleure similitude | 5,5 px (18 µm) | 13,9 px (45 µm) | 42,7 px (138 µm) |
| Reste après la meilleure transformation affine | 5,5 px (18 µm) | 13,8 px (45 µm) | 42,9 px (139 µm) |

- La meilleure similitude a une échelle de 0,993 et une rotation de −0,42°. Les surfaces locales varient de 0,885 à 1,095, sans repli.
- Le maximum affine dépasse légèrement celui de la similitude : les moindres carrés réduisent la somme des carrés, pas le maximum.
- Ces chiffres couvrent tout le rectangle de la photo, y compris hors du papyrus.
- **Ce sont des amplitudes de correction, pas des erreurs de recalage.**

Deux contrôles confirment que le maillage décodé est bien celui appliqué : sa boîte englobante redonne celle du calque à 0,41 px près (arrondi entier), et les 47 ancres tombent sur leurs sommets à 0,000 px près.

**Résolution réelle de la photo.** Une borne existe sous trois hypothèses non vérifiées : le `.tif` est la source, le passage est une similitude, et la photo remplit tout le rectangle intégré, sans marge ajoutée. L'agrandissement vaut alors au moins 3,16, quels que soient la rotation et le recadrage (rapport des diagonales : 11 688 / 3 697). Un pixel de photo couvrirait au moins 3,16 pixels CT, soit environ 10,2 µm nominaux, et les bords d'encre ne seraient pas plus fins que cela. *Mesuré le 24/12 : l'agrandissement est de 6,10, et le passage n'est pas une simple similitude.*

## 3. Conséquences pour le contrôle du recalage (#113, #116)

1. **Les 47 ancres ne peuvent pas servir de contrôle** : la photo a été ajustée dessus. Les repères de contrôle doivent en être éloignés, avec une distance minimale fixée d'avance.
2. **Ne pas recaler la photo brute sur le CT avec le module #113 seul.** Il s'arrête à l'affine, et l'affine laisse déjà 45 µm au p95 par rapport à la déformation d'origine.
3. **Deux mesures séparées suffisent :**
   - photo brute → `photo.psb` : même modalité, une similitude devrait suffire (*démenti le 24/12 : il reste 16 px en médiane*) ;
   - photo alignée → texture CT, sur la même grille : des repères hors encre et hors ancres, où l'on attend l'identité. Leurs résidus donnent la précision cherchée.
4. Ces deux mesures lisent des pixels. Elles dépassent les métadonnées et **attendent l'accord du directeur**.

## 4. Droits

Source : `dl.ash2txt.org/LICENSE.txt`, relue le 22/12, inchangée depuis #114 (SHA-256 `9dc08a92…`). Lecture technique, à confirmer par Chonk.

| Usage | Ce que dit le texte |
|---|---|
| Traitement interne | Aucune clause ne l'interdit. Les termes s'appliquent par l'inscription au téléchargement, et chaque membre d'une équipe doit les accepter individuellement. |
| Redistribution | Interdite sans accord écrit. Les coordonnées des ancres et du maillage viennent du jeu de données : elles ne sont **pas** publiées ici, seulement des agrégats et une empreinte. |
| Images d'étiquettes, texte révélé et code associé | Publication interdite hors du Discord officiel sans accord écrit. |
| Chiffres agrégés (scores, résidus) | Non mentionnés. À trancher avant toute publication externe. |
| Citation | Parsons et al. (2023), arXiv 2304.02084, obligatoire pour toute publication. |

## 5. Exposition de M3

**Toujours non établie.** Rien de nouveau ne relie le poids publié (`490a98f9…`) à ses données d'entraînement.

- La carte du modèle n'a pas de section remplie sur ces données. L'adresse `YoussefMoNader/timesformer_GP_scroll1`, citée dans la carte, redirige vers le même dépôt : ce n'est pas une seconde source.
- Le script archivé `train_timesformer_og.py` ne liste aucun fragment (déjà établi dans `T28-contamination-M3.md`), mais le lien entre ce script et le poids reste à prouver.
- Côté ResNet3D (pas M3), l'historique du fork villa est lisible par l'API : la branche `'frag4'` existe dès l'ajout du script (`94602c9`, 22/04/2026), et `frag4` était déjà absent de la liste d'entraînement. C'est donc une trace de prise en charge, pas une preuve d'entraînement.

Seul l'auteur du poids peut trancher. Le mandat exclut un nouveau contact externe.

## 6. Admissibilité de Frag4 au 22/12

| Critère | État |
|---|---|
| Photo source | Identifiée, lien avec la photo intégrée déduit |
| Transformation photo → grille CT | **Enregistrée**, sauf le premier passage |
| Précision du recalage | Non mesurée |
| Tracé fait sur la photo | Selon l'article et les dates |
| Droits | Usage interne possible, publication restreinte |
| Indépendance vis-à-vis d'EduceLab | Non |
| Indépendance vis-à-vis de M3 | Non établie |

## 7. Reproduire

```bash
python experiments/T37-benchmark-photo/frag4_alignment_provenance.py \
    --out-json experiments/T37-benchmark-photo/results/frag4_alignment_provenance.json
```

Environ 20 s. Le script lit 118 346 octets du PSD (sur 207 Mo) : en-têtes, XMP et fiches de calques. Il ne demande ni données de canaux, ni vignettes, ni cache du filtre ; un test sur PSD synthétique le vérifie pour les canaux et les vignettes. `--private-npz` écrit les ancres et le maillage, et refuse un chemin situé dans ce dépôt public.

Le JSON porte le commit Git exact de l'exécution, sur un arbre propre.

**Écart à signaler :** pendant l'exploration, avant ce script, des lectures à fenêtre fixe (300 à 600 octets) ont débordé sur le début des vignettes et du cache du filtre. La première version du script lisait aussi une cinquantaine d'octets après l'en-tête des deux `.ppm` (coordonnées, pas des images) ; elle s'arrête maintenant au terminateur. Ces octets n'ont été ni décodés en image ni conservés dans le dépôt.
