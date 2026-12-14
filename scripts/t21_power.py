"""T21 v2.1 (Homere) — puissance H003. Corrige revue ChatGPT (#57) + bug ancrage.
V0 calibre sur comptes TEST H002 (prev 0.100381) ; f_prev ancre a P0=0.100381.
Prev (prevalence cible) et P (nb papyri) sont DISTINCTS : per_papyrus = n_total/P.
Puissance conjointe declaree non estimee (scenarios correles tout-encre requis).
Estimand papyri fixes (IC conditionnel) vs population (tau^2/P). Sensibilite 256 + total/cout.
Modele dependance 1D DE=(1+rho)/(1-rho) hypothetique.
"""
import math, json
Z95, Z80 = 1.959964, 0.841621
P_TEST = 0.100381
SE128, N128, PX128 = 0.015532, 80, 16384
SE256, N256, PX256 = 0.017189, 24, 65536
V0 = {128: SE128**2*N128, 256: SE256**2*N256}
def f_prev(prev, P0=P_TEST): return (P0*(1-P0))/(prev*(1-prev))
def DE(rho): return (1+rho)/(1-rho)
def n_total(delta, prev, rho, blk):
    return ((Z95+Z80)**2 * V0[blk] * f_prev(prev) * DE(rho)) / delta**2
rows=[]
for blk,PX in ((128,PX128),(256,PX256)):
    for rho in (0.0,0.3,0.6):
        for P in (1,2):
            nt=n_total(0.02,P_TEST,rho,blk); npp=nt/P
            rows.append({"blk":blk,"rho":rho,"P":P,"prev":P_TEST,
                         "n_per_papyrus":int(math.ceil(npp)),"n_total":int(math.ceil(nt)),
                         "Mpx_total":round(nt*PX/1e6,1)})
print(json.dumps(rows,indent=1))
print("JOINT_POWER: non estimee (scenarios correles tout-encre requis); a effet 0.02, P(primaire bas>0)~0.5")
print("ESTIMAND: papyri fixes -> IC conditionnel; population -> + tau^2/P (IC distinct).")
