#!/usr/bin/env python3
"""Independent statistical audit of H002 results (AURA, contradicteur).

Recomputes metrics from raw counts and RE-IMPLEMENTS the paired block
bootstrap independently (numpy only); does not trust the engine's reported
numbers. Verifies pre-registration integrity, pairing, per-tile sums,
SHA binding, interval determinism and antisymmetry.

Usage:
  python scripts/audit_h002.py --frozen frozen.json --scores scores.json \
      --uncertainty uncertainty.json --manifest data-manifest.json
Exit code 0 = all checks pass, 1 = at least one failure.
"""
from __future__ import annotations
import argparse, json, sys
import numpy as np


def f05(tp, fp, fn):
    den = 1.25 * tp + fp + 0.25 * fn
    return float(1.25 * tp / den) if den else 0.0


def group_tiles(rects, tile, k):
    groups = {}
    for i, (y0, x0, _, _) in enumerate(rects):
        groups.setdefault((y0 // (tile * k), x0 // (tile * k)), []).append(i)
    return [groups[g] for g in sorted(groups)]


def bootstrap(a, b, seed, n_resamples):
    """Independent re-implementation of the paired block bootstrap."""
    rng = np.random.default_rng(seed)
    n = len(a)
    diffs = np.empty(n_resamples)
    for i in range(n_resamples):
        ix = rng.integers(0, n, size=n)
        sa = a[ix].sum(axis=0)
        sb = b[ix].sum(axis=0)
        diffs[i] = f05(sa[0], sa[1], sa[2]) - f05(sb[0], sb[1], sb[2])
    lo, hi = np.quantile(diffs, [0.025, 0.975])
    delta = f05(a.sum(0)[0], a.sum(0)[1], a.sum(0)[2]) - f05(b.sum(0)[0], b.sum(0)[1], b.sum(0)[2])
    return float(delta), [float(lo), float(hi)]


def main(argv=None):
    ap = argparse.ArgumentParser()
    ap.add_argument("--frozen", required=True)
    ap.add_argument("--scores", required=True)
    ap.add_argument("--uncertainty", required=True)
    ap.add_argument("--manifest", required=True)
    ap.add_argument("--tol", type=float, default=1e-6)
    args = ap.parse_args(argv)
    frozen = json.load(open(args.frozen))
    scores = json.load(open(args.scores))
    unc = json.load(open(args.uncertainty))
    manifest = json.load(open(args.manifest))
    checks = []
    def chk(name, ok):
        checks.append((name, bool(ok)))

    N = scores["test_pixels"]
    sm = scores["scores"]
    # 1. counts sum to N
    for m, r in sm.items():
        chk(f"counts_sum[{m}]", r["tp"] + r["fp"] + r["fn"] + r["tn"] == N)
    # 2. pairing: TP+FN identical across methods
    pos = {m: r["tp"] + r["fn"] for m, r in sm.items()}
    chk("pairing_TP+FN_constant", len(set(pos.values())) == 1)
    chk("test_ink_matches", next(iter(pos.values())) == scores["test_ink_pixels"])
    # 3. recompute precision/recall/F1/F0.5
    for m, r in sm.items():
        tp, fp, fn = r["tp"], r["fp"], r["fn"]
        prec = tp / (tp + fp) if tp + fp else 0.0
        rec = tp / (tp + fn) if tp + fn else 0.0
        f1 = 2 * prec * rec / (prec + rec) if prec + rec else 0.0
        chk(f"precision[{m}]", abs(prec - r["precision"]) < args.tol)
        chk(f"recall[{m}]", abs(rec - r["recall"]) < args.tol)
        chk(f"f1[{m}]", abs(f1 - r["f1"]) < args.tol)
        chk(f"f05[{m}]", abs(f05(tp, fp, fn) - r["f05"]) < args.tol)
    # 4. per-tile sums == global
    bc = scores["block_counts"]
    for m, rows in bc["counts"].items():
        tot = np.asarray(rows, dtype=np.int64).sum(axis=0).tolist()
        glob = [sm[m][k] for k in ("tp", "fp", "fn", "tn")]
        chk(f"tile_sum[{m}]", tot == glob)
    # 5. SHA binding
    chk("sha_match_manifest", frozen["data_sha256"] == manifest["npz_file_sha256"])
    chk("scores_sha_match", scores["data_sha256"] == frozen["data_sha256"])
    # 6. uncertainty plan integrity
    plan = frozen["config"]["uncertainty"]
    chk("rank_is_secondary", "rank" not in plan["primary"])
    chk("unc_plan_matches", unc["plan"]["seed"] == plan["seed"]
        and unc["plan"]["n_resamples"] == plan["n_resamples"]
        and unc["plan"]["block_tiles"] == plan["block_tiles"])
    # 7. re-run bootstrap independently per analysis
    counts = {m: np.asarray(v, dtype=np.int64) for m, v in bc["counts"].items()}
    rects = bc["tiles_yxyx"]; tile = bc["tile_px"]
    by_key = {(a["role"], a["candidate"], a["reference"], a["block_tiles"]): a for a in unc["analyses"]}
    for a in unc["analyses"]:
        if a.get("skipped"):
            continue
        groups = group_tiles(rects, tile, a["block_tiles"])
        A = np.stack([counts[a["candidate"]][g].sum(axis=0) for g in groups])
        B = np.stack([counts[a["reference"]][g].sum(axis=0) for g in groups])
        delta, ci = bootstrap(A, B, plan["seed"], plan["n_resamples"])
        tag = f'{a["candidate"]}-{a["reference"]}-k{a["block_tiles"]}'
        chk(f"delta[{tag}]", abs(delta - a["delta_f05"]) < args.tol)
        chk(f"ci[{tag}]", abs(ci[0] - a["percentile_95"][0]) < args.tol
            and abs(ci[1] - a["percentile_95"][1]) < args.tol)
        chk(f"nblocks[{tag}]", len(groups) == a["n_blocks"])
        if len(groups) < 20:
            chk(f"warn_lt20[{tag}]", "warning" in a)
    # 8. antisymmetry on primary
    prim = plan["primary"]
    fwd = by_key.get(("primary", prim[0], prim[1], plan["block_tiles"][0]))
    if fwd:
        groups = group_tiles(rects, tile, plan["block_tiles"][0])
        A = np.stack([counts[prim[0]][g].sum(axis=0) for g in groups])
        B = np.stack([counts[prim[1]][g].sum(axis=0) for g in groups])
        d_rev, _ = bootstrap(B, A, plan["seed"], plan["n_resamples"])
        chk("antisymmetry_primary", abs(d_rev + fwd["delta_f05"]) < args.tol)

    n_fail = sum(1 for _, ok in checks if not ok)
    for name, ok in checks:
        print(("PASS" if ok else "FAIL"), name)
    print(f"\n{len(checks)} checks, {n_fail} failures")
    return 1 if n_fail else 0


if __name__ == "__main__":
    sys.exit(main())
