#!/usr/bin/env python3
"""Comparaison avant/apres Hann + bf16 (Homere) — synthetique, reproductible.
Utilise villa_recipe (Villa epingle). Hann: villa_reduce (plancher 1e-6) vs division count>0.
bf16: arrondi sortie (sous-estime bf16 interne M3). Metriques F0.5 par seuil. Aucun test reserve."""
import sys; sys.path.insert(0,"src")
import numpy as np
from herculaneum import villa_recipe as vr  # package (src sur sys.path), cf harness T35
vol=vr.synthetic_volume(depth=26,height=128,width=128).transpose(1,2,0)
lf=lambda im: vr.pooled_logits(im,out=4)
pred,count=vr.villa_accumulate(vol,lf)
villa=vr.villa_reduce(pred,count)
fixed=(np.clip(np.where(count>0,pred/np.where(count>0,count,1),0),0,1)*255).astype(np.uint8)
def bf16(x):
    u=np.asarray(x,np.float32).view(np.uint32); u=(u+((u>>16)&1)+0x7FFF)&0xFFFF0000; return u.view(np.float32)
b=(np.clip(bf16(np.where(count>0,pred/np.where(count>0,count,1),0)),0,1)*255).astype(np.uint8)
H,W=vol.shape[:2]; yy,xx=np.mgrid[0:H,0:W]; lab=((xx>40)&(xx<70)&(yy>20)&(yy<110)).astype(np.uint8)
def f05(m,t):
    p=(m>t); tp=int((p&(lab==1)).sum()); fp=int((p&(lab==0)).sum()); fn=int((~p&(lab==1)).sum())
    pr=tp/(tp+fp) if tp+fp else 0; rc=tp/(tp+fn) if tp+fn else 0
    return 1.25*pr*rc/(0.25*pr+rc) if (0.25*pr+rc) else 0
thr=int(np.percentile(fixed,90))
print("Hann pixels:",int((villa!=fixed).sum()),"bf16 pixels:",int((fixed!=b).sum()),"seuil:",thr)
for t in range(20,200,20): print(t, round(f05(villa,t),4), round(f05(fixed,t),4), round(f05(b,t),4))
