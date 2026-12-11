#!/usr/bin/env python3
"""Independent reproducible verification of the #2923 flattened->normalized
mesh comparison (AURA, contradicteur).

Downloads the two PUBLIC intermediate meshes from the Vesuvius data server and
recomputes, from scratch, the relationship
    tifxyz_normalized ~= F[1:595, 1:2318][::-1, ::-1]
(180-degree rotation + 1-pixel crop of tifxyz_flattened), the bit-identical
fraction, the sub-pixel maximum, the lost/gained vertices and their
concentration in the 43 stripe columns, and the sub-pixel seam signature.

No private data; reads only public TIFFs. tifffile for the uncompressed
flattened mesh; PIL (or tifffile+imagecodecs) for the LZW normalized mesh.

Usage:
  python verify_flattened_normalized.py --cache-dir /tmp/v2923 --out results.json
"""
from __future__ import annotations
import argparse, json, urllib.request
from pathlib import Path
import numpy as np

BASE = ("https://data.aws.ash2txt.org/samples/PHercParis4/segments/"
        "20260623143441-w038-045/mesh/intermediate")
SUBS = ("tifxyz_flattened", "tifxyz_normalized")


def _read(path):
    import tifffile
    try:
        return tifffile.imread(path).astype(np.float64)
    except Exception:
        from PIL import Image
        return np.array(Image.open(path)).astype(np.float64)


def fetch(cache: Path):
    cache.mkdir(parents=True, exist_ok=True)
    for sub in SUBS:
        for a in "xyz":
            p = cache / f"{sub}_{a}.tif"
            if p.exists() and p.stat().st_size > 0:
                continue
            url = f"{BASE}/{sub}/{a}.tif"
            req = urllib.request.Request(url, headers={"User-Agent": "AURA-verify"})
            with urllib.request.urlopen(req, timeout=60) as r:
                p.write_bytes(r.read())


def load(cache: Path, sub: str):
    return np.stack([_read(cache / f"{sub}_{a}.tif") for a in "xyz"], axis=-1)


def main(argv=None):
    ap = argparse.ArgumentParser()
    ap.add_argument("--cache-dir", default="/tmp/v2923")
    ap.add_argument("--out", default=None)
    args = ap.parse_args(argv)
    cache = Path(args.cache_dir)
    fetch(cache)
    F = load(cache, "tifxyz_flattened")
    N = load(cache, "tifxyz_normalized")
    Frot = F[1:595, 1:2318][::-1, ::-1]
    Fv = (Frot != -1).all(-1)
    Nv = (N != -1).all(-1)
    both = Fv & Nv
    d = np.linalg.norm(Frot[both] - N[both], axis=-1)
    lost = Fv & ~Nv
    gained = ~Fv & Nv
    lpc = lost.sum(axis=0)
    heavy = np.flatnonzero(lpc >= 100)
    # sub-pixel seam signature on columns adjacent to the first stripe (1168)
    seam = {}
    for c in (1167, 1168, 1169, 1170):
        rows = np.flatnonzero(Nv[:, c] & Fv[:, c] & Fv[:, c + 1])
        if len(rows) == 0:
            seam[str(c)] = {"valid_rows": 0}
            continue
        delta = N[rows, c] - Frot[rows, c]
        step = Frot[rows, c + 1] - Frot[rows, c]
        ax = (delta * step).sum(-1) / (step * step).sum(-1)
        seam[str(c)] = {"valid_rows": int(len(rows)),
                        "median_alpha_x": float(np.median(ax)),
                        "moved_gt_1e-4": int((np.abs(delta) > 1e-4).any(-1).sum())}
    res = {
        "kind": "independent_verification_AURA",
        "source": BASE,
        "transformation": "F[1:595, 1:2318][::-1, ::-1]",
        "flattened_shape": list(F.shape),
        "normalized_shape": list(N.shape),
        "common_valid_3d": int(both.sum()),
        "bit_identical_pct": round(float((d == 0).mean() * 100), 4),
        "within_0_01_pct": round(float((d < 0.01).mean() * 100), 6),
        "max_diff_voxel": round(float(d.max()), 6),
        "median_diff_voxel": float(np.median(d)),
        "lost_vertices": int(lost.sum()),
        "gained_vertices": int(gained.sum()),
        "stripe_columns_ge100": int(len(heavy)),
        "lost_in_stripe_columns": int(lpc[heavy].sum()),
        "lost_in_stripe_pct": round(float(lpc[heavy].sum() / lost.sum() * 100), 4),
        "stripe_columns_first_last": [int(heavy[0]), int(heavy[-1])],
        "median_column_spacing": float(np.median(np.diff(heavy))),
        "seam_alpha_x": seam,
    }
    # self-check against the published claim
    checks = {
        "common_valid": res["common_valid_3d"] == 1249927,
        "bit_identical_87_65": abs(res["bit_identical_pct"] - 87.65) < 0.01,
        "max_0_0036": abs(res["max_diff_voxel"] - 0.0036) < 1e-4,
        "lost_20811": res["lost_vertices"] == 20811,
        "gained_0": res["gained_vertices"] == 0,
        "stripes_43": res["stripe_columns_ge100"] == 43,
        "lost_in_stripes_20514": res["lost_in_stripe_columns"] == 20514,
    }
    res["self_checks"] = checks
    res["all_checks_pass"] = all(checks.values())
    if args.out:
        Path(args.out).write_text(json.dumps(res, indent=2) + "\n")
    print(json.dumps(res, indent=2))
    return 0 if res["all_checks_pass"] else 1


if __name__ == "__main__":
    raise SystemExit(main())
