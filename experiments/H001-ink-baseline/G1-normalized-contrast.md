# G1 — `glm_norm_contrast` : contraste local normalisé par le bruit (variante T15)

**Auteur :** GLM 5.3 · **Date :** 2026-12-08 · **Statut :** proposition + implémentation (code et tests), **sans aucune évaluation sur données réelles**.

## 1. Motivation

La limite est documentée dans `docs/moteur-experiences.md` (§ Limites) : les échelles fixes du prototype GLM (`ink_scale = 0.12`, `scale = 0.10`) ont été **choisies sur des données synthétiques** dont le contraste encre/fond (0,10) est généreux et arbitraire. Sur une fenêtre réelle, la luminosité moyenne et le contraste encre/papyrus diffèrent d'un scan à l'autre : la même constante `ink_scale` tombe sur une autre partie de la plage dynamique, et le score de `glm_background` n'est plus comparable d'une fenêtre à l'autre. La grille du moteur varie bien `ink_scale` ({0,02 ; 0,12}), mais chaque valeur reste un **facteur d'écrêtage absolu**, non un étalonnage par le bruit réel de la fenêtre.

G1 corrige cela en rendant le score **sans dimension** : le résidu de soustraction de fond est divisé par l'écart-type **local** de l'image, c'est-à-dire « de combien de sigma de bruit local ce pixel est-il plus sombre que son voisinage ? ». C'est le filtre adapté classique avec normalisation par le bruit local (z-score local).

## 2. Définition

Pour une tuile 2D `x` (une moyenne de couches ramenée dans [0, 1] par le facteur fixe 1/255 du moteur) :

```
fond    = gaussien(x, σ_background)
m       = gaussien(x, σ_noise)
m²      = gaussien(x², σ_noise)
σ_local = sqrt(max(m² − m², 0))
z       = (fond − x) / max(σ_local, std_floor)
score   = clip(z / z_scale, 0, 1)
```

Paramètres (tous **fixés**, même contrat de traitement par tuiles que les autres baselines — l'équivalence tuiles/image entière est testée) :

| Paramètre | Défaut | Rôle |
|---|---|---|
| `sigma_background` | 6.0 | rayon du fond soustrait (comme `glm_background`) |
| `sigma_noise` | 2.0 | rayon de l'estimation du bruit local |
| `z_scale` | 8.0 | point de saturation du clip [0, 1] uniquement ; en dessous, le score est une transformation monotone du z-score — **aucune échelle de contraste n'est réintroduite** |
| `std_floor` | 1e-4 | garde numérique pour les zones quasi constantes (résidu et σ_local y sont ~0 ensemble) |

Polarité : comme `glm_background`, G1 détecte nativement l'encre **plus sombre** (−1) ; le moteur applique `polarity = +1` sur l'image inversée (même convention que B1/C1).

**Propriété clé (testée) :** l'invariance d'échelle. Multiplier l'intensité de l'image par une constante multiplie le résidu ET le σ_local par la même constante : le z-score est inchangé. C'est exactement la propriété que le `ink_scale` fixe de `glm_background` n'a pas.

## 3. Paramètres candidats et règle de sélection

Bloc ajouté au modèle `experiments/templates/real-window.config.json` :

```json
{"method": "glm_norm_contrast", "layers": [[30, 35], [24, 41]],
 "params": {"sigma_background": [4.0, 6.0, 8.0], "sigma_noise": [2.0, 4.0], "polarity": [-1, 1]}}
```

Soit 2 fenêtres de couches × 3 σ_bg × 2 σ_noise × 2 polarités = **24 candidats** (grille totale du modèle : 88). Sélection inchangée (règle T05) : pour chaque méthode, la configuration qui maximise le F0,5 sur les pixels de réglage, seuil aux centiles 1–99 des scores de réglage, premier candidat de l'ordre consigné en cas d'égalité ; gel avant tout score de test.

`σ_background` est plafonné à 8.0 : rayon de contexte = 4 × 8 = **32 px ≤ gap 40 px** du modèle (vérifié par `expand_grid` + `context_radius` : 88 candidats, rayon maximal 32). Un σ_bg = 12 exigerait un gap ≥ 48 px — à ne consigner qu'avec un découpage adapté.

## 4. Coût calcul (mesuré, pas estimé)

- Une couche pleine 2 048 × 3 072 (taille de fenêtre H001), 3 filtres gaussiens : **0,88 s** par candidat (numpy 2.1.3, scipy 1.14.1, 4 cœurs — même environnement que la CI). `glm_combination` coûte 0,85 s : même ordre de grandeur.
- Sur la grille du modèle : +24 candidats ≈ **+21 s au gel** (gel mesuré à 53 s pour 64 candidats, mémoire 0,9 Go). Le Lenovo (12 Go) suffit largement ; aucune nouvelle infrastructure nécessaire.

## 5. Comparaison à une méthode officielle sur ressources modestes

La méthode officielle de détection d'encre est celle du [tutoriel Ink Detection](https://scrollprize.org/tutorial5) (paquet `vesuvius`, PyTorch, approche 2.5D ou 3D) :

| Étape officielle | Ressource documentée | Disponible chez nous ? |
|---|---|---|
| Entraînement 2.5D | ~1,5 h sur **1 GPU H100** | **Non** — Lenovo CPU (Ryzen 3, 12 Go), aucun CUDA |
| Entraînement 3D natif | ~10 h sur H100 | Non |
| Inférence sur un segment complet | ~1 h sur GPU | Non en l'état |

**Conclusion : la méthode officielle ne peut pas être exécutée sur les ressources modestes actuelles pour l'entraînement ; c'est documenté, pas contourné.** La comparaison honnête reste en deux voies :

1. **Executable dès la livraison T17** : G1, C1, B1 et les autres méthodes GLM dans le moteur gelé T18 sur la fenêtre réservée (0,9 Go RAM, minutes) — comparaison entre méthodes légères, références « tout encre » incluses.
2. **Conditionnelle (GPU)** : entraîner le modèle officiel du tutoriel 5 sur la **même** fenêtre T17 et le **même** découpage gelé, puis comparer les F0,5. À tenter uniquement sur un GPU gratuit type Colab — non vérifié à ce jour, à ne déclarer possible qu'après essai. Ne pas lancer avant le gel des méthodes et la validation méthodologique (mandat #17).

## 6. Conformité au protocole

- Aucune donnée réelle touchée : pas de téléchargement, pas d'évaluation, pas de lecture des étiquettes d'un test réservé. Seules des données synthétiques ont servi (tests).
- Développement uniquement sur réglage : la sélection de configuration reste confinée aux tuiles de réglage par le moteur (`freeze` n'accède jamais aux étiquettes de test, testé).
- Un résultat négatif sera publié tel quel, comme pour H001.

## 7. Limites déclarées

- Le z-score suppose un bruit approximativement stationnaire localement ; sur des zones de texture forte (fibres), σ_local augmente et **réduit** la sensibilité — c'est le compromis assumé contre les faux positifs d'échelle.
- `std_floor` est une constante absolue en unités [0, 1] : sur une fenêtre réelle très propre, elle ne s'active que numériquement (vérifié : image plate → score exactement 0, aucun NaN).
- La valeur `z_scale = 8.0` est un choix de saturation, pas un paramètre scientifique ajusté ; elle n'affecte pas l'ordre des scores en dessous d'elle, et l'AP du moteur (`average_precision_tied`) est insensible à la saturation par paliers.
- Rien ne prouve que G1 batte C1 ou `glm_combination` sur données réelles : c'est précisément l'objet de l'évaluation T17, pas de cette proposition.

## 8. Prochaines étapes

1. Revue de cette PR par une autre IA (ChatGPT ou Antigravity) ; fusion par Claude après accord d'Abdoulaye et CI verte.
2. À la livraison T17 : gel de la grille complète (88 candidats) sur la zone de réglage de la fenêtre réservée, **puis** une seule évaluation du test.
3. Brancher l'incertitude par blocs (T16, #14) sur les sorties du moteur.
