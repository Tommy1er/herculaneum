"""Audit real mask.tif files for the villa #2482 follow-up (HERCULANUM).

Scans mask files from real scroll data and reports whether any pixel value
falls strictly between 0 and 255. Values 1..254 are the ones the two official
readers disagree on (see ScrollPrize/villa#2482 and upstream/2482/repro.py):
vc_reader keeps them valid, the object-store ingestion invalidates them.

This audit alone claims nothing about any reader: it only measures the masks.
The counter-reading on real surfaces is the next step and only makes sense if
intermediate values actually occur on real data.

Usage:
  python audit_mask.py --data-root /path/to/data [--out audit.json]
  python audit_mask.py --masks a.tif b.tif        # explicit list

Requires: numpy, tifffile (no vc_reader, no GPU) — fits a 12 GB laptop.
"""

from __future__ import annotations

import argparse
import json
import platform
from pathlib import Path

import numpy as np
import tifffile


def audit_one(path: Path) -> dict:
    entry: dict = {"path": str(path), "size_bytes": path.stat().st_size}
    mask = tifffile.imread(path)
    if mask.ndim == 3:
        entry["pages"] = int(mask.shape[0])
        entry["note"] = "multipage: vc_reader uses the first page only"
        mask = mask[0]
    values, counts = np.unique(mask, return_counts=True)
    total = int(mask.size)
    histogram = {str(int(v)): int(c) for v, c in zip(values, counts)}
    intermediate = {v: c for v, c in histogram.items() if 0 < int(v) < 255}
    inter_count = int(sum(intermediate.values()))
    entry.update({
        "dtype": str(mask.dtype),
        "shape": list(mask.shape),
        "pixels": total,
        "histogram": histogram,
        "intermediate_values": intermediate,
        "intermediate_pixel_count": inter_count,
        "fraction_intermediate": round(inter_count / total, 8) if total else 0.0,
        "verdict": "intermediate values present" if intermediate else "only 0/255",
    })
    return entry


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--masks", nargs="*", help="explicit mask.tif paths")
    parser.add_argument("--data-root", type=Path, help="recurse here for mask.tif files")
    parser.add_argument("--out", type=Path, default=Path("audit.json"))
    args = parser.parse_args()

    paths = [Path(p) for p in (args.masks or [])]
    if args.data_root:
        paths += sorted(args.data_root.rglob("mask.tif"))

    if not paths:
        print("No mask.tif found; pass --masks or --data-root.")
        return 1

    entries = []
    for p in paths:
        try:
            entries.append(audit_one(p))
        except Exception as exc:  # report, do not hide
            entries.append({"path": str(p), "error": f"{type(exc).__name__}: {exc}"})

    with_inter = [e for e in entries if e.get("intermediate_pixel_count", 0) > 0]
    summary = {
        "purpose": "ScrollPrize/villa#2482 real-mask audit (HERCULANUM)",
        "python": platform.python_version(),
        "platform": platform.platform(),
        "masks_scanned": len(entries),
        "masks_with_intermediate_values": len(with_inter),
        "total_intermediate_pixels": sum(e.get("intermediate_pixel_count", 0) for e in entries),
        "conclusion": (
            "intermediate mask values exist on real data: proceed to the two-reader counter-check"
            if with_inter
            else "no intermediate mask value observed on the audited real data: divergence not observable here today"
        ),
        "entries": entries,
    }
    args.out.write_text(json.dumps(summary, indent=2))
    print(summary["conclusion"])
    print(f"masks scanned: {summary['masks_scanned']}, "
          f"with intermediate values: {summary['masks_with_intermediate_values']}")
    print(f"details written to {args.out}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
