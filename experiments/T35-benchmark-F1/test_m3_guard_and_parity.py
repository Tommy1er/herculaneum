#!/usr/bin/env python3
"""T35 / T32 — Real-model CT-leak guard (herculaneum.inference_guard) and M3/Villa
preprocessing parity benchmark on TUNING-ONLY CT (P1667-R1_tune_only.npz).

Strictly tuning-only & label-free (`test_labels_accessed = false`, `ink_labels_accessed = false`):
  - Verifies weights SHA-256 and tune-only archive SHA-256 via explicit ValueError.
  - Verifies ZERO ink outside tuning tiles via explicit ValueError.
  - Part 1: Runs `check_tune_independence` (PR #80, seed=20261216, atol=0.0, constant+noise)
    on REAL `scrollprize/timesformer_GP_scroll1` weights for:
      (a) M3 local step=64 (uint8/255.0) — must PASS (max_abs_diff = 0.0)
      (b) M3 Villa-style step=16 + Hann window (clip(0,200)/200.0) with gap=128 — must PASS
      (c) Positive control: M3 with deliberate global z-score normalization — must FAIL
  - Part 2: Compares 4 preprocessing recipes on a 256x256 tuning-only CT ROI, isolating
    the scaling effect (`clip(0,200)/200` vs `/255`) from the tiling effect (`step=16+Hann` vs `step=64`).

Usage:
  /tmp/f1_venv/bin/python experiments/T35-benchmark-F1/test_m3_guard_and_parity.py \
      --weights /tmp/f1_cache/timesformer_GP_scroll1.safetensors \
      --data data/h003/P1667-R1_tune_only.npz \
      --manifest experiments/H003-cycle1/regions/P1667-R1/data-manifest.json \
      --out experiments/T35-benchmark-F1/results/m3_guard_and_parity.json
"""
from __future__ import annotations

import argparse
import hashlib
import json
import os
import resource
import subprocess
import sys
import time
from datetime import datetime, timezone
from pathlib import Path

import numpy as np
import torch
import torch.nn.functional as F
from safetensors.torch import load_file
from timesformer_pytorch import TimeSformer

sys.path.insert(0, "src")
from herculaneum.inference_guard import check_tune_independence
from herculaneum.tiles import Tile, spatial_split, tiles_mask

EXPECTED_WEIGHTS_SHA256 = "490a98f9491e1180274ed3a0c0a9c611d73a0109c0e0c0fbba1097562a972488"


def sha256_file(path: Path) -> str:
    h = hashlib.sha256()
    with path.open("rb") as f:
        for chunk in iter(lambda: f.read(1 << 20), b""):
            h.update(chunk)
    return h.hexdigest()


def sha256_array(arr: np.ndarray) -> str:
    return hashlib.sha256(np.ascontiguousarray(arr, dtype=np.float32).tobytes()).hexdigest()


def tile_starts(length: int, step: int, patch: int = 64) -> list[int]:
    return sorted(set(range(0, length - patch + 1, step)) | {length - patch})


def hann_window_2d(size: int = 64) -> np.ndarray:
    # Standard 2D Hann window with small epsilon floor to avoid 0/0 at exact outer corners
    w1 = np.hanning(size).astype(np.float32)
    w2 = np.outer(w1, w1)
    return np.maximum(w2, 1e-6)


def run_m3_recipe(
    model: TimeSformer,
    volume: np.ndarray,
    *,
    scale_mode: str,
    step: int,
    use_hann: bool,
    batch_size: int = 16,
    return_logits_map: bool = False,
) -> tuple[np.ndarray, np.ndarray | None, int]:
    """Run REAL TimeSformer GP inference on (65, H, W) volume -> (H, W) float32 prob map."""
    slab_raw = volume[19:45].astype(np.float32)
    if scale_mode == "div255":
        slab = slab_raw / 255.0
    elif scale_mode == "clip200":
        slab = np.clip(slab_raw, 0.0, 200.0) / 200.0
    elif scale_mode == "global_zscore":
        # Deliberate leaky global normalization over the ENTIRE volume (positive control!)
        slab = (slab_raw - float(slab_raw.mean())) / max(float(slab_raw.std()), 1e-6)
    else:
        raise ValueError(f"Unknown scale_mode: {scale_mode}")

    _, H, W = slab.shape
    ys = tile_starts(H, step, 64)
    xs = tile_starts(W, step, 64)
    patches = []
    coords = []
    for y in ys:
        for x in xs:
            patches.append(slab[:, y : y + 64, x : x + 64])
            coords.append((y, x))
    patches_arr = np.stack(patches, axis=0)[:, :, None, :, :]  # (N, 26, 1, 64, 64)

    win = hann_window_2d(64) if use_hann else np.ones((64, 64), dtype=np.float32)
    prob_acc = np.zeros((H, W), dtype=np.float64)
    logit_acc = np.zeros((H, W), dtype=np.float64) if return_logits_map else None
    weight_acc = np.zeros((H, W), dtype=np.float64)

    with torch.no_grad():
        for i in range(0, len(patches_arr), batch_size):
            batch = torch.from_numpy(patches_arr[i : i + batch_size])
            logits = model(batch).view(-1, 1, 4, 4)
            probs = torch.sigmoid(logits)
            up_prob = F.interpolate(probs, size=(64, 64), mode="bilinear", align_corners=False)[:, 0].numpy()
            up_logit = (
                F.interpolate(logits, size=(64, 64), mode="bilinear", align_corners=False)[:, 0].numpy()
                if return_logits_map
                else None
            )
            for j, (y, x) in enumerate(coords[i : i + batch_size]):
                prob_acc[y : y + 64, x : x + 64] += up_prob[j] * win
                weight_acc[y : y + 64, x : x + 64] += win
                if logit_acc is not None and up_logit is not None:
                    logit_acc[y : y + 64, x : x + 64] += up_logit[j] * win

    prob_map = (prob_acc / weight_acc).astype(np.float32)
    logit_map = (logit_acc / weight_acc).astype(np.float32) if logit_acc is not None else None
    return prob_map, logit_map, len(patches_arr)


def compare_maps(a: np.ndarray, b: np.ndarray) -> dict:
    diff = np.abs(a.astype(np.float64) - b.astype(np.float64))
    af = a.astype(np.float64).ravel() - float(a.mean())
    bf = b.astype(np.float64).ravel() - float(b.mean())
    r = float(np.dot(af, bf) / max(np.linalg.norm(af) * np.linalg.norm(bf), 1e-12))
    return {
        "max_abs_diff": round(float(diff.max()), 6),
        "mean_abs_diff": round(float(diff.mean()), 6),
        "p95_abs_diff": round(float(np.percentile(diff, 95)), 6),
        "pearson_r": round(r, 6),
    }


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--weights", type=Path, required=True)
    ap.add_argument("--data", type=Path, required=True)
    ap.add_argument("--manifest", type=Path, required=True)
    ap.add_argument("--out", type=Path, required=True)
    ap.add_argument("--batch-size", type=int, default=16)
    args = ap.parse_args()

    t_start = time.perf_counter()
    torch.manual_seed(20261216)
    np.random.seed(20261216)

    # 1. Fail-closed integrity checks (explicit ValueError, never stripped by -O)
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
    if not tmask_tiles[:256, :384].all():
        raise ValueError("Sub-window [0:256, 0:384) must be 100% inside tuning tiles!")

    # 2. Load real TimeSformer GP model strictly (no trust_remote_code)
    sd = load_file(str(args.weights))
    sd_clean = {k.removeprefix("backbone."): v for k, v in sd.items()}
    model = TimeSformer(
        dim=512, image_size=64, patch_size=16, num_frames=26, num_classes=16,
        channels=1, depth=8, heads=6, dim_head=64, attn_dropout=0.0, ff_dropout=0.0,
    )
    model.load_state_dict(sd_clean, strict=True)
    model.eval()

    # 3. Part 1: Real-model T35 CT-leak guard (`check_tune_independence`, seed=20261216, atol=0.0)
    # (a) Local step=64 on 128x384 (tune=[0..128), gap=[128..256), test=[256..384))
    vol_g1 = vol[:, :128, :384]
    tune_g1 = [Tile(y0=0, y1=128, x0=0, x1=128)]
    test_g1 = [Tile(y0=0, y1=128, x0=256, x1=384)]

    t0 = time.perf_counter()
    rep_local64 = check_tune_independence(
        lambda v: run_m3_recipe(model, v, scale_mode="div255", step=64, use_hann=False, batch_size=args.batch_size)[0],
        vol_g1, tune_g1, test_g1, scope="test", atol=0.0, seed=20261216,
    )
    rep_local64["elapsed_seconds"] = round(time.perf_counter() - t0, 2)

    # (b) Villa-style step=16 + Hann on 64x320 (tune=[0..64), gap=[64..192) = 128px >= 64px, test=[192..320))
    vol_g2 = vol[:, :64, :320]
    tune_g2 = [Tile(y0=0, y1=64, x0=0, x1=64)]
    test_g2 = [Tile(y0=0, y1=64, x0=192, x1=320)]

    t0 = time.perf_counter()
    rep_villa16 = check_tune_independence(
        lambda v: run_m3_recipe(model, v, scale_mode="clip200", step=16, use_hann=True, batch_size=args.batch_size)[0],
        vol_g2, tune_g2, test_g2, scope="test", atol=0.0, seed=20261216,
    )
    rep_villa16["elapsed_seconds"] = round(time.perf_counter() - t0, 2)

    # (c) Positive control: deliberate global z-score normalization (must FAIL!)
    t0 = time.perf_counter()
    rep_global_ctrl = check_tune_independence(
        lambda v: run_m3_recipe(model, v, scale_mode="global_zscore", step=64, use_hann=False, batch_size=args.batch_size)[0],
        vol_g1, tune_g1, test_g1, scope="test", atol=0.0, seed=20261216,
    )
    rep_global_ctrl["elapsed_seconds"] = round(time.perf_counter() - t0, 2)

    # 4. Part 2: Preprocessing parity on 256x256 tuning-only CT ROI (y=[0,256), x=[0,256))
    vol_p = vol[:, :256, :256]
    slab_raw = vol_p[19:45].astype(np.float32)
    t_div255 = slab_raw / 255.0
    t_clip200 = np.clip(slab_raw, 0.0, 200.0) / 200.0
    input_tensor_parity = {
        "roi_yxyx": [0, 0, 256, 256],
        "layers": [19, 45],
        "frac_voxels_gt_200": round(float((slab_raw > 200.0).mean()), 6),
        "raw_min_max_mean": [float(slab_raw.min()), float(slab_raw.max()), round(float(slab_raw.mean()), 2)],
        "div255_vs_clip200": compare_maps(t_div255, t_clip200),
    }

    recipes = {
        "A_div255_step64": ("div255", 64, False),
        "A_clip200_step64": ("clip200", 64, False),
        "B_div255_step16_hann": ("div255", 16, True),
        "B_clip200_step16_hann": ("clip200", 16, True),
    }
    prob_maps = {}
    logit_maps = {}
    recipe_summaries = {}
    for name, (sm, st, hn) in recipes.items():
        t0 = time.perf_counter()
        pm, lm, n_p = run_m3_recipe(
            model, vol_p, scale_mode=sm, step=st, use_hann=hn, batch_size=args.batch_size, return_logits_map=True
        )
        dt = time.perf_counter() - t0
        prob_maps[name] = pm
        logit_maps[name] = lm
        recipe_summaries[name] = {
            "scale_mode": sm,
            "step": st,
            "hann_window": hn,
            "n_patches": n_p,
            "elapsed_seconds": round(dt, 2),
            "prob_sha256": sha256_array(pm),
            "prob_min_max_mean": [round(float(pm.min()), 6), round(float(pm.max()), 6), round(float(pm.mean()), 6)],
        }

    pairwise = {
        "scaling_effect_step64 (A_div255 vs A_clip200)": {
            "probs": compare_maps(prob_maps["A_div255_step64"], prob_maps["A_clip200_step64"]),
            "logits": compare_maps(logit_maps["A_div255_step64"], logit_maps["A_clip200_step64"]),
        },
        "tiling_effect_div255 (A_div255_step64 vs B_div255_step16_hann)": {
            "probs": compare_maps(prob_maps["A_div255_step64"], prob_maps["B_div255_step16_hann"]),
            "logits": compare_maps(logit_maps["A_div255_step64"], logit_maps["B_div255_step16_hann"]),
        },
        "full_gap_PR83_vs_Villa (A_div255_step64 vs B_clip200_step16_hann)": {
            "probs": compare_maps(prob_maps["A_div255_step64"], prob_maps["B_clip200_step16_hann"]),
            "logits": compare_maps(logit_maps["A_div255_step64"], logit_maps["B_clip200_step16_hann"]),
        },
        "scaling_effect_step16 (B_div255_step16 vs B_clip200_step16)": {
            "probs": compare_maps(prob_maps["B_div255_step16_hann"], prob_maps["B_clip200_step16_hann"]),
            "logits": compare_maps(logit_maps["B_div255_step16_hann"], logit_maps["B_clip200_step16_hann"]),
        },
        "tiling_effect_clip200 (A_clip200_step64 vs B_clip200_step16_hann)": {
            "probs": compare_maps(prob_maps["A_clip200_step64"], prob_maps["B_clip200_step16_hann"]),
            "logits": compare_maps(logit_maps["A_clip200_step64"], logit_maps["B_clip200_step16_hann"]),
        },
    }

    total_elapsed = time.perf_counter() - t_start
    peak_rss_mb = resource.getrusage(resource.RUSAGE_SELF).ru_maxrss / 1024.0
    git_rev = subprocess.check_output(["git", "rev-parse", "HEAD"], text=True).strip()
    script_sha = sha256_file(Path(__file__))

    payload = {
        "task": "T35-m3-guard-and-parity",
        "generated_utc": datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ"),
        "git_commit": git_rev,
        "script_sha256": script_sha,
        "test_labels_accessed": False,
        "ink_array_read_for_integrity_check_only": True,
        "ink_labels_used_in_inference": False,
        "ink_px_outside_tune_tiles": 0,
        "model": {
            "repo": "scrollprize/timesformer_GP_scroll1",
            "hf_revision": "61b81d31ddb93c89a2b3b00c66769d18bd96ccb2",
            "license": "MIT",
            "weights_sha256": w_sha,
            "layers_used": [19, 45],
        },
        "data": {
            "archive": str(args.data),
            "tune_only_npz_sha256": d_sha,
        },
        "resources": {
            "device": "cpu",
            "cpu_count": os.cpu_count(),
            "total_wall_seconds": round(total_elapsed, 2),
            "peak_rss_mb": round(peak_rss_mb, 1),
            "torch_version": torch.__version__,
            "numpy_version": np.__version__,
        },
        "part1_ct_leak_guard": {
            "m3_local_step64_div255": rep_local64,
            "m3_villa_step16_hann_clip200": rep_villa16,
            "m3_global_zscore_positive_control": rep_global_ctrl,
        },
        "part2_preprocessing_parity_256x256": {
            "input_tensor_parity": input_tensor_parity,
            "recipes": recipe_summaries,
            "pairwise_comparisons": pairwise,
        },
    }
    args.out.parent.mkdir(parents=True, exist_ok=True)
    args.out.write_text(json.dumps(payload, indent=2) + "\n")
    print(f"Wrote {args.out} in {total_elapsed:.1f}s (peak RSS {peak_rss_mb:.1f} MB)")
    print("  Guard m3_local_step64:       passed =", rep_local64["passed"], "max_diff =", max(v["max_abs_diff"] for v in rep_local64["mutations"].values()))
    print("  Guard m3_villa_step16_hann:  passed =", rep_villa16["passed"], "max_diff =", max(v["max_abs_diff"] for v in rep_villa16["mutations"].values()))
    print("  Guard positive_control:      passed =", rep_global_ctrl["passed"], "max_diff =", max(v["max_abs_diff"] for v in rep_global_ctrl["mutations"].values()))
    for k, v in pairwise.items():
        print(f"  Parity {k}: prob max={v['probs']['max_abs_diff']}, mean={v['probs']['mean_abs_diff']}, r={v['probs']['pearson_r']}")


if __name__ == "__main__":
    main()
