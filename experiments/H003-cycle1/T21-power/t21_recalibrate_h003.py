#!/usr/bin/env python3
"""T21 recalibrage H003 (Homere) — puissance sur le reglage H003 reel.

Ancrage : prevalences de REGLAGE H003 (manifestes #64, 4 regions / 2 papyri),
geometrie reelle (64 tuiles test/region a 128px, 2 regions/papyrus, 2 papyri).
La variance par bloc reste un PROXY H002 (V0=SE128^2*80, prevalence test H002
0.100381), mis a l'echelle de prevalence H003 ; elle sera remplacee par le SE
bootstrap reel du reglage H003 au gel T33. La prevalence TEST H003 est aveugle
(non lue) : le reglage sert d'hypothese de planification, pas de mesure test.

Estimand : moyenne equiponderee par papyrus du micro-F0.5 appari (G1-B1).
SE_mean = sqrt(sigma_b^2 * DE / B_pp) / sqrt(P), B_pp blocs/papyrus, P papyri.
MDE80 (CI-seul, borne basse IC95>0) = 2.8016 * SE_mean.
DE=(1+rho)/(1-rho) hypothetique (1D) ; a mesurer sur reglage H003.

Usage : python t21_recalibrate_h003.py
"""
import math
Z = 1.959964 + 0.841621
SE128_H002, B_H002, PREV_H002_TEST = 0.01543, 80, 0.100381
V0 = SE128_H002**2 * B_H002            # proxy variance*blocs (H002 test)
# Manifestes H003 #64 (reglage), verifies :
REG = {  # region: (papyrus, tune_prevalence, test_tiles_128, test_sup_px)
 "P4-R1":   ("P4",   0.263383, 64, 986928),
 "P4-R2":   ("P4",   0.235036, 64, 1048576),
 "P1667-R1":("P1667",0.224345, 64, 1021545),
 "P1667-R2":("P1667",0.321117, 64, 698146),
}
def fprev(p): return PREV_H002_TEST*(1-PREV_H002_TEST)/(p*(1-p))
def main():
    pap = {}
    for rid,(p,prev,tt,px) in REG.items():
        pap.setdefault(p, []).append((prev,tt))
    print("Papyri:", {p:len(v) for p,v in pap.items()})
    B_pp = sum(tt for _,tt in pap["P4"])   # blocs 128px/papyrus (2 regions x 64)
    P = len(pap)
    prev_pp = {p: sum(prev for prev,_ in v)/len(v) for p,v in pap.items()}
    prev_mean = sum(prev_pp.values())/P
    print(f"Blocs 128px/papyrus B_pp={B_pp}, P={P}, prevalence reglage moy={prev_mean:.4f} (par papyrus {prev_pp})")
    sigma_b2 = V0 * fprev(prev_mean)
    print(f"sigma_b^2 proxy (prevalence reglage {prev_mean:.3f}) = {sigma_b2:.5f}")
    print(f"{'rho':>5s} {'DE':>6s} {'SE_mean':>9s} {'MDE80':>8s} {'power@0.02':>11s}")
    for rho in (0.0,0.3,0.6):
        de=(1+rho)/(1-rho); se=math.sqrt(sigma_b2*de/B_pp)/math.sqrt(P)
        mde=Z*se
        # power CI-seul a effet vrai 0.02 : P(borne basse>0)=P(delta_hat>1.96 se), delta_hat~N(0.02,se^2)
        z=(1.959964*se-0.02)/se
        pw=1-0.5*(1+math.erf(z/math.sqrt(2)))
        print(f"{rho:5.1f} {de:6.2f} {se:9.5f} {mde:8.4f} {pw:11.3f}")
    print("\nLecture : a rho0 (DE1) MDE~0.0165<0.02 (puissant) ; rho0.3 marginal ; rho0.6 sous-puissant.")
    print("Le DE reel et le SE bootstrap du reglage H003 doivent etre mesures au gel T33 (proxy H002 entre-temps).")
    print("Prevalence TEST aveugle : le reglage est une hypothese de planification, pas une mesure test.")
    print("Conjoint (delta>=0.02 ET borne basse>0) : puissance <=50% a effet vrai 0.02 (cf T21 v2).")
if __name__=="__main__":
    main()
