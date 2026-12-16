# Cartes de probabilité externes F1 dans le moteur multi-régions (T29)

Code : `src/herculaneum/external_maps.py` (+ branchement dans `multiregion.py`), script `scripts/run_multiregion.py --maps-dir`, tests `tests/test_external_maps.py` (données synthétiques uniquement).

## But

Un modèle F1 (inventaire T25) est exécuté hors du dépôt et livre, pour chaque région, une carte 2D de probabilités d'encre alignée pixel à pixel sur la fenêtre de la région. Ces cartes entrent dans le moteur T20 comme une méthode de plus (par exemple `F1`), à côté de B1 et G1 : même gel commun, mêmes seuils percentiles sur le réglage seul, même évaluation unique, même bootstrap intra-région. Aucune inférence n'est lancée ici (T35).

## Garde-fous

1. **Empreintes déclarées avant le gel.** `model_sha256` (poids du modèle), et pour chaque région `tune_sha256` et `full_sha256` (fichiers de carte). Chaque fichier est vérifié à l'ouverture.
2. **Alignement.** Chaque carte déclare le SHA-256 de la fenêtre sur laquelle elle a été calculée (`region_data_sha256`, égal au `data_sha256` de la région) et doit avoir sa forme (H, W). Format : `.npy` sans pickle, float32/float64, valeurs dans [0, 1].
   Avec les archives « réglage seul » de T23 (#70), le gel charge l'archive réglage : la carte reste liée au `data_sha256` de l'archive complète, une fois vérifié que l'archive réglage chargée est bien celle que déclare `tune_data_sha256` (même fenêtre, étiquettes test retirées). L'évaluation exige les archives complètes et refuse des cartes complètes associées à des archives réglage.
3. **Seuils sur le réglage seul.** Le seuil commun de la carte est choisi par la règle du moteur (percentiles 1..n des scores de réglage de toutes les régions, pondération gelée).
4. **Séparation des archives.** Chaque carte est livrée deux fois :
   - le fichier **réglage** ne contient des valeurs que sur les tuiles de réglage, NaN partout ailleurs (vérifié) ; c'est le seul que `check` et `freeze` ouvrent ;
   - le fichier **complet**, dont le SHA-256 est inscrit avant le gel, n'est ouvert que par `evaluate`, qui le refuse s'il diffère du fichier réglage sur une tuile de réglage (tolérance `tune_full_atol`, 0 par défaut, au plus 1e-3, fixée avant le gel).
   `freeze` refuse des cartes chargées en phase « complète », `evaluate` refuse des cartes chargées en phase « réglage » ou depuis un autre manifeste que celui du gel (modèle changé après le gel, par exemple). Les cartes chargées sont aussi liées aux tuiles réglage/test sur lesquelles elles ont été vérifiées : si le découpage change après le chargement, `check`, `freeze` et `evaluate` refusent et demandent de les recharger.
5. **Rayon du modèle.** `context_radius_px` (rayon du champ réceptif) entre dans les gardes géométriques de T20 (gap des bandes, 2 × rayon entre tuiles). Si le gap couvre ce rayon, l'égalité réglage/complet sur les tuiles de réglage montre que les prédictions de réglage n'ont pas utilisé la bande de test (inférence exécutée sur l'archive de réglage puis sur l'archive complète).

## Mettre en forme les sorties d'un modèle (T35)

`scripts/package_external_maps.py` transforme les sorties brutes d'un modèle en fichiers attendus par le moteur. Il prend une carte `<region_id>.npy` par région pour l'exécution de réglage (`--tune-run`) et une pour l'exécution complète (`--full-run`). Il écrit :

- `<map_id>_<région>_tune.npy` : valeurs sur les tuiles de réglage, NaN ailleurs ;
- `<map_id>_<région>_full.npy` ;
- le bloc `external_maps` avec toutes les empreintes (`<map_id>.manifest.json`), et, avec `--into-config`, une copie de la config qui contient ce bloc.

Le script ne lit aucune étiquette d'encre : la forme de chaque fenêtre vient du tableau `volume`, et chaque archive est vérifiée contre sa SHA-256 déclarée. Il refuse tout, sans rien écrire, si une carte manque, a une autre forme, n'est pas finie ou sort de [0, 1] là où une valeur est nécessaire, ou si l'exécution complète diffère de celle de réglage sur une tuile de réglage de plus que `--tune-full-atol` (0 par défaut).

`scripts/synthetic_f1_chain.py --out DIR` produit une expérience F1 synthétique complète par le moteur : données, sorties brutes, cartes, config, `frozen.json`, `scores.json` et `uncertainty.json`. Elle sert d'entrée de test pour étendre l'auditeur T34 aux candidats externes (travail de GLM ou AURA). Le « modèle » y est une fonction bruitée des étiquettes et ne dit rien d'un modèle réel.

## Ce qui n'est pas vérifié ici

- Le recouvrement entre les données d'entraînement du modèle et les papyri H003 : matrice de contamination T25, pré-enregistrement T32.
- Le déterminisme de l'inférence sur la VM : si deux exécutions diffèrent, déclarer `tune_full_atol` avant le gel plutôt que de l'ajuster après.
- La séparation physique des archives : le moteur vérifie le contenu des fichiers, pas qui y a eu accès.

## Exemple

```json
"external_maps": {
  "f1_modelA": {
    "model_id": "…", "model_sha256": "<64 hex>", "context_radius_px": 64,
    "regions": {
      "P4-R1": {"region_data_sha256": "<64 hex>",
                "tune_file": "f1A_P4-R1_tune.npy", "tune_sha256": "<64 hex>",
                "full_file": "f1A_P4-R1_full.npy", "full_sha256": "<64 hex>"}
    }
  }
},
"grid": [
  {"method": "B1", "layers": [[30, 35]], "params": {"polarity": [1, -1]}},
  {"method": "external", "name": "F1", "maps": ["f1_modelA"]}
],
"uncertainty": {"primary": ["F1", "B1"], "...": "..."}
```

Ordre : `check --maps-dir` (fichiers réglage) → `freeze --maps-dir` (fichiers réglage) → commit de `frozen.json` → autorisation → `evaluate --maps-dir` (fichiers complets) → `uncertainty`.

Sans bloc `external` dans la grille, le moteur T20 se comporte exactement comme avant (testé).
