#!/usr/bin/env python3
"""T38 — Exploratory depth sensitivity benchmark on historical tuning ONLY
(data/h003/P1667-R2_tune_only.npz), per Dec 22 HUB #53 mandate (7945828972)
and Homere's statistical protocol (PR #118).

Distinguishes three phenomena across 5 fixed 26-layer depth probes:
  offsets = (-8, -4, 0, +4, +8) -> slices [11:37), [15:41), [19:45), [23:49), [27:53)
  1. Depth sensitivity (ranking AP across offsets on EVAL).
  2. Classification threshold drift (F0.5 at nominal CAL threshold vs depth-specific CAL threshold).
  3. True discrimination capacity (AP_selected and AP_best vs B1 and naive baselines).

Safeguards:
  - Strictly historical tuning ONLY (test_labels_accessed = False, 0 €).
  - Purely geometric deterministic CAL/EVAL selection (ZERO ink or prediction inspection):
      * Archive: P1667-R2_tune_only.npz (disjoint from #109 and #112 which used P1667-R1).
      * CAL  : [512:768,   512:768)  -> interior [528:752,   528:752)  (224x224 = 50,176 px)
      * EVAL : [1280:1536, 1280:1536) -> interior [1296:1520, 1296:1520) (224x224 = 50,176 px)
      * Gap  : dy=512 px, dx=512 px (724.08 px Euclidean, >11x 64-px patch).
  - Same weights, same pixels, same Villa preprocessing (clip 0..200 / 200, tile=64,
    stride=16, normalized Hann, conditional divide where=count>0), pure float32.
  - CT-leak guard (herculaneum.inference_guard.check_tune_independence, atol=0.0) on M3 and B1.
  - Non-neural depth sensitivity control: B1 at all 5 depth offsets.
  - Paired spatial block bootstrap at 32x32, 56x56, and 112x112.

Usage:
  PYTHONPATH=src /tmp/f1_venv/bin/python experiments/T38-depth/run_t38_depth.py \
      --weights /tmp/f1_cache/timesformer_GP_scroll1.safetensors \
      --data data/h003/P1667-R2_tune_only.npz \
      --manifest experiments/H003-cycle1/regions/P1667-R2/data-manifest.json \
      --cache-dir /tmp/t38_cache \
      --phase all \
      --out-json experiments/T38-depth/results/T38-depth-sensitivity.json \
      --out-png experiments/T38-depth/results/T38-depth-sensitivity.png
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
OFFSETS = (-8, -4, 0, 4, 8)
TIE_BREAK_ORDER = (0, -4, 4, -8, 8)  # min |offset|, then predefined order
NOMINAL_START = 19
DEPTH = 26
CAL_YX = (512, 512)
EVAL_YX = (1280, 1280)
BOX_SIZE = 256
MARGIN = 16  # interior 224x224 = 50,176 px (divisible by 32, 56, 112)
SEED = 20261222
BOOT_N_F = 2000
BOOT_N_AP = 500
BLOCK_SIZES = (32, 56, 112)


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


def slice_for_offset(offset: int) -> tuple[int, int]:
    z0 = NOMINAL_START + offset
    z1 = z0 + DEPTH
    if z0 < 0 or z1 > 65:
        raise ValueError(f"Offset {offset} yields out-of-range slice [{z0}:{z1})")
    return z0, z1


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
        if arr.size == 0:
            return {}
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


def run_m3_offset_fp32(model: TimeSformer, vol_65hw: np.ndarray, offset: int, batch_size: int = 16) -> tuple[np.ndarray, np.ndarray]:
    z0, z1 = slice_for_offset(offset)
    slab = vol_65hw[z0:z1]
    vol_hwc = np.ascontiguousarray(np.moveaxis(slab, 0, -1))

    def _logits_fn(images: np.ndarray) -> np.ndarray:
        x = torch.from_numpy(np.ascontiguousarray(images[:, :, None, :, :]))
        with torch.no_grad():
            out = model(x)
        return out.float().view(-1, 4, 4).numpy()

    pred, count = villa_accumulate(vol_hwc, _logits_fn, tile=64, stride=16, batch_size=batch_size)
    if not (np.isfinite(pred).all() and np.isfinite(count).all()):
        raise ValueError(f"Non-finite M3 pred/count for offset={offset}")
    prob = np.clip(
        np.divide(pred, count, out=np.zeros_like(pred, dtype=np.float32), where=count > 0),
        0.0,
        1.0,
    ).astype(np.float32)
    return prob, count


def run_b1_offset(vol_65hw: np.ndarray, offset: int, polarity: int) -> np.ndarray:
    z0, z1 = slice_for_offset(offset)
    img = vol_65hw[z0:z1].astype(np.float32).mean(axis=0) / 255.0
    return _b1(img, polarity=polarity).astype(np.float32)


def paired_block_bootstrap_multi(
    pairs_ap: dict[str, tuple[np.ndarray, np.ndarray]],
    pairs_bin: dict[str, tuple[np.ndarray, np.ndarray]],
    y_true: np.ndarray,
) -> dict:
    """Paired spatial block bootstrap at 32x32, 56x56, and 112x112."""
    H, W = y_true.shape
    out = {}
    for b in BLOCK_SIZES:
        nh, nw = H // b, W // b
        nb = nh * nw
        rng = np.random.default_rng(SEED)
        draws = rng.integers(0, nb, size=(BOOT_N_F, nb))

        def _blk_sums(mask: np.ndarray) -> np.ndarray:
            return mask.reshape(nh, b, nw, b).sum(axis=(1, 3)).ravel()

        def _f05_from_counts(tp, pos_pred, pos_true):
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
            diff = _f05_from_counts(tpa, ppa, y_draw_sum) - _f05_from_counts(tpb, ppb, y_draw_sum)
            bin_res[name] = {
                "mean": round(float(diff.mean()), 6),
                "std": round(float(diff.std(ddof=1)), 6),
                "ci95_low": round(float(np.percentile(diff, 2.5)), 6),
                "ci95_high": round(float(np.percentile(diff, 97.5)), 6),
                "p_gt_0": round(float(np.mean(diff > 0.0)), 6),
            }

        # Block-split flat arrays for AP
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


def save_depth_figure(
    out_png: Path,
    mean_ct: np.ndarray,
    y_true: np.ndarray,
    b1_nom: np.ndarray,
    m3_maps: dict[int, np.ndarray],
    ap_eval: dict[int, float],
    b1_ap: float,
) -> None:
    """Render 2x4 diagnostic PNG: Mean CT, GT Ink, B1(0), and 5 M3 depth prob maps."""
    H, W = y_true.shape

    def to_gray_bgr(arr: np.ndarray) -> np.ndarray:
        lo, hi = float(np.percentile(arr, 1)), float(np.percentile(arr, 99))
        g = (np.clip((arr - lo) / max(hi - lo, 1e-6), 0.0, 1.0) * 255).astype(np.uint8)
        return cv2.cvtColor(g, cv2.COLOR_GRAY2BGR)

    p_ct = to_gray_bgr(mean_ct)
    p_gt = np.where(y_true[:, :, None], np.uint8(240), np.uint8(25)).repeat(3, axis=2)
    p_b1 = to_gray_bgr(b1_nom)
    panels = [
        (p_ct, "1. Mean CT [19:45)"),
        (p_gt, f"2. GT Ink ({100*y_true.mean():.1f}%)"),
        (p_b1, f"3. B1(d=0) AP={b1_ap:.3f}"),
    ]
    for idx, off in enumerate(OFFSETS, start=4):
        z0, z1 = slice_for_offset(off)
        pm = cv2.applyColorMap((np.clip(m3_maps[off], 0.0, 1.0) * 255).astype(np.uint8), cv2.COLORMAP_INFERNO)
        panels.append((pm, f"{idx}. M3 d={off:+d} [{z0}:{z1}) AP={ap_eval[off]:.3f}"))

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
    ap.add_argument("--cache-dir", type=Path, required=True)
    ap.add_argument("--phase", choices=("cal", "eval", "all"), default="all")
    ap.add_argument("--out-json", type=Path, required=True)
    ap.add_argument("--out-png", type=Path, required=True)
    ap.add_argument("--batch-size", type=int, default=16)
    args = ap.parse_args()

    t_total = time.perf_counter()
    torch.manual_seed(SEED)
    np.random.seed(SEED)
    args.cache_dir.mkdir(parents=True, exist_ok=True)

    # Record git provenance BEFORE writing any outputs in repo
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

    cy, cx = CAL_YX
    ey, ex = EVAL_YX
    if not (tmask_tiles[cy : cy + BOX_SIZE, cx : cx + BOX_SIZE].all() and tmask_tiles[ey : ey + BOX_SIZE, ex : ex + BOX_SIZE].all()):
        raise ValueError("CAL or EVAL box not 100% inside tuning tiles")
    dy_gap = max(0, ey - (cy + BOX_SIZE))
    dx_gap = max(0, ex - (cx + BOX_SIZE))
    euclid_gap = math.hypot(dy_gap, dx_gap)
    if euclid_gap < 512.0:
        raise ValueError(f"CAL/EVAL gap too small: {euclid_gap:.1f} px")

    cal_vol = vol[:, cy : cy + BOX_SIZE, cx : cx + BOX_SIZE]
    eval_vol = vol[:, ey : ey + BOX_SIZE, ex : ex + BOX_SIZE]
    sl = slice(MARGIN, BOX_SIZE - MARGIN)

    y_cal = (ink[cy : cy + BOX_SIZE, cx : cx + BOX_SIZE][sl, sl] > 0)
    sup_cal = (sup[cy : cy + BOX_SIZE, cx : cx + BOX_SIZE][sl, sl] > 0)
    y_eval = (ink[ey : ey + BOX_SIZE, ex : ex + BOX_SIZE][sl, sl] > 0)
    sup_eval = (sup[ey : ey + BOX_SIZE, ex : ex + BOX_SIZE][sl, sl] > 0)
    if not (sup_cal.all() and sup_eval.all()):
        raise ValueError("Expected 100% supervised 224x224 interiors")

    model = load_m3(args.weights)

    # Phase CAL: CT-leak guard + 5 M3 depth passes on CAL
    guard_path = args.cache_dir / "guard.json"
    timings_path = args.cache_dir / "timings.json"
    timings = json.loads(timings_path.read_text()) if timings_path.exists() else {}

    if args.phase in ("cal", "all"):
        print("[CAL] Running CT-leak guard on M3 (d=0, d=+8) and B1...", flush=True)
        tg0 = time.perf_counter()
        guard_vol = vol[:, cy : cy + 64, cx : cx + 192]
        g_tune, g_test = [Tile(0, 64, 0, 64)], [Tile(0, 64, 128, 192)]
        g_m3_0 = check_tune_independence(lambda v: run_m3_offset_fp32(model, v, 0, args.batch_size)[0], guard_vol, g_tune, g_test, atol=0.0, seed=SEED)
        g_m3_p8 = check_tune_independence(lambda v: run_m3_offset_fp32(model, v, 8, args.batch_size)[0], guard_vol, g_tune, g_test, atol=0.0, seed=SEED)
        g_b1 = check_tune_independence(lambda v: run_b1_offset(v, 0, -1), guard_vol, g_tune, g_test, atol=0.0, seed=SEED)
        if not (g_m3_0["passed"] and g_m3_p8["passed"] and g_b1["passed"]):
            raise ValueError("CT-leak guard failed!")
        timings["guard_s"] = round(time.perf_counter() - tg0, 3)
        guard_path.write_text(json.dumps({"m3_d0": g_m3_0, "m3_dp8": g_m3_p8, "b1_d0": g_b1}, indent=2))
        print(f"[CAL] Guard PASS in {timings['guard_s']}s", flush=True)

        for off in OFFSETS:
            t0 = time.perf_counter()
            prob, cnt = run_m3_offset_fp32(model, cal_vol, off, args.batch_size)
            min_cnt = float(cnt[sl, sl].min())
            if min_cnt < COUNT_FLOOR:
                raise ValueError(f"Starved pixels in CAL interior for offset {off}: min_cnt={min_cnt}")
            np.save(args.cache_dir / f"m3_cal_d{off:+d}.npy", prob[sl, sl])
            dt = round(time.perf_counter() - t0, 3)
            timings[f"m3_cal_d{off:+d}_s"] = dt
            print(f"[CAL] offset={off:+d} done in {dt}s (min_cnt={min_cnt:.6f})", flush=True)
        timings_path.write_text(json.dumps(timings, indent=2))
        if args.phase == "cal":
            print("[CAL] Phase CAL complete.", flush=True)
            return

    if args.phase in ("eval", "all"):
        for off in OFFSETS:
            t0 = time.perf_counter()
            prob, cnt = run_m3_offset_fp32(model, eval_vol, off, args.batch_size)
            min_cnt = float(cnt[sl, sl].min())
            if min_cnt < COUNT_FLOOR:
                raise ValueError(f"Starved pixels in EVAL interior for offset {off}: min_cnt={min_cnt}")
            np.save(args.cache_dir / f"m3_eval_d{off:+d}.npy", prob[sl, sl])
            dt = round(time.perf_counter() - t0, 3)
            timings[f"m3_eval_d{off:+d}_s"] = dt
            print(f"[EVAL] offset={off:+d} done in {dt}s (min_cnt={min_cnt:.6f})", flush=True)
        timings_path.write_text(json.dumps(timings, indent=2))

    # Load all cached CAL & EVAL maps and compute complete statistical decomposition
    guards = json.loads(guard_path.read_text())
    m3_cal_maps = {off: np.load(args.cache_dir / f"m3_cal_d{off:+d}.npy") for off in OFFSETS}
    m3_eval_maps = {off: np.load(args.cache_dir / f"m3_eval_d{off:+d}.npy") for off in OFFSETS}

    # 2. Calibration strictly on CAL (M3 per-depth threshold + single global offset selection; B1 per-depth)
    cal_m3 = {}
    for off in OFFSETS:
        sc = m3_cal_maps[off]
        ap_c = grouped_average_precision(sc, y_cal)
        best_f05 = calibrate_threshold_f05(sc, y_cal)
        cal_m3[off] = {
            "layers_slice": list(slice_for_offset(off)),
            "ap_float32": round(ap_c, 6),
            "best_f05": best_f05,
            "score_quantiles": score_quantiles(sc, y_cal),
        }

    # Global offset selected strictly on CAL (max AP, tie-break min |offset| then TIE_BREAK_ORDER)
    d_sel = max(TIE_BREAK_ORDER, key=lambda o: cal_m3[o]["ap_float32"])
    thr_nom = cal_m3[0]["best_f05"]["threshold"]

    cal_b1 = {}
    for off in OFFSETS:
        best_pol, best_ap, best_f05 = None, -1.0, None
        for pol in (1, -1):
            sc = run_b1_offset(cal_vol, off, pol)[sl, sl]
            ap_c = grouped_average_precision(sc, y_cal)
            if ap_c > best_ap:
                best_pol, best_ap, best_f05 = pol, ap_c, calibrate_threshold_f05(sc, y_cal)
        cal_b1[off] = {
            "layers_slice": list(slice_for_offset(off)),
            "polarity": best_pol,
            "ap_float32": round(best_ap, 6),
            "best_f05": best_f05,
        }

    # 3. Evaluation strictly on EVAL (frozen CAL thresholds)
    eval_m3 = {}
    eval_m3_pred_opt = {}
    eval_m3_pred_nom = {}
    for off in OFFSETS:
        sc = m3_eval_maps[off]
        u8 = (sc * 255).astype(np.uint8)
        ap_e = grouped_average_precision(sc, y_eval)
        ap_u8 = grouped_average_precision(u8.astype(np.float64) / 255.0, y_eval)
        thr_d = cal_m3[off]["best_f05"]["threshold"]
        pred_opt = sc > thr_d
        pred_nom = sc > thr_nom
        eval_m3_pred_opt[off] = pred_opt
        eval_m3_pred_nom[off] = pred_nom
        eval_m3[off] = {
            "layers_slice": list(slice_for_offset(off)),
            "ap_float32": round(ap_e, 6),
            "ap_uint8": round(ap_u8, 6),
            "threshold_cal_depth": thr_d,
            "metrics_at_depth_cal_thr": confusion_metrics(pred_opt, y_eval),
            "threshold_cal_nominal": thr_nom,
            "metrics_at_nominal_cal_thr": confusion_metrics(pred_nom, y_eval),
            "score_quantiles": score_quantiles(sc, y_eval),
            "prob_sha256": map_digest(sc),
        }

    d_best_eval = max(TIE_BREAK_ORDER, key=lambda o: eval_m3[o]["ap_float32"])

    eval_b1 = {}
    b1_eval_maps = {}
    b1_eval_preds = {}
    for off in OFFSETS:
        pol = cal_b1[off]["polarity"]
        thr_b = cal_b1[off]["best_f05"]["threshold"]
        sc = run_b1_offset(eval_vol, off, pol)[sl, sl]
        b1_eval_maps[off] = sc
        pred_b = sc > thr_b
        b1_eval_preds[off] = pred_b
        eval_b1[off] = {
            "layers_slice": list(slice_for_offset(off)),
            "polarity_from_cal": pol,
            "threshold_from_cal": thr_b,
            "ap_float32": round(grouped_average_precision(sc, y_eval), 6),
            "metrics_at_cal_thr": confusion_metrics(pred_b, y_eval),
        }

    # 4. Paired spatial block bootstrap across 32x32, 56x56, 112x112
    print("[EVAL] Computing paired spatial block bootstrap (32/56/112)...", flush=True)
    pairs_ap = {
        "m3_sel_minus_m3_nom": (m3_eval_maps[d_sel], m3_eval_maps[0]),
        "m3_best_eval_minus_m3_nom_descriptive": (m3_eval_maps[d_best_eval], m3_eval_maps[0]),
        "m3_sel_minus_b1_nom": (m3_eval_maps[d_sel], b1_eval_maps[0]),
        "m3_nom_minus_b1_nom": (m3_eval_maps[0], b1_eval_maps[0]),
        "m3_best_eval_minus_b1_nom_descriptive": (m3_eval_maps[d_best_eval], b1_eval_maps[0]),
    }
    pairs_bin = {
        "m3_sel_opt_minus_m3_nom_opt": (eval_m3_pred_opt[d_sel], eval_m3_pred_opt[0]),
        "m3_sel_opt_minus_m3_sel_nomthr": (eval_m3_pred_opt[d_sel], eval_m3_pred_nom[d_sel]),
        "m3_sel_opt_minus_b1_nom": (eval_m3_pred_opt[d_sel], b1_eval_preds[0]),
        "m3_nom_opt_minus_b1_nom": (eval_m3_pred_opt[0], b1_eval_preds[0]),
    }
    bootstrap = paired_block_bootstrap_multi(pairs_ap, pairs_bin, y_eval)

    # 5. Diagnostic PNG figure
    mean_ct = eval_vol[19:45, sl, sl].astype(np.float32).mean(axis=0)
    save_depth_figure(
        args.out_png,
        mean_ct,
        y_eval,
        b1_eval_maps[0],
        m3_eval_maps,
        {o: eval_m3[o]["ap_float32"] for o in OFFSETS},
        eval_b1[0]["ap_float32"],
    )
    png_sha = sha256_file(args.out_png)
    peak_rss_mb = resource.getrusage(resource.RUSAGE_SELF).ru_maxrss / 1024.0
    timings["final_phase_wall_s"] = round(time.perf_counter() - t_total, 3)
    timings["sum_inference_and_guard_s"] = round(sum(v for k, v in timings.items() if k.endswith("_s") and k != "final_phase_wall_s"), 3)

    result = {
        "schema_version": "t38-depth-sensitivity-v1",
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
            "ink_px_outside_tune_tiles": ink_outside,
            "precision": "float32",
            "hann_reduction": "conditional_where_count_gt_0",
            "offsets": list(OFFSETS),
            "selection_rule": "purely_geometric_deterministic_independent_of_ink_and_scores",
            "cal_box_yx": [cy, cy + BOX_SIZE, cx, cx + BOX_SIZE],
            "cal_interior_yx": [cy + MARGIN, cy + BOX_SIZE - MARGIN, cx + MARGIN, cx + BOX_SIZE - MARGIN],
            "eval_box_yx": [ey, ey + BOX_SIZE, ex, ex + BOX_SIZE],
            "eval_interior_yx": [ey + MARGIN, ey + BOX_SIZE - MARGIN, ex + MARGIN, ex + BOX_SIZE - MARGIN],
            "cal_eval_gap_px": {"dy": dy_gap, "dx": dx_gap, "euclidean": round(euclid_gap, 2)},
        },
        "ct_leak_guard": guards,
        "timings_and_memory": {**timings, "peak_rss_mb": round(peak_rss_mb, 2)},
        "naive_baselines": {"cal": naive_baselines(y_cal), "eval": naive_baselines(y_eval)},
        "cal_selected_global_offset": d_sel,
        "eval_best_offset_descriptive": d_best_eval,
        "calibration_on_cal": {
            "m3": {str(k): v for k, v in cal_m3.items()},
            "b1": {str(k): v for k, v in cal_b1.items()},
        },
        "evaluation_on_eval": {
            "m3": {str(k): v for k, v in eval_m3.items()},
            "b1": {str(k): v for k, v in eval_b1.items()},
        },
        "paired_block_bootstrap": bootstrap,
        "figure": {"png_path": str(args.out_png.as_posix()), "png_sha256": png_sha},
    }

    args.out_json.parent.mkdir(parents=True, exist_ok=True)
    args.out_json.write_text(json.dumps(result, indent=2) + "\n")
    print(f"Wrote {args.out_json} & {args.out_png} (sum_s={timings['sum_inference_and_guard_s']}s, RSS={peak_rss_mb:.1f} MB)")
    print(f"CAL selected offset: d_sel={d_sel:+d} | EVAL best (descriptive): d_best={d_best_eval:+d}")
    for off in OFFSETS:
        e = eval_m3[off]
        b = eval_b1[off]
        print(
            f"  d={off:+2d} [{e['layers_slice'][0]:2d}:{e['layers_slice'][1]:2d}): "
            f"M3 AP={e['ap_float32']:.4f} F0.5(opt)={e['metrics_at_depth_cal_thr']['f05']:.4f} "
            f"F0.5(nom)={e['metrics_at_nominal_cal_thr']['f05']:.4f} | "
            f"B1(pol={b['polarity_from_cal']:+d}) AP={b['ap_float32']:.4f} F0.5={b['metrics_at_cal_thr']['f05']:.4f}"
        )


if __name__ == "__main__":
    main()
