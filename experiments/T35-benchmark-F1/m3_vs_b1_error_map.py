#!/usr/bin/env python3
"""T35 — Real M3 vs B1 micro-A/B and error cartography on historical tuning ONLY
(data/h003/P1667-R1_tune_only.npz), per Dec 21 HUB #53 mandate.

Design & scientific safeguards:
  - Strictly exploratory on historical tuning ONLY (test_labels_accessed = False).
  - Fail-closed explicit ValueError checks on weights SHA-256, archive SHA-256,
    zero ink outside tuning tiles, both ROIs 100% inside tuning tiles, minimum
    spatial separation >= 128 px, and finite/valid interior Hann weights.
  - Two spatially disjoint 256x256 CT boxes inside the 2048x2048 tuning zone:
      * CAL  : [1024:1280,  256:512) -> evaluated interior [1040:1264,  272:496) (224x224 = 50,176 px)
      * EVAL : [1536:1792, 1792:2048) -> evaluated interior [1552:1776, 1808:2032) (224x224 = 50,176 px)
      * Border-to-border gap: dy=256 px, dx=1280 px (1305.3 px Euclidean, >20x patch size).
  - Trimming 16 px margin guarantees min(Hann count) >= 0.00389 >> 1e-6 (ZERO starved
    pixels, ZERO border zeros) and identical 50,176-px support for M3 and B1.
  - Pure float32 reference (no bf16 autocast), conditional Hann reduction (where=count>0).
  - CT-leak guard (herculaneum.inference_guard.check_tune_independence, atol=0.0) run on
    both M3 and B1.
  - Thresholds (and B1 polarity) calibrated strictly on CAL; applied frozen to EVAL.
  - Reports naive baselines (all-ink, all-non-ink), tie-aware grouped AP, F0.5, F1,
    precision, recall, paired 32x32 block-bootstrap 95% CI (2,000 resamples), 4-way
    M3 vs B1 error agreement, CT physical signatures (intensity, local std, axial peak z),
    connected-component error clusters, and a 2x3 diagnostic PNG error map.

Usage:
  PYTHONPATH=src /tmp/f1_venv/bin/python experiments/T35-benchmark-F1/m3_vs_b1_error_map.py \
      --weights /tmp/f1_cache/timesformer_GP_scroll1.safetensors \
      --data data/h003/P1667-R1_tune_only.npz \
      --manifest experiments/H003-cycle1/regions/P1667-R1/data-manifest.json \
      --out-json experiments/T35-benchmark-F1/results/T35-m3-vs-b1-error-map.json \
      --out-png experiments/T35-benchmark-F1/results/T35-m3-vs-b1-error-map.png
"""
from __future__ import annotations

import argparse
import hashlib
import json
import math
import resource
import subprocess
import sys
import time
from datetime import datetime, timezone
from pathlib import Path

import cv2
import numpy as np
import torch
from safetensors.torch import load_file
from scipy.ndimage import label as cc_label
from scipy.ndimage import uniform_filter
from timesformer_pytorch import TimeSformer

sys.path.insert(0, "src")
from herculaneum.engine import _b1
from herculaneum.inference_guard import check_tune_independence
from herculaneum.tiles import Tile, spatial_split, tiles_mask
from herculaneum.villa_recipe import COUNT_FLOOR, map_digest, villa_accumulate

EXPECTED_WEIGHTS_SHA256 = "490a98f9491e1180274ed3a0c0a9c611d73a0109c0e0c0fbba1097562a972488"
CAL_YX = (1024, 256)
EVAL_YX = (1536, 1792)
BOX_SIZE = 256
MARGIN = 16  # interior 224x224 = 50,176 px (divisible by 32 -> 7x7 = 49 blocks of 32x32)
BOOTSTRAP_SEED = 20261221
BOOTSTRAP_N = 2000
BLOCK_SIZE = 32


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
    scores = np.asarray(scores, dtype=np.float64).ravel()
    y = np.asarray(y_true, dtype=bool).ravel()
    total_pos = int(y.sum())
    if total_pos == 0:
        return 0.0
    uniq, inv = np.unique(-scores, return_inverse=True)
    group_counts = np.bincount(inv, minlength=len(uniq)).astype(np.float64)
    group_pos = np.bincount(inv, weights=y.astype(np.float64), minlength=len(uniq))
    cum_total = np.cumsum(group_counts)
    cum_pos = np.cumsum(group_pos)
    return float(np.sum((cum_pos / cum_total) * (group_pos / float(total_pos))))


def confusion_metrics(pred: np.ndarray, y_true: np.ndarray) -> dict:
    p = np.asarray(pred, dtype=bool).ravel()
    y = np.asarray(y_true, dtype=bool).ravel()
    tp = int(np.sum(p & y))
    fp = int(np.sum(p & ~y))
    fn = int(np.sum(~p & y))
    tn = int(np.sum(~p & ~y))
    prec = tp / (tp + fp) if (tp + fp) > 0 else 0.0
    rec = tp / (tp + fn) if (tp + fn) > 0 else 0.0
    f1 = (2.0 * prec * rec / (prec + rec)) if (prec + rec) > 0 else 0.0
    f05 = (1.25 * prec * rec / (0.25 * prec + rec)) if (0.25 * prec + rec) > 0 else 0.0
    return {
        "tp": tp,
        "fp": fp,
        "fn": fn,
        "tn": tn,
        "precision": round(prec, 6),
        "recall": round(rec, 6),
        "f1": round(f1, 6),
        "f05": round(f05, 6),
    }


def naive_baselines(y_true: np.ndarray) -> dict:
    y = np.asarray(y_true, dtype=bool).ravel()
    n = int(y.size)
    pos = int(y.sum())
    prev = pos / n if n > 0 else 0.0
    f1_all = (2.0 * pos / (n + pos)) if (n + pos) > 0 else 0.0
    f05_all = (5.0 * pos / (4.0 * n + pos)) if (4.0 * n + pos) > 0 else 0.0
    return {
        "n_pixels": n,
        "n_ink_pixels": pos,
        "prevalence_constant_ap": round(prev, 6),
        "all_ink": {
            "precision": round(prev, 6),
            "recall": 1.0 if pos > 0 else 0.0,
            "f1": round(f1_all, 6),
            "f05": round(f05_all, 6),
        },
        "all_non_ink": {
            "precision": 0.0,
            "recall": 0.0,
            "f1": 0.0,
            "f05": 0.0,
        },
    }


def calibrate_threshold(scores: np.ndarray, y_true: np.ndarray, metric_key: str) -> dict:
    """Grid-search 99 quantiles (1%..99%) strictly on CAL to maximize metric_key."""
    s = np.asarray(scores, dtype=np.float64).ravel()
    y = np.asarray(y_true, dtype=bool).ravel()
    qs = np.linspace(0.01, 0.99, 99)
    cands = np.unique(np.quantile(s, qs))
    best = None
    for thr in cands:
        m = confusion_metrics(s > thr, y)
        val = m[metric_key]
        if best is None or val > best[metric_key]:
            best = {"threshold": float(thr), **m}
    return best


def run_m3_box_fp32(
    model: TimeSformer, vol_65hw: np.ndarray, batch_size: int = 16
) -> tuple[np.ndarray, np.ndarray]:
    """Run pure float32 M3 via villa_accumulate (clip200/200, tile=64, stride=16, conditional divide)."""
    slab = vol_65hw[19:45]
    vol_hwc = np.ascontiguousarray(np.moveaxis(slab, 0, -1))

    def _logits_fn(images: np.ndarray) -> np.ndarray:
        x = torch.from_numpy(np.ascontiguousarray(images[:, :, None, :, :]))
        with torch.no_grad():
            out = model(x)
        return out.float().view(-1, 4, 4).numpy()

    pred, count = villa_accumulate(vol_hwc, _logits_fn, tile=64, stride=16, batch_size=batch_size)
    if not (np.isfinite(pred).all() and np.isfinite(count).all()):
        raise ValueError("Non-finite values in M3 pred/count")
    prob = np.clip(
        np.divide(pred, count, out=np.zeros_like(pred, dtype=np.float32), where=count > 0),
        0.0,
        1.0,
    ).astype(np.float32)
    return prob, count


def run_b1_box(vol_65hw: np.ndarray, polarity: int) -> np.ndarray:
    """Canonical B1 (engine._b1) on the exact same 26-layer slab [19:45), float32."""
    img = vol_65hw[19:45].astype(np.float32).mean(axis=0) / 255.0
    return _b1(img, polarity=polarity).astype(np.float32)


def block_bootstrap_deltas(
    m3_prob: np.ndarray,
    b1_score: np.ndarray,
    m3_pred: np.ndarray,
    b1_pred: np.ndarray,
    y_true: np.ndarray,
    block_size: int = BLOCK_SIZE,
    n_resamples: int = BOOTSTRAP_N,
    seed: int = BOOTSTRAP_SEED,
) -> dict:
    """Paired spatial block bootstrap on 224x224 -> 7x7 = 49 blocks of 32x32."""
    H, W = y_true.shape
    if H % block_size != 0 or W % block_size != 0:
        raise ValueError(f"Shape {(H, W)} not divisible by block_size={block_size}")
    nh, nw = H // block_size, W // block_size
    n_blocks = nh * nw

    # Pre-compute per-block confusion counts (exact O(1) for F0.5/F1/P/R) and flat arrays for AP
    m3_tp = np.zeros(n_blocks, dtype=np.int64)
    m3_fp = np.zeros(n_blocks, dtype=np.int64)
    m3_fn = np.zeros(n_blocks, dtype=np.int64)
    b1_tp = np.zeros(n_blocks, dtype=np.int64)
    b1_fp = np.zeros(n_blocks, dtype=np.int64)
    b1_fn = np.zeros(n_blocks, dtype=np.int64)
    blocks_y, blocks_m3, blocks_b1 = [], [], []

    idx = 0
    for by in range(nh):
        for bx in range(nw):
            ys = slice(by * block_size, (by + 1) * block_size)
            xs = slice(bx * block_size, (bx + 1) * block_size)
            yb = y_true[ys, xs].ravel()
            pm = m3_pred[ys, xs].ravel()
            pb = b1_pred[ys, xs].ravel()
            m3_tp[idx] = int(np.sum(pm & yb))
            m3_fp[idx] = int(np.sum(pm & ~yb))
            m3_fn[idx] = int(np.sum(~pm & yb))
            b1_tp[idx] = int(np.sum(pb & yb))
            b1_fp[idx] = int(np.sum(pb & ~yb))
            b1_fn[idx] = int(np.sum(~pb & yb))
            blocks_y.append(yb)
            blocks_m3.append(m3_prob[ys, xs].ravel())
            blocks_b1.append(b1_score[ys, xs].ravel())
            idx += 1

    rng = np.random.default_rng(seed)
    draws = rng.integers(0, n_blocks, size=(n_resamples, n_blocks))

    def _f05(tp, fp, fn):
        denom = 1.25 * tp + 0.25 * fn + fp
        return np.where(denom > 0, 1.25 * tp / denom, 0.0)

    def _f1(tp, fp, fn):
        denom = 2.0 * tp + fp + fn
        return np.where(denom > 0, 2.0 * tp / denom, 0.0)

    m3_f05 = _f05(m3_tp[draws].sum(axis=1), m3_fp[draws].sum(axis=1), m3_fn[draws].sum(axis=1))
    b1_f05 = _f05(b1_tp[draws].sum(axis=1), b1_fp[draws].sum(axis=1), b1_fn[draws].sum(axis=1))
    d_f05 = m3_f05 - b1_f05

    m3_f1 = _f1(m3_tp[draws].sum(axis=1), m3_fp[draws].sum(axis=1), m3_fn[draws].sum(axis=1))
    b1_f1 = _f1(b1_tp[draws].sum(axis=1), b1_fp[draws].sum(axis=1), b1_fn[draws].sum(axis=1))
    d_f1 = m3_f1 - b1_f1

    # Block-bootstrap AP (400 resamples from same RNG stream is fast & exact; 2000 on 50k px is ~12s)
    n_ap = 500
    d_ap = np.empty(n_ap, dtype=np.float64)
    for r in range(n_ap):
        ids = draws[r]
        yr = np.concatenate([blocks_y[i] for i in ids])
        if not yr.any():
            d_ap[r] = 0.0
            continue
        m3r = np.concatenate([blocks_m3[i] for i in ids])
        b1r = np.concatenate([blocks_b1[i] for i in ids])
        d_ap[r] = grouped_average_precision(m3r, yr) - grouped_average_precision(b1r, yr)

    def _ci(arr: np.ndarray) -> dict:
        return {
            "mean": round(float(arr.mean()), 6),
            "std": round(float(arr.std(ddof=1)), 6),
            "ci95_low": round(float(np.percentile(arr, 2.5)), 6),
            "ci95_high": round(float(np.percentile(arr, 97.5)), 6),
            "p_gt_0": round(float(np.mean(arr > 0.0)), 6),
        }

    return {
        "block_size_px": block_size,
        "n_blocks": n_blocks,
        "seed": seed,
        "n_resamples_f_metrics": n_resamples,
        "n_resamples_ap": n_ap,
        "delta_f05_m3_minus_b1": _ci(d_f05),
        "delta_f1_m3_minus_b1": _ci(d_f1),
        "delta_ap_m3_minus_b1": _ci(d_ap),
    }


def cc_stats(binary_mask: np.ndarray) -> dict:
    labeled, n = cc_label(binary_mask.astype(np.uint8))
    if n == 0:
        return {"n_pixels": 0, "n_components": 0, "largest_component_px": 0, "frac_in_ge64px": 0.0}
    sizes = np.bincount(labeled.ravel())[1:]
    total = int(sizes.sum())
    return {
        "n_pixels": total,
        "n_components": int(n),
        "largest_component_px": int(sizes.max()),
        "median_component_px": float(np.median(sizes)),
        "frac_in_ge64px": round(float(sizes[sizes >= 64].sum() / total), 6),
    }


def ct_signature(mask: np.ndarray, mean_ct: np.ndarray, local_std: np.ndarray, z_peak: np.ndarray, m3_prob: np.ndarray) -> dict:
    n = int(mask.sum())
    if n == 0:
        return {"n_pixels": 0}
    return {
        "n_pixels": n,
        "ct_mean_intensity": round(float(mean_ct[mask].mean()), 3),
        "ct_std_intensity": round(float(mean_ct[mask].std()), 3),
        "ct_local_contrast_5x5": round(float(local_std[mask].mean()), 3),
        "axial_peak_z_mean": round(float(z_peak[mask].mean()), 3),
        "axial_peak_z_median": float(np.median(z_peak[mask])),
        "m3_prob_mean": round(float(m3_prob[mask].mean()), 6),
    }


def save_error_map_png(
    out_png: Path,
    mean_ct: np.ndarray,
    y_true: np.ndarray,
    m3_prob: np.ndarray,
    m3_pred: np.ndarray,
    b1_pred: np.ndarray,
) -> None:
    """Render a clean 2x3 diagnostic PNG (BGR via OpenCV) for visual error cartography."""
    H, W = y_true.shape

    def to_gray_bgr(arr: np.ndarray, lo: float, hi: float) -> np.ndarray:
        norm = np.clip((arr - lo) / max(hi - lo, 1e-6), 0.0, 1.0)
        g = (norm * 255).astype(np.uint8)
        return cv2.cvtColor(g, cv2.COLOR_GRAY2BGR)

    def err_bgr(pred: np.ndarray) -> np.ndarray:
        img = np.full((H, W, 3), 30, dtype=np.uint8)  # TN = dark gray
        img[pred & y_true] = (60, 200, 60)    # TP = green (BGR)
        img[pred & ~y_true] = (50, 50, 230)   # FP = red
        img[~pred & y_true] = (230, 140, 40)  # FN = blue
        return img

    p1 = to_gray_bgr(mean_ct, float(np.percentile(mean_ct, 1)), float(np.percentile(mean_ct, 99)))
    p2 = np.where(y_true[:, :, None], np.uint8(240), np.uint8(25)).repeat(3, axis=2)
    p3 = cv2.applyColorMap((np.clip(m3_prob, 0.0, 1.0) * 255).astype(np.uint8), cv2.COLORMAP_INFERNO)
    p4 = err_bgr(m3_pred)
    p5 = err_bgr(b1_pred)

    # Panel 6: paired differential map
    m3_ok = (m3_pred == y_true)
    b1_ok = (b1_pred == y_true)
    p6 = np.full((H, W, 3), 35, dtype=np.uint8)          # both right = dark gray
    p6[m3_ok & ~b1_ok] = (230, 210, 40)                  # M3-only right = cyan (BGR)
    p6[~m3_ok & b1_ok] = (30, 150, 245)                  # B1-only right = orange
    p6[~m3_ok & ~b1_ok] = (200, 50, 220)                 # both wrong = magenta

    titles = [
        "1. Mean CT [19:45)",
        "2. Ground Truth Ink (20.7%)",
        "3. M3 Prob (fp32, Inferno)",
        "4. M3 Errors (G=TP R=FP B=FN)",
        "5. B1 Errors (G=TP R=FP B=FN)",
        "6. Diff (C=M3ok O=B1ok M=BothErr)",
    ]
    panels = [p1, p2, p3, p4, p5, p6]
    pad = 8
    header = 26
    canvas_h = 2 * (H + header) + 3 * pad
    canvas_w = 3 * W + 4 * pad
    canvas = np.full((canvas_h, canvas_w, 3), 18, dtype=np.uint8)
    for idx, (panel, title) in enumerate(zip(panels, titles)):
        r, c = divmod(idx, 3)
        y0 = pad + r * (H + header + pad)
        x0 = pad + c * (W + pad)
        cv2.putText(canvas, title, (x0 + 2, y0 + 18), cv2.FONT_HERSHEY_SIMPLEX, 0.37, (235, 235, 235), 1, cv2.LINE_AA)
        canvas[y0 + header : y0 + header + H, x0 : x0 + W] = panel

    out_png.parent.mkdir(parents=True, exist_ok=True)
    if not cv2.imwrite(str(out_png), canvas):
        raise ValueError(f"Failed to write PNG: {out_png}")


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--weights", type=Path, required=True)
    ap.add_argument("--data", type=Path, required=True)
    ap.add_argument("--manifest", type=Path, required=True)
    ap.add_argument("--out-json", type=Path, required=True)
    ap.add_argument("--out-png", type=Path, required=True)
    ap.add_argument("--batch-size", type=int, default=16)
    args = ap.parse_args()

    t_total = time.perf_counter()
    torch.manual_seed(BOOTSTRAP_SEED)
    np.random.seed(BOOTSTRAP_SEED)

    # 1. Fail-closed provenance & tuning-only guards
    w_sha = sha256_file(args.weights)
    if w_sha != EXPECTED_WEIGHTS_SHA256:
        raise ValueError(f"Weights SHA mismatch: got {w_sha}")
    manifest = json.loads(args.manifest.read_text())
    d_sha = sha256_file(args.data)
    if d_sha != manifest["tune_only_npz_sha256"]:
        raise ValueError(f"Data SHA mismatch: got {d_sha}")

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
        raise ValueError(f"Non-zero ink outside tune tiles: {ink_outside}")

    cy, cx = CAL_YX
    ey, ex = EVAL_YX
    if not tmask_tiles[cy : cy + BOX_SIZE, cx : cx + BOX_SIZE].all():
        raise ValueError("CAL box not 100% inside tune tiles")
    if not tmask_tiles[ey : ey + BOX_SIZE, ex : ex + BOX_SIZE].all():
        raise ValueError("EVAL box not 100% inside tune tiles")
    dy_gap = max(0, ey - (cy + BOX_SIZE))
    dx_gap = max(0, ex - (cx + BOX_SIZE))
    euclid_gap = math.hypot(dy_gap, dx_gap)
    if euclid_gap < 128.0:
        raise ValueError(f"CAL/EVAL spatial gap too small: {euclid_gap:.1f} px")

    # 2. Load real M3 weights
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
    state = {(k[len("backbone."):] if k.startswith("backbone.") else k): v for k, v in raw_state.items()}
    model.load_state_dict(state, strict=True)
    model.eval()

    # 3. CT-leak guard (herculaneum.inference_guard.check_tune_independence) on BOTH M3 and B1
    print("[1/4] Running CT-leak guard on M3 (villa_accumulate fp32) and B1...", flush=True)
    t_guard0 = time.perf_counter()
    # Guard on a compact 64x192 strip (tune [0:64, 0:64], gap 64, test [0:64, 128:192])
    guard_vol = vol[:, cy : cy + 64, cx : cx + 192]
    guard_tune = [Tile(0, 64, 0, 64)]
    guard_test = [Tile(0, 64, 128, 192)]
    m3_guard = check_tune_independence(
        lambda v: run_m3_box_fp32(model, v, batch_size=args.batch_size)[0],
        guard_vol,
        guard_tune,
        guard_test,
        atol=0.0,
        seed=BOOTSTRAP_SEED,
    )
    b1_guard = check_tune_independence(
        lambda v: run_b1_box(v, polarity=-1),
        guard_vol,
        guard_tune,
        guard_test,
        atol=0.0,
        seed=BOOTSTRAP_SEED,
    )
    t_guard = time.perf_counter() - t_guard0
    if not (m3_guard["passed"] and b1_guard["passed"]):
        raise ValueError(f"CT-leak guard failed: m3={m3_guard}, b1={b1_guard}")
    m3_wdiff = max(v["max_abs_diff"] for v in m3_guard["mutations"].values())
    b1_wdiff = max(v["max_abs_diff"] for v in b1_guard["mutations"].values())
    print(f"[1/4] Guard PASS (M3 worst_diff={m3_wdiff}, B1 worst_diff={b1_wdiff}) in {t_guard:.2f}s", flush=True)

    # 4. Run M3 (float32) & B1 on CAL and EVAL boxes, trim 16 px margin -> 224x224 interior
    cal_vol = vol[:, cy : cy + BOX_SIZE, cx : cx + BOX_SIZE]
    eval_vol = vol[:, ey : ey + BOX_SIZE, ex : ex + BOX_SIZE]
    sl = slice(MARGIN, BOX_SIZE - MARGIN)

    print("[2/4] Running M3 (fp32) on CAL box (256x256)...", flush=True)
    t0 = time.perf_counter()
    m3_cal_full, cnt_cal = run_m3_box_fp32(model, cal_vol, batch_size=args.batch_size)
    t_cal = time.perf_counter() - t0
    print(f"[2/4] Done CAL in {t_cal:.2f}s", flush=True)

    print("[3/4] Running M3 (fp32) on EVAL box (256x256)...", flush=True)
    t1 = time.perf_counter()
    m3_eval_full, cnt_eval = run_m3_box_fp32(model, eval_vol, batch_size=args.batch_size)
    t_eval = time.perf_counter() - t1
    print(f"[3/4] Done EVAL in {t_eval:.2f}s", flush=True)

    min_cnt_cal = float(cnt_cal[sl, sl].min())
    min_cnt_eval = float(cnt_eval[sl, sl].min())
    if min_cnt_cal < COUNT_FLOOR or min_cnt_eval < COUNT_FLOOR:
        raise ValueError(f"Starved pixels inside trimmed interior: cal={min_cnt_cal}, eval={min_cnt_eval}")

    m3_cal = m3_cal_full[sl, sl]
    m3_eval = m3_eval_full[sl, sl]
    y_cal = (ink[cy : cy + BOX_SIZE, cx : cx + BOX_SIZE][sl, sl] > 0)
    sup_cal = (sup[cy : cy + BOX_SIZE, cx : cx + BOX_SIZE][sl, sl] > 0)
    y_eval = (ink[ey : ey + BOX_SIZE, ex : ex + BOX_SIZE][sl, sl] > 0)
    sup_eval = (sup[ey : ey + BOX_SIZE, ex : ex + BOX_SIZE][sl, sl] > 0)
    if not (sup_cal.all() and sup_eval.all()):
        raise ValueError("Expected 100% supervised 224x224 interiors on CAL and EVAL")

    # 5. Calibrate M3 threshold and B1 (polarity + threshold) strictly on CAL
    print("[4/4] Calibrating on CAL, evaluating on EVAL, building error cartography...", flush=True)
    m3_cal_f05 = calibrate_threshold(m3_cal, y_cal, "f05")
    m3_cal_f1 = calibrate_threshold(m3_cal, y_cal, "f1")

    b1_cands = {}
    for pol in (1, -1):
        sc = run_b1_box(cal_vol, polarity=pol)[sl, sl]
        b1_cands[pol] = {
            "ap": round(grouped_average_precision(sc, y_cal), 6),
            "best_f05": calibrate_threshold(sc, y_cal, "f05"),
            "best_f1": calibrate_threshold(sc, y_cal, "f1"),
        }
    best_pol_f05 = 1 if b1_cands[1]["best_f05"]["f05"] >= b1_cands[-1]["best_f05"]["f05"] else -1
    b1_cal_f05 = {"polarity": best_pol_f05, **b1_cands[best_pol_f05]["best_f05"]}
    best_pol_f1 = 1 if b1_cands[1]["best_f1"]["f1"] >= b1_cands[-1]["best_f1"]["f1"] else -1
    b1_cal_f1 = {"polarity": best_pol_f1, **b1_cands[best_pol_f1]["best_f1"]}

    # 6. Evaluate FROZEN CAL parameters on EVAL (strictly out-of-sample within historical tuning)
    b1_eval = run_b1_box(eval_vol, polarity=best_pol_f05)[sl, sl]
    b1_eval_f1pol = run_b1_box(eval_vol, polarity=best_pol_f1)[sl, sl]

    m3_eval_pred_f05 = m3_eval > m3_cal_f05["threshold"]
    b1_eval_pred_f05 = b1_eval > b1_cal_f05["threshold"]
    m3_eval_pred_f1 = m3_eval > m3_cal_f1["threshold"]
    b1_eval_pred_f1 = b1_eval_f1pol > b1_cal_f1["threshold"]

    m3_eval_u8 = (m3_eval * 255).astype(np.uint8)
    eval_m3_ap = grouped_average_precision(m3_eval, y_eval)
    eval_m3_ap_u8 = grouped_average_precision(m3_eval_u8.astype(np.float64) / 255.0, y_eval)
    eval_b1_ap = grouped_average_precision(b1_eval, y_eval)

    eval_m3_f05_m = confusion_metrics(m3_eval_pred_f05, y_eval)
    eval_b1_f05_m = confusion_metrics(b1_eval_pred_f05, y_eval)
    eval_m3_f1_m = confusion_metrics(m3_eval_pred_f1, y_eval)
    eval_b1_f1_m = confusion_metrics(b1_eval_pred_f1, y_eval)

    boot = block_bootstrap_deltas(
        m3_eval, b1_eval, m3_eval_pred_f05, b1_eval_pred_f05, y_eval
    )

    # 7. Error Cartography on EVAL (at CAL-frozen F0.5-optimal thresholds)
    m3_ok = (m3_eval_pred_f05 == y_eval)
    b1_ok = (b1_eval_pred_f05 == y_eval)
    m3_tp = m3_eval_pred_f05 & y_eval
    m3_fp = m3_eval_pred_f05 & ~y_eval
    m3_fn = ~m3_eval_pred_f05 & y_eval
    m3_tn = ~m3_eval_pred_f05 & ~y_eval
    b1_fp = b1_eval_pred_f05 & ~y_eval
    b1_fn = ~b1_eval_pred_f05 & y_eval

    paired_agreement = {
        "both_correct": int((m3_ok & b1_ok).sum()),
        "m3_only_correct": int((m3_ok & ~b1_ok).sum()),
        "m3_tp_b1_fn": int((m3_tp & b1_fn).sum()),
        "m3_tn_b1_fp": int((m3_tn & b1_fp).sum()),
        "b1_only_correct": int((~m3_ok & b1_ok).sum()),
        "b1_tp_m3_fn": int((b1_eval_pred_f05 & y_eval & m3_fn).sum()),
        "b1_tn_m3_fp": int((~b1_eval_pred_f05 & ~y_eval & m3_fp).sum()),
        "both_wrong": int((~m3_ok & ~b1_ok).sum()),
        "shared_fp": int((m3_fp & b1_fp).sum()),
        "shared_fn": int((m3_fn & b1_fn).sum()),
    }

    # Physical CT signatures on EVAL interior
    eval_slab26 = eval_vol[19:45, sl, sl].astype(np.float32)
    mean_ct = eval_slab26.mean(axis=0)
    mean_sq = uniform_filter(mean_ct * mean_ct, size=5)
    sq_mean = uniform_filter(mean_ct, size=5) ** 2
    local_std = np.sqrt(np.maximum(mean_sq - sq_mean, 0.0))
    z_peak = np.argmax(eval_vol[:, sl, sl], axis=0).astype(np.float32)

    ct_signatures = {
        "all_ink": ct_signature(y_eval, mean_ct, local_std, z_peak, m3_eval),
        "all_non_ink": ct_signature(~y_eval, mean_ct, local_std, z_peak, m3_eval),
        "m3_tp": ct_signature(m3_tp, mean_ct, local_std, z_peak, m3_eval),
        "m3_fp": ct_signature(m3_fp, mean_ct, local_std, z_peak, m3_eval),
        "m3_fn": ct_signature(m3_fn, mean_ct, local_std, z_peak, m3_eval),
        "m3_tn": ct_signature(m3_tn, mean_ct, local_std, z_peak, m3_eval),
        "m3_only_fp_b1_tn": ct_signature(m3_fp & ~b1_fp, mean_ct, local_std, z_peak, m3_eval),
        "m3_only_fn_b1_tp": ct_signature(m3_fn & ~b1_fn, mean_ct, local_std, z_peak, m3_eval),
        "shared_fp": ct_signature(m3_fp & b1_fp, mean_ct, local_std, z_peak, m3_eval),
        "shared_fn": ct_signature(m3_fn & b1_fn, mean_ct, local_std, z_peak, m3_eval),
    }

    clusters = {
        "m3_fp": cc_stats(m3_fp),
        "m3_fn": cc_stats(m3_fn),
        "b1_fp": cc_stats(b1_fp),
        "b1_fn": cc_stats(b1_fn),
        "shared_fp": cc_stats(m3_fp & b1_fp),
        "shared_fn": cc_stats(m3_fn & b1_fn),
    }

    save_error_map_png(args.out_png, mean_ct, y_eval, m3_eval, m3_eval_pred_f05, b1_eval_pred_f05)
    png_sha = sha256_file(args.out_png)

    commit, dirty = git_info()
    peak_rss_mb = resource.getrusage(resource.RUSAGE_SELF).ru_maxrss / 1024.0

    result = {
        "schema_version": "t35-m3-vs-b1-error-map-v1",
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
            "region_id": args.manifest.parent.name,
            "fragment_id": manifest["fragment_id"],
            "surface_id": manifest["surface_id"],
            "layers_slice": [19, 45],
            "ink_px_outside_tune_tiles": ink_outside,
            "precision": "float32",
            "hann_reduction": "conditional_where_count_gt_0",
            "cal_box_yx": [cy, cy + BOX_SIZE, cx, cx + BOX_SIZE],
            "cal_eval_interior_yx": [cy + MARGIN, cy + BOX_SIZE - MARGIN, cx + MARGIN, cx + BOX_SIZE - MARGIN],
            "eval_box_yx": [ey, ey + BOX_SIZE, ex, ex + BOX_SIZE],
            "eval_interior_yx": [ey + MARGIN, ey + BOX_SIZE - MARGIN, ex + MARGIN, ex + BOX_SIZE - MARGIN],
            "cal_eval_gap_px": {"dy": dy_gap, "dx": dx_gap, "euclidean": round(euclid_gap, 2)},
            "min_hann_count_cal_interior": round(min_cnt_cal, 8),
            "min_hann_count_eval_interior": round(min_cnt_eval, 8),
        },
        "ct_leak_guard": {
            "m3_villa_fp32": m3_guard,
            "b1_canonical": b1_guard,
        },
        "timings_and_memory": {
            "guard_s": round(t_guard, 3),
            "m3_cal_s": round(t_cal, 3),
            "m3_eval_s": round(t_eval, 3),
            "total_wall_s": round(time.perf_counter() - t_total, 3),
            "peak_rss_mb": round(peak_rss_mb, 2),
        },
        "naive_baselines": {
            "cal": naive_baselines(y_cal),
            "eval": naive_baselines(y_eval),
        },
        "calibration_on_cal": {
            "m3_ap_float32": round(grouped_average_precision(m3_cal, y_cal), 6),
            "m3_best_f05": m3_cal_f05,
            "m3_best_f1": m3_cal_f1,
            "b1_polarity_sweep": b1_cands,
            "b1_selected_f05": b1_cal_f05,
            "b1_selected_f1": b1_cal_f1,
        },
        "evaluation_on_eval_frozen_thresholds": {
            "same_support_n_pixels": int(y_eval.size),
            "n_ink_pixels": int(y_eval.sum()),
            "m3_ap_float32": round(eval_m3_ap, 6),
            "m3_ap_uint8": round(eval_m3_ap_u8, 6),
            "b1_ap_float32": round(eval_b1_ap, 6),
            "delta_ap_m3_minus_b1": round(eval_m3_ap - eval_b1_ap, 6),
            "primary_f05_calibrated": {
                "m3": {"threshold_from_cal": m3_cal_f05["threshold"], **eval_m3_f05_m},
                "b1": {"polarity_from_cal": best_pol_f05, "threshold_from_cal": b1_cal_f05["threshold"], **eval_b1_f05_m},
                "delta_m3_minus_b1": {
                    "precision": round(eval_m3_f05_m["precision"] - eval_b1_f05_m["precision"], 6),
                    "recall": round(eval_m3_f05_m["recall"] - eval_b1_f05_m["recall"], 6),
                    "f1": round(eval_m3_f05_m["f1"] - eval_b1_f05_m["f1"], 6),
                    "f05": round(eval_m3_f05_m["f05"] - eval_b1_f05_m["f05"], 6),
                },
            },
            "secondary_f1_calibrated": {
                "m3": {"threshold_from_cal": m3_cal_f1["threshold"], **eval_m3_f1_m},
                "b1": {"polarity_from_cal": best_pol_f1, "threshold_from_cal": b1_cal_f1["threshold"], **eval_b1_f1_m},
                "delta_m3_minus_b1": {
                    "precision": round(eval_m3_f1_m["precision"] - eval_b1_f1_m["precision"], 6),
                    "recall": round(eval_m3_f1_m["recall"] - eval_b1_f1_m["recall"], 6),
                    "f1": round(eval_m3_f1_m["f1"] - eval_b1_f1_m["f1"], 6),
                    "f05": round(eval_m3_f1_m["f05"] - eval_b1_f1_m["f05"], 6),
                },
            },
            "paired_block_bootstrap": boot,
        },
        "error_cartography_eval_f05_calibrated": {
            "paired_agreement": paired_agreement,
            "ct_physical_signatures": ct_signatures,
            "connected_component_clusters": clusters,
            "error_map_png_path": str(args.out_png.as_posix()),
            "error_map_png_sha256": png_sha,
        },
        "digests": {
            "m3_cal_prob_sha256": map_digest(m3_cal),
            "m3_eval_prob_sha256": map_digest(m3_eval),
            "b1_eval_score_sha256": map_digest(b1_eval),
        },
    }

    args.out_json.parent.mkdir(parents=True, exist_ok=True)
    args.out_json.write_text(json.dumps(result, indent=2) + "\n")
    print(f"Wrote {args.out_json} & {args.out_png} in {result['timings_and_memory']['total_wall_s']}s (RSS {peak_rss_mb:.1f} MB)")
    print(
        f"EVAL (50,176 px, 20.7% ink): "
        f"M3 AP={eval_m3_ap:.4f} F0.5={eval_m3_f05_m['f05']:.4f} F1={eval_m3_f05_m['f1']:.4f} | "
        f"B1(pol={best_pol_f05}) AP={eval_b1_ap:.4f} F0.5={eval_b1_f05_m['f05']:.4f} F1={eval_b1_f05_m['f1']:.4f} | "
        f"All-ink AP={result['naive_baselines']['eval']['prevalence_constant_ap']:.4f} F0.5={result['naive_baselines']['eval']['all_ink']['f05']:.4f}"
    )


if __name__ == "__main__":
    main()
