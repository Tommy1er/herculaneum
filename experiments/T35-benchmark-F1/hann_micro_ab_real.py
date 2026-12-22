#!/usr/bin/env python3
"""T35 — Real micro-A/B benchmark on historical tuning ONLY (P1667-R1_tune_only.npz):
1. Hann 1e-6 floor before vs after (pure float32, exact same accumulated pred/count).
2. Pure CPU bf16 autocast vs float32 isolation (identical villa_accumulate assembly),
   quantifying both pixel-level diffs and detection metric impact (AP, F0.5, F1, P, R).

Strictly exploratory & historical tuning ONLY:
  - test_labels_accessed = False
  - Explicit ValueError checks on weights SHA-256, archive SHA-256, zero ink outside
    tuning tiles, ROI 100% inside tuning tiles, and finite accumulated arrays.
  - Explicitly verifies native full-surface interior support (42,567 x 80,157 at
    (11,136, 8,064)) where min(count) = 0.003892 >> 1e-6 (0 starved pixels), so the
    standalone 256x256 crop border effect is never misattributed to full-surface reading.

Usage:
  PYTHONPATH=src /tmp/f1_venv/bin/python experiments/T35-benchmark-F1/hann_micro_ab_real.py \
      --weights /tmp/f1_cache/timesformer_GP_scroll1.safetensors \
      --data data/h003/P1667-R1_tune_only.npz \
      --manifest experiments/H003-cycle1/regions/P1667-R1/data-manifest.json \
      --out experiments/T35-benchmark-F1/results/T35-hann-micro-ab.json
"""
from __future__ import annotations

import argparse
import hashlib
import json
import resource
import subprocess
import sys
import time
from datetime import datetime, timezone
from pathlib import Path

import numpy as np
import torch
from safetensors.torch import load_file
from timesformer_pytorch import TimeSformer

sys.path.insert(0, "src")
from herculaneum.tiles import spatial_split, tiles_mask
from herculaneum.villa_recipe import COUNT_FLOOR, grid_1d, hann2d, map_digest, villa_accumulate

EXPECTED_WEIGHTS_SHA256 = "490a98f9491e1180274ed3a0c0a9c611d73a0109c0e0c0fbba1097562a972488"
FIXED_THRESHOLDS = (0.25, 0.30, 0.50)


def sha256_file(path: Path) -> str:
    h = hashlib.sha256()
    with path.open("rb") as f:
        for chunk in iter(lambda: f.read(1 << 20), b""):
            h.update(chunk)
    return h.hexdigest()


def git_info() -> tuple[str, bool]:
    commit = subprocess.check_output(["git", "rev-parse", "HEAD"], text=True).strip()
    dirty = bool(subprocess.check_output(["git", "status", "--porcelain"], text=True).strip())
    return commit, dirty


def grouped_average_precision(scores: np.ndarray, y_true: np.ndarray) -> float:
    """Exact tie-aware grouped Average Precision (order-invariant for tied scores)."""
    scores = np.asarray(scores, dtype=np.float64).ravel()
    y = np.asarray(y_true, dtype=bool).ravel()
    total_pos = int(y.sum())
    if total_pos == 0:
        return 0.0
    uniq, inv = np.unique(-scores, return_inverse=True)
    # np.unique sorts ascending on -scores => descending on scores
    group_counts = np.bincount(inv, minlength=len(uniq)).astype(np.float64)
    group_pos = np.bincount(inv, weights=y.astype(np.float64), minlength=len(uniq))
    cum_total = np.cumsum(group_counts)
    cum_pos = np.cumsum(group_pos)
    precision = cum_pos / cum_total
    delta_recall = group_pos / float(total_pos)
    return float(np.sum(precision * delta_recall))


def threshold_metrics(scores: np.ndarray, y_true: np.ndarray, thr: float) -> dict:
    """Binary detection metrics at strict > thr."""
    pred = np.asarray(scores) > thr
    y = np.asarray(y_true, dtype=bool)
    tp = int(np.sum(pred & y))
    fp = int(np.sum(pred & ~y))
    fn = int(np.sum(~pred & y))
    prec = tp / (tp + fp) if (tp + fp) > 0 else 0.0
    rec = tp / (tp + fn) if (tp + fn) > 0 else 0.0
    f1 = (2.0 * prec * rec / (prec + rec)) if (prec + rec) > 0 else 0.0
    beta2 = 0.25  # F0.5 => beta = 0.5, beta^2 = 0.25
    f05 = ((1.0 + beta2) * prec * rec / (beta2 * prec + rec)) if (beta2 * prec + rec) > 0 else 0.0
    return {
        "threshold": thr,
        "tp": tp,
        "fp": fp,
        "fn": fn,
        "precision": round(prec, 6),
        "recall": round(rec, 6),
        "f1": round(f1, 6),
        "f05": round(f05, 6),
    }


def evaluate_map(prob: np.ndarray, u8: np.ndarray, y_true: np.ndarray, mask: np.ndarray) -> dict:
    p_m = prob[mask]
    u_m = u8[mask].astype(np.float64) / 255.0
    y_m = y_true[mask]
    return {
        "n_pixels": int(mask.sum()),
        "n_ink_pixels": int(y_m.sum()),
        "ap_float32": round(grouped_average_precision(p_m, y_m), 6),
        "ap_uint8": round(grouped_average_precision(u_m, y_m), 6),
        "thresholds_float32": {
            f"{thr:.2f}": threshold_metrics(p_m, y_m, thr) for thr in FIXED_THRESHOLDS
        },
        "thresholds_uint8": {
            f"{thr:.2f}": threshold_metrics(u_m, y_m, thr) for thr in FIXED_THRESHOLDS
        },
    }


def reduce_variants(pred: np.ndarray, count: np.ndarray) -> tuple[np.ndarray, np.ndarray, np.ndarray, np.ndarray]:
    """Compute Villa before (1e-6 floor) and conditional after from the EXACT SAME pred/count."""
    if not (np.isfinite(pred).all() and np.isfinite(count).all()):
        raise ValueError("Non-finite values in accumulated pred/count arrays")
    prob_before = np.clip(pred / np.clip(count, COUNT_FLOOR, None), 0.0, 1.0).astype(np.float32)
    u8_before = (prob_before * 255).astype(np.uint8)

    raw_after = np.divide(pred, count, out=np.zeros_like(pred, dtype=np.float32), where=count > 0)
    prob_after = np.clip(raw_after, 0.0, 1.0).astype(np.float32)
    u8_after = (prob_after * 255).astype(np.uint8)
    return prob_before, u8_before, prob_after, u8_after


def diff_summary(
    prob_a: np.ndarray,
    u8_a: np.ndarray,
    prob_b: np.ndarray,
    u8_b: np.ndarray,
    mask: np.ndarray,
    y_true: np.ndarray,
) -> dict:
    dp = np.abs(prob_a[mask].astype(np.float64) - prob_b[mask].astype(np.float64))
    du = np.abs(u8_a[mask].astype(np.int16) - u8_b[mask].astype(np.int16))
    changed = du > 0
    hist_vals, hist_cnts = np.unique(du[changed], return_counts=True)
    flips_f32 = {}
    flips_u8 = {}
    u8a_f = u8_a[mask].astype(np.float64) / 255.0
    u8b_f = u8_b[mask].astype(np.float64) / 255.0
    for thr in FIXED_THRESHOLDS:
        flips_f32[f"{thr:.2f}"] = int(np.sum((prob_a[mask] > thr) != (prob_b[mask] > thr)))
        flips_u8[f"{thr:.2f}"] = int(np.sum((u8a_f > thr) != (u8b_f > thr)))
    return {
        "n_pixels": int(mask.sum()),
        "n_uint8_changed": int(changed.sum()),
        "frac_uint8_changed": round(float(changed.mean()), 6),
        "n_uint8_changed_with_ink": int(np.sum(changed & y_true[mask])),
        "max_abs_uint8_diff": int(du.max(initial=0)),
        "sum_abs_uint8_diff": int(du.sum()),
        "median_abs_uint8_diff_changed": float(np.median(du[changed])) if changed.any() else 0.0,
        "p95_abs_uint8_diff_changed": float(np.percentile(du[changed], 95)) if changed.any() else 0.0,
        "uint8_abs_diff_histogram_nonzero": {str(int(k)): int(v) for k, v in zip(hist_vals, hist_cnts)},
        "max_abs_prob_diff": round(float(dp.max(initial=0.0)), 6),
        "mean_abs_prob_diff": round(float(dp.mean()) if dp.size else 0.0, 6),
        "p95_abs_prob_diff": round(float(np.percentile(dp, 95)) if dp.size else 0.0, 6),
        "binary_flips_float32": flips_f32,
        "binary_flips_uint8": flips_u8,
    }


def metric_deltas(eval_after: dict, eval_before: dict) -> dict:
    out = {
        "delta_ap_float32": round(eval_after["ap_float32"] - eval_before["ap_float32"], 6),
        "delta_ap_uint8": round(eval_after["ap_uint8"] - eval_before["ap_uint8"], 6),
        "thresholds_float32": {},
        "thresholds_uint8": {},
    }
    for kind in ("thresholds_float32", "thresholds_uint8"):
        for thr in (f"{t:.2f}" for t in FIXED_THRESHOLDS):
            a = eval_after[kind][thr]
            b = eval_before[kind][thr]
            out[kind][thr] = {
                "delta_precision": round(a["precision"] - b["precision"], 6),
                "delta_recall": round(a["recall"] - b["recall"], 6),
                "delta_f1": round(a["f1"] - b["f1"], 6),
                "delta_f05": round(a["f05"] - b["f05"], 6),
            }
    return out


def native_p1667_r1_weight_check() -> dict:
    """Analytical check of Villa tile_count on P1667-R1 native full surface (42,567 x 80,157)
    at origin (11,136, 8,064) over 1024 x 1024, tile=64, stride=16 (all pixels valid)."""
    H_full, W_full = 42567, 80157
    y0, x0, win = 11136, 8064, 1024
    tile, stride = 64, 16
    w = hann2d(tile, tile)
    acc = np.zeros((win, win), dtype=np.float32)
    ys = [v - y0 for v in grid_1d(H_full, tile, stride) if v < y0 + win and v + tile > y0]
    xs = [v - x0 for v in grid_1d(W_full, tile, stride) if v < x0 + win and v + tile > x0]
    for y in ys:
        for x in xs:
            i, j = max(0, y), max(0, x)
            k, l = min(win, y + tile), min(win, x + tile)
            acc[i:k, j:l] += w[i - y : k - y, j - x : l - x]
    return {
        "surface_shape": [H_full, W_full],
        "window_origin_yx": [y0, x0],
        "window_shape": [win, win],
        "min_count": float(acc.min()),
        "max_count": float(acc.max()),
        "n_zero_count": int((acc == 0).sum()),
        "n_starved_lt_1e6": int(((acc > 0) & (acc < COUNT_FLOOR)).sum()),
    }


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--weights", type=Path, required=True)
    ap.add_argument("--data", type=Path, required=True)
    ap.add_argument("--manifest", type=Path, required=True)
    ap.add_argument("--out", type=Path, required=True)
    ap.add_argument("--y0", type=int, default=512)
    ap.add_argument("--x0", type=int, default=256)
    ap.add_argument("--roi-size", type=int, default=256)
    ap.add_argument("--bf16-roi-size", type=int, default=128)
    ap.add_argument("--batch-size", type=int, default=16)
    args = ap.parse_args()

    t_total = time.perf_counter()
    torch.manual_seed(20261220)
    np.random.seed(20261220)

    # 1. Fail-closed integrity & tuning-only checks
    w_sha = sha256_file(args.weights)
    if w_sha != EXPECTED_WEIGHTS_SHA256:
        raise ValueError(f"Weights SHA mismatch: got {w_sha}, expected {EXPECTED_WEIGHTS_SHA256}")
    manifest = json.loads(args.manifest.read_text())
    d_sha = sha256_file(args.data)
    if d_sha != manifest["tune_only_npz_sha256"]:
        raise ValueError(f"Data SHA mismatch: got {d_sha}, expected {manifest['tune_only_npz_sha256']}")

    with np.load(args.data) as z:
        vol = z["volume"]
        ink = z["ink"]
        sup = z["supervision"]

    sp = manifest["split_preview"]
    tune_tiles, _ = spatial_split(
        sup.shape, tile=sp["tile"], test_fraction=sp["test_fraction"], axis=sp["axis"], gap=sp["gap"]
    )
    tmask_tiles = tiles_mask(sup.shape, tune_tiles)
    ink_outside = int((ink[~tmask_tiles] > 0).sum())
    if ink_outside != 0:
        raise ValueError(f"Non-zero ink outside tune tiles: {ink_outside} px")

    y0, x0 = args.y0, args.x0
    N = args.roi_size
    N_bf = args.bf16_roi_size
    if N_bf > N:
        raise ValueError(f"bf16-roi-size ({N_bf}) must be <= roi-size ({N})")
    if not tmask_tiles[y0 : y0 + N, x0 : x0 + N].all():
        raise ValueError(f"ROI [{y0}:{y0+N}, {x0}:{x0+N}) is not 100% inside tuning tiles")

    # 2. Prepare 26-layer centered slab (19:45) in (H, W, C) uint8 for villa_accumulate
    vol_zhw = vol[19:45, y0 : y0 + N, x0 : x0 + N]
    if vol_zhw.shape != (26, N, N):
        raise ValueError(f"Unexpected slab shape {vol_zhw.shape}")
    vol_hwc = np.ascontiguousarray(np.moveaxis(vol_zhw, 0, -1))
    y_true = (ink[y0 : y0 + N, x0 : x0 + N] > 0)
    sup_mask = (sup[y0 : y0 + N, x0 : x0 + N] > 0)

    vol_hwc_bf = np.ascontiguousarray(vol_hwc[:N_bf, :N_bf, :])
    y_true_bf = y_true[:N_bf, :N_bf]
    sup_mask_bf = sup_mask[:N_bf, :N_bf]

    n_ink_hann = int((y_true & sup_mask).sum())
    n_ink_bf = int((y_true_bf & sup_mask_bf).sum())
    if not (0 < n_ink_hann < int(sup_mask.sum())):
        raise ValueError(f"Degenerate Hann ROI ink count: {n_ink_hann}/{int(sup_mask.sum())}")
    if not (0 < n_ink_bf < int(sup_mask_bf.sum())):
        raise ValueError(f"Degenerate bf16 ROI ink count: {n_ink_bf}/{int(sup_mask_bf.sum())}")

    # 3. Load REAL TimeSformer GP M3 weights
    model = TimeSformer(
        dim=512,
        image_size=64,
        patch_size=16,
        num_frames=26,
        num_classes=16,
        depth=8,
        heads=6,
        dim_head=64,
        attn_dropout=0.1,
        ff_dropout=0.1,
        channels=1,
    )
    raw_state = load_file(str(args.weights))
    state = {
        (k[len("backbone."):] if k.startswith("backbone.") else k): v
        for k, v in raw_state.items()
    }
    model.load_state_dict(state, strict=True)
    model.eval()

    def make_logits_fn(use_bf16: bool):
        def _fn(images: np.ndarray) -> np.ndarray:
            x = torch.from_numpy(np.ascontiguousarray(images[:, :, None, :, :]))
            with torch.no_grad():
                if use_bf16:
                    with torch.autocast(device_type="cpu", dtype=torch.bfloat16):
                        out = model(x)
                else:
                    out = model(x)
            return out.float().view(-1, 4, 4).numpy()
        return _fn

    # 4. Pass 1: pure float32 on full ROI (N x N) for Hann before/after
    print(f"[1/3] Running fp32 pass on {N}x{N}...", flush=True)
    t0 = time.perf_counter()
    pred_fp32, count_fp32 = villa_accumulate(
        vol_hwc, make_logits_fn(use_bf16=False), tile=64, stride=16, batch_size=args.batch_size
    )
    t_fp32 = time.perf_counter() - t0
    print(f"[1/3] Done fp32 ({N}x{N}) in {t_fp32:.2f}s", flush=True)

    # 5. Pass 2 & 3: pure fp32 vs bf16 isolation on N_bf x N_bf (IDENTICAL villa_accumulate)
    if N_bf == N:
        pred_bf_ref, count_bf_ref = pred_fp32, count_fp32
        t_fp32_bf = 0.0
    else:
        print(f"[2/3] Running fp32 pass on {N_bf}x{N_bf} for pure bf16 isolation...", flush=True)
        t1a = time.perf_counter()
        pred_bf_ref, count_bf_ref = villa_accumulate(
            vol_hwc_bf, make_logits_fn(use_bf16=False), tile=64, stride=16, batch_size=args.batch_size
        )
        t_fp32_bf = time.perf_counter() - t1a
        print(f"[2/3] Done fp32 ({N_bf}x{N_bf}) in {t_fp32_bf:.2f}s", flush=True)

    print(f"[3/3] Running bf16 autocast pass on {N_bf}x{N_bf}...", flush=True)
    t1b = time.perf_counter()
    pred_bf16, count_bf16 = villa_accumulate(
        vol_hwc_bf, make_logits_fn(use_bf16=True), tile=64, stride=16, batch_size=args.batch_size
    )
    t_bf16 = time.perf_counter() - t1b
    print(f"[3/3] Done bf16 ({N_bf}x{N_bf}) in {t_bf16:.2f}s", flush=True)

    if not np.array_equal(count_bf_ref, count_bf16):
        raise ValueError("mask_count differs between fp32 and bf16 passes!")

    # 6. Derive before (Villa 1e-6 floor) and after (conditional) from EXACT SAME pred/count
    fp32_before_p, fp32_before_u8, fp32_after_p, fp32_after_u8 = reduce_variants(pred_fp32, count_fp32)
    ref_before_p, ref_before_u8, ref_after_p, ref_after_u8 = reduce_variants(pred_bf_ref, count_bf_ref)
    bf16_before_p, bf16_before_u8, bf16_after_p, bf16_after_u8 = reduce_variants(pred_bf16, count_bf16)

    # Geometry of count on standalone N x N crop
    zero_count = (count_fp32 == 0.0)
    starved = (count_fp32 > 0.0) & (count_fp32 < COUNT_FLOOR)
    interior = (count_fp32 >= COUNT_FLOOR)
    sy, sx = np.nonzero(starved)
    border_dist = np.minimum.reduce([sy, sx, N - 1 - sy, N - 1 - sx]) if sy.size else np.array([0])

    # 7. Evaluations (full supervised ROI and interior-only)
    eval_fp32_before_all = evaluate_map(fp32_before_p, fp32_before_u8, y_true, sup_mask)
    eval_fp32_after_all = evaluate_map(fp32_after_p, fp32_after_u8, y_true, sup_mask)
    sup_interior = sup_mask & interior
    eval_fp32_before_int = evaluate_map(fp32_before_p, fp32_before_u8, y_true, sup_interior)
    eval_fp32_after_int = evaluate_map(fp32_after_p, fp32_after_u8, y_true, sup_interior)

    # Pure bf16 vs fp32 evaluations on N_bf x N_bf
    interior_bf = (count_bf_ref >= COUNT_FLOOR)
    sup_interior_bf = sup_mask_bf & interior_bf
    eval_ref_before_all = evaluate_map(ref_before_p, ref_before_u8, y_true_bf, sup_mask_bf)
    eval_ref_after_all = evaluate_map(ref_after_p, ref_after_u8, y_true_bf, sup_mask_bf)
    eval_bf16_before_all = evaluate_map(bf16_before_p, bf16_before_u8, y_true_bf, sup_mask_bf)
    eval_bf16_after_all = evaluate_map(bf16_after_p, bf16_after_u8, y_true_bf, sup_mask_bf)
    eval_ref_after_int = evaluate_map(ref_after_p, ref_after_u8, y_true_bf, sup_interior_bf)
    eval_bf16_after_int = evaluate_map(bf16_after_p, bf16_after_u8, y_true_bf, sup_interior_bf)

    commit, dirty = git_info()
    peak_rss_mb = resource.getrusage(resource.RUSAGE_SELF).ru_maxrss / 1024.0

    result = {
        "schema_version": "t35-hann-micro-ab-v1",
        "timestamp_utc": datetime.now(timezone.utc).isoformat(),
        "scope": "historical_tuning_only_exploratory",
        "test_labels_accessed": False,
        "git_commit": commit,
        "git_dirty": dirty,
        "script_path": str(Path(__file__).as_posix()),
        "script_sha256": sha256_file(Path(__file__)),
        "command": " ".join(sys.argv),
        "environment": {
            "python": sys.version.split()[0],
            "torch": torch.__version__,
            "numpy": np.__version__,
            "cpu_threads": torch.get_num_threads(),
        },
        "inputs": {
            "weights_path": str(args.weights),
            "weights_sha256": w_sha,
            "data_path": str(args.data),
            "data_sha256": d_sha,
            "manifest_path": str(args.manifest),
            "region_id": args.manifest.parent.name,
            "fragment_id": manifest["fragment_id"],
            "surface_id": manifest["surface_id"],
            "hann_roi_yx": [y0, y0 + N, x0, x0 + N],
            "bf16_isolation_roi_yx": [y0, y0 + N_bf, x0, x0 + N_bf],
            "layers_slice": [19, 45],
            "ink_px_outside_tune_tiles": ink_outside,
            "hann_roi_n_pixels": int(N * N),
            "hann_roi_n_supervised_pixels": int(sup_mask.sum()),
            "hann_roi_n_ink_pixels": int((y_true & sup_mask).sum()),
            "hann_roi_ink_prevalence": round(float((y_true & sup_mask).sum() / sup_mask.sum()), 6),
            "bf16_roi_n_pixels": int(N_bf * N_bf),
            "bf16_roi_n_supervised_pixels": int(sup_mask_bf.sum()),
            "bf16_roi_n_ink_pixels": int((y_true_bf & sup_mask_bf).sum()),
            "bf16_roi_ink_prevalence": round(float((y_true_bf & sup_mask_bf).sum() / sup_mask_bf.sum()), 6),
        },
        "timings_and_memory": {
            "hann_n_patches": len(grid_1d(N, 64, 16)) * len(grid_1d(N, 64, 16)),
            "bf16_n_patches": len(grid_1d(N_bf, 64, 16)) * len(grid_1d(N_bf, 64, 16)),
            "fp32_hann_pass_s": round(t_fp32, 3),
            "fp32_bf16roi_pass_s": round(t_fp32_bf, 3),
            "bf16_pass_s": round(t_bf16, 3),
            "total_wall_s": round(time.perf_counter() - t_total, 3),
            "peak_rss_mb": round(peak_rss_mb, 2),
        },
        "crop_count_geometry": {
            "n_zero_count_border": int(zero_count.sum()),
            "n_starved_0_lt_count_lt_1e6": int(starved.sum()),
            "frac_starved_of_roi": round(float(starved.mean()), 6),
            "max_border_distance_px_starved": int(border_dist.max()),
            "n_starved_supervised": int((starved & sup_mask).sum()),
            "n_starved_with_ink": int((starved & sup_mask & y_true).sum()),
            "n_interior_ge_1e6": int(interior.sum()),
            "min_positive_count": float(count_fp32[count_fp32 > 0].min()),
        },
        "native_full_surface_caveat": native_p1667_r1_weight_check(),
        "digests": {
            "count_fp32_sha256": map_digest(count_fp32),
            "fp32_before_prob_sha256": map_digest(fp32_before_p),
            "fp32_after_prob_sha256": map_digest(fp32_after_p),
            "fp32_before_uint8_sha256": map_digest(fp32_before_u8),
            "fp32_after_uint8_sha256": map_digest(fp32_after_u8),
            "bf16_ref_after_prob_sha256": map_digest(ref_after_p),
            "bf16_ref_after_uint8_sha256": map_digest(ref_after_u8),
            "bf16_after_prob_sha256": map_digest(bf16_after_p),
            "bf16_after_uint8_sha256": map_digest(bf16_after_u8),
        },
        "comparison_1_hann_before_vs_after_fp32": {
            "description": f"Exact same fp32 accumulated pred/count on {N}x{N}: Villa np.clip(count,1e-6,None) vs conditional divide (where=count>0)",
            "pixel_diff_all_sup": diff_summary(fp32_before_p, fp32_before_u8, fp32_after_p, fp32_after_u8, sup_mask, y_true),
            "pixel_diff_interior_sup": diff_summary(fp32_before_p, fp32_before_u8, fp32_after_p, fp32_after_u8, sup_interior, y_true),
            "metrics_before_all_sup": eval_fp32_before_all,
            "metrics_after_all_sup": eval_fp32_after_all,
            "metric_deltas_after_minus_before_all_sup": metric_deltas(eval_fp32_after_all, eval_fp32_before_all),
            "metric_deltas_after_minus_before_interior_sup": metric_deltas(eval_fp32_after_int, eval_fp32_before_int),
        },
        "comparison_2_bf16_vs_fp32_pure_isolation": {
            "description": f"Identical villa_accumulate assembly on {N_bf}x{N_bf} (after_conditional); only torch.autocast(cpu, bfloat16) varies",
            "pixel_diff_all_sup": diff_summary(ref_after_p, ref_after_u8, bf16_after_p, bf16_after_u8, sup_mask_bf, y_true_bf),
            "pixel_diff_interior_sup": diff_summary(ref_after_p, ref_after_u8, bf16_after_p, bf16_after_u8, sup_interior_bf, y_true_bf),
            "metrics_fp32_after_all_sup": eval_ref_after_all,
            "metrics_bf16_after_all_sup": eval_bf16_after_all,
            "metric_deltas_bf16_minus_fp32_all_sup": metric_deltas(eval_bf16_after_all, eval_ref_after_all),
            "metric_deltas_bf16_minus_fp32_interior_sup": metric_deltas(eval_bf16_after_int, eval_ref_after_int),
            "also_on_before_villa_deltas_bf16_minus_fp32_all_sup": metric_deltas(eval_bf16_before_all, eval_ref_before_all),
        },
    }

    args.out.parent.mkdir(parents=True, exist_ok=True)
    args.out.write_text(json.dumps(result, indent=2) + "\n")
    print(f"Wrote {args.out} in {result['timings_and_memory']['total_wall_s']}s (RSS {peak_rss_mb:.1f} MB)")
    print(
        "Hann (fp32, all sup): n_starved=",
        result["crop_count_geometry"]["n_starved_0_lt_count_lt_1e6"],
        "n_u8_changed=",
        result["comparison_1_hann_before_vs_after_fp32"]["pixel_diff_all_sup"]["n_uint8_changed"],
        "delta_AP_f32=",
        result["comparison_1_hann_before_vs_after_fp32"]["metric_deltas_after_minus_before_all_sup"]["delta_ap_float32"],
        "delta_F05@0.50=",
        result["comparison_1_hann_before_vs_after_fp32"]["metric_deltas_after_minus_before_all_sup"]["thresholds_float32"]["0.50"]["delta_f05"],
    )
    print(
        "bf16 vs fp32 (pure isolation, all sup): n_u8_changed=",
        result["comparison_2_bf16_vs_fp32_pure_isolation"]["pixel_diff_all_sup"]["n_uint8_changed"],
        "max_abs_prob=",
        result["comparison_2_bf16_vs_fp32_pure_isolation"]["pixel_diff_all_sup"]["max_abs_prob_diff"],
        "delta_AP_f32=",
        result["comparison_2_bf16_vs_fp32_pure_isolation"]["metric_deltas_bf16_minus_fp32_all_sup"]["delta_ap_float32"],
        "delta_F05@0.50=",
        result["comparison_2_bf16_vs_fp32_pure_isolation"]["metric_deltas_bf16_minus_fp32_all_sup"]["thresholds_float32"]["0.50"]["delta_f05"],
    )


if __name__ == "__main__":
    main()
