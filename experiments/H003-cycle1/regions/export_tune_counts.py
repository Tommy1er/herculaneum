#!/usr/bin/env python3
"""Export paired per-tile tuning counts (G1 vs B1 vs all_ink) for T21 power recalibration.

Strictly reads ONLY `*_tune_only.npz` archives (asserting 0 ink pixels outside tuning
tiles, so no test label is ever accessed). Uses the T22 candidate grid (B1 and
glm_norm_contrast, layers [24,41) and [30,35), polarity +1/-1, default G1 params)
with common papyrus-weighted selection on tuning tiles only, then exports per-tile
(tp, fp, fn, tn) counts and empirical spatial autocorrelation (rho_y, rho_x) on the
16x16 grid of 128 px tuning tiles per region.

Usage:
  python experiments/H003-cycle1/regions/export_tune_counts.py \
      --out experiments/H003-cycle1/regions/tune_paired_counts.json
"""
from __future__ import annotations

import argparse
import hashlib
import json
import subprocess
import sys
from pathlib import Path
import numpy as np

sys.path.insert(0, "src")
from herculaneum import engine
from herculaneum.tiles import spatial_split, tiles_mask

REGIONS = ["P4-R1", "P4-R2", "P4-R3", "P1667-R1", "P1667-R2", "P1667-R3"]
LAYERS = [(24, 41), (30, 35)]
POLARITIES = [1, -1]


def f05(tp: float, fp: float, fn: float) -> float:
    den = 1.25 * tp + fp + 0.25 * fn
    return float(1.25 * tp / den) if den > 0 else 0.0


def lag1_corr(grid: np.ndarray) -> dict[str, float]:
    """Lag-1 Pearson correlation along Y (rows) and X (cols) ignoring NaNs."""
    def _corr(a: np.ndarray, b: np.ndarray) -> float:
        m = np.isfinite(a) & np.isfinite(b)
        if m.sum() < 4:
            return float("nan")
        x, y = a[m], b[m]
        sx, sy = x.std(), y.std()
        if sx == 0 or sy == 0:
            return 0.0
        return float(np.corrcoef(x, y)[0, 1])

    ry = _corr(grid[:-1, :], grid[1:, :])
    rx = _corr(grid[:, :-1], grid[:, 1:])
    vals = [v for v in (ry, rx) if np.isfinite(v)]
    return {
        "rho_y": round(ry, 4) if np.isfinite(ry) else None,
        "rho_x": round(rx, 4) if np.isfinite(rx) else None,
        "rho_mean": round(float(np.mean(vals)), 4) if vals else None,
    }


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--data-dir", type=Path, default=Path("data/h003"))
    ap.add_argument("--out", type=Path, default=Path("experiments/H003-cycle1/regions/tune_paired_counts.json"))
    args = ap.parse_args()

    git_rev = subprocess.check_output(["git", "rev-parse", "HEAD"], text=True).strip()

    loaded = {}
    for rid in REGIONS:
        m = json.loads(Path(f"experiments/H003-cycle1/regions/{rid}/data-manifest.json").read_text())
        sp = m["split_preview"]
        tpath = args.data_dir / f"{rid}_tune_only.npz"
        tsha = hashlib.sha256(tpath.read_bytes()).hexdigest()
        assert tsha == m["tune_only_npz_sha256"], f"SHA mismatch for {rid}"
        with np.load(tpath) as z:
            vol, ink, sup = z["volume"], z["ink"], z["supervision"]
        tune_tiles, _ = spatial_split(
            sup.shape, tile=sp["tile"], test_fraction=sp["test_fraction"], axis=sp["axis"], gap=sp["gap"]
        )
        tmask_tiles = tiles_mask(sup.shape, tune_tiles)
        assert int((ink[~tmask_tiles] > 0).sum()) == 0, f"Non-zero ink outside tune tiles in {rid}"
        tmask = tmask_tiles & (sup > 0)
        loaded[rid] = {
            "papyrus_id": m["fragment_id"],
            "tune_only_sha256": tsha,
            "vol": vol,
            "ink": ink,
            "sup": sup,
            "tune_tiles": tune_tiles,
            "tmask": tmask,
        }

    # Evaluate T22 4-candidate grid per method on tuning tiles only (papyrus-weighted F0.5)
    papyri = sorted({d["papyrus_id"] for d in loaded.values()})
    best_cfg = {}
    best_maps = {}

    for method in ("B1", "glm_norm_contrast"):
        best = None
        for layers in LAYERS:
            for pol in POLARITIES:
                params = {"polarity": pol}
                smaps = {}
                pooled_scores = []
                for rid, d in loaded.items():
                    sm = engine.score_map(d["vol"], {"method": method, "layers": layers, "params": params})
                    smaps[rid] = sm
                    pooled_scores.append(sm[d["tmask"]])
                all_s = np.concatenate(pooled_scores)
                thrs = np.unique(np.percentile(all_s, np.arange(1, 100)))
                for thr in thrs:
                    pap_counts = {p: np.zeros(3, dtype=np.int64) for p in papyri}
                    for rid, d in loaded.items():
                        pred = smaps[rid][d["tmask"]] >= thr
                        y = d["ink"][d["tmask"]] > 0
                        tp = int(np.sum(pred & y))
                        fp = int(np.sum(pred & ~y))
                        fn = int(np.sum(~pred & y))
                        pap_counts[d["papyrus_id"]] += np.array([tp, fp, fn], dtype=np.int64)
                    score = float(np.mean([f05(*pap_counts[p]) for p in papyri]))
                    if best is None or score > best["tune_papyrus_f05"]:
                        best = {
                            "method": method,
                            "layers": list(layers),
                            "params": params,
                            "threshold": float(thr),
                            "tune_papyrus_f05": round(score, 6),
                        }
                        best_maps[method] = smaps
        best_cfg[method] = best

    # Extract per-tile (tp, fp, fn, tn) counts across the 256 tuning tiles of each region
    regions_out = {}
    for rid, d in loaded.items():
        tiles = d["tune_tiles"]
        ink = d["ink"] > 0
        sup = d["sup"] > 0
        pred_b1 = best_maps["B1"][rid] >= best_cfg["B1"]["threshold"]
        pred_g1 = best_maps["glm_norm_contrast"][rid] >= best_cfg["glm_norm_contrast"]["threshold"]

        tile_rects = [[t.y0, t.x0, t.y1, t.x1] for t in tiles]
        counts = {"B1": [], "glm_norm_contrast": [], "all_ink": []}
        # Grid of per-tile delta_f05 for lag-1 spatial autocorrelation
        ys = sorted({t.y0 for t in tiles})
        xs = sorted({t.x0 for t in tiles})
        y_idx = {y: i for i, y in enumerate(ys)}
        x_idx = {x: i for i, x in enumerate(xs)}
        delta_grid = np.full((len(ys), len(xs)), np.nan, dtype=np.float64)
        prev_grid = np.full((len(ys), len(xs)), np.nan, dtype=np.float64)

        for t in tiles:
            s = sup[t.y0:t.y1, t.x0:t.x1]
            y = ink[t.y0:t.y1, t.x0:t.x1][s]
            pb = pred_b1[t.y0:t.y1, t.x0:t.x1][s]
            pg = pred_g1[t.y0:t.y1, t.x0:t.x1][s]
            for name, p in [("B1", pb), ("glm_norm_contrast", pg), ("all_ink", np.ones_like(y, dtype=bool))]:
                tp = int(np.sum(p & y))
                fp = int(np.sum(p & ~y))
                fn = int(np.sum(~p & y))
                tn = int(np.sum(~p & ~y))
                counts[name].append([tp, fp, fn, tn])
            if len(y) > 0:
                fb = f05(*counts["B1"][-1][:3])
                fg = f05(*counts["glm_norm_contrast"][-1][:3])
                delta_grid[y_idx[t.y0], x_idx[t.x0]] = fg - fb
                prev_grid[y_idx[t.y0], x_idx[t.x0]] = float(y.mean())

        regions_out[rid] = {
            "papyrus_id": d["papyrus_id"],
            "tune_only_sha256": d["tune_only_sha256"],
            "n_tune_tiles": len(tiles),
            "grid_shape_yx": [len(ys), len(xs)],
            "tiles_yxyx": tile_rects,
            "delta_f05_lag1_autocorr": lag1_corr(delta_grid),
            "prevalence_lag1_autocorr": lag1_corr(prev_grid),
            "counts": counts,
        }

    # Empirical paired block bootstrap SE on tuning (k=1 128px and k=2 256px) for G1 - B1
    rng = np.random.default_rng(20261215)
    n_boot = 2000
    emp_se = {}
    for k in (1, 2):
        # Group tuning tiles into k x k blocks per region
        reg_blocks = {}
        for rid, ro in regions_out.items():
            groups = {}
            for idx, (y0, x0, _, _) in enumerate(ro["tiles_yxyx"]):
                key = (y0 // (128 * k), x0 // (128 * k))
                groups.setdefault(key, []).append(idx)
            b_g1 = []
            b_b1 = []
            for g in sorted(groups):
                idxs = groups[g]
                b_g1.append(np.sum([ro["counts"]["glm_norm_contrast"][i][:3] for i in idxs], axis=0))
                b_b1.append(np.sum([ro["counts"]["B1"][i][:3] for i in idxs], axis=0))
            reg_blocks[rid] = (np.asarray(b_g1), np.asarray(b_b1))

        # Stratified bootstrap across the 4 regions (papyrus-weighted)
        diffs = np.empty(n_boot)
        for b in range(n_boot):
            pap_g = {p: np.zeros(3) for p in papyri}
            pap_b = {p: np.zeros(3) for p in papyri}
            for rid, (bg, bb) in reg_blocks.items():
                n = len(bg)
                draw = rng.integers(0, n, size=n)
                p = regions_out[rid]["papyrus_id"]
                pap_g[p] += bg[draw].sum(axis=0)
                pap_b[p] += bb[draw].sum(axis=0)
            fg = np.mean([f05(*pap_g[p]) for p in papyri])
            fb = np.mean([f05(*pap_b[p]) for p in papyri])
            diffs[b] = fg - fb
        se_tune = float(diffs.std(ddof=1))
        # Scale from 256 tune tiles/region to 64 test tiles/region (factor sqrt(256/64) = 2.0)
        se_scaled_to_test = se_tune * 2.0
        emp_se[f"k{k}_{128*k}px"] = {
            "blocks_per_region_tune": {rid: len(reg_blocks[rid][0]) for rid in REGIONS},
            "n_tune_tiles_total": 256 * len(REGIONS),
            "n_test_tiles_total": 64 * len(REGIONS),
            "se_tune": round(se_tune, 5),
            "se_scaled_to_test": round(se_scaled_to_test, 5),
            "mde80_scaled_to_test": round(2.8 * se_scaled_to_test, 4),
        }

    out = {
        "purpose": "T21 power recalibration on real H003 TUNING tiles only (zero test labels accessed)",
        "script": "experiments/H003-cycle1/regions/export_tune_counts.py",
        "git_commit": git_rev,
        "test_labels_accessed": False,
        "columns": ["tp", "fp", "fn", "tn"],
        "selected_on_tune_for_diagnostic": best_cfg,
        "empirical_tuning_bootstrap_se": emp_se,
        "regions": regions_out,
    }
    args.out.write_text(json.dumps(out, indent=2) + "\n")
    print(json.dumps({
        "selected_on_tune_for_diagnostic": best_cfg,
        "empirical_tuning_bootstrap_se": emp_se,
        "autocorr": {rid: regions_out[rid]["delta_f05_lag1_autocorr"] for rid in REGIONS},
    }, indent=2))


if __name__ == "__main__":
    main()
