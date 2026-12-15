"""T21 v2 (Homere) — puissance H003. Corrige la revue ChatGPT (#57, tete d3fc72b).
Correction P1 : V0 est calibre sur les comptes TEST H002 (prevalence 0.100381) ;
le facteur binomial de prevalence est ancre a P0=0.100381 (coherent avec V0),
et NON a 0.2661 (reglage) qui double-countait la variance a 10 %.
Ajouts : puissance conjointe (declaree non estimee sans scenarios correles tout-encre),
estimand papyri fixes (IC conditionnel) vs population (tau^2/P), sensibilite 256,
total sur P papyri + cout surface. Modele de dependance 1D DE=(1+rho)/(1-rho) hypothetique.
"""
import math, json
Z95, Z80 = 1.959964, 0.841621
P_TEST, P_TUNE = 0.100381, 0.2661
SE128, N128, PX128 = 0.015532, 80, 16384
SE256, N256, PX256 = 0.017189, 24, 65536
V0 = {128: SE128**2*N128, 256: SE256**2*N256}
def f_prev(P, P0=P_TEST): return (P0*(1-P0))/(P*(1-P))
def DE(rho): return (1+rho)/(1-rho)
def n_total(delta, P, rho, blk, prev=P_TEST):
    # total de blocs pour l'effet (independant du nb de papyri) ; f_prev ancre TEST
    return ((Z95+Z80)**2 * V0[blk] * f_prev(prev) * DE(rho)) / delta**2
rows=[]
for blk,PX in ((128,PX128),(256,PX256)):
    for rho in (0.0,0.3,0.6):
        for P in (1,2):
            nt=n_total(0.02,P,rho,blk); npp=nt/P
            rows.append({"blk":blk,"rho":rho,"P":P,"n_per_papyrus":int(math.ceil(npp)),
                         "n_total":int(math.ceil(nt)),"Mpx_total":round(nt*PX/1e6,1)})
# puissance conjointe : au vrai effet 0.02, P(borne basse IC95>0)~0.5 (MDE80~0.043>0.02)
# la regle conjointe (+ tout-encre) n'a pas 80% de puissance ; non estimee sans scenarios correles.
print(json.dumps(rows,indent=1))
print("JOINT_POWER: non estimee (scenarios correles tout-encre requis) ; a effet 0.02, P(primaire bas>0)~0.5")
print("ESTIMAND: papyri fixes -> IC conditionnel ; population -> + tau^2/P (IC distinct). Pas de sous-couverture declaree du seul fait d'effets heterogenes.")
