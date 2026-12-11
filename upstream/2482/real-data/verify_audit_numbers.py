#!/usr/bin/env python3
"""Independent verification of the ATLAS-15k real-mask audit (HERCULANUM #21).

Re-derives every figure published in upstream/2482/real-data from the
committed CSVs, then cross-checks one surface end-to-end when its downloaded
files are available:

  1. manifest.csv / audit.csv row counts (84 masks, 28 papyri);
  2. histogram re-aggregation: pixels, px_0, px_255, px_0+px_255 == pixels;
  3. manifest/audit join on uuid + mask semantics:
       - meta.json valid_nodes (cleaned) == rows*cols grid size
       - mask 255 count == meta.json fixed.valid_nodes (pre-cleaning validity)
       - mask 255 count == audit px_255;
  4. SHA-256 of the downloaded mask.tif vs manifest.mask_sha256.

No raw data is committed anywhere: this script only prints statistics.
Requires: numpy, tifffile, imagecodecs (the masks are LZW-compressed TIFFs).

Usage:
  python verify_audit_numbers.py --data-dir upstream/2482/real-data \
      --sample-dir . [--check-uuid PHerc0125-x01259-y04039-z09564]

--data-dir holds manifest.csv and audit.csv; --sample-dir is the root under
which fetch_sample.py stored the audited paths (default: current directory).
The end-to-end spot check is skipped (not an error) when the surface has not
been downloaded locally.
"""
from __future__ import annotations

import argparse
import csv
import hashlib
import json
from pathlib import Path

import numpy as np
import tifffile

EXPECTED = {
    "masks": 84,
    "papyri": 28,
    "pixels": 3922496,
    "px_0": 317344,
    "px_255": 3605152,
}


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--data-dir", type=Path, default=Path("."),
                    help="directory holding manifest.csv and audit.csv")
    ap.add_argument("--sample-dir", type=Path, default=Path("."),
                    help="root under which the audited 'path' entries were downloaded")
    ap.add_argument("--check-uuid", default="PHerc0125-x01259-y04039-z09564")
    args = ap.parse_args()
    d = args.data_dir

    def rows(name):
        with open(d / name, newline="") as f:
            return list(csv.DictReader(f))

    failures = []
    man_list, aud_list = rows("manifest.csv"), rows("audit.csv")
    print(f"[counts] manifest.csv: {len(man_list)} data rows | audit.csv: {len(aud_list)} data rows")

    man = {r["uuid"]: r for r in man_list}
    aud = {}
    for r in aud_list:
        parts = r["path"].split("/")
        r["papyrus"] = parts[1]
        r["uuid"] = parts[-2]
        aud[r["uuid"]] = r
    common = set(man) & set(aud)
    print(f"[keys] common manifest/audit uuids: {len(common)} (manifest {len(man)}, audit {len(aud)})")

    s_vn = sum(int(r["valid_nodes"]) for r in man.values())
    s_fixed = sum(int(r["fixed_valid_nodes"]) for r in man.values())
    s_px = sum(int(r["pixels"]) for r in aud.values())
    s_0 = sum(int(r["px_0"]) for r in aud.values())
    s_255 = sum(int(r["px_255"]) for r in aud.values())
    print(f"[sums] valid_nodes={s_vn:,} | fixed_valid_nodes={s_fixed:,}")
    print(f"[sums] pixels={s_px:,} | px_0={s_0:,} | px_255={s_255:,} | px_0+px_255={s_0 + s_255:,}")

    m_vn_px = sum(1 for u in common if int(man[u]["valid_nodes"]) == int(aud[u]["pixels"]))
    m_fix_255 = sum(1 for u in common if int(man[u]["fixed_valid_nodes"]) == int(aud[u]["px_255"]))
    print(f"[matches] valid_nodes == pixels (grid size)        : {m_vn_px}/{len(common)}")
    print(f"[matches] fixed_valid_nodes == px_255 (mask valid) : {m_fix_255}/{len(common)}")
    print(f"[fractions] 0: {s_0 / s_px * 100:.2f} % | 255: {s_255 / s_px * 100:.2f} %")

    checks = [
        ("84 masks", len(man_list) == EXPECTED["masks"] and len(aud_list) == EXPECTED["masks"]),
        ("28 distinct papyri", len({r["papyrus"] for r in aud.values()}) == EXPECTED["papyri"]),
        (f"total pixels = {EXPECTED['pixels']:,}", s_px == EXPECTED["pixels"]),
        (f"zeros = {EXPECTED['px_0']:,}", s_0 == EXPECTED["px_0"]),
        (f"255s = {EXPECTED['px_255']:,}", s_255 == EXPECTED["px_255"]),
        ("sum(valid_nodes) == total pixels (independent control)", s_vn == EXPECTED["pixels"]),
        ("no intermediate value (px_0+px_255==pixels, every row)",
         all(int(r["px_0"]) + int(r["px_255"]) == int(r["pixels"]) for r in aud.values())),
    ]
    print("[published claims — INVENTORY.md / #21 control]")
    for label, ok in checks:
        print(f"  - {label}: {'OK' if ok else 'MISMATCH !'}")
        if not ok:
            failures.append(label)

    # End-to-end spot check on one downloaded surface (skipped if absent).
    uuid = args.check_uuid
    mrow, arow = man.get(uuid), aud.get(uuid)
    sample = (args.sample_dir / arow["path"]) if arow else None
    if mrow and arow and sample and sample.exists():
        meta_path = sample.parent / "meta.json"
        mask_bytes = sample.read_bytes()
        sha = hashlib.sha256(mask_bytes).hexdigest()
        print(f"[spot check] {uuid}")
        print(f"  size={len(mask_bytes):,} B | SHA256={sha[:16]}... | expected={mrow['mask_sha256'][:16]}... -> "
              f"{'MATCH' if sha == mrow['mask_sha256'] else 'MISMATCH'}")
        if sha != mrow["mask_sha256"]:
            failures.append("SHA256 mismatch on spot-check surface")
        arr = tifffile.imread(sample)
        u, c = np.unique(arr, return_counts=True)
        print(f"  shape={arr.shape} dtype={arr.dtype} values={dict(zip(u.tolist(), c.tolist()))}")
        if meta_path.exists():
            meta = json.loads(meta_path.read_text())
            gs = meta["grid_shape_rows_cols"]
            prod = gs[0] * gs[1]
            n255 = int((arr == 255).sum())
            ok_grid = prod == meta["valid_nodes"]
            ok_fix = n255 == meta["fixed"]["valid_nodes"]
            ok_audit = n255 == int(arow["px_255"])
            print(f"[meta.json] grid_shape_rows_cols={gs} -> product={prod:,} | valid_nodes={meta['valid_nodes']:,} "
                  f"| valid_fraction={meta['valid_fraction']} | fixed.valid_nodes={meta['fixed']['valid_nodes']:,}")
            print(f"[cross-check] grid == valid_nodes: {ok_grid} | mask(255) == fixed.valid_nodes: {ok_fix} | "
                  f"mask(255) == audit px_255: {ok_audit}")
            for label, ok in (("grid==valid_nodes", ok_grid),
                              ("mask(255)==fixed.valid_nodes", ok_fix),
                              ("mask(255)==px_255", ok_audit)):
                if not ok:
                    failures.append(f"{uuid}: {label}")
        else:
            print("  meta.json not found next to the mask: metadata cross-check skipped")
    else:
        print(f"[spot check] skipped: {uuid} not downloaded locally "
              "(pass --sample-dir pointing at the fetch_sample.py output to enable it)")

    if failures:
        print(f"RESULT: {len(failures)} deviation(s): {failures}")
        return 1
    print("RESULT: no deviation — every published figure reproduces.")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
