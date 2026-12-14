#!/usr/bin/env python3
"""Reproducible tune-only verification of T23 H003 Cycle 1 regions.

Checks without ever reading any test ink labels:
  1. Zero 2D overlap and >= 512 px separation between all same-frame regions
     and historical exposed windows (H001, H002) loaded from their manifests.
  2. Distinct physical papyri (>= 2).
  3. Zero silent-zero CT chunks (volume_integrity.zero_chunk_count == 0).
  4. Anti-leakage: test_ink_px is None and test_labels_accessed is False.
  5. Quantitative alignment on *_tune_only.npz (shape, binary values, CT non-zero
     coverage inside tune supervision, mid-slab CT mean on tune ink vs non-ink).

Usage:
  python experiments/H003-cycle1/regions/verify_t23.py \
      --out experiments/H003-cycle1/regions/verification_report.json
"""
from __future__ import annotations

import argparse
import hashlib
import json
import subprocess
from pathlib import Path
import numpy as np

REGIONS = ["P4-R1", "P4-R2", "P4-R3", "P1667-R1", "P1667-R2", "P1667-R3"]
HISTORICAL = {
    "H001": ("phercparis4/w00_20231016151002", Path("experiments/H001-ink-baseline/results/data-manifest.json")),
    "H002": ("phercparis4/w00_20231016151002", Path("experiments/H002-real-holdout/data-manifest.json")),
}


def box_distance_px(a: tuple[int, int, int, int], b: tuple[int, int, int, int]) -> int:
    """Chebyshev separation in pixels between two [y0, x0, y1, x1) boxes (0 if overlapping)."""
    dy = max(0, max(a[0] - b[2], b[0] - a[2]))
    dx = max(0, max(a[1] - b[3], b[1] - a[3]))
    return max(dy, dx)


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--data-dir", type=Path, default=Path("data/h003"))
    ap.add_argument("--out", type=Path, default=Path("experiments/H003-cycle1/regions/verification_report.json"))
    args = ap.parse_args()

    git_rev = subprocess.check_output(["git", "rev-parse", "HEAD"], text=True).strip()

    hist_boxes: dict[str, tuple[str, tuple[int, int, int, int]]] = {}
    for name, (frame, mpath) in HISTORICAL.items():
        r = json.loads(mpath.read_text())["selected_roi_zyx"]
        hist_boxes[name] = (frame, (r["y"][0], r["x"][0], r["y"][1], r["x"][1]))

    region_rows = []
    region_boxes: dict[str, tuple[str, tuple[int, int, int, int]]] = {}
    papyri = set()
    all_shas = set()

    for rid in REGIONS:
        mpath = Path(f"experiments/H003-cycle1/regions/{rid}/data-manifest.json")
        m = json.loads(mpath.read_text())
        r = m["selected_roi_zyx"]
        box = (r["y"][0], r["x"][0], r["y"][1], r["x"][1])
        papyrus = m["fragment_id"]
        frame = f"{'phercparis4' if papyrus == 'PHercParis4' else '1667'}/{m['surface_id']}"
        papyri.add(papyrus)
        region_boxes[rid] = (frame, box)

        sp = m["split_preview"]
        vi = m["volume_integrity"]
        assert sp.get("test_ink_px") is None, f"Leakage in {rid} manifest"
        assert m["registration_evidence"]["test_labels_accessed"] is False
        assert vi["zero_chunk_count"] == 0, f"Zero CT chunks in {rid}"
        assert m["npz_file_sha256"] not in all_shas, f"Duplicate archive SHA in {rid}"
        all_shas.add(m["npz_file_sha256"])

        row = {
            "region_id": rid,
            "papyrus_id": papyrus,
            "frame": frame,
            "roi_yxyx": list(box),
            "npz_file_sha256": m["npz_file_sha256"],
            "tune_only_npz_sha256": m["tune_only_npz_sha256"],
            "zero_chunk_count": vi["zero_chunk_count"],
            "supervision_coverage": m["counts"]["supervision_coverage"],
            "tune_tiles": sp["tune_tile_count"],
            "test_tiles": sp["test_tile_count"],
            "tune_supervised_px": sp["tune_supervised_px"],
            "test_supervised_px": sp["test_supervised_px"],
            "tune_ink_px": sp["tune_ink_px"],
            "tune_ink_prevalence": round(sp["tune_ink_px"] / sp["tune_supervised_px"], 6),
            "test_ink_px": None,
        }

        tpath = args.data_dir / f"{rid}_tune_only.npz"
        if tpath.exists():
            import sys
            sys.path.insert(0, "src")
            from herculaneum.tiles import spatial_split, tiles_mask

            tsha = hashlib.sha256(tpath.read_bytes()).hexdigest()
            assert tsha == m["tune_only_npz_sha256"], f"tune_only SHA mismatch for {rid}"
            with np.load(tpath) as z:
                vol, ink, sup = z["volume"], z["ink"], z["supervision"]
            assert vol.shape == (65, 2048, 3072) and vol.dtype == np.uint8
            assert ink.shape == (2048, 3072) and sup.shape == (2048, 3072)
            assert set(np.unique(ink)).issubset({0, 1})
            assert set(np.unique(sup)).issubset({0, 1})
            tune_tiles, _ = spatial_split(
                sup.shape,
                tile=sp["tile"],
                test_fraction=sp["test_fraction"],
                axis=sp["axis"],
                gap=sp["gap"],
            )
            tune_tile_mask = tiles_mask(sup.shape, tune_tiles)
            assert int((ink[~tune_tile_mask] > 0).sum()) == 0, f"Non-zero ink outside tune tiles in {rid}"
            mid = vol[24:41].mean(axis=0)
            tmask = tune_tile_mask & (sup > 0)
            assert int(tmask.sum()) == sp["tune_supervised_px"], f"tune_supervised_px mismatch in {rid}"
            row["tune_only_verified"] = True
            row["ink_px_outside_tune_tiles"] = 0
            row["nonzero_ct_in_tune_sup"] = round(float((mid[tmask] > 0).mean()), 6)
            row["tune_mid_ct_mean_ink"] = round(float(mid[(ink > 0) & tmask].mean()), 2)
            row["tune_mid_ct_mean_non_ink"] = round(float(mid[(ink == 0) & tmask].mean()), 2)
        else:
            row["tune_only_verified"] = False

        region_rows.append(row)

    assert len(papyri) >= 2, f"Need >=2 distinct papyri, got {papyri}"

    # Pairwise same-frame separation checks (regions vs regions and regions vs H001/H002)
    separations = []
    all_named = {**hist_boxes, **region_boxes}
    names = list(all_named.keys())
    for i in range(len(names)):
        for j in range(i + 1, len(names)):
            na, nb = names[i], names[j]
            fa, ba = all_named[na]
            fb, bb = all_named[nb]
            if fa != fb:
                continue
            dist = box_distance_px(ba, bb)
            separations.append({"a": na, "b": nb, "frame": fa, "chebyshev_dist_px": dist})
            # Any pair involving a T23 region must be >= 512 px apart
            if na in region_boxes or nb in region_boxes:
                assert dist >= 512, f"Overlap or margin < 512 px between {na} and {nb}: {dist} px"

    report = {
        "script": "experiments/H003-cycle1/regions/verify_t23.py",
        "git_commit": git_rev,
        "distinct_papyri": sorted(papyri),
        "n_regions": len(region_rows),
        "total_tune_tiles": sum(r["tune_tiles"] for r in region_rows),
        "total_test_tiles": sum(r["test_tiles"] for r in region_rows),
        "total_tune_supervised_px": sum(r["tune_supervised_px"] for r in region_rows),
        "total_test_supervised_px": sum(r["test_supervised_px"] for r in region_rows),
        "historical_exclusions": {k: {"frame": v[0], "roi_yxyx": list(v[1])} for k, v in hist_boxes.items()},
        "same_frame_separations_px": separations,
        "regions": region_rows,
    }
    args.out.write_text(json.dumps(report, indent=2) + "\n")
    print(json.dumps(report, indent=2))


if __name__ == "__main__":
    main()
