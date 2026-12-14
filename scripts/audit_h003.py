#!/usr/bin/env python3
"""T34 (AURA) — independent multi-region audit of H003 cycle-1 results (T20 schema).
numpy + stdlib only; does NOT import the engine. Recomputes per-region/per-papyrus/
pooled F0.5 from raw tile counts, re-implements the stratified paired block bootstrap
(blocks resampled WITHIN each region, one RNG, region order preserved), verifies
region/papyrus attachment, distinct per-region SHA, frozen digest, pre-registration +
weighting vs the frozen config, analysis completeness, raw counts domain (reject
float/bool), per-tile pairing, and antisymmetry. Exit 0 all pass, 1 any failure.
"""
from __future__ import annotations
import argparse, hashlib, json, sys
import numpy as np
BASELINES = {"all_ink", "all_no_ink"}
COLS = ("tp", "fp", "fn", "tn")
def f05(tp, fp, fn):
    den = 1.25*tp + fp + 0.25*fn
    return float(1.25*tp/den) if den else 0.0
def digest(f):
    return hashlib.sha256(json.dumps(f, sort_keys=True, separators=(",",":"), ensure_ascii=True).encode("ascii")).hexdigest()
def agg(counts, papyrus_of, weighting):
    rs = list(counts)
    if weighting == "pooled":
        return f05(*np.sum([counts[r] for r in rs], axis=0)[:3])
    if weighting == "region":
        return float(np.mean([f05(*counts[r][:3]) for r in rs]))
    if weighting == "papyrus":
        p = {}
        for r in rs: p.setdefault(papyrus_of[r], []).append(counts[r])
        return float(np.mean([f05(*np.sum(v,axis=0)[:3]) for v in p.values()]))
    raise ValueError(weighting)
def group(rects, tile, k):
    g = {}
    for i,(y0,x0,_,_) in enumerate(rects): g.setdefault((y0//(tile*k), x0//(tile*k)), []).append(i)
    return [g[key] for key in sorted(g)]
def strat(ca, cb, papyrus_of, weighting, seed, n):
    rng = np.random.default_rng(seed)
    aa = {k: np.asarray(v, np.int64) for k,v in ca.items()}
    bb = {k: np.asarray(v, np.int64) for k,v in cb.items()}
    diffs = np.empty(n)
    for i in range(n):
        sa, sb = {}, {}
        for rid in aa:
            m = len(aa[rid]); ix = rng.integers(0, m, size=m)
            sa[rid], sb[rid] = aa[rid][ix].sum(axis=0), bb[rid][ix].sum(axis=0)
        diffs[i] = (f05(*np.sum(list(sa.values()),axis=0)[:3]) - f05(*np.sum(list(sb.values()),axis=0)[:3])) if weighting=="pooled" else (agg(sa,papyrus_of,weighting)-agg(sb,papyrus_of,weighting))
    lo,hi = np.quantile(diffs,[0.025,0.975])
    fa = {k: v.sum(axis=0) for k,v in aa.items()}; fb = {k: v.sum(axis=0) for k,v in bb.items()}
    d = (f05(*np.sum(list(fa.values()),axis=0)[:3]) - f05(*np.sum(list(fb.values()),axis=0)[:3])) if weighting=="pooled" else (agg(fa,papyrus_of,weighting)-agg(fb,papyrus_of,weighting))
    return d, [float(lo),float(hi)], {k:len(v) for k,v in aa.items()}
def main(argv=None):
    ap = argparse.ArgumentParser()
    ap.add_argument("--frozen", required=True); ap.add_argument("--scores", required=True)
    ap.add_argument("--uncertainty", required=True); ap.add_argument("--config", required=True)
    ap.add_argument("--tol", type=float, default=1e-6)
    a = ap.parse_args(argv)
    fz = json.load(open(a.frozen)); sc = json.load(open(a.scores)); un = json.load(open(a.uncertainty)); cfg = json.load(open(a.config))
    fails = []
    def chk(name, ok):
        if not ok: fails.append(name)
    frozen_grid = fz.get("grid") or fz.get("config", {}).get("grid")
    chk("frozen_grid_matches_config", frozen_grid == cfg.get("grid"))
    expect_methods = {g["method"] for g in (frozen_grid or cfg["grid"])} | BASELINES
    chk("methods_exact", set(sc["aggregated"]) == expect_methods)
    fregions = {r["region_id"]: r for r in fz["regions"]}
    chk("regions_no_dup", len(fregions) == len(fz["regions"]))
    byreg = sc["by_region"]
    if isinstance(byreg, list): byreg = {x["region_id"]: x for x in byreg}
    chk("regions_exact", set(byreg) == set(fregions))
    chk("papyrus_attach", all(byreg[r]["papyrus_id"] == fregions[r]["papyrus_id"] for r in byreg if r in fregions))
    shas = [fregions[r]["data_sha256"] for r in fregions]
    chk("sha_distinct", len(set(shas)) == len(shas))
    chk("sha_per_region", all(sc["data_sha256"].get(r) == fregions[r]["data_sha256"] for r in fregions))
    d = digest(fz)
    chk("frozen_digest_scores", sc.get("frozen_sha256") == d)
    chk("frozen_digest_unc", un.get("frozen_sha256") == d)
    def rawint(x): return isinstance(x, int) and not isinstance(x, bool) and x >= 0
    for br in sc["block_counts"]["regions"]:
        rid = br["region_id"]
        for m, rows in br["counts"].items():
            chk(f"rawint[{rid}/{m}]", all(rawint(v) for row in rows for v in row))
            arr = np.asarray(rows, dtype=np.int64); tot = arr.sum(axis=0)
            reg = byreg[rid]["scores"][m]
            chk(f"tile_sum[{rid}/{m}]", tot.tolist() == [reg[k] for k in COLS])
            chk(f"region_f05[{rid}/{m}]", abs(f05(*tot[:3]) - reg["f05"]) < a.tol)
            for m2, rows2 in br["counts"].items():
                t2 = np.asarray(rows2, dtype=np.int64)
                chk(f"pair_pos[{rid}/{m}/{m2}]", np.array_equal(t2[:,0]+t2[:,2], arr[:,0]+arr[:,2]))
                chk(f"pair_neg[{rid}/{m}/{m2}]", np.array_equal(t2[:,1]+t2[:,3], arr[:,1]+arr[:,3]))
    papyrus_of = {r: fregions[r]["papyrus_id"] for r in fregions}
    w = sc["weighting"]
    chk("weighting", w == fz["selection"]["weighting"])
    for m in expect_methods:
        if any(m not in byreg[r]["scores"] for r in byreg):
            chk(f"method_present[{m}]", False); continue
        rc = {r: np.asarray([byreg[r]["scores"][m][k] for k in COLS], np.int64) for r in byreg}
        chk(f"agg[{m}]", abs(agg(rc, papyrus_of, w) - float(sc["aggregated"][m])) < 1e-6)
        bp = {}
        for r in rc: bp.setdefault(papyrus_of[r], []).append(rc[r])
        for pap, v in bp.items():
            chk(f"bypap[{m}/{pap}]", abs(f05(*np.sum(v,axis=0)[:3]) - sc["by_papyrus"][pap][m]["f05"]) < a.tol)
    up = un.get("plan", un)
    fp_ = fz["config"]["uncertainty"]
    chk("plan_primary", up["primary"] == fp_["primary"])
    chk("plan_secondary", up.get("secondary",[]) == fp_.get("secondary",[]))
    chk("plan_seed", up["seed"] == fp_["seed"])
    chk("plan_n", up["n_resamples"] == fp_["n_resamples"])
    chk("plan_blocks", up["block_tiles"] == fp_["block_tiles"])
    pairs = [("primary", fp_["primary"][0], fp_["primary"][1])] + [("secondary", p[0], p[1]) for p in fp_.get("secondary",[])]
    expected = {(role,c,r,k) for role,c,r in pairs for k in fp_["block_tiles"]}
    pub = [(x["role"],x["candidate"],x["reference"],x["block_tiles"]) for x in un["analyses"]]
    chk("analyses_no_dup", len(pub)==len(set(pub)))
    chk("analyses_no_missing", not (expected - set(pub)))
    chk("analyses_no_extra", not (set(pub) - expected))
    bykey = {(x["role"],x["candidate"],x["reference"],x["block_tiles"]): x for x in un["analyses"]}
    blocks = sc["block_counts"]["regions"]
    def regblocks(method, k):
        return {b["region_id"]: np.stack([np.asarray(b["counts"][method],np.int64)[g].sum(axis=0) for g in group(b["tiles_yxyx"], b["tile_px"], k)]) for b in blocks}
    for key in sorted(expected):
        role,c,r,k = key
        if key not in bykey: continue
        dd, ci, nb = strat(regblocks(c,k), regblocks(r,k), papyrus_of, w, fp_["seed"], fp_["n_resamples"])
        x = bykey[key]
        chk(f"delta[{c}-{r}-k{k}]", abs(dd - x["delta_f05"]) < a.tol)
        chk(f"ci[{c}-{r}-k{k}]", abs(ci[0]-x["percentile_95"][0])<a.tol and abs(ci[1]-x["percentile_95"][1])<a.tol)
        chk(f"nblocks[{c}-{r}-k{k}]", nb == x["n_blocks"])
    k0 = fp_["block_tiles"][0]; pc, pr = fp_["primary"]
    fwd = bykey.get(("primary",pc,pr,k0))
    if fwd:
        dr,_,_ = strat(regblocks(pr,k0), regblocks(pc,k0), papyrus_of, w, fp_["seed"], fp_["n_resamples"])
        chk("antisymmetry", abs(dr + fwd["delta_f05"]) < a.tol)
    for f in fails: print("FAIL", f)
    print(f"{len(fails)} failures")
    return 1 if fails else 0
if __name__ == "__main__":
    sys.exit(main())
