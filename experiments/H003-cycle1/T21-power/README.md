# T21 — Puissance indicative H003 cycle 1 (AURA)

**Indicatif, non gelé.** Variances/effets **explicitement hypothétiques**. Calibration H002 (un papyrus, une fenêtre). Fourchette, pas une garantie ; variance spatiale réelle à mesurer sur le réglage H003.

## Objet
MDE + blocs utiles pour effet **+0,02 F0.5**, puissance **80 %**, alpha **5 %**, critère **borne basse IC95 apparié > 0** (vs B1) ; scénarios dépendance spatiale / prévalence / hétérogénéité.

## Calibration H002 (comptages appariés réels)
Bootstrap blocs (seed 20261210, 10000 tirages), `glm_combination`−`B1` (proxy ; G1 non évalué sur H002) :
- **128 px / 80 blocs : SE 0,01543 → MDE80 ≈ 0,0432**
- **256 px / 24 blocs : SE 0,01726 → MDE80 ≈ 0,0483**

**H002 sous-dimensionné pour 0,02** (MDE ~0,043 ≫ 0,02 ; puissance ~0,25).

## Modèle (approx normale, hypothèses)
`v0=SE128²×80=0,01905` ; `SE²=(v0×DE_spat×f_prev/B_p+τ²)/P` ; `DE_spat=(1+ρ)/(1−ρ)` (AR(1) 1D hypothétique) ; `f_prev=p0(1−p0)/(p(1−p))`, p0=0,2661 (binomial hypothétique) ; `MDE80=2,8016×SE`. **Le bloc est l'unité de resampling** ; pixels/tuiles voisines ne sont PAS des répétitions indépendantes.

## Scénarios homogènes (τ=0), blocs 128 px requis/papyrus
| Scénario | B_req/p | surf/H002 | MDE@80 | power@80 | power@B_req |
|---|---|---|---|---|---|
| 1 papyrus ρ0 prev26,6% | 374 | 4,7× | 0,0432 | 0,255 | 0,799 |
| 1 papyrus ρ0.3 prev26,6% | 694 | 8,7× | 0,0589 | 0,163 | 0,800 |
| 1 papyrus ρ0.6 prev26,6% | 1495 | 18,7× | 0,0865 | 0,100 | 0,799 |
| 2 papyri ρ0.3 prev10% | 753 | 9,4× | 0,0614 | 0,148 | 0,802 |
| 2 papyri ρ0.3 prev26,6% | 347 | 4,3× | 0,0417 | 0,264 | 0,803 |
| 2 papyri ρ0.6 prev10% | 1622 | 20,3× | 0,0901 | 0,087 | 0,802 |

Power@B_req ≈ 0,80 validée MC (4000 sims). power@80 = taille H002.

## Hétérogénéité inter-papyrus (risque majeur)
| τ | P requis population | B_req/p (2 papyri) |
|---|---|---|
| 0,005 | ≥0,5 | 998 |
| 0,010 | ≥2,0 | 39865 |
| 0,020 | ≥7,8 | inf |

**Population** : τ≥~0,010 → 2 papyri insuffisants (plancher τ²/P > cible) ; il faut **plus de papyri**. **Conditionnel** (plan H003) : l'IC intra-région ne couvre pas τ² → **sous-couvre** si hétérogène (faux positifs). Valide seulement si homogène (à tester).

## Commande
`python experiments/H003-cycle1/T21-power/t21_power.py --mc 4000 --seed 20261210 --target 0.02`

## Limites
H002 = un papyrus → fourchette indicative. Dépendance 2D réelle, prévalence, hétérogénéité à mesurer sur le **réglage** H003 (jamais le test). Approx normale validée MC sur homogène ; `f_prev`/`DE_spat` = hypothèses, pas des mesures.

## Recommandations T22
1. Dimensionner sur la variance du réglage H003 (pas H002 seul) ; ~400–1600 blocs 128 px/papyrus selon ρ/prévalence, ou pilote descriptif séparé.
2. Tester l'homogénéité inter-papyrus ; sinon plus de papyri ou IC resamplant papyri (dégénéré à 2). Pas de généralisation population à 2 papyri.
3. Prévalence appariée ou métrique invariante ; pré-enregistrer la prévalence test (échec H002 26,6%→10%).
4. Critère delta≥0,02 ET borne basse IC95>0 vs B1 + supériorité vs tout-encre (secondaire). Pas d'équivalence si non significatif.
5. Une seule hypothèse G1−B1 ; pas de grille improvisée ; pas de nouveau cycle d'une famille sur le même test.

— AURA
