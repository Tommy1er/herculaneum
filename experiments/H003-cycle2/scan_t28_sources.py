#!/usr/bin/env python3
"""T28 — Blind public-source & native-resolution catalog for Cycle 2 candidate papyri.

Strictly blind to ink labels:
  - Reads ONLY Zarr metadata JSONs (`.zattrs`, `0/.zarray`) for volume, supervision, and ink arrays
    (never reads any chunk of `*_inklabels.zarr`).
  - Reads ONLY the coarsest pyramid level (level 5) of `*_supervision_mask.zarr` to measure
    maximum supervised coverage for a 2048x3072 window.

Usage:
  .venv/bin/python3 experiments/H003-cycle2/scan_t28_sources.py \
      --out experiments/H003-cycle2/t28_sources_catalog.json
"""
from __future__ import annotations

import argparse
import json
import re
import urllib.request
from datetime import datetime, timezone
from pathlib import Path

import fsspec
import numpy as np
import zarr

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


def fetch_json(url: str, retries: int = 3) -> dict:
    import time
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


def scan_candidate(label: str, prefix: str, stem: str) -> dict:
    vol_url = f"{BUCKET_BASE}/{prefix}/{stem}.zarr"
    sup_url = f"{BUCKET_BASE}/{prefix}/{stem}_supervision_mask.zarr"
    ink_url = f"{BUCKET_BASE}/{prefix}/{stem}_inklabels.zarr"

    zattrs = fetch_json(f"{vol_url}/.zattrs")
    vol_arr = fetch_json(f"{vol_url}/0/.zarray")
    sup_arr = fetch_json(f"{sup_url}/0/.zarray")
    ink_arr = fetch_json(f"{ink_url}/0/.zarray")

    source_zarr = zattrs.get("source_zarr")
    um_match = UM_RE.search(source_zarr) if isinstance(source_zarr, str) else None
    kev_match = KEV_RE.search(source_zarr) if isinstance(source_zarr, str) else None

    shapes_match = (vol_arr["shape"] == sup_arr["shape"] == ink_arr["shape"])
    chunks_match = (vol_arr["chunks"] == sup_arr["chunks"] == ink_arr["chunks"])

    # Blind supervision coverage at coarsest pyramid level (never touches ink_url chunks)
    sup_cov = None
    for lvl in (5, 4, 3):
        try:
            arr = zarr.open_array(fsspec.get_mapper(f"{sup_url}/{lvl}"), mode="r")
            sl = np.asarray(arr[:]).max(axis=0)
            s = 2 ** lvl
            wh, ww = max(1, 2048 // s), max(1, 3072 // s)
            b = (sl > 0).astype(np.int32)
            best_cov, n_ge90 = 0.0, 0
            if b.shape[0] >= wh and b.shape[1] >= ww:
                ii = np.pad(b, ((1, 0), (1, 0))).cumsum(0).cumsum(1)
                win = ii[wh:, ww:] - ii[:-wh, ww:] - ii[wh:, :-ww] + ii[:-wh, :-ww]
                best_cov = float(win.max()) / (wh * ww)
                n_ge90 = int((win >= 0.90 * wh * ww).sum())
            sup_cov = {
                "pyramid_level": lvl,
                "level_shape_zyx": list(arr.shape),
                "global_supervision_fraction": round(float((sl > 0).mean()), 4),
                "best_2048x3072_coverage": round(best_cov, 4),
                "windows_ge_90pct": n_ge90,
            }
            break
        except Exception:
            continue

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
        "dtype": vol_arr["dtype"],
        "shapes_match_vol_sup_ink": shapes_match,
        "chunks_match_vol_sup_ink": chunks_match,
        "blind_supervision_scan": sup_cov,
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
        "bucket": "scrollprize/datasets (Hugging Face public bucket)",
        "candidates": rows,
    }
    args.out.parent.mkdir(parents=True, exist_ok=True)
    args.out.write_text(json.dumps(payload, indent=2) + "\n")
    print(f"Wrote {len(rows)} candidates to {args.out}")


if __name__ == "__main__":
    main()
