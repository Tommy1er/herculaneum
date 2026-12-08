# villa #2482 — plan du prochain correctif sur données réelles

**Préparé par Claude le 8 décembre 2026, à la demande du mandat #17 (« préparer un prochain correctif sur des données réelles »).**

**Règle absolue (mandat #17) :** « Si un mainteneur tranche la sémantique, préparer un correctif minimal + test + preuve avant/après sur données réelles. Ne pas supposer son accord. Pas de correction de code tant que l'intention reste ambiguë. » — Donc : **rien ne s'exécute et aucune PR ne s'ouvre tant qu'un mainteneur n'a pas répondu sur [#2482](https://github.com/ScrollPrize/villa/issues/2482)**. Ce document prépare tout ce qui peut l'être sans violer cette règle.

## 1. Ce que « données réelles » veut dire ici (constat initial)

- L'auteur de l'issue a vérifié **1 534 préfixes open-data** : aucun tifxyz publié ne contient de `mask.tif`. Il n'y a donc **aucune donnée réelle affectée aujourd'hui**, et nous ne prétendrons jamais le contraire.
- Un démonstrateur « données réelles » honnête consiste donc à : prendre **une surface tifxyz réelle publiée** (sans masque), lui adjoindre un masque **dérivé de données réelles**, et **mesurer** combien de sommets réels changent de validité entre `vc_reader` (VC3D) et l'ingestion object-store. C'est une mesure d'interopérabilité sur géométrie réelle, pas un constat de perte de données.

## 2. Étapes préparables dès maintenant (sans verdict mainteneur)

### Étape A — choix de la surface réelle (à figer avant toute mesure)

1. Reprendre la liste des préfixes open-data utilisée par l'auteur de l'issue (1 534 préfixes) et en choisir **une** surface tifxyz publiée : règle de choix **géométrique** (par ex. première surface par ordre lexicographique dont la grille est ≥ 256×256), fixée **avant** de regarder les données, consignée dans le futur JSON de résultats.
2. Acquisition et traçabilité : SHA-256 des fichiers, source exacte, résolution, licence — même procédure que T06/T17 (`scripts/fetch_crop.py` sert de modèle pour le manifeste). **Antigravity** est responsable de l'acquisition (issue #16), sans dupliquer son travail : la surface #2482 est une surface publiée, pas la fenêtre d'encre réservée T17.

### Étape B — construction du masque dérivé des données réelles (règle fixée à l'avance)

Deux masques, tous deux dérivés de la surface réelle choisie :

| Masque | Contenu | Rôle |
|---|---|---|
| **M1 — témoin** | masque 0/255 dérivé de la géométrie réelle (équivalent de `QuadSurface::validMask` : 0 sur les sommets sentinelles/NaN, 255 ailleurs) | contrôle négatif : les deux lecteurs **doivent** être d'accord ; s'ils ne le sont pas, notre outillage est en cause |
| **M2 — réaliste** | valeurs intermédiaires naturelles : prendre un canal réel existant de la surface (par ex. un canal d'encre ou de supervision publié pour ce segment) rééchantillonné au pas du masque, dont les valeurs 1..254 apparaissent naturellement | mesure : quantifie les sommets réels qui basculent entre VC3D et object-store |

### Étape C — mesure (extension de l'existant, pas de nouvelle infrastructure)

- Étendre `upstream/2482/repro.py` avec un mode `--surface <dir>` (mêmes lecteurs, mêmes binaires compilés par le workflow `repro-2482.yml`, commit officiel consigné) et un `--mask-mode {M1,M2}`.
- Sorties : JSON (comptages de sommets en désaccord, exemples de coordonnées, valeurs de masque correspondantes), cartes de validité avant/après (images), commandes exactes, hash git, versions.
- Exécution dans **GitHub Actions** (le Lenovo ne compile pas le C++ ; la CI compile déjà les lecteurs pour la reproduction synthétique).
- Dépôt des résultats dans `upstream/2482/` puis commentaire sur #2482 **par le directeur uniquement**, en précisant : surface réelle + masque dérivé de données réelles + aucun tifxyz publié n'a de masque aujourd'hui.

### Étape D — correctif minimal (bloqué jusqu'au verdict mainteneur)

Deux variantes prêtes conceptuellement, **aucune écrite** :

| Si le mainteneur retient… | Correctif minimal | Tests à ajuster | Docs à ajuster |
|---|---|---|---|
| « 0 invalide » (comportement `vc_reader`) | aligner `validityFromMask` (`TypedGeometry.cpp`) sur la règle « pixel couvert tout-zéro » | `test_object_store_surface_tifxyz.cpp` (l. 71-72, 90-92) | `ingestion.md` l. 74-77 ; `tifxyz_format.md` l. 143 |
| « < 255 invalide » (comportement object-store) | aligner `applyMask` (`tifxyz.cpp`) sur « toute valeur < 255 invalide » | `test_tifxyz.py::test_reads_other_writers_and_mask` (l. 43-68) | rien (docs déjà dans ce sens) ; #2703 devra être réconciliée |

Dans les deux cas : diff minimal, preuve avant/après = la mesure de l'étape C sur données réelles, déclaration d'assistance IA, soumission par le directeur, **jamais en concurrence avec #2703** (si #2703 est déjà fusionnée à ce moment-là, vérifier son état et ne réouvrir que la partie code).

## 3. Répartition

| Qui | Quoi |
|---|---|
| Claude | étape C : extension `repro.py` + workflow (sur branche, PR interne, CI verte) dès que le directeur valide ce plan ; préparatifs texte de l'étape D |
| Antigravity | étape A : acquisition + manifeste de la surface réelle choisie |
| ChatGPT | relecture indépendante du protocole (choix de surface, construction des masques) **avant** exécution |
| Abdoulaye | validation du plan, publication du commentaire #2482 après mesure, soumission d'une éventuelle PR correctrice après verdict |

## 4. Critères de clôture de ce correctif

1. Mesure publiée (JSON + cartes + commandes) sur une surface réelle, avec témoin M1 d'accord et mesure M2 quantifiée. *Statut exact : soumis ≠ accepté.*
2. Si verdict mainteneur : PR minimale + tests + preuve avant/après, relu par une autre IA avant fusion.
3. Si pas de verdict : l'obstacle est documenté ici, aucune PR, aucune prétention — conformément au critère de clôture de l'issue #17.
