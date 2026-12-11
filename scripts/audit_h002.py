#!/usr/bin/env python3
"""Independent statistical audit of H002 results (AURA, contradicteur).

Recomputes metrics from raw counts and RE-IMPLEMENTS the paired block
bootstrap and the frozen digest independently (numpy + stdlib only); does not
trust the engine's reported numbers. Verifies COMPLETENESS (exactly the
expected methods and the expected analysis keys, no missing/duplicate/extra),
pre-registration integrity, pairing (global and per-tile), counts domain,
SHA binding, interval determinism and antisymmetry.

Usage:
  python scripts/audit_h002.py --frozen frozen.json --scores scores.json \
      --uncertainty uncertainty.json --manifest data-manifest.json \
      [--expect-tiles 80] [--expect-pixels 1310720]
Exit 0 = all checks pass, 1 = at least one failure.
"""
from __future__ import annotations
import argparse, hashlib, json, sys
import numpy as np

BASELINES = {"all_ink", "all_no_ink"}


def f05(tp, fp, fn):
    den = 1.25 * tp + fp + 0.25 * fn
    return float(1.25 * tp / den) if den else 0.0


def frozen_digest(frozen):
    blob = json.dumps(frozen, sort_keys=True, separators=(",", ":"), ensure_ascii=True)
    return hashlib.sha256(blob.encode("ascii")).hexdigest()


def group_tiles(rects, tile, k):
    groups = {}
    for i, (y0, x0, _, _) in enumerate(rects):
        groups.setdefault((y0 // (tile * k), x0 // (tile * k)), []).append(i)
    return [groups[g] for g in sorted(groups)]


def bootstrap(a, b, seed, n_resamples):
    rng = np.random.default_rng(seed)
    n = len(a)
    diffs = np.empty(n_resamples)
    for i in range(n_resamples):
        ix = rng.integers(0, n, size=n)
        sa = a[ix].sum(axis=0); sb = b[ix].sum(axis=0)
        diffs[i] = f05(sa[0], sa[1], sa[2]) - f05(sb[0], sb[1], sb[2])
    lo, hi = np.quantile(diffs, [0.025, 0.975])
    ta = a.sum(0); tb = b.sum(0)
    delta = f05(ta[0], ta[1], ta[2]) - f05(tb[0], tb[1], tb[2])
    return float(delta), [float(lo), float(hi)]


def main(argv=None):
    ap = argparse.ArgumentParser()
    ap.add_argument("--frozen", required=True)
    ap.add_argument("--scores", required=True)
    ap.add_argument("--uncertainty", required=True)
    ap.add_argument("--manifest", required=True)
    ap.add_argument("--expect-tiles", type=int, default=None)
    ap.add_argument("--expect-pixels", type=int, default=None)
    ap.add_argument("--tol", type=float, default=1e-6)
    ap.add_argument("--config", default=None, help="versioned pre-registered H002 config.json (independent reference)")
    ap.add_argument("--require-h002", action="store_true", help="enforce 80 tiles, 1310720 px, mandatory freeze digests and --config")
    args = ap.parse_args(argv)
    frozen = json.load(open(args.frozen))
    scores = json.load(open(args.scores))
    unc = json.load(open(args.uncertainty))
    manifest = json.load(open(args.manifest))
    checks = []
    def chk(name, ok):
        checks.append((name, bool(ok)))

    plan = frozen["config"]["uncertainty"]
    grid_methods = {b["method"] for b in frozen["config"]["grid"]}
    expected_methods = grid_methods | BASELINES
    sm = scores["scores"]
    N = scores["test_pixels"]

    # --- completeness: methods ---
    chk("methods_exact", set(sm.keys()) == expected_methods)
    # --- counts domain + sum + global pairing ---
    for m, r in sm.items():
        vals = [r[k] for k in ("tp", "fp", "fn", "tn")]
        chk(f"counts_int_nonneg[{m}]", all(isinstance(v, int) and not isinstance(v, bool) and v >= 0 for v in vals))
        chk(f"counts_sum[{m}]", sum(vals) == N)
    pos = {m: r["tp"] + r["fn"] for m, r in sm.items()}
    neg = {m: r["fp"] + r["tn"] for m, r in sm.items()}
    chk("pairing_TP+FN_constant", len(set(pos.values())) == 1)
    chk("pairing_FP+TN_constant", len(set(neg.values())) == 1)
    chk("test_ink_matches", next(iter(pos.values())) == scores["test_ink_pixels"])
    # --- recompute metrics ---
    for m, r in sm.items():
        tp, fp, fn = r["tp"], r["fp"], r["fn"]
        prec = tp / (tp + fp) if tp + fp else 0.0
        rec = tp / (tp + fn) if tp + fn else 0.0
        f1 = 2 * prec * rec / (prec + rec) if prec + rec else 0.0
        chk(f"precision[{m}]", abs(prec - r["precision"]) < args.tol)
        chk(f"recall[{m}]", abs(rec - r["recall"]) < args.tol)
        chk(f"f1[{m}]", abs(f1 - r["f1"]) < args.tol)
        chk(f"f05[{m}]", abs(f05(tp, fp, fn) - r["f05"]) < args.tol)
    # --- per-tile counts: domain, sums, pairing ---
    bc = scores["block_counts"]
    methods_bc = list(bc["counts"].keys())
    chk("block_methods_exact", set(methods_bc) == expected_methods)
    n_tiles = len(bc["tiles_yxyx"])
    for m in methods_bc:
        rows = bc["counts"][m]
        chk(f"tile_count[{m}]", len(rows) == n_tiles)
        raw_ok = all(len(row) == 4 for row in rows) and all(isinstance(v, int) and not isinstance(v, bool) and v >= 0 for row in rows for v in row)
        chk(f"tile_raw_int_nonneg[{m}]", raw_ok)
        arr = np.asarray(rows, dtype=np.int64)
        chk(f"tile_int_nonneg[{m}]", bool((arr >= 0).all()))
        chk(f"tile_sum[{m}]", arr.sum(axis=0).tolist() == [sm[m][k] for k in ("tp", "fp", "fn", "tn")])
    if methods_bc:
        ref = np.asarray(bc["counts"][methods_bc[0]], dtype=np.int64)
        ref_pos = ref[:, 0] + ref[:, 2]; ref_neg = ref[:, 1] + ref[:, 3]
        for m in methods_bc[1:]:
            a = np.asarray(bc["counts"][m], dtype=np.int64)
            chk(f"tile_pairing_pos[{m}]", bool((a[:, 0] + a[:, 2] == ref_pos).all()))
            chk(f"tile_pairing_neg[{m}]", bool((a[:, 1] + a[:, 3] == ref_neg).all()))
    # --- tile/pixel expectations (real H002) ---
    sp = manifest.get("split_preview", {})
    exp_tiles = args.expect_tiles if args.expect_tiles is not None else sp.get("test_tile_count")
    exp_px = args.expect_pixels if args.expect_pixels is not None else sp.get("test_supervised_px")
    if exp_tiles is not None:
        chk("expected_tile_count", n_tiles == exp_tiles)
    if exp_px is not None:
        chk("expected_pixels", N == exp_px)
    # --- SHA binding ---
    chk("sha_match_manifest", frozen["data_sha256"] == manifest["npz_file_sha256"])
    chk("scores_sha_match", scores["data_sha256"] == frozen["data_sha256"])
    digest = frozen_digest(frozen)
    if "frozen_sha256" in scores:
        chk("scores_frozen_digest", scores["frozen_sha256"] == digest)
    if "frozen_sha256" in unc:
        chk("unc_frozen_digest", unc["frozen_sha256"] == digest)
    if args.config:
        ref = json.load(open(args.config))
        fc = frozen["config"]
        chk("config_grid_matches", fc["grid"] == ref["grid"])
        chk("config_uncertainty_matches", fc["uncertainty"] == ref["uncertainty"])
        chk("config_split_matches", fc["split"] == ref["split"])
        chk("config_threshold_matches", fc.get("threshold_percentiles") == ref.get("threshold_percentiles"))
    if args.require_h002:
        chk("h002_tiles_80", n_tiles == 80)
        chk("h002_pixels_1310720", N == 1310720)
        chk("h002_scores_digest_present", "frozen_sha256" in scores)
        chk("h002_unc_digest_present", "frozen_sha256" in unc)
        chk("h002_config_provided", bool(args.config))
    # --- plan integrity ---
    chk("rank_is_secondary", "rank" not in plan["primary"])
    up = unc["plan"]
    chk("plan_primary", up["primary"] == plan["primary"])
    chk("plan_secondary", up.get("secondary", []) == plan.get("secondary", []))
    chk("plan_seed", up["seed"] == plan["seed"])
    chk("plan_n_resamples", up["n_resamples"] == plan["n_resamples"])
    chk("plan_block_tiles", up["block_tiles"] == plan["block_tiles"])
    known = grid_methods | BASELINES
    pairs = [("primary", plan["primary"][0], plan["primary"][1])]
    for sec in plan.get("secondary", []):
        pairs.append(("secondary", sec[0], sec[1]))
    chk("plan_methods_known", all(c in known and r in known for _, c, r in pairs))
    # --- completeness: analysis keys ---
    expected = {(role, c, r, k) for role, c, r in pairs for k in plan["block_tiles"]}
    published = [(a["role"], a["candidate"], a["reference"], a["block_tiles"]) for a in unc["analyses"]]
    chk("analyses_no_duplicate", len(published) == len(set(published)))
    missing = expected - set(published)
    extra = set(published) - expected
    chk("analyses_no_missing", not missing)
    chk("analyses_no_extra", not extra)
    by_key = {(a["role"], a["candidate"], a["reference"], a["block_tiles"]): a for a in unc["analyses"]}
    # --- re-run bootstrap per expected analysis ---
    counts = {m: np.asarray(v, dtype=np.int64) for m, v in bc["counts"].items()}
    rects = bc["tiles_yxyx"]; tile = bc["tile_px"]
    for key in sorted(expected):
        role, c, r, k = key
        tag = f"{c}-{r}-k{k}"
        a = by_key.get(key)
        if a is None:
            chk(f"present[{tag}]", False)
            continue
        groups = group_tiles(rects, tile, k)
        if a.get("skipped"):
            chk(f"skip_legit[{tag}]", len(groups) < 2)
            continue
        if c not in counts or r not in counts:
            chk(f"counts_present[{tag}]", False)
            continue
        A = np.stack([counts[c][g].sum(axis=0) for g in groups])
        B = np.stack([counts[r][g].sum(axis=0) for g in groups])
        delta, ci = bootstrap(A, B, plan["seed"], plan["n_resamples"])
        chk(f"delta[{tag}]", abs(delta - a["delta_f05"]) < args.tol)
        chk(f"ci[{tag}]", abs(ci[0] - a["percentile_95"][0]) < args.tol
            and abs(ci[1] - a["percentile_95"][1]) < args.tol)
        chk(f"nblocks[{tag}]", len(groups) == a["n_blocks"])
        if len(groups) < 20:
            chk(f"warn_lt20[{tag}]", "warning" in a)
    # --- antisymmetry on primary ---
    prim = plan["primary"]; k0 = plan["block_tiles"][0]
    fwd = by_key.get(("primary", prim[0], prim[1], k0))
    if fwd and not fwd.get("skipped") and prim[0] in counts and prim[1] in counts:
        groups = group_tiles(rects, tile, k0)
        A = np.stack([counts[prim[0]][g].sum(axis=0) for g in groups])
        B = np.stack([counts[prim[1]][g].sum(axis=0) for g in groups])
        d_rev, _ = bootstrap(B, A, plan["seed"], plan["n_resamples"])
        chk("antisymmetry_primary", abs(d_rev + fwd["delta_f05"]) < args.tol)

    n_fail = sum(1 for _, ok in checks if not ok)
    for name, ok in checks:
        print(("PASS" if ok else "FAIL"), name)
    if missing:
        print("MISSING analyses:", sorted(missing))
    if extra:
        print("EXTRA analyses:", sorted(extra))
    print(f"\n{len(checks)} checks, {n_fail} failures")
    return 1 if n_fail else 0


if __name__ == "__main__":
    sys.exit(main())
