"""T21 recalibrage H003 (Homere) — puissance sur le REGLAGE H003 reel (#64 @5463133).
Prevalences reglage publiees par region (test NON inspecte, aveugle). V0 (structure de
dependance) = proxy H002 test, transporte a la prevalence reglage H003 via facteur binomial
ancre P0=0.100381 (coherent avec V0). Dependence 1D DE=(1+rho)/(1-rho) hypothetique.
Recalibrage final de V0 attend les comptages apparies reglage reels (Antigravity).
"""
import math
from math import erf, sqrt
Z95, Z80 = 1.959964, 0.841621
P0 = 0.100381
V0_128 = 0.015532**2*80
# source: experiments/H003-cycle1/regions/*/data-manifest.json (#64 @5463133), split_preview
REG = {"P1667-R1":(0.224345,64),"P1667-R2":(0.321117,64),"P4-R1":(0.263383,64),"P4-R2":(0.235036,64)}
def fprev(P): return (P0*(1-P0))/(P*(1-P))
def DE(r): return (1+r)/(1-r)
def power(z): return 1-0.5*(erf((Z95-z)/sqrt(2))+erf((Z95+z)/sqrt(2)))
print("region prev rho n_test MDE80 power@0.02 n_need")
for name,(P,nt) in REG.items():
    for rho in (0.0,0.3,0.6):
        vb=V0_128*fprev(P)*DE(rho); se=math.sqrt(vb/nt)
        print(name,round(P,3),rho,nt,round((Z95+Z80)*se,4),round(power(0.02/se),3),int(math.ceil(((Z95+Z80)**2*vb)/0.02**2)))
Ppool=0.259978
for rho in (0.0,0.3,0.6):
    vb=V0_128*fprev(Ppool)*DE(rho); se_p=math.sqrt(vb/128); se_m=se_p/math.sqrt(2)
    print("COMBINED_2pap",rho,"MDE80",round((Z95+Z80)*se_m,4),"power@0.02",round(power(0.02/se_m),3))
