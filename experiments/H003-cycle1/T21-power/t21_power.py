#!/usr/bin/env python3
"""T21 — Puissance indicative H003 cycle 1 (AURA). MDE + blocs utiles pour
effet +0.02 F0.5, puissance 80%, alpha 5%, critere borne basse IC95 appari > 0.
Calibration H002 (comptages apparies reels, bootstrap blocs, seed 20261210,
10000 tirages) : 128px/80 blocs SE=0.01543 (MDE80~0.0432) ; 256px/24 blocs
SE=0.01726 (MDE80~0.0483). H002 sous-dimensionne pour 0.02.
Modele normal, variances EXPLICITEMENT HYPOTHETIQUES :
  v0=SE128^2*80 ; SE^2=(v0*DE_spat*f_prev/B_p+tau2)/P
  DE_spat=(1+rho)/(1-rho) (AR(1) 1D hypothetique) ; f_prev=p0(1-p0)/(p(1-p))
  MDE80=2.8016*SE. Le bloc est l'unite de resampling (pixels/tuiles voisines
  ne sont PAS des repetitions independantes).
Deux inferrences : CONDITIONNELLE (2 papyri, IC intra-region ne couvre pas
tau2 -> sous-couvre si heterogene) ; POPULATION (inclut tau2/P ; 2 papyri et
tau2>=~0.010 -> plancher depasse 0.02, il faut plus de papyri).
Transposabilite limitee (H002=1 papyrus) ; fourchette indicative, variance
reelle a mesurer sur reglage H003.
Usage : python t21_power.py [--mc 4000] [--seed 20261210] [--target 0.02]
"""
from __future__ import annotations
import argparse, math
import numpy as np
SE128, B128 = 0.01543, 80
V0 = SE128**2 * B128
Z975, Z80 = 1.959964, 0.841621
Z = Z975 + Z80
P0 = 0.2661
def design(rho, prev):
    de = (1+rho)/(1-rho) if rho < 1 else 1e9
    return de * (P0*(1-P0)/(prev*(1-prev)))
def se2(B_p,P,rho,prev,tau2): return (V0*design(rho,prev)/B_p + tau2)/P
def mde(B_p,P,rho,prev,tau2=0.0): return Z*math.sqrt(se2(B_p,P,rho,prev,tau2))
def req_Bp(target,P,rho,prev,tau2=0.0):
    rhs = target**2*P/Z**2 - tau2
    return V0*design(rho,prev)/rhs if rhs > 0 else float('inf')
def req_P(target,tau2): return Z**2*tau2/target**2 if tau2 > 0 else 1
def mc_power(delta,B_p,P,rho,prev,tau2,nsim,seed):
    rng=np.random.default_rng(seed); s2=V0*design(rho,prev)/B_p
    se_ci=math.sqrt(s2/P); ok=0
    for _ in range(nsim):
        tp=delta+rng.normal(0,math.sqrt(tau2),P) if tau2>0 else np.full(P,delta)
        est=tp+rng.normal(0,math.sqrt(s2),P)
        if est.mean()-Z975*se_ci>0: ok+=1
    return ok/nsim
def main(argv=None):
    ap=argparse.ArgumentParser()
    ap.add_argument("--mc",type=int,default=4000); ap.add_argument("--seed",type=int,default=20261210)
    ap.add_argument("--target",type=float,default=0.02); a=ap.parse_args(argv); t=a.target
    print(f"Calibration H002 : V0={V0:.5f}. MDE80 H002 (80 blocs 128px)={Z*SE128:.4f} >> {t} -> sous-puissant.")
    print(f"Cible {t}, puissance 80%, alpha 5%, critere borne basse IC95>0. Variances hypothetiques.\n")
    print("== Scenarios HOMOGENES (tau2=0) : blocs 128px requis par papyrus ==")
    print(f"{'scenario':36s} {'B_req/p':>8s} {'surf/H002':>10s} {'MDE@80':>8s} {'power@80':>9s} {'power@Breq':>11s}")
    hom=[("1 papyrus, rho0, prev26.6%",1,0.0,0.2661),("1 papyrus, rho0.3, prev26.6%",1,0.3,0.2661),
         ("1 papyrus, rho0.6, prev26.6%",1,0.6,0.2661),("2 papyri, rho0.3, prev10%",2,0.3,0.10),
         ("2 papyri, rho0.3, prev26.6%",2,0.3,0.2661),("2 papyri, rho0.6, prev10%",2,0.6,0.10)]
    for label,P,rho,prev in hom:
        Br=req_Bp(t,P,rho,prev); m80=mde(80,P,rho,prev)
        p80=mc_power(t,80,P,rho,prev,0.0,a.mc,a.seed)
        pBr=mc_power(t,max(2,int(math.ceil(Br))),P,rho,prev,0.0,a.mc,a.seed)
        print(f"{label:36s} {Br:8.0f} {Br/80:9.1f}x {m80:8.4f} {p80:9.3f} {pBr:11.3f}")
    print("\n== HETEROGENEITE inter-papyrus (risque protocolaire) ==")
    for tau in (0.005,0.01,0.02):
        Pmin=req_P(t,tau**2); Br2=req_Bp(t,2,0.3,0.10,tau**2)
        brs=f"{Br2:.0f}" if math.isfinite(Br2) else "inf"
        print(f"  tau={tau:.3f} : population P>={Pmin:.1f} ; 2 papyri B_req/p={brs} ; IC conditionnel sous-couvre si heterogene.")
    print("\nLecture : ~374 blocs 128px/papyrus (indep, prev26.6%) pour 0.02 a 80% ; ~694 (rho0.3),")
    print("~1495 (rho0.6) ; basse prevalence multiplie. Heterogeneite >=0.01 -> 2 papyri insuffisants")
    print("(population) + IC conditionnel sous-couvre. Fourchette indicative (H002=1 papyrus) ;")
    print("mesurer variance spatiale reelle sur reglage H003. T22 : tester homogeneite, ou plus de")
    print("papyri, ou IC resamplant papyri (degenere a 2) ; pas de generalisation population a 2 papyri.")
    return 0
if __name__ == "__main__":
    raise SystemExit(main())
