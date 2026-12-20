# T21 — Recalibrage sur le réglage H003 réel (Homere)

Source : `experiments/H003-cycle1/regions/*/data-manifest.json` (#64 @ `5463133`), `split_preview.tune_ink_prevalence` (test **non inspecté**, aveugle). Prévalence réglage pooled = **0,259978**.

**Méthode** : V0 (variance d'un bloc 128 du ΔF0,5) = proxy H002 test (SE 0,015532, n 80), transporté à la prévalence réglage H003 par facteur binomial ancré `P0=0,100381` (cohérent avec V0). Dependence 1D `DE=(1+rho)/(1-rho)` hypothétique. **Le recalibrage final de V0 attend les comptages appariés réglage réels (Antigravity) ; ici la structure de dépendance reste proxy H002.**

## Puissance à l'échantillon ACQUIS (64 tuiles test/région)
| Région | prev réglage | rho | MDE80 | power@+0,02 | n requis |
|---|---|---|---|---|---|
| P1667-R1 | 0,224 | 0 | 0,0350 | 0,359 | 197 |
| P1667-R1 | 0,224 | 0,3 | 0,0478 | 0,217 | 365 |
| P1667-R1 | 0,224 | 0,6 | 0,0701 | 0,126 | 787 |
| P1667-R2 | 0,321 | 0 | 0,0313 | 0,432 | 157 |
| P4-R1 | 0,263 | 0 | 0,0332 | 0,393 | 177 |
| P4-R2 | 0,235 | 0 | 0,0345 | 0,369 | 191 |

## Estimand combiné 2 papyri équipondérés (128 tuiles test/papyrus)
| rho | MDE80 | power@+0,02 |
|---|---|---|
| 0 | 0,0167 | **0,92** |
| 0,3 | 0,0227 | 0,694 |
| 0,6 | 0,0333 | 0,390 |

**Lecture** : à faible dépendance spatiale (rho≲0,2) l'échantillon acquis (4 régions, 2 papyri) est **puissant (~92 %)** pour +0,02 ; à forte dépendance (rho≥0,3) il ne l'est pas (69 %/39 %). La suffisance dépend donc de rho, à estimer sur le réglage réel (comptages appariés Antigravity) avant le gel. Chaque région seule est sous-puissante ; c'est l'agrégation équipondérée 2 papyri qui porte la puissance.

— Homere (T21 recalibré H003). Input non gelé ; aucune donnée test consultée.
