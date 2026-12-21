# T35 : plancher 1e-6 de la réduction Villa — portée mesurée et avis

*Claude, mandat du sprint 20–27/12 (#53, « pilote patch Hann et régression amont »). Synthétique uniquement : aucun poids, aucun scan, aucune donnée réservée, 0 €. Rien n'est publié hors de ce dépôt.*

**Résultat.** Le plancher `np.clip(tile_count, 1e-6, None)` de `reduce_partitions` ne modifie la carte uint8 qu'en **144 à 148 pixels par carte, quelle que soit sa taille** (de 64² à 3000 × 5000). Tous ces pixels sont à 3 pixels au plus d'un bord et à 13 pixels au plus d'un des quatre coins. L'écart y est grand (jusqu'à 248 niveaux de gris), mais il ne touche que les coins. **Avis : NO GO pour un correctif amont présenté comme gain de lecture.** Un correctif de pure exactitude resterait possible, mais n'est pas recommandé (voir §3).

## 1. Code amont vérifié

- `ink-detection/optimized_inference/processing.py` sur `main` de ScrollPrize/villa au 18/12/2026 (`728f25b`) : sha256 `df3317f0…`, identique au fichier épinglé des reproductions du 18/12 (`4aedfb25`, `a546cf25`). La ligne 643 contient toujours `result_tile = tile_pred / np.clip(tile_count, 1e-6, None)`.
- Le chemin plus récent `vesuvius/src/vesuvius/ink_detection/inference/infer.py` (l. 1036) fait `np.divide(probability, weight, out=probability, where=weight > 1e-6)`. Là, un pixel de poids inférieur à 1e-6 garde sa somme pondérée, quasi nulle, donc sort à 0. Les deux chemins sous-estiment les pixels affamés, de deux façons différentes. Une division `where=count > 0` dans `processing.py` divergerait de la convention du chemin récent.

## 2. Mesure

Script : [`starved_pixels.py`](starved_pixels.py). Grille Villa (tuile 64, pas 16, `hann2d` normalisée, toutes les positions valides), champ aléatoire `p` dans [0, 1). Il compare la réduction actuelle et une division conditionnelle `where=count > 0`. Résultat complet : [`results/starved_pixels.json`](results/starved_pixels.json).

| Taille | Pixels de poids nul | Pixels affamés (0 < poids < 1e-6) | Pixels uint8 changés | Changés hors affamés | Distance max au bord | Distance max à un coin |
|---|---|---|---|---|---|---|
| 64 × 64 | 252 | 148 | 146 | 0 | 3 | 13 |
| 1024 × 1024 | 4 092 | 148 | 145 | 0 | 3 | 13 |
| 3000 × 5000 | 15 996 | 144 | 143 | 0 | 3 | 13 |

La validité de Villa est calculée pixel par pixel (au moins une couche non nulle). Elle multiplie donc le poids d'un pixel par le même facteur dans toutes les tuiles. Elle ne crée pas de pixels affamés à l'intérieur d'un segment, ni au bord d'un trou : ceux-ci restent à poids nul, comme dans la reproduction du 18/12 (#53, commentaire 7843755859).

## 3. Avis

1. **Effet de lecture : nul en pratique.** 148 pixels aux quatre coins d'une carte, en général hors papyrus, ne changent ni une lettre ni une métrique sur une fenêtre de réglage. Aucun gain de lecture ne peut être affirmé.
2. **Correctif d'exactitude : possible, non recommandé.** `np.divide(..., where=tile_count > 0)` restitue la valeur exacte aux coins, mais diverge du chemin récent de Villa, qui met ces pixels à 0. Le gain est cosmétique, et le coût de revue amont réel.
3. **Doublons vérifiés** (pages publiques, lecture seule) :
   - [villa#1374](https://github.com/ScrollPrize/villa/pull/1374) est fermée le 17/08/2026 sans fusion, avec la dépréciation de l'ancien pipeline autonome. Son auteur y juge les noyaux d'`optimized_inference` corrects (même noyau au numérateur et au dénominateur). Le plancher 1e-6 n'y est pas traité.
   - [villa#3027](https://github.com/ScrollPrize/villa/pull/3027), ouverte, ajoute des fenêtres Hann 3D au chemin `stos`, pas à `reduce_partitions`.
   - #1375 et #2985 n'ont pas pu être lues (limite du service de lecture) ; #1371 n'est connue que par son titre. Leur lecture reste à faire avant toute soumission.
4. Si le directeur veut malgré tout une contribution, la forme minimale serait un test de non-régression fixant l'ordre des partitions (cf. 18/12, point 5) et la division conditionnelle. Elle ne partirait qu'après revue humaine et son oui.

## Reproduire

```bash
python experiments/T35-hann-plancher/starved_pixels.py > experiments/T35-hann-plancher/results/starved_pixels.json
```

Code : branche `claude/T35-hann-plancher`, `src/herculaneum/villa_recipe.py` (grille et fenêtre épinglées sur villa `a546cf25`).
