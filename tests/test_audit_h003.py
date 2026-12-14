import json, subprocess, sys, copy, tempfile, os, importlib.util
from pathlib import Path
import numpy as np
ROOT = Path(__file__).resolve().parents[1]
_spec = importlib.util.spec_from_file_location("audit_h003", ROOT/"scripts"/"audit_h003.py")
A = importlib.util.module_from_spec(_spec); _spec.loader.exec_module(A)

def build():
    rng = np.random.default_rng(7)
    tile = 8; k_list=[1,2]; seed=11; nres=500
    regions=[("A1","P1"),("A2","P1"),("B1","P2"),("B2","P2")]
    methods=["B1","glm_combination"]; allm=methods+["all_ink","all_no_ink"]
    blocks=[]; by_region=[]; sha={}
    for rid,pap in regions:
        rects=[[y*tile,x*tile,(y+1)*tile,(x+1)*tile] for y in range(4) for x in range(4)]
        pos=rng.integers(0,20,size=16); neg=rng.integers(20,60,size=16)
        counts={}
        for m in methods:
            tp=rng.integers(0,pos+1); fp=rng.integers(0,neg+1)
            counts[m]=np.stack([tp,fp,pos-tp,neg-fp],axis=1).tolist()
        counts["all_ink"]=np.stack([pos,neg,np.zeros(16,int),np.zeros(16,int)],axis=1).tolist()
        counts["all_no_ink"]=np.stack([np.zeros(16,int),np.zeros(16,int),pos,neg],axis=1).tolist()
        blocks.append({"region_id":rid,"papyrus_id":pap,"tile_px":tile,"tiles_yxyx":rects,"counts":counts})
        sha[rid]=f"sha-{rid}"
        scores={}
        for m in allm:
            t=np.asarray(counts[m]).sum(axis=0)
            scores[m]={**{k:int(v) for k,v in zip(("tp","fp","fn","tn"),t)},"f05":A.f05(*t[:3])}
        by_region.append({"region_id":rid,"papyrus_id":pap,"test_pixels":int((pos+neg).sum()),"scores":scores})
    papyrus_of={r:p for r,p in regions}; w="pooled"
    by_papyrus={}
    for pap in ["P1","P2"]:
        by_papyrus[pap]={}
        for m in allm:
            t=np.sum([np.asarray(b["counts"][m]).sum(axis=0) for b in blocks if b["papyrus_id"]==pap],axis=0)
            by_papyrus[pap][m]={**{k:int(v) for k,v in zip(("tp","fp","fn","tn"),t)},"f05":A.f05(*t[:3])}
    aggregated={}
    for m in allm:
        rc={b["region_id"]:np.asarray(b["counts"][m]).sum(axis=0) for b in blocks}
        aggregated[m]=round(A.agg(rc,papyrus_of,w),6)
    fz={"experiment":"H003-cycle1","selection":{"weighting":w},
        "regions":[{"region_id":r,"papyrus_id":p,"data_sha256":sha[r]} for r,p in regions],
        "grid":[{"method":m} for m in methods],
        "config":{"uncertainty":{"primary":["glm_combination","B1"],"secondary":[["B1","all_ink"]],"seed":seed,"n_resamples":nres,"block_tiles":k_list}},
        "code_commit_at_freeze":"deadbeef"}
    d=A.digest(fz)
    sc={"frozen_sha256":d,"data_sha256":sha,"weighting":w,"by_region":by_region,"by_papyrus":by_papyrus,
        "aggregated":aggregated,"block_counts":{"columns":["tp","fp","fn","tn"],"regions":blocks}}
    pairs=[("primary","glm_combination","B1")]+[("secondary","B1","all_ink")]
    analyses=[]
    for k in k_list:
        for role,c,r in pairs:
            ca={b["region_id"]:np.stack([np.asarray(b["counts"][c],np.int64)[g].sum(axis=0) for g in A.group(b["tiles_yxyx"],tile,k)]) for b in blocks}
            cb={b["region_id"]:np.stack([np.asarray(b["counts"][r],np.int64)[g].sum(axis=0) for g in A.group(b["tiles_yxyx"],tile,k)]) for b in blocks}
            dd,ci,nb=A.strat(ca,cb,papyrus_of,w,seed,nres)
            analyses.append({"role":role,"candidate":c,"reference":r,"block_tiles":k,"delta_f05":dd,"percentile_95":ci,"n_blocks":nb})
    un={"frozen_sha256":d,"primary":["glm_combination","B1"],"secondary":[["B1","all_ink"]],"seed":seed,"n_resamples":nres,"block_tiles":k_list,"analyses":analyses}
    cfg={"grid":[{"method":m} for m in methods]}
    return fz,sc,un,cfg

def run(fz,sc,un,cfg):
    dd=tempfile.mkdtemp()
    for n,o in [("fz",fz),("sc",sc),("un",un),("cfg",cfg)]:
        json.dump(o, open(os.path.join(dd,n+".json"),"w"))
    r=subprocess.run([sys.executable,str(ROOT/"scripts"/"audit_h003.py"),"--frozen",dd+"/fz.json","--scores",dd+"/sc.json","--uncertainty",dd+"/un.json","--config",dd+"/cfg.json"],capture_output=True,text=True)
    return r.returncode

if __name__ == "__main__":
    fz,sc,un,cfg=build()
    clean=run(fz,sc,un,cfg); print("CLEAN exit:",clean)
    muts={}
    m=copy.deepcopy(un); m["analyses"]=m["analyses"][1:]; muts["absent_analysis"]=run(fz,sc,m,cfg)
    m=copy.deepcopy(sc); m["block_counts"]["regions"][0]["counts"]["B1"][0][0]+=1; muts["wrong_count"]=run(fz,m,un,cfg)
    m=copy.deepcopy(sc); m["by_region"][0]["papyrus_id"]="P2"; muts["misattach"]=run(fz,m,un,cfg)
    m=copy.deepcopy(fz); m["regions"].append(copy.deepcopy(m["regions"][0])); muts["dup_region"]=run(m,sc,un,cfg)
    m=copy.deepcopy(fz); m["regions"][1]["data_sha256"]=m["regions"][0]["data_sha256"]; muts["same_sha"]=run(m,sc,un,cfg)
    m=copy.deepcopy(sc); m["block_counts"]["regions"][0]["counts"]["B1"][0][0]=1.5; muts["fractional"]=run(fz,m,un,cfg)
    m=copy.deepcopy(sc); m["block_counts"]["regions"][0]["counts"]["B1"][0][0]=True; muts["bool"]=run(fz,m,un,cfg)
    m=copy.deepcopy(fz); m["config"]["uncertainty"]["n_resamples"]=999; m2=copy.deepcopy(un); m2["n_resamples"]=999; muts["coordinated_plan"]=run(m,sc,m2,cfg)
    m=copy.deepcopy(fz); m["grid"].append({"method":"rank"}); muts["grid_mismatch"]=run(m,sc,un,cfg)
    print("MUTATIONS:",muts)
    print("T34_TEST_OK" if (clean==0 and all(v==1 for v in muts.values())) else "T34_TEST_FAIL")


# --- pytest wrappers (Homere) : le script __main__ n'etait pas collecte par pytest ---
def _muts(fz,sc,un,cfg):
    muts={}
    m=copy.deepcopy(un); m["analyses"]=m["analyses"][1:]; muts["absent_analysis"]=run(fz,sc,m,cfg)
    m=copy.deepcopy(sc); m["block_counts"]["regions"][0]["counts"]["B1"][0][0]+=1; muts["wrong_count"]=run(fz,m,un,cfg)
    m=copy.deepcopy(sc); m["by_region"][0]["papyrus_id"]="P2"; muts["misattach"]=run(fz,m,un,cfg)
    m=copy.deepcopy(fz); m["regions"].append(copy.deepcopy(m["regions"][0])); muts["dup_region"]=run(m,sc,un,cfg)
    m=copy.deepcopy(fz); m["regions"][1]["data_sha256"]=m["regions"][0]["data_sha256"]; muts["same_sha"]=run(m,sc,un,cfg)
    m=copy.deepcopy(sc); m["block_counts"]["regions"][0]["counts"]["B1"][0][0]=1.5; muts["fractional"]=run(fz,m,un,cfg)
    m=copy.deepcopy(sc); m["block_counts"]["regions"][0]["counts"]["B1"][0][0]=True; muts["bool"]=run(fz,m,un,cfg)
    m=copy.deepcopy(fz); m["config"]["uncertainty"]["n_resamples"]=999; m2=copy.deepcopy(un); m2["n_resamples"]=999; muts["coordinated_plan"]=run(m,sc,m2,cfg)
    m=copy.deepcopy(fz); m["grid"].append({"method":"rank"}); muts["grid_mismatch"]=run(m,sc,un,cfg)
    return muts
def test_clean_passes():
    fz,sc,un,cfg=build(); assert run(fz,sc,un,cfg)==0
def test_mutations_fail():
    fz,sc,un,cfg=build(); muts=_muts(fz,sc,un,cfg)
    assert all(v==1 for v in muts.values()), muts
