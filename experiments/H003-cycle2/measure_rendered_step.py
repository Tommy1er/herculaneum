#!/usr/bin/env python3
"""T28 — Label-free empirical measurement of rendered physical step (XY & Z), center,
orientation, and metadata consistency for Cycle 2 HF65 candidates (PHerc. 0009B & PHerc. 0841).

Strictly label-free (`ink_labels_accessed = false`):
  - Reads ONLY metadata (`.zattrs`, `meta.json`), `tifxyz` (`x.tif`, `y.tif`, `z.tif`),
    and a small 65x256x256 CT-only ROI via `open_strict_http_zarr` (fail-closed).
  - Never opens any `*_inklabels.zarr` or `*_supervision_mask.zarr`.
  - Compares CT physical rulers (XY & Z autocorrelation half-width, Z sheet peak & FWHM)
    against local H003 Cycle 1 tuning-only CT controls (`P1667-R1` @ 2.399 um, `P4-R1` @ 7.91 um).

Usage:
  PYTHONPATH=src .venv/bin/python3 experiments/H003-cycle2/measure_rendered_step.py \
      --out experiments/H003-cycle2/results/t28_rendered_step_measurement.json
"""
from __future__ import annotations

import argparse
import json
import resource
import sys
import time
import urllib.request
from datetime import datetime, timezone
from pathlib import Path

import numpy as np
import tifffile

sys.path.insert(0, "src")
from herculaneum.holdout import open_strict_http_zarr

BUCKET_BASE = "https://huggingface.co/buckets/scrollprize/datasets/resolve"

REMOTE_TARGETS = [
    {
        "region_id": "P0009B-R1",
        "papyrus_id": "PHerc0009B",
        "prefix": "ink/0009b/auto_grown_20250919055754487_inp_hr_2um",
        "stem": "auto_grown_20250919055754487_inp_hr_2um",
        "y0": 18816,
        "x0": 6912,
    },
    {
        "region_id": "P0841-R1",
        "papyrus_id": "PHerc0841",
        "prefix": "ink/841/auto_grown_20260220144552896",
        "stem": "auto_grown_20260220144552896",
        "y0": 2560,
        "x0": 9600,
    },
    {
        "region_id": "P0841-R2",
        "papyrus_id": "PHerc0841",
        "prefix": "ink/841/auto_grown_20260220174252405",
        "stem": "auto_grown_20260220174252405",
        "y0": 4992,
        "x0": 9600,
    },
]

LOCAL_CONTROLS = [
    {
        "region_id": "P1667-R1-ctrl",
        "papyrus_id": "PHerc1667",
        "declared_um": 2.399,
        "npz_path": Path("data/h003/P1667-R1_tune_only.npz"),
    },
    {
        "region_id": "P4-R1-ctrl",
        "papyrus_id": "PHercParis4",
        "declared_um": 7.91,
        "npz_path": Path("data/h003/P4-R1_tune_only.npz"),
    },
]


def download_cached(url: str, dst: Path) -> Path:
    if not dst.exists():
        dst.parent.mkdir(parents=True, exist_ok=True)
        urllib.request.urlretrieve(url, dst)
    return dst


def autocorr_half_lag_1d(arr: np.ndarray, axis: int, max_lag: int = 32) -> float:
    """Lag (in pixels/slices) where Pearson autocorrelation drops to 0.5 (linear interp)."""
    a = arr.astype(np.float64)
    a = a - a.mean()
    var = float(np.mean(a * a))
    if var <= 1e-12:
        return 0.0
    prev_r = 1.0
    for lag in range(1, min(max_lag, a.shape[axis] - 1) + 1):
        sl0 = [slice(None)] * a.ndim
        sl1 = [slice(None)] * a.ndim
        sl0[axis] = slice(0, a.shape[axis] - lag)
        sl1[axis] = slice(lag, a.shape[axis])
        r = float(np.mean(a[tuple(sl0)] * a[tuple(sl1)]) / var)
        if r <= 0.5:
            # Linear interpolation between (lag-1, prev_r) and (lag, r)
            frac = (prev_r - 0.5) / max(prev_r - r, 1e-12)
            return round(float((lag - 1) + frac), 3)
        prev_r = r
    return float(max_lag)


def ct_physical_metrics(slab: np.ndarray) -> dict:
    """Compute label-free CT Z-profile, centering, and XY/Z autocorrelation rulers."""
    # slab shape: (65, H, W)
    z_mean = slab.mean(axis=(1, 2)).astype(np.float64)
    z_std = slab.std(axis=(1, 2)).astype(np.float64)
    z_peak = int(np.argmax(z_mean))
    z_min = float(z_mean.min())
    z_max = float(z_mean.max())
    half_lvl = z_min + 0.5 * (z_max - z_min)
    above = np.flatnonzero(z_mean >= half_lvl)
    fwhm_z = int(above[-1] - above[0] + 1) if len(above) else 0

    # Central 21 slices around z_peak for XY autocorrelation (papyrus sheet interior)
    z_lo = max(0, z_peak - 10)
    z_hi = min(slab.shape[0], z_peak + 11)
    core = slab[z_lo:z_hi]

    lag_z = autocorr_half_lag_1d(slab, axis=0, max_lag=24)
    lag_y = autocorr_half_lag_1d(core, axis=1, max_lag=32)
    lag_x = autocorr_half_lag_1d(core, axis=2, max_lag=32)

    return {
        "slab_shape_zyx": list(slab.shape),
        "ct_mean": round(float(slab.mean()), 2),
        "ct_std": round(float(slab.std()), 2),
        "z_peak_index": z_peak,
        "z_offset_from_center_32": int(z_peak - 32),
        "z_mean_at_0": round(float(z_mean[0]), 2),
        "z_mean_at_32": round(float(z_mean[32]), 2),
        "z_mean_at_peak": round(float(z_mean[z_peak]), 2),
        "z_mean_at_64": round(float(z_mean[-1]), 2),
        "z_sheet_fwhm_slices": fwhm_z,
        "autocorr_half_lag_z_slices": lag_z,
        "autocorr_half_lag_y_px": lag_y,
        "autocorr_half_lag_x_px": lag_x,
        "xy_anisotropy_ratio_y_over_x": round(lag_y / max(lag_x, 1e-6), 3),
    }


def measure_tifxyz_jacobian(prefix: str, tag: str, y0: int, x0: int, roi_hw: int, H0: int, W0: int, cache: Path) -> dict:
    """Measure exact 3D Jacobian norms ||dP/dx_px|| and ||dP/dy_px|| in tifxyz 3D units per rendered level-0 px."""
    base = f"{BUCKET_BASE}/{prefix}"
    meta = json.loads(urllib.request.urlopen(f"{base}/meta.json", timeout=15).read())
    xs = tifffile.imread(download_cached(f"{base}/x.tif", cache / tag / "x.tif"))
    ys = tifffile.imread(download_cached(f"{base}/y.tif", cache / tag / "y.tif"))
    zs = tifffile.imread(download_cached(f"{base}/z.tif", cache / tag / "z.tif"))

    Hg, Wg = xs.shape
    ry = Hg / float(H0)
    rx = Wg / float(W0)
    px_per_grid_y = float(H0) / Hg
    px_per_grid_x = float(W0) / Wg

    # Use a 2048x2048 window around (y0, x0) in tifxyz grid space for robust median Jacobian
    gy0 = max(0, int(np.floor(y0 * ry)))
    gy1 = min(Hg, int(np.ceil((y0 + 2048) * ry)))
    gx0 = max(0, int(np.floor(x0 * rx)))
    gx1 = min(Wg, int(np.ceil((x0 + 2048) * rx)))

    P = np.stack([xs[gy0:gy1, gx0:gx1], ys[gy0:gy1, gx0:gx1], zs[gy0:gy1, gx0:gx1]], axis=-1).astype(np.float64)
    valid = np.all(np.isfinite(P), axis=-1) & (np.any(P > 0, axis=-1))

    # Finite differences along grid x (col) and y (row), divided by level-0 pixels per grid step
    dx_v = valid[:, 1:] & valid[:, :-1]
    dy_v = valid[1:, :] & valid[:-1, :]
    dP_dx_px = (P[:, 1:] - P[:, :-1])[dx_v] / px_per_grid_x
    dP_dy_px = (P[1:, :] - P[:-1, :])[dy_v] / px_per_grid_y

    nx = np.linalg.norm(dP_dx_px, axis=-1)
    ny = np.linalg.norm(dP_dy_px, axis=-1)

    # Orthogonality cos(theta) where both dx and dy are valid
    both = valid[:-1, :-1] & valid[:-1, 1:] & valid[1:, :-1]
    vx = (P[:-1, 1:] - P[:-1, :-1])[both]
    vy = (P[1:, :-1] - P[:-1, :-1])[both]
    cos_th = np.sum(vx * vy, axis=-1) / np.maximum(np.linalg.norm(vx, axis=-1) * np.linalg.norm(vy, axis=-1), 1e-12)

    return {
        "meta_volume": meta.get("volume"),
        "meta_scale": meta.get("scale"),
        "tifxyz_shape_hw": [int(Hg), int(Wg)],
        "level0_px_per_tifxyz_grid": [round(px_per_grid_y, 4), round(px_per_grid_x, 4)],
        "dP_dx_per_level0_px_3d_units": {
            "median": round(float(np.median(nx)), 4),
            "p05": round(float(np.percentile(nx, 5)), 4),
            "p95": round(float(np.percentile(nx, 95)), 4),
        },
        "dP_dy_per_level0_px_3d_units": {
            "median": round(float(np.median(ny)), 4),
            "p05": round(float(np.percentile(ny, 5)), 4),
            "p95": round(float(np.percentile(ny, 95)), 4),
        },
        "jacobian_isotropy_y_over_x": round(float(np.median(ny) / max(np.median(nx), 1e-12)), 4),
        "median_abs_cos_theta_uv": round(float(np.median(np.abs(cos_th))), 4),
    }


def check_level2_truncation(vol_url: str, slab_lvl0: np.ndarray, y0: int, x0: int) -> dict:
    """Confirm villa#2107: compare level-2 slices [0..16] against (a) XY-pooled level-0 [0..16]
    vs (b) 4x4x4 XYZ-pooled level-0 [0..64]."""
    arr2 = open_strict_http_zarr(f"{vol_url}/2", timeout=30.0, max_retries=5)
    h, w = slab_lvl0.shape[1], slab_lvl0.shape[2]
    y2, x2 = y0 // 4, x0 // 4
    h2, w2 = h // 4, w // 4
    slab2 = np.asarray(arr2[:17, y2 : y2 + h2, x2 : x2 + w2], dtype=np.float64)

    # (a) Truncation hypothesis: level-0[:17] pooled 4x4 in XY only
    xy_pool = slab_lvl0[:17].astype(np.float64).reshape(17, h2, 4, w2, 4).mean(axis=(2, 4))
    # (b) Depth-pooling hypothesis: level-0[:64] pooled 4x4x4 in ZYX (first 16 slices)
    xyz_pool = slab_lvl0[:64].astype(np.float64).reshape(16, 4, h2, 4, w2, 4).mean(axis=(1, 3, 5))

    def pearson(a: np.ndarray, b: np.ndarray) -> float:
        af = a.ravel() - a.mean()
        bf = b.ravel() - b.mean()
        return float(np.dot(af, bf) / max(np.linalg.norm(af) * np.linalg.norm(bf), 1e-12))

    r_trunc = [pearson(slab2[k], xy_pool[k]) for k in range(17)]
    r_pool = [pearson(slab2[k], xyz_pool[k]) for k in range(16)]
    return {
        "level2_shape_zyx": list(arr2.shape),
        "median_r_vs_xy_truncation_0_16": round(float(np.median(r_trunc)), 5),
        "median_r_vs_xyz_depth_pooling": round(float(np.median(r_pool)), 5),
        "confirmed_truncated_villa_2107": bool(np.median(r_trunc) > 0.90 and np.median(r_pool) < 0.50),
    }


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--out", type=Path, required=True)
    ap.add_argument("--roi-size", type=int, default=256)
    args = ap.parse_args()

    t0 = time.perf_counter()
    cache = Path("/tmp/t28_3d")
    roi_hw = args.roi_size

    remote_results = []
    for tgt in REMOTE_TARGETS:
        vol_url = f"{BUCKET_BASE}/{tgt['prefix']}/{tgt['stem']}.zarr"
        zattrs = json.loads(urllib.request.urlopen(f"{vol_url}/.zattrs", timeout=15).read())
        arr0 = open_strict_http_zarr(f"{vol_url}/0", timeout=30.0, max_retries=5)
        y0, x0 = tgt["y0"], tgt["x0"]
        slab = np.asarray(arr0[:, y0 : y0 + roi_hw, x0 : x0 + roi_hw])

        jac = measure_tifxyz_jacobian(tgt["prefix"], tgt["region_id"], y0, x0, roi_hw, arr0.shape[1], arr0.shape[2], cache)
        ct_m = ct_physical_metrics(slab)
        lvl2 = check_level2_truncation(vol_url, slab, y0, x0)

        remote_results.append({
            "region_id": tgt["region_id"],
            "papyrus_id": tgt["papyrus_id"],
            "roi_yxyx": [y0, x0, y0 + roi_hw, x0 + roi_hw],
            "zattrs_source_zarr": zattrs.get("source_zarr"),
            "zattrs_slice_step": zattrs.get("slice_step"),
            "zattrs_num_slices": zattrs.get("num_slices"),
            "zattrs_note_axes_order": zattrs.get("note_axes_order"),
            "tifxyz_jacobian": jac,
            "ct_physical_metrics": ct_m,
            "level2_truncation_check": lvl2,
        })

    control_results = []
    for ctrl in LOCAL_CONTROLS:
        if not ctrl["npz_path"].exists():
            continue
        with np.load(ctrl["npz_path"]) as z:
            vol = z["volume"][:, :roi_hw, :roi_hw]
        control_results.append({
            "region_id": ctrl["region_id"],
            "papyrus_id": ctrl["papyrus_id"],
            "declared_um": ctrl["declared_um"],
            "archive": str(ctrl["npz_path"]),
            "ct_physical_metrics": ct_physical_metrics(vol),
        })

    elapsed = time.perf_counter() - t0
    peak_rss_mb = resource.getrusage(resource.RUSAGE_SELF).ru_maxrss / 1024.0

    payload = {
        "task": "T28-rendered-step-measurement",
        "generated_utc": datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ"),
        "ink_labels_accessed": False,
        "http_transport": "StrictHTTPZarrStore (fail-closed)",
        "roi_size_px": roi_hw,
        "resources": {
            "wall_clock_seconds": round(elapsed, 2),
            "peak_rss_mb": round(peak_rss_mb, 1),
        },
        "remote_candidates": remote_results,
        "local_ct_controls": control_results,
    }
    args.out.parent.mkdir(parents=True, exist_ok=True)
    args.out.write_text(json.dumps(payload, indent=2) + "\n")
    print(f"Wrote {args.out} in {elapsed:.1f}s (peak RSS {peak_rss_mb:.1f} MB)")
    for r in remote_results:
        j = r["tifxyz_jacobian"]
        c = r["ct_physical_metrics"]
        l2 = r["level2_truncation_check"]
        print(
            f"  {r['region_id']:10s} | meta_vol={j['meta_volume']} | dP/dx={j['dP_dx_per_level0_px_3d_units']['median']} "
            f"dP/dy={j['dP_dy_per_level0_px_3d_units']['median']} | z_peak={c['z_peak_index']} (FWHM={c['z_sheet_fwhm_slices']}) "
            f"| acf_z={c['autocorr_half_lag_z_slices']} acf_xy=({c['autocorr_half_lag_y_px']},{c['autocorr_half_lag_x_px']}) "
            f"| lvl2_trunc={l2['confirmed_truncated_villa_2107']} (r_t={l2['median_r_vs_xy_truncation_0_16']}, r_p={l2['median_r_vs_xyz_depth_pooling']})"
        )
    for c_row in control_results:
        c = c_row["ct_physical_metrics"]
        print(
            f"  {c_row['region_id']:14s} ({c_row['declared_um']} um) | z_peak={c['z_peak_index']} (FWHM={c['z_sheet_fwhm_slices']}) "
            f"| acf_z={c['autocorr_half_lag_z_slices']} acf_xy=({c['autocorr_half_lag_y_px']},{c['autocorr_half_lag_x_px']})"
        )


if __name__ == "__main__":
    main()
