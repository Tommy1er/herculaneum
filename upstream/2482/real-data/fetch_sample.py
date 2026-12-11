#!/usr/bin/env python3
"""Re-download the sampled ATLAS masks and verify SHA256 (HERCULANUM #21, P2).

Reads manifest.csv next to this script and fetches each sampled mask.tif
from dl.ash2txt.org into sample-masks/<PAPYRUS>/<uuid>/mask.tif, verifying
the SHA256 recorded at sampling time (2026-12-09). No raw data is stored in
the repository: run this to rebuild the sample locally, then audit it:

  python fetch_sample.py
  python audit_mask.py --data-root sample-masks --out audit.json

Requires: nothing beyond the standard library for the fetch itself;
audit_mask.py needs numpy, tifffile and imagecodecs (LZW masks).
"""

from __future__ import annotations

import argparse
import csv
import hashlib
import sys
import time
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
from urllib import request

HERE = Path(__file__).resolve().parent
UA = "herculaneum-inventory/1.0 (HERCULANUM issue #21 sample fetch)"
BASE = "https://dl.ash2txt.org"
DATASET = "/datasets/surfaces/ATLAS-15k_surfaces_cleaned"


def fetch(url: str, tries: int = 3) -> bytes:
    last: Exception | None = None
    for i in range(tries):
        try:
            req = request.Request(url, headers={"User-Agent": UA})
            with request.urlopen(req, timeout=90) as resp:
                return resp.read()
        except Exception as exc:  # noqa: BLE001
            last = exc
            time.sleep(1.5 * (i + 1))
    raise RuntimeError(f"fetch failed after {tries} tries: {url}: {last}")


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--manifest", type=Path, default=HERE / "manifest.csv")
    parser.add_argument("--out-dir", type=Path, default=HERE / "sample-masks")
    parser.add_argument("--jobs", type=int, default=8)
    args = parser.parse_args()

    with args.manifest.open(newline="") as fh:
        entries = list(csv.DictReader(fh))
    print(f"manifest: {len(entries)} sampled masks ({args.manifest})")

    def grab(entry: dict) -> str:
        papyri, acq, uuid = entry["papyri"], entry["acquisition"], entry["uuid"]
        url = f"{BASE}{DATASET}/{papyri}/{acq}/{uuid}/mask.tif"
        dest: Path = args.out_dir / papyri / uuid / "mask.tif"
        rel = f"sample-masks/{papyri}/{uuid}/mask.tif"
        data = fetch(url)
        digest = hashlib.sha256(data).hexdigest()
        if digest != entry["mask_sha256"]:
            return f"MISMATCH {rel} (got {digest}, expected {entry['mask_sha256']})"
        dest.parent.mkdir(parents=True, exist_ok=True)
        dest.write_bytes(data)
        return f"ok {rel} ({len(data)} B)"

    results: list[str] = []
    with ThreadPoolExecutor(max_workers=max(1, args.jobs)) as ex:
        for res in ex.map(grab, entries):
            results.append(res)
            print(res, flush=True)

    bad = [r for r in results if not r.startswith("ok ")]
    print(f"\nfetched: {len(results) - len(bad)}/{len(results)} verified against manifest SHA256")
    if bad:
        print("FAILURES:")
        for r in bad:
            print(" ", r)
        return 1
    print("sample ready:", args.out_dir)
    return 0


if __name__ == "__main__":
    sys.exit(main())
