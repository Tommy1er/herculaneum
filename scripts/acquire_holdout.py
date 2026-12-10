"""Reproducible holdout window acquisition and smoke-test CLI (T17, issue #16).

Subcommands:
    select  — choose the first 100%-supervised window disjoint from H001 using
              ONLY the coarse supervision mask (never reads ink labels).
    fetch   — blockwise download of a window into a bit-for-bit deterministic
              .npz (compatible with ``scripts/run_experiment.py --sha256``),
              plus tuning-only .npz, tuning-only alignment overlays, and a
              provenance manifest that never inspects test ink labels.
    smoke   — synthetic end-to-end smoke test of T17 -> T18 (freeze + evaluate)
              with measured RAM and wall-clock time.
"""

from __future__ import annotations

import argparse
import json
import os
import sys
import tempfile
import time
from pathlib import Path

import numpy as np

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))

from herculaneum import engine  # noqa: E402
from herculaneum.holdout import (  # noqa: E402
    DEFAULT_SEGMENT_ID,
    DEFAULT_SEGMENT_URL,
    H001_WINDOW_YXYX,
    build_manifest,
    fetch_window_blockwise,
    open_strict_http_zarr,
    peak_rss_mb,
    render_tune_alignment,
    select_disjoint_window,
    tune_only_ink,
    write_deterministic_npz,
)
from herculaneum.tiles import spatial_split  # noqa: E402

DEFAULT_SPLIT = {"tile": 128, "test_fraction": 0.25, "axis": 1, "gap": 40}


def _selection_rule_text(height: int, width: int, step: int, clearance: int) -> str:
    hy0, hy1, hx0, hx1 = H001_WINDOW_YXYX
    return (
        f"first {height}x{width} window aligned to the {step}-px block grid, "
        f"in row-major order (y0, x0), disjoint from H001 window "
        f"y=[{hy0}, {hy1}), x=[{hx0}, {hx1}) with minimum Chebyshev clearance "
        f">= {clearance} px, with 100% supervision coverage at 1/32 scale "
        f"(pyramid level 5, verified at level 0); ink labels not accessed."
    )


def _cmd_select(args: argparse.Namespace) -> int:
    sup5_uri = f"{args.segment}/{args.segment_id}_supervision_mask.zarr/5"
    sup0_uri = f"{args.segment}/{args.segment_id}_supervision_mask.zarr/0"
    sup0 = open_strict_http_zarr(sup0_uri)
    sup5 = open_strict_http_zarr(sup5_uri)
    full_h, full_w = int(sup0.shape[1]), int(sup0.shape[2])
    coarse = np.asarray(sup5[32])

    y0, x0 = select_disjoint_window(
        coarse,
        full_shape_hw=(full_h, full_w),
        scale=32,
        window_hw=(args.height, args.width),
        step=args.step,
        excluded_boxes_yxyx=[H001_WINDOW_YXYX],
        clearance_px=args.clearance,
    )
    out = {
        "segment_id": args.segment_id,
        "y0": y0,
        "y1": y0 + args.height,
        "x0": x0,
        "x1": x0 + args.width,
        "height": args.height,
        "width": args.width,
        "clearance_px": args.clearance,
        "excluded_h001_yxyx": list(H001_WINDOW_YXYX),
        "selection_rule": _selection_rule_text(args.height, args.width, args.step, args.clearance),
    }
    print(json.dumps(out, indent=2))
    return 0


def _cmd_fetch(args: argparse.Namespace) -> int:
    sid = args.segment_id
    uris = {
        "volume": f"{args.segment}/{sid}.zarr/0",
        "ink": f"{args.segment}/{sid}_inklabels.zarr/0",
        "supervision": f"{args.segment}/{sid}_supervision_mask.zarr/0",
    }
    arrays = {k: open_strict_http_zarr(u) for k, u in uris.items()}

    if args.y0 is None or args.x0 is None:
        sup5 = open_strict_http_zarr(f"{args.segment}/{sid}_supervision_mask.zarr/5")
        full_h, full_w = int(arrays["volume"].shape[1]), int(arrays["volume"].shape[2])
        y0, x0 = select_disjoint_window(
            np.asarray(sup5[32]),
            full_shape_hw=(full_h, full_w),
            scale=32,
            window_hw=(args.height, args.width),
            step=args.step,
            excluded_boxes_yxyx=[H001_WINDOW_YXYX],
            clearance_px=args.clearance,
        )
    else:
        y0, x0 = args.y0, args.x0

    rule = args.selection_rule or _selection_rule_text(args.height, args.width, args.step, args.clearance)
    split = {
        "tile": args.tile,
        "test_fraction": args.test_fraction,
        "axis": args.axis,
        "gap": args.gap,
    }

    print(
        f"fetching {sid} window y=[{y0}, {y0 + args.height}), x=[{x0}, {x0 + args.width}) "
        f"in strips of {args.block_rows} rows ...",
        flush=True,
    )
    volume, ink, sup, diag = fetch_window_blockwise(
        volume_array=arrays["volume"],
        ink_array=arrays["ink"],
        supervision_array=arrays["supervision"],
        y0=y0,
        x0=x0,
        height=args.height,
        width=args.width,
        block_rows=args.block_rows,
    )

    npz_sha = write_deterministic_npz(args.out, volume=volume, ink=ink, supervision=sup)
    # Sanity check: verify the saved .npz loads cleanly through engine.load_npz.
    engine.load_npz(args.out, expected_sha256=npz_sha)

    tune_only_sha = None
    if args.tune_only_out is not None:
        tune_tiles, _ = spatial_split(
            ink.shape,
            split["tile"],
            test_fraction=split["test_fraction"],
            axis=split["axis"],
            gap=split["gap"],
        )
        safe_ink = tune_only_ink(ink, tune_tiles)
        tune_only_sha = write_deterministic_npz(
            args.tune_only_out, volume=volume, ink=safe_ink, supervision=sup
        )

    alignment_info = None
    if args.alignment_dir is not None:
        alignment_info = render_tune_alignment(
            volume,
            ink,
            sup,
            split,
            overview_path=args.alignment_dir / "alignment_tune.png",
            zoom_path=args.alignment_dir / "alignment_tune_zoom.png",
        )

    hy0, hy1, hx0, hx1 = H001_WINDOW_YXYX
    excluded = [
        {
            "name": "H001-ink-baseline",
            "surface_id": DEFAULT_SEGMENT_ID,
            "y": [hy0, hy1],
            "x": [hx0, hx1],
            "min_clearance_px": args.clearance,
        }
    ]
    manifest = build_manifest(
        fragment_id=args.fragment_id,
        surface_id=sid,
        segment_url=args.segment,
        y0=y0,
        x0=x0,
        volume=volume,
        ink=ink,
        supervision=sup,
        split=split,
        selection_rule=rule,
        excluded_rois_yxyx=excluded,
        diagnostics=diag,
        npz_path=args.out,
        npz_file_sha256=npz_sha,
        alignment_info=alignment_info,
        tune_only_npz_sha256=tune_only_sha,
    )

    manifest_path = args.manifest_out or args.out.with_suffix(".manifest.json")
    manifest_path.parent.mkdir(parents=True, exist_ok=True)
    manifest_path.write_text(json.dumps(manifest, indent=2) + "\n", encoding="utf-8")

    # Print ONLY non-leaking summary (never test ink counts).
    summary = {
        "output_file": str(args.out),
        "manifest": str(manifest_path),
        "npz_file_sha256": npz_sha,
        "selected_roi_zyx": manifest["selected_roi_zyx"],
        "supervision_coverage": manifest["counts"]["supervision_coverage"],
        "tune_supervised_px": manifest["split_preview"]["tune_supervised_px"],
        "test_supervised_px": manifest["split_preview"]["test_supervised_px"],
        "tune_ink_px": manifest["split_preview"]["tune_ink_px"],
        "test_ink_px": manifest["split_preview"]["test_ink_px"],
        "resource_usage": manifest["resource_usage"],
    }
    print(json.dumps(summary, indent=2))
    return 0


def _cmd_smoke(args: argparse.Namespace) -> int:
    """Run a synthetic T17 -> T18 smoke test and record measured RAM & runtime."""
    rng = np.random.default_rng(args.seed)
    z, h, w = args.layers, args.height, args.width
    ink = np.zeros((h, w), dtype=bool)
    for y in range(16, h - 16, 32):
        ink[y:y + 6, 8:w - 8] = True
    ink &= rng.random((h, w)) > 0.35

    base = 148.0 + rng.normal(0.0, 9.0, (z, h, w))
    mid0, mid1 = max(0, z // 2 - 2), min(z, z // 2 + 3)
    base[mid0:mid1] -= 22.0 * ink
    volume = np.clip(base, 0, 255).astype(np.uint8)
    sup = np.ones((h, w), dtype=bool)

    config = {
        "experiment": "T17-synthetic-smoke",
        "split": {"tile": 64, "test_fraction": 0.25, "axis": 1, "gap": 32},
        "threshold_percentiles": 99,
        "grid": [
            {"method": "B1", "layers": [[mid0, mid1]], "params": {"polarity": [1, -1]}},
            {"method": "C1", "layers": [[mid0, mid1]], "params": {"sigma": [2.0, 4.0], "polarity": [1, -1]}},
            {"method": "glm_background", "layers": [[mid0, mid1]], "params": {"sigma_background": [4.0, 6.0], "ink_scale": [0.05, 0.12], "polarity": [-1, 1]}},
            {"method": "glm_texture", "layers": [[mid0, mid1]], "params": {"sigma": [1.0, 2.0], "scale": [0.05, 0.10]}},
            {"method": "glm_combination", "layers": [[mid0, mid1]], "params": {"sigma_background": [6.0], "ink_scale": [0.12], "sigma": [2.0], "scale": [0.10], "polarity": [-1, 1]}},
        ],
    }

    with tempfile.TemporaryDirectory(prefix="t17_smoke_") as tmp:
        tmp_dir = Path(tmp)
        p1 = tmp_dir / "w1.npz"
        p2 = tmp_dir / "w2.npz"

        t0 = time.perf_counter()
        sha1 = write_deterministic_npz(p1, volume=volume, ink=ink, supervision=sup)
        sha2 = write_deterministic_npz(p2, volume=volume, ink=ink, supervision=sup)
        t_write = time.perf_counter() - t0
        if sha1 != sha2:
            raise RuntimeError("deterministic NPZ SHA-256 mismatch across repeated writes")

        t1 = time.perf_counter()
        data = engine.load_npz(p1, expected_sha256=sha1)
        frozen = engine.freeze(data, config)
        t_freeze = time.perf_counter() - t1

        t2 = time.perf_counter()
        scores = engine.evaluate(data, frozen, tmp_dir / "scores.json")
        t_eval = time.perf_counter() - t2

        rss_mb = peak_rss_mb()
        npz_size_mb = p1.stat().st_size / (1024 * 1024)

    report = {
        "kind": "synthetic_smoke_test_only",
        "note": "Measures T17->T18 pipeline determinism, runtime, and RAM on synthetic data; no real holdout test labels touched.",
        "seed": args.seed,
        "shape_zyx": [z, h, w],
        "deterministic_npz_verified": True,
        "npz_file_sha256": sha1,
        "npz_size_mb": round(npz_size_mb, 2),
        "candidates_evaluated": len(frozen["all_candidates_in_order"]),
        "timing_seconds": {
            "write_deterministic_npz_x2": round(t_write, 3),
            "load_and_freeze": round(t_freeze, 3),
            "evaluate": round(t_eval, 3),
        },
        "peak_rss_mb": round(rss_mb, 1) if rss_mb is not None else None,
        "cpu_count": os.cpu_count(),
        "synthetic_scores_summary": {
            k: {"f05": round(v["f05"], 4), "ap": round(v["ap"], 4) if v.get("ap") is not None else None}
            for k, v in scores["scores"].items()
        },
        "code_commit": engine.git_hash(),
        "dependency_versions": frozen["dependency_versions"],
    }
    if args.out is not None:
        args.out.parent.mkdir(parents=True, exist_ok=True)
        args.out.write_text(json.dumps(report, indent=2) + "\n", encoding="utf-8")
    print(json.dumps(report, indent=2))
    return 0


def build_parser() -> argparse.ArgumentParser:
    p = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    sub = p.add_subparsers(dest="cmd", required=True)

    sel = sub.add_parser("select", help="Select a disjoint window from coarse supervision only")
    sel.add_argument("--segment", default=DEFAULT_SEGMENT_URL)
    sel.add_argument("--segment-id", default=DEFAULT_SEGMENT_ID)
    sel.add_argument("--height", type=int, default=2048)
    sel.add_argument("--width", type=int, default=3072)
    sel.add_argument("--step", type=int, default=128)
    sel.add_argument("--clearance", type=int, default=512)

    f = sub.add_parser("fetch", help="Blockwise download + deterministic NPZ + anti-leakage manifest")
    f.add_argument("--segment", default=DEFAULT_SEGMENT_URL)
    f.add_argument("--segment-id", default=DEFAULT_SEGMENT_ID)
    f.add_argument("--fragment-id", default="PHercParis4")
    f.add_argument("--y0", type=int, default=None, help="omit to auto-select from coarse supervision")
    f.add_argument("--x0", type=int, default=None, help="omit to auto-select from coarse supervision")
    f.add_argument("--height", type=int, default=2048)
    f.add_argument("--width", type=int, default=3072)
    f.add_argument("--step", type=int, default=128)
    f.add_argument("--clearance", type=int, default=512)
    f.add_argument("--block-rows", type=int, default=256)
    f.add_argument("--tile", type=int, default=DEFAULT_SPLIT["tile"])
    f.add_argument("--test-fraction", type=float, default=DEFAULT_SPLIT["test_fraction"])
    f.add_argument("--axis", type=int, default=DEFAULT_SPLIT["axis"])
    f.add_argument("--gap", type=int, default=DEFAULT_SPLIT["gap"])
    f.add_argument("--selection-rule", default="")
    f.add_argument("--out", type=Path, required=True)
    f.add_argument("--tune-only-out", type=Path, default=None)
    f.add_argument("--manifest-out", type=Path, default=None)
    f.add_argument("--alignment-dir", type=Path, default=None)

    sm = sub.add_parser("smoke", help="Run synthetic T17->T18 smoke test and measure RAM/time")
    sm.add_argument("--layers", type=int, default=65)
    sm.add_argument("--height", type=int, default=512)
    sm.add_argument("--width", type=int, default=768)
    sm.add_argument("--seed", type=int, default=42)
    sm.add_argument("--out", type=Path, default=None)

    return p


def main(argv=None) -> int:
    args = build_parser().parse_args(argv)
    if args.cmd == "select":
        return _cmd_select(args)
    if args.cmd == "fetch":
        return _cmd_fetch(args)
    return _cmd_smoke(args)


if __name__ == "__main__":
    sys.exit(main())
