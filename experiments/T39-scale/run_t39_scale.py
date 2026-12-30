#!/usr/bin/env python3
"""T39 — Exploratory physical-scale mismatch benchmark on historical tuning ONLY
(data/h003/P1667-R2_tune_only.npz), testing the physical hypothesis from T38 (#120):
M3 (timesformer_GP_scroll1) was trained on Scroll 1 at 7.91 um/px (26 layers = 205.7 um),
whereas PHerc1667 is rendered at 2.40 um/px (26 layers = 62.4 um, 3.3x finer).

Compares 5 strictly local, zero-padding physical-scale configurations on the EXACT SAME
224x224 CAL ([528:752)^2) and EVAL ([1296:1520)^2) interiors as T38 (#120):
  1. s1x_xy_1x_z : 2.40 um XY x 2.40 um Z ([19:45), 62.4 um depth, nominal T38 d=0)
  2. s2x_xy_1x_z : 4.80 um XY x 2.40 um Z ([19:45), 62.4 um depth)
  3. s2x_xy_2x_z : 4.80 um XY x 4.80 um Z ([6:58) 2x block-mean, 124.8 um depth)
  4. s3x_xy_1x_z : 7.20 um XY x 2.40 um Z ([19:45), 62.4 um depth)
  5. s3x_xy_2x_z : 7.20 um XY x 4.80 um Z ([6:58) 2x block-mean, 124.8 um depth)

Safeguards:
  - Strictly exploratory on historical tuning ONLY (test_labels_accessed = False, 0 €).
  - Pure float32, exact villa_accumulate (clip 0..200/200, tile=64, stride=16, conditional divide).
  - Local area-average downsampling (reshape.mean, zero global normalization, zero padding).
  - CAL/EVAL border-to-border gap even at 3x XY (480x480 boxes): dy=288, dx=288 (407.3 px > 192 px patch).
  - CT-leak guard (check_tune_independence, atol=0.0) on s1x_xy_1x_z and s3x_xy_2x_z.
  - Non-neural control B1 at all 5 scales + naive baselines + paired 32/56/112 block bootstrap.

Usage:
  PYTHONPATH=src /tmp/f1_venv/bin/python experiments/T39-scale/run_t39_scale.py \
      --weights /tmp/f1_cache/timesformer_GP_scroll1.safetensors \
      --data data/h003/P1667-R2_tune_only.npz \
      --manifest experiments/H003-cycle1/regions/P1667-R2/data-manifest.json \
      --out-json experiments/T39-scale/results/T39-scale-sensitivity.json \
      --out-png experiments/T39-scale/results/T39-scale-sensitivity.png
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
from timesformer_pytorch import TimeSformer

sys.path.insert(0, "src")
from herculaneum.engine import _b1
from herculaneum.inference_guard import check_tune_independence
from herculaneum.tiles import Tile, spatial_split, tiles_mask
from herculaneum.villa_recipe import COUNT_FLOOR, map_digest, villa_accumulate

EXPECTED_WEIGHTS_SHA256 = "490a98f9491e1180274ed3a0c0a9c611d73a0109c0e0c0fbba1097562a972488"
NATIVE_UM = 2.403
CAL_INT = (528, 752, 528, 752)     # 224x224 interior (exact T38 CAL)
EVAL_INT = (1296, 1520, 1296, 1520)  # 224x224 interior (exact T38 EVAL)
SEED = 20261230
BOOT_N_F = 2000
BOOT_N_AP = 500
BLOCK_SIZES = (32, 56, 112)

# (name, xy_factor, z_factor, pad_native_each_side)
# Box sizes around 224x224 interior:
#   1x: 224 + 2*16  = 256 -> 256/1 = 256 (169 patches)
#   2x: 224 + 2*64  = 352 -> 352/2 = 176 (64 patches; margin 32 ds px >= 16)
#   3x: 224 + 2*128 = 480 -> 480/3 = 160 (49 patches; margin 42.7 ds px >= 16)
CONFIGS = [
    ("s1x_xy_1x_z", 1, 1, 16),
    ("s2x_xy_1x_z", 2, 1, 64),
    ("s2x_xy_2x_z", 2, 2, 64),
    ("s3x_xy_1x_z", 3, 1, 128),
    ("s3x_xy_2x_z", 3, 2, 128),
]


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
    n = tp + fp + fn + tn
    prec = tp / (tp + fp) if (tp + fp) > 0 else 0.0
    rec = tp / (tp + fn) if (tp + fn) > 0 else 0.0
    f1 = (2.0 * prec * rec / (prec + rec)) if (prec + rec) > 0 else 0.0
    f05 = (1.25 * prec * rec / (0.25 * prec + rec)) if (0.25 * prec + rec) > 0 else 0.0
    return {
        "tp": tp,
        "fp": fp,
        "fn": fn,
        "tn": tn,
        "frac_pred_pos": round((tp + fp) / n, 6) if n > 0 else 0.0,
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
        "all_ink": {"precision": round(prev, 6), "recall": 1.0 if pos > 0 else 0.0, "f1": round(f1_all, 6), "f05": round(f05_all, 6)},
        "all_non_ink": {"precision": 0.0, "recall": 0.0, "f1": 0.0, "f05": 0.0},
    }


def score_quantiles(scores: np.ndarray, y_true: np.ndarray) -> dict:
    s = np.asarray(scores, dtype=np.float64).ravel()
    y = np.asarray(y_true, dtype=bool).ravel()

    def _q(arr):
        return {
            "mean": round(float(arr.mean()), 6),
            "p10": round(float(np.percentile(arr, 10)), 6),
            "p50": round(float(np.percentile(arr, 50)), 6),
            "p90": round(float(np.percentile(arr, 90)), 6),
        }

    return {"ink": _q(s[y]), "non_ink": _q(s[~y])}


def calibrate_threshold_f05(scores: np.ndarray, y_true: np.ndarray) -> dict:
    s = np.asarray(scores, dtype=np.float64).ravel()
    y = np.asarray(y_true, dtype=bool).ravel()
    cands = np.unique(np.quantile(s, np.linspace(0.01, 0.99, 99)))
    best = None
    for thr in cands:
        m = confusion_metrics(s > thr, y)
        if best is None or m["f05"] > best["f05"]:
            best = {"threshold": float(thr), **m}
    return best


def load_m3(weights: Path) -> TimeSformer:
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
    raw_state = load_file(str(weights))
    state = {(k[len("backbone."):] if k.startswith("backbone.") else k): v for k, v in raw_state.items()}
    model.load_state_dict(state, strict=True)
    model.eval()
    return model


def downsample_slab(vol_65hw: np.ndarray, xy_factor: int, z_factor: int) -> np.ndarray:
    """Strictly local area-average downsampling to (26, H//xy, W//xy) float32 in [0, 255]."""
    if z_factor == 1:
        slab = vol_65hw[19:45].astype(np.float32)  # 26 layers centered on z=32
    elif z_factor == 2:
        # 52 layers [6:58) centered on z=32 -> 26 exact 2-layer means (zero padding)
        slab = vol_65hw[6:58].astype(np.float32).reshape(26, 2, vol_65hw.shape[1], vol_65hw.shape[2]).mean(axis=1)
    else:
        raise ValueError(f"Unsupported z_factor: {z_factor}")

    if xy_factor == 1:
        return slab
    Z, H, W = slab.shape
    if H % xy_factor != 0 or W % xy_factor != 0:
        raise ValueError(f"Shape {(H, W)} not divisible by xy_factor={xy_factor}")
    return slab.reshape(Z, H // xy_factor, xy_factor, W // xy_factor, xy_factor).mean(axis=(2, 4))


def run_m3_scaled_fp32(
    model: TimeSformer,
    vol_65hw: np.ndarray,
    xy_factor: int,
    z_factor: int,
    pad_native: int,
    batch_size: int = 16,
) -> tuple[np.ndarray, float]:
    """Run M3 fp32 at (xy_factor, z_factor), upsample to native box, crop 224x224 interior."""
    slab = downsample_slab(vol_65hw, xy_factor, z_factor)
    vol_hwc = np.ascontiguousarray(np.moveaxis(slab, 0, -1))

    def _logits_fn(images: np.ndarray) -> np.ndarray:
        x = torch.from_numpy(np.ascontiguousarray(images[:, :, None, :, :]))
        with torch.no_grad():
            out = model(x)
        return out.float().view(-1, 4, 4).numpy()

    pred, count = villa_accumulate(vol_hwc, _logits_fn, tile=64, stride=16, batch_size=batch_size)
    if not (np.isfinite(pred).all() and np.isfinite(count).all()):
        raise ValueError(f"Non-finite M3 pred/count for xy={xy_factor}, z={z_factor}")
    prob_ds = np.clip(
        np.divide(pred, count, out=np.zeros_like(pred, dtype=np.float32), where=count > 0),
        0.0,
        1.0,
    ).astype(np.float32)

    # Check Hann count inside the downscaled interior corresponding to the 224x224 native interior
    m_ds = pad_native // xy_factor
    min_cnt = float(count[m_ds : count.shape[0] - m_ds, m_ds : count.shape[1] - m_ds].min())
    if min_cnt < COUNT_FLOOR:
        raise ValueError(f"Starved pixels in interior for xy={xy_factor}, z={z_factor}: min_cnt={min_cnt}")

    if xy_factor == 1:
        prob_native = prob_ds
    else:
        H_nat, W_nat = vol_65hw.shape[1], vol_65hw.shape[2]
        prob_native = cv2.resize(prob_ds, (W_nat, H_nat), interpolation=cv2.INTER_LINEAR).astype(np.float32)

    return prob_native[pad_native : prob_native.shape[0] - pad_native, pad_native : prob_native.shape[1] - pad_native], min_cnt


def run_b1_scaled(vol_65hw: np.ndarray, xy_factor: int, z_factor: int, pad_native: int, polarity: int) -> np.ndarray:
    slab = downsample_slab(vol_65hw, xy_factor, z_factor)
    img_ds = slab.mean(axis=0) / 255.0
    sc_ds = _b1(img_ds, polarity=polarity).astype(np.float32)
    if xy_factor == 1:
        sc_nat = sc_ds
    else:
        sc_nat = cv2.resize(sc_ds, (vol_65hw.shape[2], vol_65hw.shape[1]), interpolation=cv2.INTER_LINEAR).astype(np.float32)
    return sc_nat[pad_native : sc_nat.shape[0] - pad_native, pad_native : sc_nat.shape[1] - pad_native]


def paired_block_bootstrap_multi(
    pairs_ap: dict[str, tuple[np.ndarray, np.ndarray]],
    pairs_bin: dict[str, tuple[np.ndarray, np.ndarray]],
    y_true: np.ndarray,
) -> dict:
    H, W = y_true.shape
    out = {}
    for b in BLOCK_SIZES:
        nh, nw = H // b, W // b
        nb = nh * nw
        rng = np.random.default_rng(SEED)
        draws = rng.integers(0, nb, size=(BOOT_N_F, nb))

        def _blk_sums(mask: np.ndarray) -> np.ndarray:
            return mask.reshape(nh, b, nw, b).sum(axis=(1, 3)).ravel()

        def _f05(tp, pos_pred, pos_true):
            denom = 4.0 * pos_pred + pos_true
            return np.divide(5.0 * tp, denom, out=np.zeros_like(denom, dtype=np.float64), where=denom > 0)

        by_y = _blk_sums(y_true)
        y_draw_sum = by_y[draws].sum(axis=1)
        n_no_ink = int((y_draw_sum == 0).sum())

        bin_res = {}
        for name, (pa, pb) in pairs_bin.items():
            tpa = _blk_sums(pa & y_true)[draws].sum(axis=1)
            ppa = _blk_sums(pa)[draws].sum(axis=1)
            tpb = _blk_sums(pb & y_true)[draws].sum(axis=1)
            ppb = _blk_sums(pb)[draws].sum(axis=1)
            diff = _f05(tpa, ppa, y_draw_sum) - _f05(tpb, ppb, y_draw_sum)
            bin_res[name] = {
                "mean": round(float(diff.mean()), 6),
                "std": round(float(diff.std(ddof=1)), 6),
                "ci95_low": round(float(np.percentile(diff, 2.5)), 6),
                "ci95_high": round(float(np.percentile(diff, 97.5)), 6),
                "p_gt_0": round(float(np.mean(diff > 0.0)), 6),
            }

        y_blocks = [y_true[r * b : (r + 1) * b, c * b : (c + 1) * b].ravel() for r in range(nh) for c in range(nw)]
        ap_res = {}
        for name, (sa, sb) in pairs_ap.items():
            a_blocks = [sa[r * b : (r + 1) * b, c * b : (c + 1) * b].ravel() for r in range(nh) for c in range(nw)]
            b_blocks = [sb[r * b : (r + 1) * b, c * b : (c + 1) * b].ravel() for r in range(nh) for c in range(nw)]
            diffs = np.empty(BOOT_N_AP, dtype=np.float64)
            for i in range(BOOT_N_AP):
                ids = draws[i]
                yr = np.concatenate([y_blocks[j] for j in ids])
                if not yr.any():
                    diffs[i] = 0.0
                    continue
                ar = np.concatenate([a_blocks[j] for j in ids])
                br = np.concatenate([b_blocks[j] for j in ids])
                diffs[i] = grouped_average_precision(ar, yr) - grouped_average_precision(br, yr)
            ap_res[name] = {
                "mean": round(float(diffs.mean()), 6),
                "std": round(float(diffs.std(ddof=1)), 6),
                "ci95_low": round(float(np.percentile(diffs, 2.5)), 6),
                "ci95_high": round(float(np.percentile(diffs, 97.5)), 6),
                "p_gt_0": round(float(np.mean(diffs > 0.0)), 6),
            }

        out[f"block_{b}x{b}"] = {
            "n_blocks": nb,
            "n_draws_f05": BOOT_N_F,
            "n_draws_ap": BOOT_N_AP,
            "n_draws_without_ink_f05": n_no_ink,
            "delta_ap": ap_res,
            "delta_f05": bin_res,
        }
    return out


def save_scale_figure(
    out_png: Path,
    mean_ct: np.ndarray,
    y_true: np.ndarray,
    b1_nom: np.ndarray,
    m3_maps: dict[str, np.ndarray],
    ap_eval: dict[str, float],
    b1_ap: float,
) -> None:
    H, W = y_true.shape

    def to_gray_bgr(arr: np.ndarray) -> np.ndarray:
        lo, hi = float(np.percentile(arr, 1)), float(np.percentile(arr, 99))
        g = (np.clip((arr - lo) / max(hi - lo, 1e-6), 0.0, 1.0) * 255).astype(np.uint8)
        return cv2.cvtColor(g, cv2.COLOR_GRAY2BGR)

    panels = [
        (to_gray_bgr(mean_ct), "1. Mean CT [19:45) 2.4um"),
        (np.where(y_true[:, :, None], np.uint8(240), np.uint8(25)).repeat(3, axis=2), f"2. GT Ink ({100*y_true.mean():.1f}%)"),
        (to_gray_bgr(b1_nom), f"3. B1(1x) AP={b1_ap:.3f}"),
    ]
    for idx, (cname, xy, zf, _) in enumerate(CONFIGS, start=4):
        pm = cv2.applyColorMap((np.clip(m3_maps[cname], 0.0, 1.0) * 255).astype(np.uint8), cv2.COLORMAP_INFERNO)
        panels.append((pm, f"{idx}. M3 {xy}xXY/{zf}xZ AP={ap_eval[cname]:.3f}"))

    pad, header = 8, 26
    canvas_h = 2 * (H + header) + 3 * pad
    canvas_w = 4 * W + 5 * pad
    canvas = np.full((canvas_h, canvas_w, 3), 18, dtype=np.uint8)
    for i, (panel, title) in enumerate(panels):
        r, c = divmod(i, 4)
        y0 = pad + r * (H + header + pad)
        x0 = pad + c * (W + pad)
        cv2.putText(canvas, title, (x0 + 2, y0 + 18), cv2.FONT_HERSHEY_SIMPLEX, 0.36, (235, 235, 235), 1, cv2.LINE_AA)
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
    torch.manual_seed(SEED)
    np.random.seed(SEED)
    commit, dirty = git_info()
    script_sha = sha256_file(Path(__file__))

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

    max_pad = max(p for _, _, _, p in CONFIGS)
    cy0, cy1, cx0, cx1 = CAL_INT
    ey0, ey1, ex0, ex1 = EVAL_INT
    if not (
        tmask_tiles[cy0 - max_pad : cy1 + max_pad, cx0 - max_pad : cx1 + max_pad].all()
        and tmask_tiles[ey0 - max_pad : ey1 + max_pad, ex0 - max_pad : ex1 + max_pad].all()
    ):
        raise ValueError("Max-padded CAL/EVAL boxes not 100% inside tuning tiles")
    dy_gap = (ey0 - max_pad) - (cy1 + max_pad)
    dx_gap = (ex0 - max_pad) - (cx1 + max_pad)
    euclid_gap = math.hypot(max(0, dy_gap), max(0, dx_gap))
    if euclid_gap < 256.0:
        raise ValueError(f"Max-padded CAL/EVAL gap too small: {euclid_gap:.1f} px")

    y_cal = (ink[cy0:cy1, cx0:cx1] > 0)
    y_eval = (ink[ey0:ey1, ex0:ex1] > 0)
    if not (sup[cy0:cy1, cx0:cx1].all() and sup[ey0:ey1, ex0:ex1].all()):
        raise ValueError("Expected 100% supervised 224x224 interiors")

    model = load_m3(args.weights)

    # 2. CT-leak guard on 1x (64x192) and 3x_2x (192x576 -> 64x192 downsampled, gap 192 native = 64 ds)
    print("[1/3] Running CT-leak guard on s1x_xy_1x_z and s3x_xy_2x_z...", flush=True)
    tg0 = time.perf_counter()
    g1_vol = vol[:, cy0 : cy0 + 64, cx0 : cx0 + 192]
    g_m3_1x = check_tune_independence(
        lambda v: run_m3_scaled_fp32(model, v, 1, 1, 0, args.batch_size)[0] if False else villa_accumulate(
            np.ascontiguousarray(np.moveaxis(downsample_slab(v, 1, 1), 0, -1)),
            lambda imgs: model(torch.from_numpy(np.ascontiguousarray(imgs[:, :, None, :, :]))).detach().float().view(-1, 4, 4).numpy(),
            tile=64, stride=16, batch_size=args.batch_size,
        )[0],
        g1_vol, [Tile(0, 64, 0, 64)], [Tile(0, 64, 128, 192)], atol=0.0, seed=SEED,
    )
    g3_vol = vol[:, cy0 : cy0 + 192, cx0 : cx0 + 576]
    def _m3_3x_guard_fn(v: np.ndarray) -> np.ndarray:
        slab = downsample_slab(v, 3, 2)
        pred, cnt = villa_accumulate(
            np.ascontiguousarray(np.moveaxis(slab, 0, -1)),
            lambda imgs: model(torch.from_numpy(np.ascontiguousarray(imgs[:, :, None, :, :]))).detach().float().view(-1, 4, 4).numpy(),
            tile=64, stride=16, batch_size=args.batch_size,
        )
        prob_ds = np.clip(np.divide(pred, cnt, out=np.zeros_like(pred), where=cnt > 0), 0.0, 1.0).astype(np.float32)
        return cv2.resize(prob_ds, (v.shape[2], v.shape[1]), interpolation=cv2.INTER_LINEAR).astype(np.float32)

    g_m3_3x = check_tune_independence(
        _m3_3x_guard_fn, g3_vol, [Tile(0, 192, 0, 192)], [Tile(0, 192, 384, 576)], atol=0.0, seed=SEED,
    )
    t_guard = round(time.perf_counter() - tg0, 3)
    if not (g_m3_1x["passed"] and g_m3_3x["passed"]):
        raise ValueError(f"CT-leak guard failed: 1x={g_m3_1x['passed']}, 3x={g_m3_3x['passed']}")
    print(f"[1/3] Guard PASS (1x & 3x) in {t_guard}s", flush=True)

    # 3. Run all 5 physical-scale configs on CAL and EVAL
    timings = {"guard_s": t_guard}
    cal_m3, eval_m3, cal_b1, eval_b1 = {}, {}, {}, {}
    m3_eval_maps, b1_eval_maps = {}, {}
    m3_eval_pred_opt, m3_eval_pred_nom, b1_eval_preds = {}, {}, {}

    print("[2/3] Running 5 physical-scale configs on CAL and EVAL...", flush=True)
    for cname, xy, zf, pad in CONFIGS:
        cal_box = vol[:, cy0 - pad : cy1 + pad, cx0 - pad : cx1 + pad]
        eval_box = vol[:, ey0 - pad : ey1 + pad, ex0 - pad : ex1 + pad]

        t0 = time.perf_counter()
        m3_cal, min_c_cal = run_m3_scaled_fp32(model, cal_box, xy, zf, pad, args.batch_size)
        dt_c = round(time.perf_counter() - t0, 3)
        t1 = time.perf_counter()
        m3_eval, min_c_eval = run_m3_scaled_fp32(model, eval_box, xy, zf, pad, args.batch_size)
        dt_e = round(time.perf_counter() - t1, 3)
        timings[f"{cname}_cal_s"] = dt_c
        timings[f"{cname}_eval_s"] = dt_e
        m3_eval_maps[cname] = m3_eval

        # Calibrate M3 strictly on CAL
        ap_c = grouped_average_precision(m3_cal, y_cal)
        best_f05 = calibrate_threshold_f05(m3_cal, y_cal)
        cal_m3[cname] = {
            "xy_factor": xy,
            "z_factor": zf,
            "xy_um": round(NATIVE_UM * xy, 3),
            "z_um": round(NATIVE_UM * zf, 3),
            "depth_span_um": round(NATIVE_UM * zf * 26, 2),
            "patch_span_um": round(NATIVE_UM * xy * 64, 2),
            "min_hann_count_cal": round(min_c_cal, 8),
            "ap_float32": round(ap_c, 6),
            "best_f05": best_f05,
            "score_quantiles": score_quantiles(m3_cal, y_cal),
        }

        # Calibrate B1 strictly on CAL at same scale
        best_pol, best_b1_ap, best_b1_f05 = None, -1.0, None
        for pol in (1, -1):
            sc_c = run_b1_scaled(cal_box, xy, zf, pad, pol)
            ap_b = grouped_average_precision(sc_c, y_cal)
            if ap_b > best_b1_ap:
                best_pol, best_b1_ap, best_b1_f05 = pol, ap_b, calibrate_threshold_f05(sc_c, y_cal)
        cal_b1[cname] = {"polarity": best_pol, "ap_float32": round(best_b1_ap, 6), "best_f05": best_b1_f05}

        # Evaluate B1 on EVAL
        b1_ev = run_b1_scaled(eval_box, xy, zf, pad, best_pol)
        b1_eval_maps[cname] = b1_ev
        b1_pred = b1_ev > best_b1_f05["threshold"]
        b1_eval_preds[cname] = b1_pred
        eval_b1[cname] = {
            "polarity_from_cal": best_pol,
            "threshold_from_cal": best_b1_f05["threshold"],
            "ap_float32": round(grouped_average_precision(b1_ev, y_eval), 6),
            "metrics_at_cal_thr": confusion_metrics(b1_pred, y_eval),
        }
        print(
            f"  {cname:12s} ({NATIVE_UM*xy:.2f}um XY x {NATIVE_UM*zf:.2f}um Z): "
            f"CAL AP={ap_c:.4f} | EVAL M3 AP={grouped_average_precision(m3_eval, y_eval):.4f} "
            f"B1 AP={eval_b1[cname]['ap_float32']:.4f} ({dt_c}+{dt_e}s)",
            flush=True,
        )

    # Global scale selected strictly on CAL (max AP, tie-break simpler scale order)
    c_sel = max([c[0] for c in CONFIGS], key=lambda k: cal_m3[k]["ap_float32"])
    thr_nom = cal_m3["s1x_xy_1x_z"]["best_f05"]["threshold"]

    for cname, xy, zf, _ in CONFIGS:
        sc = m3_eval_maps[cname]
        u8 = (sc * 255).astype(np.uint8)
        thr_c = cal_m3[cname]["best_f05"]["threshold"]
        p_opt = sc > thr_c
        p_nom = sc > thr_nom
        m3_eval_pred_opt[cname] = p_opt
        m3_eval_pred_nom[cname] = p_nom
        eval_m3[cname] = {
            "xy_factor": xy,
            "z_factor": zf,
            "ap_float32": round(grouped_average_precision(sc, y_eval), 6),
            "ap_uint8": round(grouped_average_precision(u8.astype(np.float64) / 255.0, y_eval), 6),
            "threshold_cal_scale": thr_c,
            "metrics_at_scale_cal_thr": confusion_metrics(p_opt, y_eval),
            "threshold_cal_nominal_1x": thr_nom,
            "metrics_at_nominal_1x_thr": confusion_metrics(p_nom, y_eval),
            "score_quantiles": score_quantiles(sc, y_eval),
            "prob_sha256": map_digest(sc),
        }

    c_best_eval = max([c[0] for c in CONFIGS], key=lambda k: eval_m3[k]["ap_float32"])

    # 4. Paired multi-scale spatial block bootstrap
    print("[3/3] Computing paired block bootstrap (32/56/112) & saving PNG...", flush=True)
    pairs_ap = {
        "m3_sel_minus_m3_1x": (m3_eval_maps[c_sel], m3_eval_maps["s1x_xy_1x_z"]),
        "m3_best_eval_minus_m3_1x_descriptive": (m3_eval_maps[c_best_eval], m3_eval_maps["s1x_xy_1x_z"]),
        "m3_3x2x_minus_m3_1x": (m3_eval_maps["s3x_xy_2x_z"], m3_eval_maps["s1x_xy_1x_z"]),
        "m3_sel_minus_b1_1x": (m3_eval_maps[c_sel], b1_eval_maps["s1x_xy_1x_z"]),
        "m3_best_eval_minus_b1_1x_descriptive": (m3_eval_maps[c_best_eval], b1_eval_maps["s1x_xy_1x_z"]),
    }
    pairs_bin = {
        "m3_sel_opt_minus_m3_1x_opt": (m3_eval_pred_opt[c_sel], m3_eval_pred_opt["s1x_xy_1x_z"]),
        "m3_sel_opt_minus_b1_1x": (m3_eval_pred_opt[c_sel], b1_eval_preds["s1x_xy_1x_z"]),
    }
    bootstrap = paired_block_bootstrap_multi(pairs_ap, pairs_bin, y_eval)

    mean_ct = vol[19:45, ey0:ey1, ex0:ex1].astype(np.float32).mean(axis=0)
    save_scale_figure(
        args.out_png,
        mean_ct,
        y_eval,
        b1_eval_maps["s1x_xy_1x_z"],
        m3_eval_maps,
        {k: eval_m3[k]["ap_float32"] for k in eval_m3},
        eval_b1["s1x_xy_1x_z"]["ap_float32"],
    )
    png_sha = sha256_file(args.out_png)
    peak_rss_mb = resource.getrusage(resource.RUSAGE_SELF).ru_maxrss / 1024.0
    timings["total_wall_s"] = round(time.perf_counter() - t_total, 3)

    result = {
        "schema_version": "t39-physical-scale-sensitivity-v1",
        "timestamp_utc": datetime.now(timezone.utc).isoformat(),
        "scope": "historical_tuning_only_exploratory",
        "test_labels_accessed": False,
        "git_commit": commit,
        "git_dirty": dirty,
        "script_path": str(Path(__file__).as_posix()),
        "script_sha256": script_sha,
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
            "native_voxel_um": NATIVE_UM,
            "ink_px_outside_tune_tiles": ink_outside,
            "precision": "float32",
            "cal_interior_yx": list(CAL_INT),
            "eval_interior_yx": list(EVAL_INT),
            "max_padded_cal_eval_gap_px": {"dy": dy_gap, "dx": dx_gap, "euclidean": round(euclid_gap, 2)},
        },
        "ct_leak_guard": {"s1x_xy_1x_z": g_m3_1x, "s3x_xy_2x_z": g_m3_3x},
        "timings_and_memory": {**timings, "peak_rss_mb": round(peak_rss_mb, 2)},
        "naive_baselines": {"cal": naive_baselines(y_cal), "eval": naive_baselines(y_eval)},
        "cal_selected_scale": c_sel,
        "eval_best_scale_descriptive": c_best_eval,
        "calibration_on_cal": {"m3": cal_m3, "b1": cal_b1},
        "evaluation_on_eval": {"m3": eval_m3, "b1": eval_b1},
        "paired_block_bootstrap": bootstrap,
        "figure": {"png_path": str(args.out_png.as_posix()), "png_sha256": png_sha},
    }

    args.out_json.parent.mkdir(parents=True, exist_ok=True)
    args.out_json.write_text(json.dumps(result, indent=2) + "\n")
    print(f"Wrote {args.out_json} & {args.out_png} in {timings['total_wall_s']}s (RSS {peak_rss_mb:.1f} MB)")
    print(f"CAL selected: {c_sel} | EVAL best (descriptive): {c_best_eval} | Naive all-ink EVAL AP={result['naive_baselines']['eval']['prevalence_constant_ap']:.4f}")


if __name__ == "__main__":
    main()
