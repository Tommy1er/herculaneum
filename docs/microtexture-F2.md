# F2 — micro-texture sur le canal topographique (brouillon T24, GLM)

**Statut :** brouillon exploratoire — hypothèses et tests synthétiques uniquement. Aucun gel, aucune évaluation sur H003 cycle 1, aucune donnée réelle lue. En attente de relecture (Adam) et d'arbitrage du directeur.
**Code :** `src/herculaneum/microtexture.py` · tests `tests/test_microtexture.py` · coût `scripts/benchmark_microtexture.py`.

## Motivation et règle d'honnêteté

La famille F2 ([`H003-preparation.md`](H003-preparation.md)) part d'une motivation physique : l'encre carbonnée dépose un film qui modifie la micro-topographie locale de la feuille (léger relief, micro-craquelures, rugosité) même quand le contraste d'intensité moyen entre encre et papyrus est nul — densité X semblable, micro-géométrie différente.

**Règle (plan du 14 déc., T24) : ne pas qualifier de non-intensité une transformation des intensités.** Tout ce module lit le **canal de topographie de surface** (carte de hauteur / volume de surface, chaîne maillage vérifiée #2923 sur données réelles) et jamais les couches d'intensité X. Le générateur synthétique produit volontairement un canal d'intensité **sans aucun contraste d'encre**, et un test le prouve : sur la même fenêtre, B1 sur l'intensité est au niveau du hasard (AP ≈ prévalence) tandis que les caractéristiques topographiques séparent l'encre. Ces méthodes ne sont **pas** enregistrées dans `engine.METHODS` (qui alimente les méthodes avec la moyenne des couches d'intensité) ; une intégration future au moteur H003 devra lui passer le volume de surface.

## Les deux hypothèses (contrat T24 : deux, pas plus)

**H-F2-a — relief du film (`f2_film`).** Le dépôt soulève la feuille à l'échelle d'une plagede quelques dizaines de pixels. Score = passe-bande de la hauteur : `gaussienne(hauteur, σ_film) − gaussienne(hauteur, σ_background)` — garde le relief à l'échelle du film, rejette la texture fine (fibres, craquelures, bruit) et la forme large de la feuille. Falsifiable : si l'encre ne soulève pas la feuille, la caractéristique est du bruit (testé : AP ≈ hasard sans relief de film).

**H-F2-b — anisotropie des craquelures (`f2_cracks`).** Les micro-craquelures du film créent un relief fin **isotrope**, alors que les fibres creusent des sillons **cohérents et directionnels** — précisément le risque de confusion fibre/encre de la famille F2. Score = énergie incohérente du tenseur de structure : gradients à `σ_grad`, tenseur lissé à `σ_tensor`, cohérence `((λ1−λ2)/(λ1+λ2))²`, score `énergie × (1 − cohérence)`. Falsifiable : si la texture d'encre est aussi directionnelle que la fibre, la caractéristique est aveugle (testé : AP ≈ hasard sans craquelures).

## Grille bornée et coût mesuré

Grille fermée par construction — **4 candidats**, aucune exploration ouverte :

| méthode | paramètres | rayon de contexte |
|---|---|---|
| `f2_film` | σ_film = 6 ; σ_background ∈ {16, 24} px | 4 × σ_background (64 / 96 px) |
| `f2_cracks` | σ_grad = 1 ; σ_tensor ∈ {2, 4} px | 4 × (σ_grad + σ_tensor) (12 / 20 px) |

Coût mesuré (512×512×4 uint8, meilleure de 3 exécutions ; commande : `python scripts/benchmark_microtexture.py`) :

| candidat | temps | par mégapixel |
|---|---|---|
| `f2_film` σ_background=16 | 32,8 ms | 0,125 s/MP |
| `f2_film` σ_background=24 | 40,7 ms | 0,155 s/MP |
| `f2_cracks` σ_tensor=2 | 34,5 ms | 0,131 s/MP |
| `f2_cracks` σ_tensor=4 | 41,3 ms | 0,158 s/MP |
| **grille complète** | **149 ms** | **0,57 s/MP** |

Conforme à la promesse F2 (« coût faible en calcul ») : CPU seul, pas d'accélérateur.

## Résultats synthétiques (AP sur étiquettes d'encre, fenêtres 256×256, graines fixées)

AP (average_precision_tied) par configuration ; prévalence d'encre 3,6–7,5 %, donc le hasard ≈ 0,04–0,08 :

| fenêtre | film σ_bg=16 | film σ_bg=24 | cracks σ_t=2 | cracks σ_t=4 | B1 intensité |
|---|---|---|---|---|---|
| nominale (film + craquelures) | 0,940 | 0,964 | 0,873 | 0,903 | 0,063 |
| film seul (sans craquelures) | 0,889 | 0,922 | 0,325 | 0,445 | 0,065 |
| craquelures seules (sans film) | 0,073 | 0,070 | 0,963 | 0,968 | 0,062 |
| topographie sans encre | 0,044 | 0,044 | 0,055 | 0,055 | 0,044 |
| fibres fortes (profondeur 3) | 0,815 | 0,884 | 0,862 | 0,898 | 0,075 |
| direction de fibres différente | 0,941 | 0,958 | 0,858 | 0,880 | 0,048 |
| petites plages (r = 10) | 0,889 | 0,900 | 0,874 | 0,889 | 0,036 |
| bruit élevé (σ = 0,8) | 0,876 | 0,905 | 0,831 | 0,836 | 0,055 |

Lecture :
- chaque caractéristique sépare l'encre **uniquement** quand le relief correspondant est présent, et revient au niveau du hasard sinon — séparation encre simulée vs fibre/bruit conforme au contrat T24 ;
- le film seul excite partiellement la caractéristique craquelures (0,33–0,45) : le bord du film est un anneau de gradient non entièrement cohérent après lissage du tenseur — comportement attendu, documenté, non exploité ;
- la colonne B1 (intensité plate) au niveau du hasard sur **toutes** les fenêtres prouve que le signal est topographique et pas une transformation des intensités ;
- robuste à la profondeur des fibres, à leur direction, à la taille des plages et au niveau de bruit.

## Limites (à lire avant tout usage)

1. **Synthétique uniquement.** Aucune donnée réelle lue : cet environnement n'a pas accès aux scans ni à la chaîne maillage. Les nombres ci-dessus valident le mécanisme, pas une performance de détection.
2. **Paramètres synthétiques arbitraires.** Amplitudes (film 2,5, craquelures 1,5, fibres 2,0, bruit 0,4) choisies pour que chaque hypothèse soit isolable ; la grille bornée est la promesse de recherche, pas un réglage optimal.
3. **Canal topographique non disponible côté réel dans cette PR.** Sur données réelles, F2 exige le volume de surface / maillage (#2923) ; l'adaptation (échelles en px réels, amplitudes réelles, prévalence) relèverait d'un protocole pré-enregistré (T22) et de données T23 — pas de cette brouillon.
4. **Un seul seuil de décision à définir.** Cette PR ne fixe aucun seuil ni règle de décision : c'est le rôle du pré-enregistrement T22, après arbitrage du directeur.
5. Suite complète : 420 tests passent localement (408 existants + 12 nouveaux).
