#!/usr/bin/env python3
"""T28 — Direct label-free 3D-CT-to-HF65 geometric correspondence proof across ALL 4 Cycle 2 windows.

Strictly label-free (`ink_labels_accessed = false`, `supervision_accessed = false`):
  - For each of the 4 candidate windows (P0009B-R1, P0009B-R2, P0841-R1, P0841-R2):
    1. Measures tifxyz XY Jacobian (dP/dx, dP/dy, isotropy, orthogonality) on the full window.
    2. Samples 3 interior 32x32 sub-ROIs per window (12 sub-ROIs total) from:
       (a) HF65 rendered surface volume (`open_strict_http_zarr`, fail-closed)
       (b) Raw 3D S3 CT volume (`open_strict_http_zarr`, fail-closed) via trilinear interpolation
           at the exact tifxyz 3D surface positions P(y,x) + k * n for k in [-16, +16] along the
           unit surface normal n = normalize(dP/dx x dP/dy).
    3. Cross-correlates HF65[32 + k] vs S3_CT(P + sign * (k + dz) * n) over sign in {+1, -1}
       and integer offset dz in [-8, +8], directly proving:
       - Exact Z-centering (whether z=32 of HF65 corresponds to k=0 on the 3D surface P),
       - Exact Z-orientation (+n vs -n),
       - Exact axial Z-step (1.0 voxel of the 2.401 / 2.403 um S3 3D volume),
       - Exact XY correspondence between rendered HF65 pixels and raw 3D S3 CT.

Usage:
  PYTHONPATH=src .venv/bin/python3 experiments/H003-cycle2/verify_ct_render_geometry.py \
      --out experiments/H003-cycle2/results/t28_4windows_ct_geometry.json
"""
from __future__ import annotations

import argparse
import hashlib
import json
import resource
import subprocess
import sys
import time
import urllib.request
from datetime import datetime, timezone
from pathlib import Path

import numpy as np
from scipy.ndimage import map_coordinates
import tifffile

sys.path.insert(0, "src")
from herculaneum.holdout import open_strict_http_zarr

HF_BASE = "https://huggingface.co/buckets/scrollprize/datasets/resolve"
S3_BASE = "https://vesuvius-challenge-open-data.s3.amazonaws.com"

WINDOWS = [
    {
        "window_id": "P0009B-R1",
        "papyrus_id": "PHerc0009B",
        "hf_prefix": "ink/0009b/auto_grown_20250919055754487_inp_hr_2um",
        "hf_stem": "auto_grown_20250919055754487_inp_hr_2um",
        "s3_vol_uri": f"{S3_BASE}/PHerc0009B/volumes/20260319104112-2.401um-0.3m-77keV-masked.zarr/0",
        "declared_s3_um": 2.401,
        "tifxyz_origin_offset_px": 20,
        "y0": 18816,
        "x0": 6912,
        "h": 2048,
        "w": 3072,
    },
    {
        "window_id": "P0009B-R2",
        "papyrus_id": "PHerc0009B",
        "hf_prefix": "ink/0009b/auto_grown_20250919055754487_inp_hr_2um",
        "hf_stem": "auto_grown_20250919055754487_inp_hr_2um",
        "s3_vol_uri": f"{S3_BASE}/PHerc0009B/volumes/20260319104112-2.401um-0.3m-77keV-masked.zarr/0",
        "declared_s3_um": 2.401,
        "tifxyz_origin_offset_px": 20,
        "y0": 18944,
        "x0": 11520,
        "h": 2048,
        "w": 3072,
    },
    {
        "window_id": "P0841-R1",
        "papyrus_id": "PHerc0841",
        "hf_prefix": "ink/841/auto_grown_20260220144552896",
        "hf_stem": "auto_grown_20260220144552896",
        "s3_vol_uri": f"{S3_BASE}/PHerc0841/volumes/20260319124803-2.403um-0.2m-77keV-masked.zarr/0",
        "declared_s3_um": 2.403,
        "tifxyz_origin_offset_px": 0,
        "y0": 2560,
        "x0": 9600,
        "h": 2048,
        "w": 3072,
    },
    {
        "window_id": "P0841-R2",
        "papyrus_id": "PHerc0841",
        "hf_prefix": "ink/841/auto_grown_20260220174252405",
        "hf_stem": "auto_grown_20260220174252405",
        "s3_vol_uri": f"{S3_BASE}/PHerc0841/volumes/20260319124803-2.403um-0.2m-77keV-masked.zarr/0",
        "declared_s3_um": 2.403,
        "tifxyz_origin_offset_px": 0,
        "y0": 4992,
        "x0": 9600,
        "h": 2048,
        "w": 3072,
    },
]

# 3 interior sub-ROIs per window (inside tuning/interior, relative to window origin)
SUB_OFFSETS = [(512, 512), (1024, 1024), (1408, 1536)]
PATCH_HW = 32
K_HALF = 12  # sample k in [-12, +12] along normal (25 slices centered on z=32)


def sha256_file(path: Path) -> str:
    h = hashlib.sha256()
    with path.open("rb") as f:
        for chunk in iter(lambda: f.read(1 << 20), b""):
            h.update(chunk)
    return h.hexdigest()


def download_cached(url: str, dst: Path) -> Path:
    if not dst.exists():
        dst.parent.mkdir(parents=True, exist_ok=True)
        urllib.request.urlretrieve(url, dst)
    return dst


def pearson(a: np.ndarray, b: np.ndarray) -> float:
    af = a.astype(np.float64).ravel() - float(a.mean())
    bf = b.astype(np.float64).ravel() - float(b.mean())
    denom = float(np.linalg.norm(af) * np.linalg.norm(bf))
    if denom <= 1e-12:
        return 0.0
    return float(np.dot(af, bf) / denom)


def load_tifxyz(prefix: str, tag: str, cache: Path) -> tuple[np.ndarray, np.ndarray, np.ndarray, dict]:
    base = f"{HF_BASE}/{prefix}"
    meta = json.loads(urllib.request.urlopen(f"{base}/meta.json", timeout=15).read())
    xs = tifffile.imread(download_cached(f"{base}/x.tif", cache / tag / "x.tif")).astype(np.float64)
    ys = tifffile.imread(download_cached(f"{base}/y.tif", cache / tag / "y.tif")).astype(np.float64)
    zs = tifffile.imread(download_cached(f"{base}/z.tif", cache / tag / "z.tif")).astype(np.float64)
    return xs, ys, zs, meta


def window_jacobian(xs: np.ndarray, ys: np.ndarray, zs: np.ndarray, H0: int, W0: int, y0: int, x0: int, h: int, w: int) -> dict:
    Hg, Wg = xs.shape
    ry, rx = Hg / float(H0), Wg / float(W0)
    px_y, px_x = float(H0) / Hg, float(W0) / Wg
    gy0, gy1 = max(0, int(np.floor(y0 * ry))), min(Hg, int(np.ceil((y0 + h) * ry)))
    gx0, gx1 = max(0, int(np.floor(x0 * rx))), min(Wg, int(np.ceil((x0 + w) * rx)))
    P = np.stack([xs[gy0:gy1, gx0:gx1], ys[gy0:gy1, gx0:gx1], zs[gy0:gy1, gx0:gx1]], axis=-1)
    valid = np.all(np.isfinite(P), axis=-1) & np.any(P > 0, axis=-1)
    dx_v = valid[:, 1:] & valid[:, :-1]
    dy_v = valid[1:, :] & valid[:-1, :]
    nx = np.linalg.norm((P[:, 1:] - P[:, :-1])[dx_v] / px_x, axis=-1)
    ny = np.linalg.norm((P[1:, :] - P[:-1, :])[dy_v] / px_y, axis=-1)
    both = valid[:-1, :-1] & valid[:-1, 1:] & valid[1:, :-1]
    vx = (P[:-1, 1:] - P[:-1, :-1])[both]
    vy = (P[1:, :-1] - P[:-1, :-1])[both]
    cos_th = np.sum(vx * vy, axis=-1) / np.maximum(np.linalg.norm(vx, axis=-1) * np.linalg.norm(vy, axis=-1), 1e-12)
    return {
        "dP_dx_median_vx_per_px": round(float(np.median(nx)), 4),
        "dP_dy_median_vx_per_px": round(float(np.median(ny)), 4),
        "isotropy_y_over_x": round(float(np.median(ny) / max(np.median(nx), 1e-12)), 4),
        "median_abs_cos_theta_uv": round(float(np.median(np.abs(cos_th))), 4),
    }


def verify_subroi_against_s3(
    hf_arr,
    s3_arr,
    xs: np.ndarray,
    ys: np.ndarray,
    zs: np.ndarray,
    H0: int,
    W0: int,
    ry_abs: int,
    rx_abs: int,
    origin_offset_px: int = 0,
) -> dict:
    """Directly compare HF65 rendered 32x32 patch against raw 3D S3 CT sampled at P(y,x) + k*n."""
    Hg, Wg = xs.shape
    yy, xx = np.meshgrid(
        np.arange(ry_abs, ry_abs + PATCH_HW, dtype=np.float64),
        np.arange(rx_abs, rx_abs + PATCH_HW, dtype=np.float64),
        indexing="ij",
    )
    gy = (yy - origin_offset_px) * (Hg / float(H0))
    gx = (xx - origin_offset_px) * (Wg / float(W0))

    # Interpolate 3D surface positions P = (X, Y, Z) at every pixel of the 32x32 patch
    Px = map_coordinates(xs, [gy, gx], order=1, mode="nearest")
    Py = map_coordinates(ys, [gy, gx], order=1, mode="nearest")
    Pz = map_coordinates(zs, [gy, gx], order=1, mode="nearest")

    # Compute local surface tangent vectors & unit normal n = normalize(dP/dx x dP/dy)
    dP_dy = np.stack([np.gradient(Px, axis=0), np.gradient(Py, axis=0), np.gradient(Pz, axis=0)], axis=-1)
    dP_dx = np.stack([np.gradient(Px, axis=1), np.gradient(Py, axis=1), np.gradient(Pz, axis=1)], axis=-1)
    normal = np.cross(dP_dx, dP_dy)
    n_norm = np.linalg.norm(normal, axis=-1, keepdims=True)
    normal = normal / np.maximum(n_norm, 1e-12)  # (32, 32, 3) in (X, Y, Z) order

    # Sample k in [-(2*K_HALF + 8), +(2*K_HALF + 8)] so dz in [-8, +8] AND step_2.0x are always inside s3_box
    k_pad = 2 * K_HALF + 8
    ks = np.arange(-k_pad, k_pad + 1, dtype=np.float64)  # length 2*k_pad + 1
    # 3D coordinates in S3 volume order (Z, Y, X)
    coords_x = Px[None, :, :] + ks[:, None, None] * normal[None, :, :, 0]
    coords_y = Py[None, :, :] + ks[:, None, None] * normal[None, :, :, 1]
    coords_z = Pz[None, :, :] + ks[:, None, None] * normal[None, :, :, 2]

    # Fetch tight 3D bounding box from raw S3 3D CT volume (fail-closed)
    z_lo = max(0, int(np.floor(coords_z.min())) - 2)
    z_hi = min(s3_arr.shape[0], int(np.ceil(coords_z.max())) + 3)
    y_lo = max(0, int(np.floor(coords_y.min())) - 2)
    y_hi = min(s3_arr.shape[1], int(np.ceil(coords_y.max())) + 3)
    x_lo = max(0, int(np.floor(coords_x.min())) - 2)
    x_hi = min(s3_arr.shape[2], int(np.ceil(coords_x.max())) + 3)

    s3_box = np.asarray(s3_arr[z_lo:z_hi, y_lo:y_hi, x_lo:x_hi], dtype=np.float32)
    s3_sampled = map_coordinates(
        s3_box,
        [coords_z - z_lo, coords_y - y_lo, coords_x - x_lo],
        order=1,
        mode="nearest",
    )  # shape (2*k_pad+1, 32, 32)

    # Read HF65 rendered patch centered on z=32: [32 - K_HALF, 32 + K_HALF + 1)
    hf_slab = np.asarray(hf_arr[32 - K_HALF : 32 + K_HALF + 1, ry_abs : ry_abs + PATCH_HW, rx_abs : rx_abs + PATCH_HW], dtype=np.float32)

    # Search over orientation sign in {+1, -1} and axial offset dz in [-8, +8]
    # Center index of s3_sampled (k=0) is k_pad
    best = {"r": -2.0, "sign": 0, "dz": 0}
    r_at_zero_plus = 0.0
    r_at_zero_minus = 0.0
    for sign in (+1, -1):
        for dz in range(-8, 9):
            # HF slice 32 + k compared to S3 at k_s3 = sign * k + dz
            idx = k_pad + sign * np.arange(-K_HALF, K_HALF + 1) + dz
            r_val = pearson(hf_slab, s3_sampled[idx])
            if dz == 0 and sign == 1:
                r_at_zero_plus = r_val
            if dz == 0 and sign == -1:
                r_at_zero_minus = r_val
            if r_val > best["r"]:
                best = {"r": r_val, "sign": sign, "dz": dz}

    # Also test axial step scale factor (0.5x vs 1.0x vs 2.0x) at best sign & dz=0
    best_sign = best["sign"]
    step_corrs = {}
    for step_mult in (0.5, 1.0, 2.0):
        ks_test = best_sign * np.arange(-K_HALF, K_HALF + 1, dtype=np.float64) * step_mult + best["dz"]
        cx = Px[None, :, :] + ks_test[:, None, None] * normal[None, :, :, 0]
        cy = Py[None, :, :] + ks_test[:, None, None] * normal[None, :, :, 1]
        cz = Pz[None, :, :] + ks_test[:, None, None] * normal[None, :, :, 2]
        # Only evaluate if inside fetched s3_box
        if cz.min() >= z_lo and cz.max() <= z_hi - 1 and cy.min() >= y_lo and cy.max() <= y_hi - 1 and cx.min() >= x_lo and cx.max() <= x_hi - 1:
            samp = map_coordinates(s3_box, [cz - z_lo, cy - y_lo, cx - x_lo], order=1, mode="nearest")
            step_corrs[f"step_{step_mult}x"] = round(pearson(hf_slab, samp), 5)

    # Exact center slice z=32 vs S3 at k=0 (no offset)
    r_z32_exact = pearson(hf_slab[K_HALF], s3_sampled[k_pad])

    return {
        "subroi_yxyx": [ry_abs, rx_abs, ry_abs + PATCH_HW, rx_abs + PATCH_HW],
        "s3_bbox_zyx": [[z_lo, z_hi], [y_lo, y_hi], [x_lo, x_hi]],
        "best_sign": best["sign"],
        "best_dz_voxels": best["dz"],
        "best_3d_slab_pearson_r": round(best["r"], 5),
        "r_at_dz0_plus_n": round(r_at_zero_plus, 5),
        "r_at_dz0_minus_n": round(r_at_zero_minus, 5),
        "r_center_slice_z32_vs_k0": round(r_z32_exact, 5),
        "axial_step_scale_check": step_corrs,
    }


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--out", type=Path, required=True)
    args = ap.parse_args()

    t0 = time.perf_counter()
    cache = Path("/tmp/t28_3d")
    s3_cache = {}
    hf_cache = {}
    tif_cache = {}

    results = []
    for w in WINDOWS:
        wid = w["window_id"]
        hf_uri = f"{HF_BASE}/{w['hf_prefix']}/{w['hf_stem']}.zarr/0"
        if hf_uri not in hf_cache:
            hf_cache[hf_uri] = open_strict_http_zarr(hf_uri, timeout=30.0, max_retries=5)
        if w["s3_vol_uri"] not in s3_cache:
            s3_cache[w["s3_vol_uri"]] = open_strict_http_zarr(w["s3_vol_uri"], timeout=30.0, max_retries=5)
        if w["hf_prefix"] not in tif_cache:
            tif_cache[w["hf_prefix"]] = load_tifxyz(w["hf_prefix"], w["papyrus_id"] + "_" + w["hf_stem"], cache)

        hf_arr = hf_cache[hf_uri]
        s3_arr = s3_cache[w["s3_vol_uri"]]
        xs, ys, zs, meta = tif_cache[w["hf_prefix"]]
        H0, W0 = hf_arr.shape[1], hf_arr.shape[2]

        jac = window_jacobian(xs, ys, zs, H0, W0, w["y0"], w["x0"], w["h"], w["w"])
        sub_reports = []
        for dy, dx in SUB_OFFSETS:
            sub = verify_subroi_against_s3(
                hf_arr, s3_arr, xs, ys, zs, H0, W0, w["y0"] + dy, w["x0"] + dx,
                origin_offset_px=w["tifxyz_origin_offset_px"],
            )
            sub_reports.append(sub)

        mean_best_r = float(np.mean([s["best_3d_slab_pearson_r"] for s in sub_reports]))
        mean_z32_r = float(np.mean([s["r_center_slice_z32_vs_k0"] for s in sub_reports]))
        dzs = [s["best_dz_voxels"] for s in sub_reports]
        signs = [s["best_sign"] for s in sub_reports]

        results.append({
            "window_id": wid,
            "papyrus_id": w["papyrus_id"],
            "hf_volume_uri": hf_uri,
            "s3_3d_volume_uri": w["s3_vol_uri"],
            "declared_s3_um": w["declared_s3_um"],
            "tifxyz_origin_offset_px": w["tifxyz_origin_offset_px"],
            "roi_yxyx": [w["y0"], w["x0"], w["y0"] + w["h"], w["x0"] + w["w"]],
            "tifxyz_jacobian": jac,
            "summary": {
                "mean_best_3d_slab_r": round(mean_best_r, 5),
                "mean_z32_vs_k0_r": round(mean_z32_r, 5),
                "best_dz_per_subroi": dzs,
                "best_sign_per_subroi": signs,
            },
            "subrois": sub_reports,
        })
        print(
            f"  {wid:10s} | jac=({jac['dP_dx_median_vx_per_px']},{jac['dP_dy_median_vx_per_px']}) "
            f"| S3<->HF65 mean_r={mean_best_r:.4f} (z32_r={mean_z32_r:.4f}) | dz={dzs} | sign={signs}"
        )

    elapsed = time.perf_counter() - t0
    peak_rss_mb = resource.getrusage(resource.RUSAGE_SELF).ru_maxrss / 1024.0
    git_rev = subprocess.check_output(["git", "rev-parse", "HEAD"], text=True).strip()

    payload = {
        "task": "T28-4windows-ct-geometry",
        "generated_utc": datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ"),
        "git_commit": git_rev,
        "script_sha256": sha256_file(Path(__file__)),
        "ink_labels_accessed": False,
        "supervision_accessed": False,
        "http_transport": "StrictHTTPZarrStore (fail-closed)",
        "resources": {
            "wall_clock_seconds": round(elapsed, 2),
            "peak_rss_mb": round(peak_rss_mb, 1),
        },
        "windows": results,
    }
    args.out.parent.mkdir(parents=True, exist_ok=True)
    args.out.write_text(json.dumps(payload, indent=2) + "\n")
    print(f"Wrote {args.out} in {elapsed:.1f}s (peak RSS {peak_rss_mb:.1f} MB)")


if __name__ == "__main__":
    main()
