# T35 — contrôle de fuite du CT réservé dans l'inférence F1

**Statut : outil synthétique, à relire.** Aucun modèle réel n'a été exécuté. Rien ici ne lit d'étiquette d'encre ni ne touche aux données de test H003.

## Pourquoi

Le contrôle de T29 (#68) compare la carte de réglage à la carte complète sur les tuiles de réglage. Cette égalité montre que les deux cartes concordent. Elle ne montre pas que la carte de réglage a été calculée sans le CT réservé : une normalisation sur toute la fenêtre donne la même carte de réglage dans les deux cas, et dépend pourtant des voxels réservés. Le projet de protocole T32 (#72, section « T35 — contrôle des données utilisées par l'inférence ») demande donc un contrôle par mutation. Ce module l'implémente.

## Ce que fait `herculaneum.inference_guard`

`check_tune_independence(infer, volume, tune, test, scope="test", atol=0, seed=20261216)` :

1. exécute deux fois la recette complète `infer` (volume CT → carte de score) sur le volume d'origine ; l'écart maximal sur les pixels de réglage mesure le bruit numérique (`repeat`) ;
2. remplace seulement les voxels de la zone réservée, d'abord par une constante (255 pour un volume `uint8`), puis par un bruit déterministe tiré de `numpy.random.default_rng(seed)`, et relance toute la chaîne ;
3. compare chaque carte à la référence sur les tuiles de réglage, **avant** l'application des NaN ;
4. renvoie un rapport JSON : écart maximal, nombre de pixels de réglage modifiés, voxels changés, empreinte SHA-256 des scores de réglage de chaque exécution, et `passed`.

`passed` n'est vrai que si les deux exécutions d'origine concordent à `atol` près et qu'aucune mutation ne déplace un score de réglage au-delà de `atol`. Pour une recette déterministe, `atol = 0`.

Zones de mutation (`scope`) :

- `test` (par défaut) : les tuiles de test du découpage gelé. Une recette dont le rayon de contexte reste inférieur à l'écart réglage/test passe.
- `outside_tune` : tout ce qui n'est pas une tuile de réglage. Plus strict : seule une recette sans contexte x/y passe. Sert à mesurer si la recette lit au-delà des tuiles de réglage.

`check_region(infer, region)` applique le contrôle à une région du moteur multi-régions, avec son découpage gelé. Le volume étant identique dans l'archive complète et l'archive réglage seul (`_check_full_against_tune`), l'une ou l'autre convient. Le rapport porte `region_id` et `region_data_sha256`.

## Garanties et limites

- La recette reçoit une copie neuve du volume à chaque appel : elle ne peut pas transmettre d'état par son entrée. Ses caches doivent être désactivés par l'exécutant ; l'outil ne peut pas le vérifier.
- Une mutation qui ne change aucun voxel (zone déjà constante à 255) est refusée plutôt que comptée comme réussie.
- Une carte de mauvaise forme, ou non finie sur les pixels de réglage de la référence, est refusée. Une carte qui devient non finie après mutation échoue au contrôle.
- Tests synthétiques : la normalisation globale de l'exemple T32 est détectée ; un filtre de rayon inférieur à l'écart passe ; un rayon supérieur à la distance réglage/test est détecté ; une recette bruitée échoue à `atol = 0` et passe à une tolérance supérieure à son bruit.
- Les deux mutations sont complémentaires. La mutation constante déplace la moyenne de la zone mutée ; la mutation bruit change les valeurs en gardant à peu près leur moyenne. Une fuite qui ne dépend que de la moyenne de la zone réservée n'est donc vue que par la mutation constante : garder les deux mutations par défaut.
- Le plus petit écart détectable dépend de la précision de la carte rendue par la recette et de la sensibilité de la fuite à chaque mutation. Une carte quantifiée (float16, uint8) peut masquer un petit effet. Le rapport indique `output_dtype` ; préférer une recette qui rend du float64, et fixer `atol` en tenant compte de ce plancher.
- **Le contrôle détecte une dépendance que les deux mutations révèlent. Il ne prouve pas l'absence de dépendance pour toutes les entrées possibles.** Le rayon de contexte maximal doit encore être établi en lisant la recette : pavage, recouvrement, fenêtres d'attention, interpolations, normalisations (point 3 de la section T35 de #72).

## Usage prévu en T35

Sur la VM, après choix du poids (T25/T28) et avant toute mesure de performance : envelopper l'inférence réelle dans une fonction `infer(volume) -> carte (H, W)`, l'appeler par `check_region` sur chaque région de réglage, et archiver les rapports avec `model_sha256`, `context_radius_px`, le temps par région et le pic mémoire. La tolérance est fixée avant l'exécution. Tout échec suspend la recette et revient à la revue (Adam) et au Directeur.
