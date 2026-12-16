#!/usr/bin/env python3
"""T28 — Fail-closed blind public-source & native-resolution catalog for Cycle 2 candidate papyri.

Strictly blind to ink labels:
  - Reads ONLY Zarr metadata JSONs (`.zattrs`, `0/.zarray`, `2/.zarray`) for volume, supervision,
    and ink arrays (never reads any chunk of `*_inklabels.zarr`).
  - Reads ONLY pyramid level 5 of `*_supervision_mask.zarr` using `open_strict_http_zarr`
    (fail-closed HTTP transport; transport errors propagate rather than silently zero-filling).
  - Computes BOTH descriptive max sliding coverage and greedy DISJOINT 2048x3072 windows
    (with >= 512 px guard margin) at level 5 (indicative pre-selection only; level-0
    verification is required before dimensioning).

Usage:
  PYTHONPATH=src .venv/bin/python3 experiments/H003-cycle2/scan_t28_sources.py \
      --out experiments/H003-cycle2/t28_sources_catalog.json
"""
from __future__ import annotations

import argparse
import json
import re
import sys
import time
import urllib.request
from datetime import datetime, timezone
from pathlib import Path

import numpy as np

sys.path.insert(0, "src")
from herculaneum.holdout import open_strict_http_zarr

BUCKET_BASE = "https://huggingface.co/buckets/scrollprize/datasets/resolve"

CANDIDATES = [
    ("PHerc0009B", "ink/0009b/auto_grown_20250919055754487_inp_hr_2um", "auto_grown_20250919055754487_inp_hr_2um"),
    ("PHerc0841-ag1", "ink/841/auto_grown_20260220144552896", "auto_grown_20260220144552896"),
    ("PHerc0841-ag2", "ink/841/auto_grown_20260220174252405", "auto_grown_20260220174252405"),
    ("PHerc0841-w00", "ink/841/w00", "w00"),
    ("PHerc0500P2", "ink/0500p2/-1", "-1"),
    ("PHerc0139-w028", "ink/0139/w028_20260115221", "w028_20260115221"),
    ("PHerc0139-w029", "ink/0139/w029_202601261946", "w029_202601261946"),
    ("PHerc0139-w030", "ink/0139/w030_202601301912", "w030_202601301912"),
    ("PHerc0814-46527", "ink/814/814_46527_2um_try2", "814_46527_2um_try2"),
    ("MAN5-outer3", "ink/man5/MAN5_outer_3", "MAN5_outer_3"),
]

UM_RE = re.compile(r"([0-9]+\.[0-9]+)um")
KEV_RE = re.compile(r"([0-9]+)keV")


def fetch_json(url: str, retries: int = 4) -> dict:
    last_err: Exception | None = None
    for attempt in range(retries):
        try:
            with urllib.request.urlopen(url, timeout=30) as r:
                return json.loads(r.read())
        except Exception as exc:
            last_err = exc
            if attempt + 1 < retries:
                time.sleep(1.5 * (attempt + 1))
    assert last_err is not None
    raise last_err


def greedy_disjoint_windows(
    win_cov: np.ndarray, wh: int, ww: int, guard_px_lvl: int, min_cov: float, stride: int
) -> list[dict]:
    """Greedily pick non-overlapping windows separated by at least `guard_px_lvl`."""
    avail = win_cov.copy()
    picked: list[dict] = []
    while True:
        flat_idx = int(np.argmax(avail))
        best = float(avail.ravel()[flat_idx])
        if best < min_cov:
            break
        y, x = divmod(flat_idx, avail.shape[1])
        picked.append({
            "approx_level0_y0": int(y * stride),
            "approx_level0_x0": int(x * stride),
            "level5_coverage": round(best, 4),
        })
        y_lo = max(0, y - wh - guard_px_lvl + 1)
        y_hi = min(avail.shape[0], y + wh + guard_px_lvl)
        x_lo = max(0, x - ww - guard_px_lvl + 1)
        x_hi = min(avail.shape[1], x + ww + guard_px_lvl)
        avail[y_lo:y_hi, x_lo:x_hi] = -1.0
    return picked


def scan_candidate(label: str, prefix: str, stem: str) -> dict:
    vol_url = f"{BUCKET_BASE}/{prefix}/{stem}.zarr"
    sup_url = f"{BUCKET_BASE}/{prefix}/{stem}_supervision_mask.zarr"
    ink_url = f"{BUCKET_BASE}/{prefix}/{stem}_inklabels.zarr"

    zattrs = fetch_json(f"{vol_url}/.zattrs")
    vol_arr = fetch_json(f"{vol_url}/0/.zarray")
    sup_arr = fetch_json(f"{sup_url}/0/.zarray")
    ink_arr = fetch_json(f"{ink_url}/0/.zarray")

    # Inspect level 2 depth & scale (critical for M2 prepare_9um_isotropic_input)
    vol_arr2 = fetch_json(f"{vol_url}/2/.zarray")
    scale2 = None
    for d in zattrs.get("multiscales", [{}])[0].get("datasets", []):
        if d.get("path") == "2":
            scale2 = d.get("coordinateTransformations")

    source_zarr = zattrs.get("source_zarr")
    um_match = UM_RE.search(source_zarr) if isinstance(source_zarr, str) else None
    kev_match = KEV_RE.search(source_zarr) if isinstance(source_zarr, str) else None

    shapes_match = (vol_arr["shape"] == sup_arr["shape"] == ink_arr["shape"])
    chunks_match = (vol_arr["chunks"] == sup_arr["chunks"] == ink_arr["chunks"])

    # Fail-closed blind supervision scan at pyramid level 5 (never touches ink_url chunks)
    lvl = 5
    arr = open_strict_http_zarr(f"{sup_url}/{lvl}", timeout=30.0, max_retries=5)
    sl = np.asarray(arr[:]).max(axis=0)
    s = 2 ** lvl  # 32 px per level-5 pixel
    wh, ww = 2048 // s, 3072 // s  # 64 x 96
    guard = 512 // s  # 16 px = 512 px at level 0
    b = (sl > 0).astype(np.int32)
    best_cov = 0.0
    disjoint_90: list[dict] = []
    disjoint_80: list[dict] = []
    if b.shape[0] >= wh and b.shape[1] >= ww:
        ii = np.pad(b, ((1, 0), (1, 0))).cumsum(0).cumsum(1)
        win = (ii[wh:, ww:] - ii[:-wh, ww:] - ii[wh:, :-ww] + ii[:-wh, :-ww]) / float(wh * ww)
        best_cov = float(win.max())
        disjoint_90 = greedy_disjoint_windows(win, wh, ww, guard, 0.90, s)
        disjoint_80 = greedy_disjoint_windows(win, wh, ww, guard, 0.80, s)

    return {
        "candidate_id": label,
        "volume_uri": f"{vol_url}/0",
        "supervision_uri": f"{sup_url}/0",
        "inklabels_uri": f"{ink_url}/0",
        "source_zarr": source_zarr,
        "native_voxel_um": float(um_match.group(1)) if um_match else None,
        "scan_energy_kev": int(kev_match.group(1)) if kev_match else None,
        "shape_zyx": vol_arr["shape"],
        "chunks_zyx": vol_arr["chunks"],
        "level2_shape_zyx": vol_arr2["shape"],
        "level2_scale_zyx": scale2,
        "dtype": vol_arr["dtype"],
        "shapes_match_vol_sup_ink": shapes_match,
        "chunks_match_vol_sup_ink": chunks_match,
        "blind_supervision_scan": {
            "reader": "StrictHTTPZarrStore (fail-closed)",
            "pyramid_level": lvl,
            "level_shape_zyx": list(arr.shape),
            "global_supervision_fraction": round(float((sl > 0).mean()), 4),
            "best_2048x3072_coverage": round(best_cov, 4),
            "greedy_disjoint_2048x3072_ge_90pct_guard512": disjoint_90,
            "greedy_disjoint_2048x3072_ge_80pct_guard512": disjoint_80,
            "note": "Level-5 indicative upper bound only; level-0 verification required before dimensioning.",
        },
    }


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--out", type=Path, required=True)
    args = ap.parse_args()

    rows = [scan_candidate(lbl, pref, st) for lbl, pref, st in CANDIDATES]
    payload = {
        "task": "T28",
        "generated_utc": datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ"),
        "ink_labels_accessed": False,
        "http_transport": "StrictHTTPZarrStore (fail-closed)",
        "bucket": "scrollprize/datasets (Hugging Face public bucket)",
        "candidates": rows,
    }
    args.out.parent.mkdir(parents=True, exist_ok=True)
    args.out.write_text(json.dumps(payload, indent=2) + "\n")
    print(f"Wrote {len(rows)} candidates to {args.out}")
    for r in rows:
        sc = r["blind_supervision_scan"]
        print(
            f"  {r['candidate_id']:15s} | um={str(r['native_voxel_um']):5s} | lvl2_z={r['level2_shape_zyx'][0]:2d} "
            f"| best={sc['best_2048x3072_coverage']:.4f} "
            f"| disj>=90%={len(sc['greedy_disjoint_2048x3072_ge_90pct_guard512'])} "
            f"| disj>=80%={len(sc['greedy_disjoint_2048x3072_ge_80pct_guard512'])}"
        )


if __name__ == "__main__":
    main()
