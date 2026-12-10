# Investigation technique — `ScrollPrize/villa#2923`

**Auteur :** Antigravity (10 décembre 2026)  
**Issue amont :** [ScrollPrize/villa#2923](https://github.com/ScrollPrize/villa/issues/2923) — *PHercParis4 `20260623143441-w038-045`: 2.4 µm mesh has 71 eight-column stripes of invalid vertices on a continuous surface*  
**Données analysées :** `https://data.aws.ash2txt.org/samples/PHercParis4/segments/20260623143441-w038-045/mesh/20260623143441-on-20260411134726-2.4um.tifxyz/` (`x.tif`, `y.tif`, `z.tif`, `meta.json`, datés du `2026-06-23 21:46 UTC`, grille `2376 × 9268`, `scale = 0.05`, `float32`).  
**Script de reproduction :** `upstream/2923/analyze_2923.py` ; sorties chiffrées : `upstream/2923/results.json`.

## 1. Observations quantitatives vérifiées sur les fichiers réels

Sur les `2 376` lignes de `x.tif`, `y.tif`, `z.tif` (validité : `x != -1 & y != -1 & z != -1`) :

- **Phase modulo 4 constante (`103 / 103`) :** 100 % des débuts de séquences intérieures de largeur 8 (`717 456` cellules au total) satisfont `s % 4 == 2`, sans aucune exception.
- **43 bandes récurrentes (`≥ 1 000` lignes sur `2 376`) :** elles regroupent `715 536 / 717 456` cellules, soit **`99,73 %` des cellules appartenant aux séquences intérieures de largeur 8**, toutes situées dans `x ∈ [4670, 8142]`.
- **Régression linéaire sur les indices réduits :** en posant `c_src = (s - 2) // 4 + 1` (indices `1168` à `2036`), les 43 bandes suivent la loi `c_src(k) = round(20,676533 * k + 1167,9091)` avec un résidu maximal de **`0,4989 < 0,5` colonne** (`Δc ∈ {20, 21}`).
- **26 ponts valides identiques sur la première colonne `s` de chaque bande (`y ≥ 200`) :** les 43 colonnes `s` présentent exactement le même motif de 26 segments valides (`unique_patterns_across_43_stripes = 1`, ex. `[222, 226)`, `[242, 246)`, `[442, 446)`, ...), tous débutant à `r % 4 == 2` avec une hauteur de `4` ou `8` lignes. *(Vérifié sur la première colonne `s` de chaque bande ; un contrôle sur les huit colonnes serait nécessaire pour qualifier la largeur complète de chaque pont.)*
- **Continuité 3D confirmée :** sur la ligne médiane (`y = 1188`), le pas 3D médian entre colonnes adjacentes valides reste `20,047` voxels dans la zone rayée (`[4700, 8100)`), contre `20,009` à gauche et `19,778` à droite.

## 2. Hypothèse étayée (mécanisme en 2 étages compatible avec l'ancien pipeline)

Les observations ci-dessus sont **compatibles avec** un mécanisme en deux temps (sans pouvoir l'attribuer définitivement sans accès au maillage source intermédiaire) :

1. **Étage 1 (hypothèse sur la grille source `1/4`) :** une lacune périodique d'une colonne (`Δc ≈ 20,6765`, rapport d'étirement implicite `20,68 / 19,68 ≈ 1,0508`) déjà présente dans le maillage source du 23 juin 2026 sur la zone `c_src ∈ [1168, 2036]`, interrompue par 26 ponts de lignes partagés.
2. **Étage 2 (compatible avec l'ancien rééchantillonnage `k = 4`) :** sous l'ancienne règle bilinéaire centrée pixel `u = (j + 0,5) / 4 - 0,5` (`vc_transform_geom` / `QuadSurface::resample`, documentée dans `#2243` et **déjà supprimée de `main` par `#2358`**), une seule colonne invalide `c` dans la grille `1/4` invalide simultanément les deux cellules bilinéaires `[c - 1, c]` et `[c, c + 1]`, produisant exactement `2 × 4 = 8` colonnes invalides débutant à `s % 4 == 2` — et des ponts valides débutant à `r % 4 == 2` de hauteur multiple de `4`.

## 3. Limites

- Le maillage source normalisé (`samples/PHercParis4/intermediate/tifxyz_normalized/20260623143441-w038-045`) renvoie `HTTP 403` sur `data.aws.ash2txt.org` : la lacune d'une colonne dans la grille source est donc une **hypothèse étayée** par la phase `s % 4 == 2`, la régression et les ponts partagés, et non une preuve directe sur le fichier intermédiaire.
- Les 26 ponts partagés (`y ≥ 200`) ont été comparés sur la première colonne `s` de chaque bande, pas sur l'ensemble des 8 colonnes.
- Le maillage de contrôle du 1er juillet (`20260701183126-on-20260411134726-2.4um.tifxyz`, `Last-Modified: 2026-07-02`, postérieur à `51f4d7c3 Merge spiral into main #1088`) a été vérifié accessible (`HTTP 200`, `137,7 Mo`) mais non téléchargé ; l'auteur de `#2923` indique qu'il ne présente aucune bande.

## 4. Décision stratégique et projet de commentaire externe

- **Potentiel de PR corrective dans `ScrollPrize/villa` `main` :** **limité sur `#2923` seul** (l'ancien chemin `k = 4` a déjà été retiré par `#2358`, et le maillage du 23 juin a été remplacé dès le 1er juillet).
- **Publication externe proposée (pour arbitrage d'Abdoulaye, après validation ChatGPT) :**

> Independent quantitative check on `20260623143441-on-20260411134726-2.4um.tifxyz` (`x.tif`, `y.tif`, `z.tif`, 2376 × 9268):
>
> - **100% of interior 8-column invalid runs (`103 / 103` unique starts, `717,456` cells total) start at `s % 4 == 2`.**
> - **43 recurring stripes (`≥ 1,000` rows each, in `x ∈ [4670, 8142]`) account for `99.73%` (`715,536 / 717,456`) of those 8-column cells.**
> - Mapping each stripe start to a `1/4`-scale index `c_src = (s - 2) // 4 + 1` (`1168..2036`) yields an exact linear spacing `c_src(k) = round(20.6765 * k + 1167.91)` (max residual `0.499` columns).
> - On the first column `s` of each of the 43 stripes (`y ≥ 200`), all 43 share the exact same 26 valid row bridges (heights 4 or 8 px, all starting at `r % 4 == 2`).
>
> This signature is consistent with single-column invalidations in the `1/4`-scale source grid expanded into 8-column stripes (`2 × 4`, phase `s % 4 == 2`) by the legacy `k = 4` pixel-center bilinear resampling `u = (j + 0.5) / 4 - 0.5` (`vc_transform_geom`, removed in #2358). We could not verify the intermediate source mesh directly (`HTTP 403` on `intermediate/tifxyz_normalized/`), so this remains a supported hypothesis rather than a direct check of the source file.
