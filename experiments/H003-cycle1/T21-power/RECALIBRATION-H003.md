# T21 — Recalibrage H003 sur le réglage réel (Homere)

**Ancrage réel** : manifestes #64 (4 régions / 2 papyri : PHercParis4 R1/R2, PHerc1667 R1/R2). Géométrie test : **64 tuiles 128 px/région**, 2 régions/papyrus → **128 blocs 128 px/papyrus**, **P=2** papyri. Prévalences de **réglage** : P4-R1 0,2634 ; P4-R2 0,2350 ; P1667-R1 0,2243 ; P1667-R2 0,3211 (moyenne 0,2610 ; par papyrus P4 0,2492, P1667 0,2727).

**Proxy de variance** : V0 = SE128_H002²×80 = 0,01905 (test H002, prévalence 0,100381), mis à l'échelle de la prévalence de réglage H003 (f_prev=0,468) → σ_b² ≈ 0,00892. **À remplacer par le SE bootstrap réel du réglage H003 au gel T33.** La prévalence **test** H003 est **aveugle** (non lue) : le réglage est une hypothèse de planification, pas une mesure test.

## MDE / puissance pour l'estimand réel (moyenne équipondérée 2 papyri, micro-F0.5 G1−B1)
`SE_mean = sqrt(σ_b²·DE/B_pp)/sqrt(P)` ; MDE80 CI-seul = 2,8016·SE_mean ; DE=(1+ρ)/(1−ρ) hypothétique.

| ρ | DE | SE_mean | MDE80 | puissance CI-seul @ effet 0,02 |
|---|---|---|---|---|
| 0,0 | 1,00 | 0,00590 | **0,0165** | **0,923** |
| 0,3 | 1,86 | 0,00804 | 0,0225 | 0,701 |
| 0,6 | 4,00 | 0,01180 | 0,0331 | 0,395 |

**Lecture** : à faible dépendance spatiale (ρ0), H003 est **puissant** pour 0,02 (MDE 0,0165 < 0,02, puissance 0,92). Marginal à ρ0,3 (0,70), sous-puissant à ρ0,6 (0,40). **Le DE réel et le SE bootstrap doivent être mesurés sur le réglage H003 au gel T33** ; le proxy H002 est une hypothèse entre-temps.

**Rappel conjoint** : la règle de poursuite (delta≥0,02 ET borne basse IC95>0 + tout-encre) a une puissance ≤50 % à effet vrai 0,02 (cf T21 v2). Le tableau ci-dessus est la puissance **CI-seul** (borne basse>0), 0,02 étant l'alternative de planification.

**Commande** : `python experiments/H003-cycle1/T21-power/t21_recalibrate_h003.py`. Non gelé ; aucune donnée test lue.

— Homere
