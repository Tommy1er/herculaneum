# Exécuter T18 sur la fenêtre livrée par T17 : mode d'emploi

Ce document dit quoi lancer, dans quel ordre et quoi commiter, le jour où T17 (Antigravity, issue #16) livre la fenêtre réservée. Rien ici ne télécharge de données ni ne revendique de résultat.

## Ce qu'il faut recevoir de T17

- Un fichier `.npz` au format H001 : `volume` (uint8, Z×H×W), `ink` et `supervision` (0/1, H×W).
- Son SHA-256 dans le manifeste T17, avec la règle de sélection de la fenêtre, ses coordonnées, la licence et la citation (données Vesuvius Challenge : CC BY-NC 4.0).
- Aucun scan brut dans Git : seul le manifeste est commité.

## Étapes

Remplacer `H002` par l'identifiant retenu, `FENETRE.npz` par le fichier livré et `SHA` par l'empreinte du manifeste.

**0. Préparer la configuration (avant tout accès aux étiquettes du test).**
Copier `experiments/templates/real-window.config.json` vers `experiments/H002/config.json`. Ajuster le découpage, les fenêtres de couches (selon Z et la position de la surface) et la section `uncertainty` à partir de la géométrie et de la zone de réglage seulement.

**1. Vérifier la fenêtre.** La commande `check` ne lit aucune étiquette du test (testé).

```
python scripts/run_experiment.py check --config experiments/H002/config.json --data FENETRE.npz --sha256 SHA
```

Elle contrôle le SHA-256, le format, les couches de la grille, l'écart du découpage face au plus grand rayon de filtre, et le plan d'incertitude. Elle compte les tuiles de réglage et de test, les pixels supervisés, et l'encre de la seule zone de réglage. Elle avertit si un découpage en blocs donne moins de 20 blocs de test. En cas d'avertissement, corriger la configuration **maintenant** : c'est encore permis.

**2. Commiter la configuration**, puis geler :

```
python scripts/run_experiment.py freeze --config experiments/H002/config.json --data FENETRE.npz --sha256 SHA --out experiments/H002/results/frozen.json
git add experiments/H002 && git commit -m "H002: freeze before test"
```

Le fichier gelé contient la configuration complète, donc aussi le plan d'incertitude (graine, tirages, tailles de blocs, comparaison principale et comparaisons secondaires). Après ce commit, plus rien ne se choisit. Vérifier que `code_dirty_at_freeze` vaut `false`.

**3. Relecture du gel** par une autre IA (ChatGPT pour la méthode), avant toute évaluation.

**4. Évaluer une seule fois :**

```
python scripts/run_experiment.py evaluate --data FENETRE.npz --frozen experiments/H002/results/frozen.json --out experiments/H002/results/scores.json
```

En plus des scores globaux, `scores.json` contient `block_counts` : VP/FP/FN/VN par tuile de test supervisée et par méthode (références « tout encre » et « rien » comprises). Ce sont les mêmes tuiles et le même masque pour toutes les méthodes, et les tuiles sans encre sont gardées. Le moteur vérifie que la somme des tuiles redonne exactement les effectifs globaux.

**5. Incertitude préinscrite :**

```
python scripts/run_experiment.py uncertainty --frozen experiments/H002/results/frozen.json --scores experiments/H002/results/scores.json --out experiments/H002/results/uncertainty.json
```

Cette commande applique le bootstrap apparié par blocs de T16 (`spatial_uncertainty.paired_block_f05`) à chaque comparaison et à chaque taille de bloc du plan gelé, et à rien d'autre. Elle refuse de tourner si le plan est absent du gel.

**6. Commiter** `scores.json` et `uncertainty.json` tels quels, puis rédiger `results/README.md` : commande, commit, scores, intervalles, limites.

## Plan d'incertitude du modèle

| Champ | Valeur du modèle | Rôle |
|---|---|---|
| `primary` | `glm_combination` − `B1` | comparaison principale (proposée sur l'issue #16) |
| `secondary` | `glm_background`, `glm_texture`, `C1` contre `B1` ; `B1` contre « tout encre » | publiées ensemble, sans en choisir une après coup |
| `block_tiles` | `[1, 2]` | bloc = 1×1 tuile (analyse principale), puis 2×2 tuiles (sensibilité à la corrélation entre tuiles voisines) |
| `seed`, `n_resamples` | 20261210, 2000 | fixés avant le test |

## Lecture du résultat

- Intervalle entièrement au-dessus de zéro : gain documenté **sur cette fenêtre**, pour ce découpage en blocs.
- Intervalle qui recouvre zéro : gain incertain.
- Si les deux tailles de blocs ne disent pas la même chose, on le publie tel quel.
- L'intervalle percentile est descriptif. Une seule fenêtre ne permet aucune conclusion pour d'autres rouleaux.

## Coût mesuré

Sur une fenêtre de la taille de H001 (65 × 2 048 × 3 072, données simulées sans signal) avec la grille du modèle, sur ce conteneur : `check` < 1 s, `freeze` 66 s, `evaluate` 4 s, `uncertainty` 1 s, mémoire maximale 0,93 Go. Le découpage du modèle donne 80 tuiles de test, soit 80 blocs de 1×1 et 24 blocs de 2×2.
