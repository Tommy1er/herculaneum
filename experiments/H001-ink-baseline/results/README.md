# H001 — résultats sur données réelles (2026-11-26)

## En une phrase

Sur un extrait réel de PHerc. Paris 4, un simple seuil sur la luminosité moyenne des couches (B1) fait **à peine mieux** que de déclarer « encre » partout (F0.5 = 0,234 contre 0,212), et le contraste local (C1) **n'apporte rien**. C'est le résultat négatif attendu pour une encre au carbone : les méthodes classiques ne suffisent pas, ce qui justifie l'apprentissage automatique.

## Données (T06)

| Élément | Valeur |
|---------|--------|
| Rouleau / segment | PHerc. Paris 4, `w00_20231016151002` ([tutoriel officiel](https://scrollprize.org/tutorial5)) |
| Source | `hf://buckets/scrollprize/datasets/ink/phercparis4/w00_20231016151002` (zarr, niveau 0) |
| Fenêtre | lignes 3 584–5 632, colonnes 24 192–27 264, les 65 couches (2 048 × 3 072 pixels) |
| Règle de choix | première fenêtre alignée sur les blocs de 128 px, en ordre ligne par ligne, avec une couverture maximale du masque de supervision (100 %). **Les étiquettes d'encre n'ont pas servi.** Une première recherche qui filtrait sur la proportion d'encre a été écartée pour cette raison. |
| Étiquettes | stockées sur la couche 32 seulement (vérifié par le script) ; 255 = encre, 0 = pas d'encre, utilisable seulement où la supervision vaut 255 |
| Provenance | annotations issues du travail de lecture de ce rouleau ; aucun masque de validation séparé n'est fourni |
| Détails, sommes SHA-256 | [`data-manifest.json`](data-manifest.json) |

Récupérer la même fenêtre (≈ 300 Mo, fonctionne sur le Lenovo) :

```
python scripts/fetch_crop.py --y0 3584 --x0 24192 --height 2048 --width 3072 --out data/phercparis4_w00_y3584_x24192.npz
```

## Contrôle de superposition (réglage uniquement)

[`alignment_tune.png`](alignment_tune.png), [`alignment_tune_zoom.png`](alignment_tune_zoom.png).
Les étiquettes sont de **grands contours lisses** (zones de lettres, pas des traits), et l'encre est invisible à l'œil dans le scanner. Le contrôle visuel **ne peut donc pas confirmer** l'alignement ; il exclut seulement un décalage grossier. Les étiquettes et le volume partagent la même grille zarr, sans transformation.

## Découpage et gel

- `spatial_split` : tuiles de 128 px, bande de test à droite (25 % des colonnes), marge de 32 px de chaque côté de la frontière (rayon maximal de C1 : 3 × 8 = 24 px).
- Réglage : 272 tuiles, prévalence de l'encre 21,6 %. Test : 80 tuiles, 1 310 720 pixels, prévalence 17,746 %.
- 40 configurations candidates listées dans l'ordre (5 fenêtres de couches × 2 polarités pour B1 ; × 3 tailles de filtre pour C1), seuil choisi parmi les centiles 1 à 99 des scores de réglage, critère F0.5 sur le réglage.
- Configurations gelées dans [`frozen.json`](frozen.json), **commit `ac373c4`, avant tout score de test**. Le test a été évalué une seule fois ensuite.

## Scores sur le test

| Méthode | Configuration retenue | Précision | Rappel | F1 | F0.5 |
|---------|-----------------------|----------:|-------:|---:|-----:|
| B0 tout « pas encre » | — | 0 | 0 | 0 | 0 |
| B0 tout « encre » | — | 0,177 | 1,000 | 0,301 | 0,212 |
| **B1** seuil global | couches 24–40, encre plus sombre | **0,198** | 0,842 | 0,321 | **0,234** |
| C1 contraste local | couches 30–34, σ = 8, encre plus claire | 0,178 | 0,992 | 0,302 | 0,213 |

Effectifs complets (VP, FP, FN, VN) : [`scores.json`](scores.json). B0 « pas encre » n'a aucune prédiction positive : sa précision vaut 0 par convention (dénominateur nul).

## Lecture

- B1 marque 75,46 % des pixels comme encre (989 084 / 1 310 720) ; 84,22 % est son rappel, pas sa proportion de pixels prédits positifs. Sa précision dépasse la prévalence de 2,06 points, donc il contient un **faible** signal (encre légèrement plus sombre en moyenne sur les couches 24–40).
- C1 déclare 99,03 % des pixels « encre » (1 297 963 / 1 310 720) : aucun signal utile démontré.
- Ces chiffres décrivent **cette bande de ce fragment** ; ils ne se généralisent pas.
- Le critère F0.5 avec des seuils au centile pousse vers « presque tout encre » quand la méthode est faible. C'est un constat sur le protocole, pas une raison de modifier ce résultat : toute variante doit être évaluée sur une **nouvelle** région réservée.

## Reproduire

```
cd experiments/H001-ink-baseline
python run_h001.py freeze   --data ../../data/phercparis4_w00_y3584_x24192.npz --out results/frozen.json
python run_h001.py evaluate --data ../../data/phercparis4_w00_y3584_x24192.npz --frozen results/frozen.json --out results/scores.json
```

Environnement : Linux, Python 3.12, numpy/scipy selon `frozen.json`.

## Incidence du bug de sélection signalé par Codex (correctif du 27 novembre)

Codex a repéré un défaut dans `run_h001.py` : lors du gel, le meilleur candidat d'une famille était remplacé si le F0.5 **pleine précision** du candidat courant dépassait le F0.5 **arrondi** (6 décimales) du meilleur en place. Quand l'arrondi jouait contre le meilleur en place, un candidat ultérieur strictement moins bon pouvait donc le remplacer — possible dès que deux candidats d'une même famille sont distants de moins de 5·10⁻⁷ en pleine précision.

**Correctif :** la sélection compare désormais des valeurs pleine précision (`select_best_per_method`, `run_h001.py`) ; l'arrondi ne sert qu'à l'affichage. Tests de non-régression : `tests/test_h001_selection.py`.

**Incidence sur les chiffres publiés ici : nulle.** Un remplacement erroné exige deux candidats d'une même famille dont les valeurs arrondies sont égales ou adjacentes au 6ᵉ décimal. Relecture de `frozen.json` avec `python analyze_selection_bug.py` (script à la racine de ce dossier), vérifiée en test par `test_replayed_published_selection_is_the_rounded_argmax` (`tests/test_h001_selection.py`) :

- **B1** : aucune paire à risque ; écart minimal entre candidats 2,9·10⁻⁵ (ordres 5 et 3). Le maximum (ordre 5, 0,258201) est unique.
- **C1** : une seule paire ambiguë (ordres 11 et 33, arrondis tous deux 0,255134), mais aucune des deux n'entre dans la chaîne des meilleurs : à leur arrivée, le meilleur en place valait 0,255150 puis 0,255471, marges sans ambiguïté de 1,6·10⁻⁵ et 3,4·10⁻⁴. Le maximum (ordre 30, 0,255471) est unique ; écart minimal hors paire ambiguë 4·10⁻⁶.
- Chaque transition de la chaîne des meilleurs des deux familles a une marge ≥ 2,4·10⁻⁵, soit environ 48 fois la granularité d'arrondi.

Les configurations retenues (B1 ordre 5, C1 ordre 30) et tous les scores de `scores.json` restent donc valides. `frozen.json` n'est **pas** régénéré : le re-geler après la publication du test détruirait la garantie « gelé avant le test » ; le correctif vaut pour les gels futurs.

## Démonstration synthétique GLM (issue #3)

Les résultats **synthétiques** du prototype GLM (`metrics_synthetic.json`, `scores_chart.svg`, `multiseed/`) sont décrits dans [`SYNTHETIC.md`](SYNTHETIC.md). Ils valident la chaîne de traitement (tuiles avec recouvrement, AP, critères de seuil) et ne disent rien des performances sur données réelles : ils ne se comparent pas aux scores B1/C1 ci-dessus.

## Relecture arithmétique du 8 décembre 2026

Les quatre effectifs de chaque méthode dans `scores.json` totalisent 1 310 720 ; TP + FN = 232 600 dans tous les cas. Les proportions prédites positives sont recalculées ci-dessus à partir de (TP + FP) / N. Le gain de B1 sur B0 tout encre est de 0,02143595 en F0.5 (2,14 points sur une échelle 0–100), sans changement des scores archivés. Aucune nouvelle évaluation des données n'a été réalisée.

Pour une prochaine région réservée, `herculaneum.spatial_uncertainty.paired_block_f05` permet de comparer les différences de F0.5 micro-agrégé par rééchantillonnage de blocs spatiaux appariés. Il faut conserver les quatre effectifs par bloc pour chaque méthode, sur exactement les mêmes pixels supervisés. Fixer la taille des blocs, la graine et le nombre de tirages avant ouverture du test ; vérifier la sensibilité à la taille des blocs. L'intervalle percentile est descriptif, conditionnel à la région et aux blocs ; des blocs adjacents peuvent rester corrélés et aucun intervalle ne démontre une généralisation à d'autres papyrus. Les effectifs globaux de H001 ne suffisent pas à calculer cet intervalle : aucun intervalle réel n'est revendiqué ici.
