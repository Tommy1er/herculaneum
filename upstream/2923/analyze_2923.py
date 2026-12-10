"""Reproducible geometric analysis of ScrollPrize/villa#2923 invalid stripes.

Reads local copies of x.tif, y.tif, z.tif from PHercParis4
20260623143441-w038-045/mesh/20260623143441-on-20260411134726-2.4um.tifxyz/
and verifies:
1. All interior 8-column invalid runs start at column index s % 4 == 2.
2. 43 full-height stripes (>= 1000 rows, 715,536 cells = 99.73% of all 8-wide
   interior cells) map to 43 single-column dropouts c_src = (s - 2) // 4 + 1
   in the 1/4-scale source grid, following an exact linear periodicity
   c_src(k) = round(m * k + b) with max residual < 0.5.
3. All 43 stripes share identical 4-row and 8-row valid bridges starting at
   r % 4 == 2, confirming a separable / column-aligned source-grid artifact
   amplified by k = 4 pixel-center bilinear resampling u = (j + 0.5) / 4 - 0.5.

Usage:
    python upstream/2923/analyze_2923.py --mesh-dir /tmp/villa2923 --out upstream/2923/results.json
"""

from __future__ import annotations

import argparse
import json
import sys
from collections import Counter
from pathlib import Path

import numpy as np
import tifffile


def analyze(mesh_dir: Path) -> dict:
    x = tifffile.imread(mesh_dir / "x.tif")
    y = tifffile.imread(mesh_dir / "y.tif")
    z = tifffile.imread(mesh_dir / "z.tif")
    if not (x.shape == y.shape == z.shape):
        raise ValueError(f"mismatched shapes: {x.shape}, {y.shape}, {z.shape}")

    valid = (x != -1) & (y != -1) & (z != -1)
    h, w = x.shape

    cnt8: Counter[int] = Counter()
    total_8wide_cells = 0
    for r in range(h):
        d = np.diff(np.r_[0, (~valid[r]).astype(int), 0])
        for s, e in zip(np.flatnonzero(d == 1), np.flatnonzero(d == -1)):
            if 0 < s and e < w and (e - s) == 8:
                cnt8[int(s)] += 1
                total_8wide_cells += 8

    full_stripes = sorted(s for s, c in cnt8.items() if c >= 1000)
    c_src = np.array([(s - 2) // 4 + 1 for s in full_stripes], dtype=np.float64)
    k = np.arange(len(c_src), dtype=np.float64)
    slope, intercept = np.polyfit(k, c_src, 1)
    max_resid = float(np.max(np.abs(c_src - (slope * k + intercept))))

    # Check shared valid row bridges across all full stripes (for rows >= 200 to exclude top edge)
    bridge_sets = []
    for s in full_stripes:
        v_s = valid[200:, s]
        d = np.diff(np.r_[0, v_s.astype(int), 0])
        runs = tuple((int(a + 200), int(b + 200)) for a, b in zip(np.flatnonzero(d == 1), np.flatnonzero(d == -1)))
        bridge_sets.append(runs)
    unique_bridge_patterns = len(set(bridge_sets))
    sample_bridges = list(bridge_sets[0]) if bridge_sets else []
    bridge_starts_mod4 = dict(Counter(a % 4 for a, _ in sample_bridges))

    # 3D column step sizes at mid-row across left / striped / right regions
    xyz = np.stack([x.astype(np.float64), y.astype(np.float64), z.astype(np.float64)], axis=-1)
    mid_r = h // 2
    region_steps = {}
    for name, c0, c1 in [("left", 1000, 4500), ("striped", 4700, 8100), ("right", 8200, 9000)]:
        ok = valid[mid_r, c0:c1 - 1] & valid[mid_r, c0 + 1:c1]
        steps = np.linalg.norm(xyz[mid_r, c0 + 1:c1][ok] - xyz[mid_r, c0:c1 - 1][ok], axis=-1)
        region_steps[name] = {
            "median_col_step_vx": round(float(np.median(steps)), 3),
            "p5_p95_vx": [round(float(v), 2) for v in np.percentile(steps, [5, 95])],
        }

    return {
        "issue": "ScrollPrize/villa#2923",
        "mesh": "PHercParis4/segments/20260623143441-w038-045/mesh/20260623143441-on-20260411134726-2.4um.tifxyz",
        "shape_hw": [int(h), int(w)],
        "dtype": str(x.dtype),
        "total_8wide_interior_cells": int(total_8wide_cells),
        "unique_8wide_starts": len(cnt8),
        "all_8wide_starts_mod4": dict(Counter(s % 4 for s in cnt8)),
        "full_height_stripes_count": len(full_stripes),
        "full_height_stripes_cells": int(sum(cnt8[s] * 8 for s in full_stripes)),
        "full_height_stripes_range_x": [full_stripes[0], full_stripes[-1]],
        "source_grid_linear_fit": {
            "formula": "c_src(k) = round(slope * k + intercept), where c_src = (s - 2) // 4 + 1",
            "slope": round(float(slope), 6),
            "intercept": round(float(intercept), 4),
            "max_abs_residual_cols": round(max_resid, 4),
            "implied_stretch_ratio": round(float(slope / (slope - 1.0)), 6),
        },
        "shared_row_bridges_y_ge_200": {
            "unique_patterns_across_43_stripes": unique_bridge_patterns,
            "bridge_count": len(sample_bridges),
            "bridge_starts_mod4": bridge_starts_mod4,
            "first_10_bridges_y0_y1": sample_bridges[:10],
        },
        "mid_row_3d_steps": region_steps,
    }


def main(argv=None) -> int:
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("--mesh-dir", type=Path, required=True)
    p.add_argument("--out", type=Path, default=None)
    args = p.parse_args(argv)
    res = analyze(args.mesh_dir)
    text = json.dumps(res, indent=2) + "\n"
    if args.out is not None:
        args.out.parent.mkdir(parents=True, exist_ok=True)
        args.out.write_text(text, encoding="utf-8")
    print(text)
    return 0


if __name__ == "__main__":
    sys.exit(main())
