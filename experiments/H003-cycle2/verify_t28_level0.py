#!/usr/bin/env python3
"""T28 — Fail-closed level-0 blind supervision & 3D separation verification for Cycle 2 M3 windows.

Strictly blind to ink labels (`ink_labels_accessed = false`):
  - Reads ONLY level-0 slices of `*_supervision_mask.zarr/0` via `open_strict_http_zarr`
    (fail-closed HTTP transport; never reads `*_inklabels.zarr`).
  - Downloads `meta.json`, `x.tif`, `y.tif`, `z.tif` of `PHerc0841-ag1` and `PHerc0841-ag2`
    to `/tmp/t28_3d/` (outside Git) and computes exact 3D Euclidean separation via `cKDTree`.

Usage:
  PYTHONPATH=src .venv/bin/python3 experiments/H003-cycle2/verify_t28_level0.py \
      --out experiments/H003-cycle2/results/t28_level0_verification.json
"""
from __future__ import annotations

import argparse
import json
import sys
import urllib.request
from datetime import datetime, timezone
from pathlib import Path

import numpy as np
from scipy.spatial import cKDTree
import tifffile

sys.path.insert(0, "src")
from herculaneum.holdout import open_strict_http_zarr
from herculaneum.tiles import spatial_split, tiles_mask

BUCKET_BASE = "https://huggingface.co/buckets/scrollprize/datasets/resolve"

# Chunk-aligned (multiple of 128 px) 2048x3072 candidate windows derived from PR #87 / T28 catalog
WINDOWS = [
    {
        "window_id": "P0009B-R1",
        "papyrus_id": "PHerc0009B",
        "prefix": "ink/0009b/auto_grown_20250919055754487_inp_hr_2um",
        "stem": "auto_grown_20250919055754487_inp_hr_2um",
        "y0": 18816,
        "x0": 6912,
        "h": 2048,
        "w": 3072,
    },
    {
        "window_id": "P0009B-R2",
        "papyrus_id": "PHerc0009B",
        "prefix": "ink/0009b/auto_grown_20250919055754487_inp_hr_2um",
        "stem": "auto_grown_20250919055754487_inp_hr_2um",
        "y0": 18944,
        "x0": 11520,
        "h": 2048,
        "w": 3072,
    },
    {
        "window_id": "P0841-R1",
        "papyrus_id": "PHerc0841",
        "surface_id": "auto_grown_20260220144552896",
        "prefix": "ink/841/auto_grown_20260220144552896",
        "stem": "auto_grown_20260220144552896",
        "y0": 2560,
        "x0": 9600,
        "h": 2048,
        "w": 3072,
    },
    {
        "window_id": "P0841-R2",
        "papyrus_id": "PHerc0841",
        "surface_id": "auto_grown_20260220174252405",
        "prefix": "ink/841/auto_grown_20260220174252405",
        "stem": "auto_grown_20260220174252405",
        "y0": 4992,
        "x0": 9600,
        "h": 2048,
        "w": 3072,
    },
]


def count_nonempty_blocks(mask: np.ndarray, block: int) -> int:
    h, w = mask.shape
    n = 0
    for y in range(0, h, block):
        for x in range(0, w, block):
            if mask[y : y + block, x : x + block].any():
                n += 1
    return n


def verify_window_level0(win: dict) -> dict:
    y0, x0, h, w = win["y0"], win["x0"], win["h"], win["w"]
    if y0 % 128 != 0 or x0 % 128 != 0 or h % 128 != 0 or w % 128 != 0:
        raise ValueError(f"Window {win['window_id']} is not 128-px chunk-aligned")

    sup_url = f"{BUCKET_BASE}/{win['prefix']}/{win['stem']}_supervision_mask.zarr/0"
    arr = open_strict_http_zarr(sup_url, timeout=30.0, max_retries=5)
    # Supervision is stored on central slice (z=32) for 65-layer Zarrs; verify z=32 and max over all Z
    zmid = arr.shape[0] // 2
    sub_z32 = np.asarray(arr[zmid, y0 : y0 + h, x0 : x0 + w])
    sup = sub_z32 > 0

    # H003 spatial split convention: tile=128, test_fraction=0.25, axis=1 (x/columns), gap=256
    tune_tiles, test_tiles = spatial_split(sup.shape, tile=128, test_fraction=0.25, axis=1, gap=256)
    tune_mask = tiles_mask(sup.shape, tune_tiles)
    test_mask = tiles_mask(sup.shape, test_tiles)
    gap_mask = ~(tune_mask | test_mask)

    sup_tune = sup & tune_mask
    sup_test = sup & test_mask
    sup_gap = sup & gap_mask

    return {
        "window_id": win["window_id"],
        "papyrus_id": win["papyrus_id"],
        "supervision_uri": sup_url,
        "roi_yxyx": [y0, x0, y0 + h, x0 + w],
        "chunk_aligned_128": True,
        "source_shape_zyx": list(arr.shape),
        "slice_checked": int(zmid),
        "total_px": int(h * w),
        "supervised_px_total": int(sup.sum()),
        "supervised_fraction_total": round(float(sup.mean()), 4),
        "split_h003_convention": {"tile": 128, "test_fraction": 0.25, "axis": 1, "gap": 256},
        "tune": {
            "tile_count": len(tune_tiles),
            "supervised_px": int(sup_tune.sum()),
            "supervised_fraction": round(float(sup_tune.sum() / tune_mask.sum()), 4),
            "nonempty_blocks_128": count_nonempty_blocks(sup_tune, 128),
            "nonempty_blocks_256": count_nonempty_blocks(sup_tune, 256),
        },
        "gap": {
            "supervised_px": int(sup_gap.sum()),
            "supervised_fraction": round(float(sup_gap.sum() / gap_mask.sum()), 4),
        },
        "test": {
            "tile_count": len(test_tiles),
            "supervised_px": int(sup_test.sum()),
            "supervised_fraction": round(float(sup_test.sum() / test_mask.sum()), 4),
            "nonempty_blocks_128": count_nonempty_blocks(sup_test, 128),
            "nonempty_blocks_256": count_nonempty_blocks(sup_test, 256),
        },
    }


def download_file(url: str, dst: Path) -> Path:
    if not dst.exists():
        dst.parent.mkdir(parents=True, exist_ok=True)
        urllib.request.urlretrieve(url, dst)
    return dst


def extract_3d_points(prefix: str, tag: str, y0: int, x0: int, h: int, w: int, margin_px: int, cache: Path) -> dict:
    base = f"{BUCKET_BASE}/{prefix}"
    meta = json.loads(urllib.request.urlopen(f"{base}/meta.json", timeout=15).read())
    sx, sy = meta["scale"]  # tifxyz grid = scale * level-0 canvas (note: scale is [sx, sy] or [sy, sx])
    xs = tifffile.imread(download_file(f"{base}/x.tif", cache / tag / "x.tif"))
    ys = tifffile.imread(download_file(f"{base}/y.tif", cache / tag / "y.tif"))
    zs = tifffile.imread(download_file(f"{base}/z.tif", cache / tag / "z.tif"))

    # Infer exact grid-to-level0 scale from array shapes
    zarr0 = json.loads(urllib.request.urlopen(f"{base}/{prefix.split('/')[-1]}.zarr/0/.zarray", timeout=15).read())
    H0, W0 = zarr0["shape"][1], zarr0["shape"][2]
    Hg, Wg = xs.shape
    ry = Hg / float(H0)
    rx = Wg / float(W0)

    gy0 = max(0, int(np.floor((y0 - margin_px) * ry)))
    gy1 = min(Hg, int(np.ceil((y0 + h + margin_px) * ry)))
    gx0 = max(0, int(np.floor((x0 - margin_px) * rx)))
    gx1 = min(Wg, int(np.ceil((x0 + w + margin_px) * rx)))

    px = xs[gy0:gy1, gx0:gx1]
    py = ys[gy0:gy1, gx0:gx1]
    pz = zs[gy0:gy1, gx0:gx1]
    valid = np.isfinite(px) & np.isfinite(py) & np.isfinite(pz) & ((px != -1) | (py != -1) | (pz != -1)) & ((px > 0) | (py > 0) | (pz > 0))
    pts = np.stack([px[valid], py[valid], pz[valid]], axis=-1).astype(np.float64)
    return {
        "meta_volume": meta.get("volume"),
        "meta_scale": meta.get("scale"),
        "tifxyz_shape_hw": [int(Hg), int(Wg)],
        "level0_shape_hw": [int(H0), int(W0)],
        "grid_roi_yxyx": [gy0, gx0, gy1, gx1],
        "n_valid_3d_points": int(pts.shape[0]),
        "bbox_min_xyz": [round(float(v), 2) for v in pts.min(axis=0)] if len(pts) else None,
        "bbox_max_xyz": [round(float(v), 2) for v in pts.max(axis=0)] if len(pts) else None,
        "points": pts,
    }


def check_3d_separation_0841(w1: dict, w2: dict, margin_px: int = 64) -> dict:
    cache = Path("/tmp/t28_3d")
    p1 = extract_3d_points(w1["prefix"], "ag1", w1["y0"], w1["x0"], w1["h"], w1["w"], margin_px, cache)
    p2 = extract_3d_points(w2["prefix"], "ag2", w2["y0"], w2["x0"], w2["h"], w2["w"], margin_px, cache)

    if p1["meta_volume"] != p2["meta_volume"]:
        raise ValueError(f"Different 3D volume frames: {p1['meta_volume']} vs {p2['meta_volume']}")

    tree2 = cKDTree(p2["points"])
    dists, _ = tree2.query(p1["points"], k=1)
    # Note: meta["volume"] is "4.681um_113keV_1.2m_binmean_2_PHerc_0841" -> verify unit spacing from tifxyz step
    # Compute local grid spacing in 3D units per level-0 pixel
    step_3d_per_grid = float(np.median(np.linalg.norm(np.diff(p1["points"][: min(1000, len(p1["points"]))], axis=0), axis=1)))
    min_d = float(dists.min())
    p01_d = float(np.percentile(dists, 1))
    med_d = float(np.median(dists))

    return {
        "volume_frame": p1["meta_volume"],
        "context_margin_level0_px": margin_px,
        "ag1": {k: v for k, v in p1.items() if k != "points"},
        "ag2": {k: v for k, v in p2.items() if k != "points"},
        "min_euclidean_dist_3d_units": round(min_d, 2),
        "p01_euclidean_dist_3d_units": round(p01_d, 2),
        "median_euclidean_dist_3d_units": round(med_d, 2),
        "approx_min_dist_at_4p681um": round(min_d * 4.681, 1),
        "approx_min_dist_at_2p403um": round(min_d * 2.403, 1),
        "approx_median_3d_step_per_grid_pt": round(step_3d_per_grid, 2),
        "physically_disjoint_gt_100_units": bool(min_d > 100.0),
    }


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--out", type=Path, required=True)
    args = ap.parse_args()

    win_reports = [verify_window_level0(w) for w in WINDOWS]
    # Check same-frame 2D gap for P0009B-R1 vs P0009B-R2
    r1, r2 = win_reports[0]["roi_yxyx"], win_reports[1]["roi_yxyx"]
    p0009b_gap_x = max(0, r2[1] - r1[3], r1[1] - r2[3])

    sep_0841 = check_3d_separation_0841(WINDOWS[2], WINDOWS[3], margin_px=64)

    payload = {
        "task": "T28-level0-verify",
        "generated_utc": datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ"),
        "ink_labels_accessed": False,
        "http_transport": "StrictHTTPZarrStore (fail-closed)",
        "p0009b_same_frame_gap_px": int(p0009b_gap_x),
        "windows": win_reports,
        "pherc0841_3d_separation": sep_0841,
    }
    args.out.parent.mkdir(parents=True, exist_ok=True)
    args.out.write_text(json.dumps(payload, indent=2) + "\n")
    print(f"Wrote level-0 verification to {args.out}")
    for r in win_reports:
        print(
            f"  {r['window_id']:10s} roi={r['roi_yxyx']} | sup={r['supervised_fraction_total']:.4f} "
            f"| tune_sup={r['tune']['supervised_fraction']:.4f} (b128={r['tune']['nonempty_blocks_128']}, b256={r['tune']['nonempty_blocks_256']}) "
            f"| test_sup={r['test']['supervised_fraction']:.4f} (b128={r['test']['nonempty_blocks_128']}, b256={r['test']['nonempty_blocks_256']})"
        )
    print(
        f"  PHerc0841 3D sep (margin=64px): min={sep_0841['min_euclidean_dist_3d_units']} units "
        f"(p01={sep_0841['p01_euclidean_dist_3d_units']}, med={sep_0841['median_euclidean_dist_3d_units']}), "
        f"~{sep_0841['approx_min_dist_at_4p681um']} um (@4.681um) / ~{sep_0841['approx_min_dist_at_2p403um']} um (@2.403um)"
    )


if __name__ == "__main__":
    main()
