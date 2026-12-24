# T37 — Frag4 : mesure du recalage photo → CT

*Claude, 24/12. Images lues hors du dépôt, avec l'accord d'Abdoulaye du 24/12. Aucune étiquette d'encre lue, aucune prédiction, 0 €. À relire par un non-auteur.*

**Résultat.** Le recalage de la photo sur le CT est mesurable, et l'écart typique est de **12 px, soit environ 38 µm nominaux** (90 % des fenêtres mesurées sous 20 px, 65 µm). C'est à peu près deux pixels de la photo d'origine. Cette mesure ne couvre que 82 fenêtres sur 144 (57 %) : ailleurs, la méthode ne conclut pas.

**Frag4 reste non admis pour un score.** L'exposition de M3 est toujours inconnue et la lignée EduceLab n'est pas indépendante.

Le [protocole](../frag4_registration_protocol.md) a été enregistré dans Git avant la mesure photo → CT. Les µm sont nominaux (3,24 µm par pixel), pas une échelle locale mesurée.

## 1. Photo alignée → CT

| Mesure | Médiane | 90e centile |
|---|---:|---:|
| Écart photo ↔ CT, 82 fenêtres acceptées | 11,8 px (38 µm) | 20,2 px (65 µm) |
| Même mesure, recherche doublée à ±200 px (77 fenêtres) | 12,4 px (40 µm) | 21,6 px (70 µm) |
| Erreur de la méthode sur une déformation connue (69 fenêtres) | 1,8 px (6 µm) | 6,7 px (22 µm) |
| Désaccord entre échelles fines et larges | 4,2 px (13 µm) | 32,6 px (106 µm) |
| Fenêtres volontairement mal appariées | 87,4 px | 120,9 px |

- La règle fixée d'avance est remplie : au moins 50 % de fenêtres acceptées (57 %) et une erreur de contrôle d'au plus 8 px (1,8 px). La première condition passe de peu.
- Sur des paires fausses gardées à part, la méthode accepte à tort dans 1,2 % des cas.
- Aucune fenêtre mesurée ne contient une des 47 ancres du recalage.

**L'écart a une direction dominante.** Le décalage médian est de −10,9 px en horizontal et −0,8 px en vertical : la photo est placée trop à droite d'environ 35 µm. Une fois ce décalage retiré, il reste 7,4 px en médiane (24 µm).

**Ne pas corriger ce décalage maintenant.** Une analyse faite après coup montre qu'il varie de −7 à −13 px selon la taille des fibres prises en compte. Un éclairage oblique, qui ombre un côté des fibres sur la photo, pourrait en produire une partie. La mesure ne sépare pas cet effet d'une vraie erreur de recalage.

## 2. Photo brute → photo intégrée au PSD

*Cette étape avait été explorée avant le protocole ; elle est descriptive.*

- **Le `.tif` est bien la source** : les 1 077 blocs comparés se retrouvent, avec une corrélation médiane de 0,97. Ce lien n'était qu'une déduction.
- La photo a été tournée de 177,4° et agrandie **6,10 fois**. Un pixel de photo couvre donc environ 20 µm, et les bords d'encre ne sont pas plus fins que cela.
- **Ce passage n'est pas une simple similitude**, contrairement à ce que supposait le dossier du 22/12. Les restes ci-dessous sont mesurés sur des blocs non utilisés pour l'ajustement :

| Modèle ajusté | Médiane | 90e centile |
|---|---:|---:|
| Similitude | 15,9 px (52 µm) | 30,6 px (99 µm) |
| Affine | 11,4 px (37 µm) | 22,4 px (73 µm) |
| Quadratique | 6,3 px (20 µm) | 13,5 px (44 µm) |
| Cubique | 4,1 px (13 µm) | 9,0 px (29 µm) |

Une déformation douce a donc été appliquée avant le PSD, ou deux prises de vue diffèrent. Son origine n'est enregistrée nulle part. Elle n'affecte pas la mesure du §1, qui part de la photo déjà alignée.

## 3. Ce que cela change pour le projet

- Une évaluation sur Frag4 devrait traiter l'encre à moins d'environ 20 px (65 µm) d'un bord comme incertaine. C'est une proposition : la tolérance doit être fixée avant tout score.
- Le module #113 seul ne peut pas relier la photo brute au CT : il s'arrête à l'affine, déjà insuffisante sur le premier passage.

## 4. Limites

- Une fenêtre fait 768 px (2,5 mm). Un défaut plus local est moyenné et reste invisible.
- Les 62 fenêtres refusées ne sont pas bien recalées pour autant : on ne sait pas. L'écart pourrait y être plus grand.
- L'encre visible ajoute sur la photo des bords absents du CT.
- Le contrôle positif teste un déplacement ajouté à la photo ; il ne détecte pas un biais commun dû à l'éclairage.
- Le descripteur a été choisi sur 14 à 16 fenêtres centrées sur des ancres. Elles sont exclues de la mesure, mais proviennent du même fragment.

## 5. Reproduire

```bash
python experiments/T37-benchmark-photo/frag4_registration.py --private-dir DOSSIER_PRIVE \
    --pins ANCRES.npz --out-json experiments/T37-benchmark-photo/results/frag4_registration.json
```

Environ 30 s. Le dossier privé, hors du dépôt, contient `raw.tif`, `align.psd` et `tex.tif` (empreintes dans le JSON). Le fichier des ancres vient de `frag4_alignment_provenance.py --private-npz`. L'analyse par taille de fibres est dans `frag4_registration_posthoc.py`, avec les mêmes options. Ni image, ni position, ni valeur par fenêtre n'est publiée, à cause de la licence EduceLab.
