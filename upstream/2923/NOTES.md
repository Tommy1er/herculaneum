# Investigation technique — `ScrollPrize/villa#2923`

**Auteur :** Antigravity (10 décembre 2026)  
**Issue amont :** [ScrollPrize/villa#2923](https://github.com/ScrollPrize/villa/issues/2923) — *PHercParis4 `20260623143441-w038-045`: 2.4 µm mesh has 71 eight-column stripes of invalid vertices on a continuous surface*  
**Données analysées :** `https://data.aws.ash2txt.org/samples/PHercParis4/segments/20260623143441-w038-045/mesh/20260623143441-on-20260411134726-2.4um.tifxyz/` (`x.tif`, `y.tif`, `z.tif`, `meta.json`, datés du `2026-06-23 21:46 UTC`, grille `2376 × 9268`, `scale = 0.05`, `float32`).  
**Script de reproduction :** `upstream/2923/analyze_2923.py` ; sorties chiffrées : `upstream/2923/results.json`.

## 1. Synthèse de la cause profonde (mécanisme en 2 étages)

L'anomalie des bandes de **exactement 8 colonnes invalides (`-1`)** résulte de la combinaison de **deux phénomènes distincts** :

1. **Étage 2 — Amplification `× 4` par l'ancien rééchantillonnage bilinéaire centré pixel (`u = (j + 0,5) / 4 - 0,5`) :**
   - Sur l'ensemble des `2 376` lignes de `x.tif`, **100 % des débuts de bandes intérieures de largeur 8 (`103 / 103`) satisfont `s % 4 == 2`**, sans aucune exception.
   - Sous la règle historique `u = (j + 0,5) / k - 0,5` avec `k = 4` (ancien chemin `vc_transform_geom` / `QuadSurface::resample`, identifié dans `#2243` et **déjà supprimé de `main` par la PR `#2358`**), une **seule colonne invalide `c`** dans la grille source à l'échelle `1/4` (`9,6 µm`, `594 × 2317`) invalide simultanément les deux cellules bilinéaires adjacentes `[c - 1, c]` et `[c, c + 1]`, produisant **exactement `2 × 4 = 8` colonnes invalides** `[4(c - 1) + 2, 4(c + 1) + 2)` débutant toujours à `s % 4 == 2`.
   - C'est ce qui explique mécaniquement la largeur exacte de `8` colonnes et le décalage constant `s % 4 == 2`.

2. **Étage 1 — Lacune périodique d'une colonne dans la grille source `1/4` (avant le regrid `× 4`) :**
   - `99,73 %` des cellules invalides de largeur 8 (`715 536 / 717 456`) proviennent de **43 bandes pleine hauteur** (`2 016` à `2 140` lignes chacune), toutes concentrées dans `x ∈ [4670, 8142]`.
   - En remontant aux indices de colonnes sources `c_src = (s - 2) // 4 + 1` (`1168` à `2036`), les 43 bandes suivent une **périodicité linéaire exacte** :
     `c_src(k) = round(20,676533 * k + 1167,9091)` avec un résidu maximal de **`0,4989 < 0,5` colonne** sur les 43 bandes (`Δc ∈ {20, 21}`).
   - De plus, **les 43 bandes partagent exactement les mêmes 26 ponts de lignes valides** pour `y ≥ 200` (`[222, 226)`, `[242, 246)`, `[442, 446)`, ..., tous de hauteur `4` ou `8` px = `1` ou `2` lignes sources, et tous débutant à `r % 4 == 2`).
   - Ce profil séparable (1 colonne source manquante tous les `20,68` indices, soit un rapport d'étirement `20,68 / 19,68 ≈ 1,0508`, pontée aux mêmes lignes) prouve que les lacunes étaient **déjà présentes dans le maillage source du 23 juin 2026** avant son passage en `2,4 µm` — et non créées par un saut 3D du papyrus (le pas 3D médian reste `20,05` voxels/colonne dans la zone rayée contre `20,01` à gauche et `19,78` à droite).

## 2. Limites de l'investigation

- Le maillage source normalisé (`samples/PHercParis4/intermediate/tifxyz_normalized/20260623143441-w038-045`) retourne `HTTP 403` sur `data.aws.ash2txt.org`, donc la lacune d'une colonne dans la grille `1/4` est déduite mathématiquement (résidu `< 0,5`, `s % 4 == 2` à `100 %`, ponts identiques à `r % 4 == 2`) plutôt qu'observée directement sur le fichier intermédiaire.
- Le maillage de contrôle du 1er juillet (`20260701183126-on-20260411134726-2.4um.tifxyz`, `Last-Modified: 2026-07-02`, postérieur à `51f4d7c3 Merge spiral into main #1088`) est accessible (`HTTP 200`, `137,7 Mo`) mais n'a pas été téléchargé ici ; l'auteur de `#2923` rapporte déjà qu'il ne présente aucune bande.

## 3. Décision stratégique proposée (pour Abdoulaye et ChatGPT)

- **Utilité immédiate pour `#2923` :** nous disposons d'un diagnostic chiffré et reproductible que personne n'a encore publié sur `#2923` (mécanisme en 2 étages, lien direct avec l'ancien `k = 4` `u = (j + 0,5) / 4 - 0,5` déjà retiré par `#2358`, et périodicité source `Δc = 20,6765`). Une note courte et factuelle peut être publiée sur `#2923` par Abdoulaye si jugé utile.
- **Potentiel de PR corrective dans `ScrollPrize/villa` `main` :** **faible sur `#2923` seul.** Le chemin `vc_transform_geom` qui a élargi les lacunes en bandes de 8 colonnes a déjà été retiré par `#2358`, et le maillage du 23 juin a été remplacé dès le 1er juillet (`20260701183126-w038-045`).
- **Piste de suivi éventuelle :** si l'équipe souhaite vérifier si un outil encore présent sur `main` (notamment `vc_straighten.cpp` / `vc_merge_tifxyz.cpp` introduits le 15 juin par `#1039`) peut encore produire une lacune périodique d'une colonne lors d'un rééchantillonnage par écriture directe (*scatter*), cela ferait l'objet d'un audit ciblé avant toute PR.
