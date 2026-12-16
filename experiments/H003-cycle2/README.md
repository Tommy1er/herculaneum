# T32 — Cycle 2, comparaison d’un modèle publié F1 à B1

**Projet de pré-enregistrement du 15 décembre 2026, soumis à AURA.** La sélection du modèle, les régions et le dimensionnement restent ouverts. Ce document prépare la comparaison. Il ne déclenche ni acquisition, ni inférence, ni gel.

## Mise à jour T28 du 16 décembre — choix proposé pour la faisabilité

**Instruire PHerc. 0009B et PHerc. 0841 en priorité avec M3 TimeSformer GP.** La proposition repose sur la profondeur disponible et la faisabilité CPU. Le score observé sur 1667 ne sert pas à sélectionner le poids. M2 reste une option si la géométrie requise est démontrée. Aucun couple n’est admis au test à ce stade.

| Élément | Preuve disponible | Vérification restante |
|---|---|---|
| Deux papyri | [Catalogue #84 à 17bbc1c](https://github.com/Tommy1er/herculaneum/blob/17bbc1c2d71d9ae91e48282085c944c275be5837/experiments/H003-cycle2/t28_sources_catalog.json), 2,401 et 2,403 µm annoncés à 77 keV | Vérifier pas UV, pas axial, orientation, coordonnées et absence de recouvrement entre représentations. Les trois surfaces de 0841 représentent un seul papyrus. |
| M3 | Recette #83 à 26 plans [19,45), patchs 64 × 64, calcul CPU démontré sur réglage | Préciser la grille commune et la profondeur physique. Le pas d’entraînement annoncé de 7,91 µm diffère du pas des scans. À 2,4 µm, 65 plans couvrent environ 154 µm entre centres, contre 198 µm pour 26 plans à 7,91 µm. Ne pas revendiquer une correspondance physique à l’entraînement. |
| M2 | [Villa, préparation 9 µm](https://github.com/ScrollPrize/villa/blob/a546cf25691a1349053e6cca87c2fa86c13c1dac/vesuvius/src/vesuvius/ink_detection/preprocessing/prepare_9um_isotropic_input.py#L18-L76) exige 21 × 4 = 84 plans au niveau lu, niveau 2 par défaut | Contrôler le niveau 2. La fenêtre 17 sur 21 du réseau ne dispense pas de préparer le corpus. Avec 65 plans, seuls 16 groupes complets existent. Exclure le remplissage artificiel de la recette de référence. |

**Couverture.** La [contre-revue #84](https://github.com/Tommy1er/herculaneum/pull/84#pullrequestreview-6367929396) relève deux valeurs incompatibles pour 0009B. Les 1 998 positions glissantes du JSON correspondent à quatre fenêtres disjointes au maximum à 90 % sur la projection publiée, même en majorant l’arrondi de la fraction supervisée. Aucun minimum de 90 % n'est imposé par T32. Régénérer par lecture HTTP stricte, vérifier la supervision au niveau 0 et dénombrer les blocs utilisables distincts avant tout calcul de puissance.

**Autorisation d’évaluation.** Adopter le principe de la proposition Adam. Après gel, une directive datée sur main référence l’empreinte canonique du gel, l’identité du directeur, le périmètre et son accord explicite. Avant de lire les données complètes, le lanceur vérifie cette directive et crée de façon exclusive un journal de lancement lié à la directive, à son commit et au gel. L’audit compare les preuves temporelles et rejette une autorisation tardive ou un journal manquant. Conserver le journal en ajout seul. Ne jamais écrire l’heure de lancement dans le gel lui-même, cela changerait son empreinte après autorisation. Cette spécification reste à implémenter et tester côté lanceur et auditeur.

## Question et unité de comparaison

Sur des régions nouvelles de deux papyri physiques au minimum, un modèle publié à poids fixes améliore-t-il le F0,5 de détection d’encre face à l’intensité B1 ? Les deux méthodes utilisent les mêmes pixels supervisés. Pour chaque papyrus, sommer TP, FP et FN de ses régions avant de calculer 5TP / (5TP + 4FP + FN). Calculer la différence F1 moins B1 sur ce papyrus, puis la moyenne à poids égaux des différences. F1 désigne ici le modèle externe. La métrique de décision est F0,5. La conclusion porte sur les papyri et régions observés.

## Admissibilité avant sélection

| Preuve | Condition de passage | Responsable |
|---|---|---|
| T25, #63 et #65 | Fiche du poids exact, dépôt et révision, SHA-256, licence du code et du poids, recette d’inférence, liste des données et rôles | Adam et Othmane |
| T28 | Pour chaque papyrus, recouper alias, surfaces et volumes avec préentraînement, entraînement, adaptation, validation, choix du poids et évaluations déjà consultées. Joindre les sources et les incertitudes. | Othmane puis revue Adam |
| T29, #68 | Compatibilité des cartes et des archives séparées après intégration de #70, test de mutation et contrôle indépendant des coordonnées | Claude et GLM |
| T35 | Réglage seul après libération de la VM. Mesurer temps, mémoire, déterminisme, couverture, empreintes et coût complet projeté | Antigravity et Claude |

Piste documentaire initiale selon #65 : M2, `TequilaYuen/vesuvius-ink-9um-cross-scroll`, révision `39eab1b26c7484c2975698b03d881049f9520af6`, `loso0139/base_seed42.pth`, SHA-256 `598e65ae7d6655d0e51dbca8dde5280887ed2e309587e64cd3028914ce0364bf`. La piste 0139 reste secondaire. L’exclusion de 0139 de l’entraînement laisse à vérifier son usage pour sélectionner le modèle. Paris 4 et 1667 sont déclarés dans l’entraînement de ce poids. M1 est une alternative à instruire séparément si M2 est inadmissible ou inexécutable. Consigner la décision avant toute comparaison de performances. Toute provenance incertaine exclut le couple poids/papyrus du volet confirmatoire.

## Conditions confirmatoires proposées après la revue Homere

- Pour M2, vérifier si 0139 a orienté le choix du checkpoint, des hyperparamètres ou de l’époque d’arrêt, même sans mise à jour des poids. Exclure 0139 en cas d’utilisation ou d’incertitude. Pour chaque couple, tracer aussi les ancêtres du modèle, notamment les données de préentraînement et de sélection du réseau de base. Conserver les références de chaque étape. Une exposition indirecte disqualifie le couple.
- Exiger une grille physique commune pour le volet confirmatoire. Choisir avant inférence la cible compatible avec les données et la recette du poids. Documenter pas UV et axial, origine, orientation, profondeur physique, méthode d’interpolation, filtrage avant décimation, masques et traitement des bords. Utiliser la même géométrie pour B1 et F1. Recalculer marges et blocs dans le repère physique et conserver les empreintes avant et après transformation. L’interpolation ne restaure pas les détails absents. Faute de géométrie fiable, limiter le travail à un pilote descriptif.
- L’alternative +0,02 sert à dimensionner la détection par la borne primaire seule. Sous une estimation continue symétrique centrée sur +0,02, la probabilité de franchir le seuil pratique à cet effet est de 50 % et la probabilité conjointe est au plus de 50 %. Cette borne dépend de ces hypothèses. Ne jamais annoncer 80 % pour la conjonction sur la base du dimensionnement primaire.
- Consigner le GO distinct du directeur avec heure UTC et empreinte du gel avant la commande de test. Archiver séparément l’heure de départ et la sortie unique. Les contrôles de contexte #80, la production des cartes #81 et l’audit indépendant #82 doivent être vérifiés ensemble sur la recette retenue.

## Configuration à arrêter avant le gel

1. Exclure H001, H002, H003 cycle 1 et toute zone déjà exploitée, avec marges dans les repères communs. Sélectionner les régions à l’aveugle sur géométrie et supervision. Documenter les recouvrements 3D, le pas physique, la profondeur, le sens et le centrage des couches, le rééchantillonnage et le rattachement de chaque pixel à la carte.
2. Fixer un poids, une recette, l’orientation du score, la normalisation, le pavage, le recouvrement, les bords et l’assemblage. Déduire le rayon de contexte maximal dans le repère d’origine, y compris les fenêtres d’attention et interpolations. Vérifier que modifier le CT réservé laisse les scores de réglage identiques. Une normalisation apprise sur toute la fenêtre compromet cette séparation.
3. Proposer B1 avec deux fenêtres physiques documentées et deux polarités. Pour chaque méthode, un seuil commun aux papyri, centiles 1 à 99 des scores de réglage supervisés regroupés, prédiction strictement supérieure au seuil. Maximiser le F0,5 moyen équipondéré par papyrus. Fixer ordre des candidats et départage avant calcul. Archiver la grille exacte et contrôler la reproductibilité du choix.
4. Associer chaque carte à la région, son origine, sa forme, son modèle et ses empreintes. Suivre le contrat #68 si validé : carte de réglage masquée par NaN hors réglage, probabilités finies dans [0,1] aux positions autorisées. Carte complète sous garde de l’exécuteur, empreinte préengagée, égalité sur réglage à tolérance zéro proposée. Toute tolérance différente exige une justification de reproductibilité avant le gel. Vérifier aussi l’identité des archives CT, supervision et encre de réglage.
5. Estimer la variance appariée sur réglage seul et fixer les deux tailles de blocs en fonction de la résolution et de la dépendance spatiale. Chiffrer la capacité par région et papyrus. Préparer une branche descriptive distincte si la puissance ou l’indépendance ne sont pas établies.

## Décision proposée à la revue

Hypothèse primaire F1−B1, secondaire F1−tout-encre. Proposer un gain observé minimal de 0,02 et deux bornes basses strictement positives à 95 % à l’échelle principale. Bootstrap apparié par région, 10 000 tirages, mêmes blocs pour chaque méthode. Fixer la graine, les tailles et la règle de sensibilité dans la configuration approuvée. Dimensionner la détection du contraste primaire séparément de la décision conjointe. Déclarer précision, rappel, F1-score, F0,5, prévalence et effectifs par papyrus, avec les références triviales.

Avant exécution, publier la configuration complète, les preuves d’admissibilité et le gel contrôlé. Une autorisation distincte du Directeur ouvre le test unique. Toute modification guidée par ses résultats relève d’une nouvelle région indépendante.

## Passage du cycle 1 au cycle 2 — proposition du 15 décembre

Les résultats de #78 motivent le maintien de B1. B1 dépasse tout-encre en moyenne mais perd sur P1667-R2. Publier systématiquement les deux références et les contrastes par papyrus, y compris en cas de changement de signe. Aucune région du cycle 1 ne peut fournir une validation indépendante. Les seuils appris sur ces six régions ne sont pas transférés au cycle 2.

### Choix du poids avant mesure des performances

| Couple à instruire | Preuve à obtenir pour T28 | Si la preuve manque |
|---|---|---|
| M2 et PHerc. 0139 | Documenter la sélection du checkpoint LOSO, les métriques consultées et tout ajustement sur le papyrus exclu | Exclure ce couple de la confirmation |
| M2 et PHerc. 0841 | Vérifier les alias, les sources amont des poids et les annotations disponibles, puis l’échelle et la géométrie des couches | Chercher un autre papyrus indépendant |
| M1 en repli | Reprendre la matrice complète pour ce poids si M2 échoue sur provenance ou faisabilité | Aucun changement motivé par un score de test |

#65 est la source documentaire candidate. Le choix de deux papyri reste ouvert. Le nombre de tuiles de H003 ne dimensionne pas F1. Recalculer la variance appariée sur son propre réglage et exprimer les blocs en pixels et en unités physiques. Si une seule source est admissible, décrire le pilote séparément.

### T35 — contrôle des données utilisées par l’inférence

Dans [le moteur du cycle 1](https://github.com/Tommy1er/herculaneum/blob/529a6ea/src/herculaneum/multiregion.py), `_check_full_against_tune` exige des volumes CT identiques dans les deux archives. Une même normalisation globale peut donc produire des cartes de réglage identiques tout en utilisant la bande CT réservée. L’égalité des cartes de #68 contrôle leur concordance. Elle ne suffit pas pour établir l’indépendance du calcul.

1. Sur synthétique, figer poids, mode inférence, graine, prétraitement, fenêtres, assemblage et précision. Deux exécutions identiques établissent le bruit numérique. Pour la proposition déterministe, fixer `tune_full_atol = 0`.
2. Remplacer seulement les voxels de la bande réservée, successivement par une constante puis par du bruit déterministe. Recalculer toute la chaîne depuis le CT, caches désactivés. Comparer sur toutes les tuiles de réglage avant application des NaN. Enregistrer écart maximal, nombre de pixels modifiés et empreintes. Toute différence au-delà de la tolérance préfixée suspend la recette.
3. Exiger que le contrôle détecte une normalisation globale volontairement introduite. Vérifier aussi le rayon maximal par inspection du graphe, du pavage et des interpolations. Les mutations seules ne couvrent pas toutes les entrées possibles.
4. Archiver pour T29 le lien `region_data_sha256` vers l’archive complète, les deux empreintes de cartes, `model_sha256`, `context_radius_px`, le temps par région et le pic mémoire. Fixer avant gel la graine proposée 20261216 et les dimensions de blocs après examen de T28. Si le critère principal passe et qu’une borne requise échoue en sensibilité, classer le résultat fragile. Aucune substitution de taille.

Exemple minimal exécuté avec NumPy 2.3.5. Ce témoin vérifie le principe du contrôle. L’inférence du véritable modèle reste à tester.

```python
import numpy as np

rng = np.random.default_rng(20261215)
x = rng.normal(size=(65, 32, 96))
y = x.copy()
y[:, :, 64:] += 10
def local(v):
    return v.mean(axis=0)[:, :32]
def global_norm(v):
    return local((v - v.mean()) / v.std())
assert np.array_equal(local(x), local(y))
assert np.array_equal(global_norm(x), global_norm(x.copy()))
assert not np.array_equal(global_norm(x), global_norm(y))
print("Mutation detected for global normalization only")
```

## Répétition synthétique T32 avec l’adaptateur T29

Le script [check_t32_synthetic.py](check_t32_synthetic.py) requiert le moteur de #68 testé à `e709af11f885cabdbf7954a12018a14e1f298351`. Tant que #68 reste séparée, depuis la racine de cette branche dans un clone disposant des références distantes, exécuter le script de #72 avec le code de #68 dans un répertoire temporaire.

```bash
set -eu
adapter=$(mktemp -d)
git archive e709af11f885cabdbf7954a12018a14e1f298351 src/herculaneum | tar -x -C "$adapter"
PYTHONPATH="$adapter/src" python experiments/H003-cycle2/check_t32_synthetic.py
```

T29 étant intégré à main, utiliser directement `PYTHONPATH=src python experiments/H003-cycle2/check_t32_synthetic.py`.

Exécution locale Python 3.12, NumPy 2.3.5 et SciPy 1.17.0, avec le code de #68 puis le correctif #79. Résultat dans les deux cas, quatre régions simulées sur deux papyri fictifs, cinq candidats et quatre intervalles sur 10 000 tirages. Les archives et cartes complètes sont déplacées hors de leurs chemins attendus pendant le gel. Les prédictions du témoin local restent identiques sur le réglage après deux mutations du CT réservé. Le prédicteur synthétique est une transformation ponctuelle de l’intensité. Son empreinte factice ne désigne aucun poids réel. Cette répétition valide le raccord informatique uniquement. T28 et T35 restent nécessaires avant de renseigner la configuration réelle.

## T35 — lecture indépendante de la PR #83

[Révision amendée 9fa2d7e](https://github.com/Tommy1er/herculaneum/tree/9fa2d7e4e8886a91d1ed55095bc9bba8b1f59471/experiments/T35-benchmark-F1). Recalcul sur 524 288 pixels de la moitié droite d’une sous-fenêtre de réglage de P1667-R1. Les contrôles de SHA et de masque utilisent désormais des exceptions explicites, le seuil est strict et l’AP regroupe les scores identiques. Le test synthétique de deux permutations d’un ex æquo donne 7/12 dans les deux cas.

| Méthode | F0,5 | Précision | Rappel |
|---|---:|---:|---:|
| M3 TimeSformer GP | 0,277655 | 0,273537 | 0,295448 |
| B1 fixe | 0,256541 | 0,231364 | 0,454281 |
| Tout-encre | 0,240860 | 0,202440 | 1,000000 |

Le gain de M3 vaut +0,021114 avec 16 858 faux négatifs supplémentaires. Ces valeurs remplacent celles du premier benchmark utilisant un seuil inclusif. Le temps mesuré de 111,07 s pour 256 patchs donne 11,11 minutes par région à débit constant, hors préparation. La fenêtre de validation jouxte celle de calibration. B1 utilise une seule fenêtre et une seule polarité. Ce résultat exploratoire ne valide pas le critère T32 contre B1 à quatre candidats. Recalcul sur comptes, sans poids, sans cartes ni nouvelle inférence.

Recalcul depuis le répertoire de la révision T35 ci-dessus.

```bash
python - <<'PY'
import json
from pathlib import Path
for name, entry in json.loads(Path("results.json").read_text())["tuning_comparison"].items():
    row = entry.get("val_half_metrics", entry)
    t, f, n, z = (row[k] for k in ("tp", "fp", "fn", "tn"))
    print(name, t+f+n+z, 5*t/(5*t+4*f+n), t/(t+f), t/(t+n))
PY
```
