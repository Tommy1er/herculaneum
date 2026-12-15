#!/usr/bin/env python3
"""T35 — Reproducible CPU feasibility benchmark of F1 (scrollprize/timesformer_GP_scroll1)
on TUNING-ONLY pixels of an uncontaminated scroll (PHerc. 1667, P1667-R1_tune_only.npz).

Zero test labels are ever read:
  - Loads ONLY `data/h003/P1667-R1_tune_only.npz` and verifies its SHA-256 against the
    T23 manifest (`53eb337f...`).
  - Asserts `ink[~tune_tile_mask].sum() == 0`.
  - Runs inference strictly on the top-left 1024x1024 tuning sub-window (64 tuning tiles
    of 128x128 px, y=[0,1024), x=[0,1024), 100% inside tuning split x=[0,2048)).
  - Calibrates thresholds on the left half (x=[0,512)) and reports out-of-sample tuning
    metrics on the right half (x=[512,1024)), plus full 1024x1024 AP, comparing
    `timesformer_GP_scroll1` vs `B1` vs `all_ink`.

Usage:
  /tmp/f1_venv/bin/python experiments/T35-benchmark-F1/benchmark_timesformer_gp.py \
      --weights /tmp/f1_cache/timesformer_GP_scroll1.safetensors \
      --data data/h003/P1667-R1_tune_only.npz \
      --manifest experiments/H003-cycle1/regions/P1667-R1/data-manifest.json \
      --out experiments/T35-benchmark-F1/results.json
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
from pathlib import Path

import numpy as np
import torch
import torch.nn.functional as F
from safetensors.torch import load_file
from timesformer_pytorch import TimeSformer

sys.path.insert(0, "src")
from herculaneum.metrics import binary_scores
from herculaneum.tiles import spatial_split, tiles_mask

EXPECTED_WEIGHTS_SHA256 = "490a98f9491e1180274ed3a0c0a9c611d73a0109c0e0c0fbba1097562a972488"


def sha256_file(path: Path) -> str:
    h = hashlib.sha256()
    with path.open("rb") as f:
        for chunk in iter(lambda: f.read(1 << 20), b""):
            h.update(chunk)
    return h.hexdigest()


def average_precision_grouped(labels: np.ndarray, scores: np.ndarray) -> float:
    """Tie-aware average precision grouping identical score values."""
    y = np.asarray(labels, dtype=np.int64).ravel()
    s = np.asarray(scores, dtype=np.float64).ravel()
    n_pos = int(y.sum())
    if n_pos == 0:
        return 0.0
    order = np.argsort(-s, kind="mergesort")
    s_sorted = s[order]
    y_sorted = y[order]
    # Group indices at the last position of each distinct score value
    distinct_idx = np.flatnonzero(np.diff(s_sorted))
    group_ends = np.append(distinct_idx, s_sorted.size - 1)
    tps = np.cumsum(y_sorted)[group_ends]
    fps = (group_ends + 1) - tps
    precisions = tps / (tps + fps)
    prev_tps = np.concatenate(([0], tps[:-1]))
    delta_recalls = (tps - prev_tps) / n_pos
    return float(np.sum(precisions * delta_recalls))


def best_f05_threshold(scores: np.ndarray, labels: np.ndarray) -> tuple[float, float]:
    thrs = np.unique(np.percentile(scores, np.arange(1, 100)))
    best_thr, best_f05 = float(thrs[0]), -1.0
    for t in thrs:
        sc = binary_scores(pred=(scores > t), target=labels)
        if sc["f05"] > best_f05:
            best_f05 = sc["f05"]
            best_thr = float(t)
    return best_thr, best_f05


def eval_method(scores: np.ndarray, ink: np.ndarray, sup: np.ndarray, cal_mask: np.ndarray, val_mask: np.ndarray) -> dict:
    cm = cal_mask & sup
    vm = val_mask & sup
    fm = (cal_mask | val_mask) & sup
    thr, cal_f05 = best_f05_threshold(scores[cm], ink[cm])
    val_sc = binary_scores(pred=(scores[vm] > thr), target=ink[vm])
    val_sc["ap"] = round(float(average_precision_grouped(ink[vm], scores[vm])), 6)
    return {
        "calibrated_threshold": round(thr, 6),
        "cal_half_f05": round(cal_f05, 6),
        "val_half_metrics": {k: (round(v, 6) if isinstance(v, float) else int(v)) for k, v in val_sc.items()},
        "full_1024_ap": round(float(average_precision_grouped(ink[fm], scores[fm])), 6),
    }


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--weights", type=Path, required=True)
    ap.add_argument("--data", type=Path, required=True)
    ap.add_argument("--manifest", type=Path, required=True)
    ap.add_argument("--out", type=Path, required=True)
    ap.add_argument("--size", type=int, default=1024)
    ap.add_argument("--batch-size", type=int, default=16)
    ap.add_argument("--seed", type=int, default=20261215)
    args = ap.parse_args()

    torch.manual_seed(args.seed)
    np.random.seed(args.seed)

    # 1. Verify weights & tune-only archive SHA-256 (explicit exceptions, never stripped by -O)
    w_sha = sha256_file(args.weights)
    if w_sha != EXPECTED_WEIGHTS_SHA256:
        raise ValueError(f"Weights SHA mismatch: got {w_sha}, expected {EXPECTED_WEIGHTS_SHA256}")
    manifest = json.loads(args.manifest.read_text())
    d_sha = sha256_file(args.data)
    if d_sha != manifest["tune_only_npz_sha256"]:
        raise ValueError(f"Data SHA mismatch: got {d_sha}, expected {manifest['tune_only_npz_sha256']}")

    # 2. Load tune-only archive and verify ZERO ink outside tuning tiles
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

    S = args.size
    if S % 64 != 0 or S <= 0 or S > 2048:
        raise ValueError(f"Sub-window size must be a positive multiple of 64 <= 2048, got {S}")
    if not tmask_tiles[:S, :S].all():
        raise ValueError(f"Sub-window [0:{S}, 0:{S}) must be 100% inside tuning tiles!")

    vol_sub = vol[:, :S, :S]
    ink_sub = (ink[:S, :S] > 0)
    sup_sub = (sup[:S, :S] > 0)

    # 3. Load TimeSformer GP weights strictly (no trust_remote_code)
    sd = load_file(str(args.weights))
    sd_clean = {k.removeprefix("backbone."): v for k, v in sd.items()}
    model = TimeSformer(
        dim=512, image_size=64, patch_size=16, num_frames=26, num_classes=16,
        channels=1, depth=8, heads=6, dim_head=64, attn_dropout=0.0, ff_dropout=0.0,
    )
    model.load_state_dict(sd_clean, strict=True)
    model.eval()

    # 4. Run non-overlapping 64x64 tiled inference on central 26 layers [19, 45)
    # Standard Vesuvius normalization: uint8 / 255.0 -> float32 in [0, 1]
    slab = vol_sub[19:45].astype(np.float32) / 255.0  # (26, S, S)
    patches = []
    coords = []
    for y in range(0, S, 64):
        for x in range(0, S, 64):
            patches.append(slab[:, y:y + 64, x:x + 64])  # (26, 64, 64)
            coords.append((y, x))
    patches_arr = np.stack(patches, axis=0)[:, :, None, :, :]  # (N, 26, 1, 64, 64)

    prob_map = np.zeros((S, S), dtype=np.float32)
    t0 = time.perf_counter()
    with torch.no_grad():
        for i in range(0, len(patches_arr), args.batch_size):
            batch = torch.from_numpy(patches_arr[i:i + args.batch_size])
            logits = model(batch).view(-1, 1, 4, 4)
            probs = torch.sigmoid(logits)
            up = F.interpolate(probs, size=(64, 64), mode="bilinear", align_corners=False)
            up_np = up[:, 0].numpy()
            for j, (y, x) in enumerate(coords[i:i + args.batch_size]):
                prob_map[y:y + 64, x:x + 64] = up_np[j]
    elapsed = time.perf_counter() - t0
    peak_rss_mb = resource.getrusage(resource.RUSAGE_SELF).ru_maxrss / 1024.0
    prob_map_sha256 = hashlib.sha256(prob_map.tobytes()).hexdigest()

    # 5. Internal 50/50 spatial split inside the 1024x1024 tuning sub-window
    # Calibrate threshold on x=[0, S//2), evaluate on x=[S//2, S) (both 100% tuning!)
    cal_mask = np.zeros((S, S), dtype=bool)
    cal_mask[:, :S // 2] = True
    val_mask = np.zeros((S, S), dtype=bool)
    val_mask[:, S // 2:] = True

    b1_scores = vol_sub[24:41].mean(axis=0).astype(np.float64) / 255.0
    vm = val_mask & sup_sub
    all_ink_sc = binary_scores(pred=np.ones(int(vm.sum()), dtype=bool), target=ink_sub[vm])

    git_rev = subprocess.check_output(["git", "rev-parse", "HEAD"], text=True).strip()
    result = {
        "task": "T35",
        "purpose": "CPU feasibility benchmark of F1 on TUNING-ONLY pixels of uncontaminated PHerc. 1667",
        "git_commit": git_rev,
        "test_labels_accessed": False,
        "ink_px_outside_tune_tiles": 0,
        "model": {
            "repo": "scrollprize/timesformer_GP_scroll1",
            "hf_revision": "61b81d31ddb93c89a2b3b00c66769d18bd96ccb2",
            "license": "MIT",
            "weights_file": "model.safetensors",
            "weights_sha256": w_sha,
            "trained_on": "PHerc. Paris 4 (Scroll 1)",
            "contamination_on_PHerc1667": "no declared overlap for this training run (full pretraining/selection chain pending T28 verification)",
            "layers_used": [19, 45],
            "preprocessing": "uint8 / 255.0, non-overlapping 64x64 patches, bilinear 16x upsample",
            "native_resolution_mismatch_note": "Model trained on 7.91 um (Scroll 1); P1667-R1 is 2.399 um (~3.3x finer native voxel size)",
        },
        "exploratory_protocol_notes": {
            "threshold_rule": "strict_gt (scores > t)",
            "ap_rule": "tie_aware_grouped",
            "differences_vs_T32": [
                "adjacent cal/val halves inside tuning without spatial guard band",
                "single fixed B1 config ([24,41), pol +1) instead of 4-candidate B1 grid",
                "single 1024x1024 tuning sub-window, exploratory feasibility only (no bootstrap CI)",
            ],
        },
        "data": {
            "region_id": "P1667-R1",
            "papyrus_id": "PHerc1667",
            "archive": str(args.data),
            "tune_only_npz_sha256": d_sha,
            "subwindow_local_yxyx": [0, 0, S, S],
            "n_pixels": S * S,
            "supervised_px": int(sup_sub.sum()),
            "cal_half_sup_px": int((cal_mask & sup_sub).sum()),
            "val_half_sup_px": int(vm.sum()),
            "val_half_prevalence": round(float(ink_sub[vm].mean()), 6),
        },
        "probability_map": {
            "shape": list(prob_map.shape),
            "dtype": str(prob_map.dtype),
            "sha256": prob_map_sha256,
            "min": round(float(prob_map.min()), 6),
            "max": round(float(prob_map.max()), 6),
            "mean": round(float(prob_map.mean()), 6),
        },
        "resources": {
            "device": "cpu",
            "cpu_count": os.cpu_count(),
            "n_patches_64x64": len(patches_arr),
            "batch_size": args.batch_size,
            "inference_seconds": round(elapsed, 2),
            "ms_per_patch": round(elapsed / len(patches_arr) * 1000.0, 1),
            "projected_minutes_per_2048x3072_region": round((elapsed / len(patches_arr)) * (32 * 48) / 60.0, 2),
            "peak_rss_mb": round(peak_rss_mb, 1),
            "torch_version": torch.__version__,
            "numpy_version": np.__version__,
        },
        "tuning_comparison": {
            "timesformer_GP_scroll1": eval_method(prob_map.astype(np.float64), ink_sub, sup_sub, cal_mask, val_mask),
            "B1_layers_24_41_pol_plus1": eval_method(b1_scores, ink_sub, sup_sub, cal_mask, val_mask),
            "all_ink": {k: (round(v, 6) if isinstance(v, float) else int(v)) for k, v in all_ink_sc.items()},
        },
    }
    args.out.parent.mkdir(parents=True, exist_ok=True)
    args.out.write_text(json.dumps(result, indent=2) + "\n")
    print(json.dumps(result, indent=2))


if __name__ == "__main__":
    main()
