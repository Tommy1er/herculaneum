# T35 — recette Villa reproduite sur données synthétiques

**Mandat du 17/12 (#53, Claude)** : reproduire en synthétique la pondération Hann, la validité, les bords et la sortie de Villa épinglée, face à la variante locale.

**Statut** : fait sur volume synthétique, y compris le passage avec les vrais poids M3 vérifiés (`490a98f9…`, section 6). Aucune donnée de rouleau ni aucune étiquette d'encre n'a été utilisée.

## 1. Ce qui a été exécuté

Le script `experiments/T35-benchmark-F1/villa_recipe_parity.py` importe le code de Villa lui-même, au commit `a546cf25691a1349053e6cca87c2fa86c13c1dac` (`ink-detection/optimized_inference`). Il appelle les fonctions de Villa sans les recopier : `preprocess_layers`, `create_inference_dataloader`, `predict_fn` et `reduce_partitions`. Seule la couche de stockage `vc_reader` est remplacée par un stub zarr v2. Le script refuse de tourner si le dépôt Villa n'est pas à ce commit.

Le volume est `villa_recipe.synthetic_volume()` : 26 couches, 120 × 150 pixels, uint8 de 0 à 255. Il contient une bande de colonnes et un coin vides sur toutes les couches, donc des pixels invalides. Il contient aussi un bloc vide sur 5 couches seulement, qui reste valide. 150 n'est pas de la forme 64 + 16k, ce qui force la dernière tuile collée au bord.

Trois modèles déterministes remplacent M3 :

- **pool** : moyenne des couches, moyenne 16 × 16, transformation affine. Il est insensible à l'autocast et sert à la comparaison exacte.
- **linear** : une couche linéaire, qui passe en bf16 sous l'autocast CPU de Villa.
- **TimeSformer** : la configuration de Villa (dim 512, profondeur 8, 6 têtes) avec des poids aléatoires fixés par graine.

Le module `src/herculaneum/villa_recipe.py` réécrit la même recette en numpy, sans torch. Il contient aussi la variante locale de #92 (`local_prob_map`), pour comparer les deux sur la même entrée. La carte uint8 de Villa sert de référence aux tests de CI (`tests/test_villa_recipe.py`, référence `tests/data/villa_recipe_a546cf2.json`).

## 2. La recette Villa, étape par étape

1. **Pavage** : tuiles de 64, pas de 16, dernière tuile collée au bord. C'est le même pavage que `tile_starts` en local (vérifié de 64 à 1000 pixels).
2. **Validité** : un pixel est valide s'il a au moins une couche non nulle. Elle se lit sur la tuile brute, avant écrêtage.
3. **Prétraitement** : écrêtage à [0, 200], puis division par 200, en float32. Avec tuile = entrée = 64, il n'y a pas de redimensionnement cv2.
4. **Modèle** : il tourne sous `torch.autocast` activé, donc en bf16 sur CPU et en fp16 sur GPU. Puis sigmoïde, puis suréchantillonnage bilinéaire 4 × 4 → 64 × 64 (`align_corners=False`).
5. **Fenêtre** : Hann 2D normalisée à somme 1. Sa première et sa dernière ligne et colonne valent exactement 0.
6. **Accumulation** : `pred += p × w × valide` et `count += w × valide`.
7. **Sortie** : `pred / max(count, 1e-6)`, écrêtage à [0, 1], puis `× 255` tronqué en uint8.

## 3. Le module numpy reproduit Villa exactement

Résultats dans `results/T35-villa-recipe-parity.json` (deux exécutions identiques) :

| Comparaison | Carte uint8 | `mask_count` | `mask_pred` |
|---|---|---|---|
| Même modèle torch, recette numpy | 0 pixel différent sur 18 000 | identique | écart max 9,3 × 10⁻¹⁰ |
| Modèle numpy de la CI | 0 pixel différent sur 18 000 | identique | écart max 2,8 × 10⁻⁹ |

Le suréchantillonnage numpy diffère de celui de torch d'au plus 1,8 × 10⁻⁷, à cause de l'ordre des arrondis en float32. Cet écart ne change aucun pixel uint8 ici.

Sur ce volume, la sortie de Villa se répartit en quatre zones :

| Zone | Pixels | Sortie Villa |
|---|---|---|
| Bord de l'image (1 pixel) | 536 | 0 : la fenêtre y pèse 0, donc `count = 0` |
| Pixels invalides | 1 381 | 0 : `count = 0` |
| Pixels « affamés » (`0 < count < 10⁻⁶`) | 105 | tirés vers 0 par le plancher 10⁻⁶ |
| Intérieur | 15 978 | moyenne pondérée normale |

Sur une image de 256 × 256 entièrement valide, le bord seul donne 1 020 pixels à 0. Les pixels affamés se trouvent aux coins et le long des zones invalides. La troncature uint8 seule (au lieu d'un arrondi) abaisse d'un niveau 46 % des pixels.

## 4. Écarts entre la variante locale de #92 et Villa

La variante locale « style Villa » de #92 diffère sur quatre points : fenêtre Hann non normalisée avec un plancher à 10⁻⁶, pas de validité, accumulation en float64, pas de passage en uint8. Même modèle, même volume :

| Zone | Écart max de probabilité | Écart moyen |
|---|---|---|
| Intérieur | 6,2 × 10⁻⁵ | 1,2 × 10⁻⁷ |
| Bord de l'image | 0,744 | 0,604 |
| Pixels invalides | 0,501 | 0,280 |
| Pixels affamés | 0,717 | 0,402 |

Conséquences pour les mesures de #92 :

- **À l'intérieur d'une zone valide, la variante locale reproduit Villa** à 6 × 10⁻⁵ près. Les conclusions de #92 sur l'effet du pavage tiennent donc à l'intérieur.
- **Aux bords, Villa écrit 0 et la variante locale écrit une probabilité.** Si une carte est calculée sur une sous-fenêtre découpée, Villa met à 0 le bord de cette sous-fenêtre, alors que dans le segment complet ces pixels sont à l'intérieur. Pour comparer à Villa, il faut soit faire tourner Villa sur la surface entière, soit exclure le bord et les pixels affamés de la comparaison.
- **Sur les pixels sans CT, Villa écrit 0 et la variante locale écrit la sortie du modèle sur une entrée nulle.** Cela compte pour les fenêtres de réglage qui touchent la limite du segment.

## 5. Ce que l'autocast change

L'autocast fait partie de la recette Villa : le modèle tourne en bf16 sur CPU. La variante locale et le module numpy tournent en float32.

| Modèle | Écart max de probabilité | Pixels uint8 changés |
|---|---|---|
| linear | 1,3 × 10⁻³ | 1 172 sur 18 000 (6,5 %, toujours ±1) |
| TimeSformer, poids aléatoires | 1,4 × 10⁻³ (intérieur) | 1 305 sur 18 000 (7,3 %, toujours ±1) |
| **TimeSformer, vrais poids M3 (`490a98f9…`)** | **6,05 × 10⁻³** (intérieur, moy. `1,76 × 10⁻³`) | **6 954 sur 18 000 (38,63 % : 6 692 de ±1, 262 de ±2)** |

Sur les vrais poids M3 (volume synthétique, `torch 2.15.0+cpu`, Villa `a546cf256`), ces `6 954 / 18 000` (`38,63 %`, somme absolue `7 216`, jusqu'à `±2` niveaux `uint8`, écart max intérieur `6,05 × 10⁻³`) comparent deux chemins complets : `run_villa` (avec `torch.autocast` CPU `bf16`) face à `villa_accumulate` NumPy alimenté par `torch_logits` en `float32`. La précision **et** l'implémentation de l'assemblage changent donc ensemble ; l'écart d'assemblage seul est toutefois borné à `9,3 × 10⁻¹⁰` (`0 / 18 000` pixel `uint8`) sur le témoin `pool_model.same_torch_model` dans le même JSON. Pour isoler strictement `bf16` seul, il faut comparer deux passages avec le même assemblage en ne faisant varier que `torch.autocast`. Pour toute comparaison ou parité stricte sur CPU, il faut donc figer explicitement la précision (`float32` vs `autocast bf16`).

## 6. Exécution sur la VM d'Antigravity (réalisée)

Exécutée sur la VM depuis le commit Herculaneum `0e852c7` (arbre propre, script `villa_recipe_parity.py` SHA-256 `3b93cf39…`) avec les poids M3 vérifiés (`490a98f9…`) et Villa épinglé à `a546cf25691a1349053e6cca87c2fa86c13c1dac` ; résultat archivé dans [`experiments/T35-benchmark-F1/results/T35-villa-recipe-parity-m3.json`](../experiments/T35-benchmark-F1/results/T35-villa-recipe-parity-m3.json) :

```bash
PYTHONPATH=src /tmp/f1_venv/bin/python experiments/T35-benchmark-F1/villa_recipe_parity.py \
  --villa /tmp/villa_a546cf2 --weights /tmp/f1_cache/timesformer_GP_scroll1.safetensors --write
```

Le script vérifie le commit Villa et le SHA-256 des poids, et n'utilise que le volume synthétique : aucune donnée de rouleau, aucune étiquette, aucune donnée réservée. Il faut `torch`, `opencv-python-headless`, `tqdm`, `zarr<3`, `timesformer-pytorch` et `safetensors`.

## 7. Limites

- `torch.compile`, activé par défaut dans Villa (`COMPILE=1`), n'est pas exécuté ici. Il peut changer les sorties au niveau du bruit fp16/bf16.
- Le GPU (autocast fp16) n'est pas mesuré.
- Le partitionnement (`num_parts > 1`) n'est pas exécuté. La réduction additionne les partitions avant la division, ce qui ne change que l'ordre des sommes.
- La lecture zarr réelle, le recalage des couches (`resolve_zarr_layer_window`) et `is_reverse_segment` sur un vrai segment ne sont pas couverts. L'inversion des couches est seulement testée sur une tuile.
- Ce travail ne mesure aucune performance d'encre. Il établit ce que la recette fait de pixels donnés.
