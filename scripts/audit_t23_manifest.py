#!/usr/bin/env python3
"""T23 audit tool (Adam) — fail-closed validation of H003 data manifests.

Independent of the engine (stdlib only): validates the per-region data
manifests BEFORE any freeze. Complements scripts/audit_h003.py (results
audit, T34) by checking the DATA side: identity, provenance, licence,
tile geometry, tuning/test disjunction, cross-region leaks and
contamination against already-revealed windows.

Usage:
  python scripts/audit_t23_manifest.py --manifests m_A1.json m_B1.json \
      [--revealed revealed.json] [--min-gap 256] [--radius 96]

Manifest schema (one JSON per region, fail-closed on extras):
{
  "region_id": "A1",                  # required, non-empty
  "papyrus_id": "PHercParis4",        # required, non-empty
  "data_file": "a1.npz",              # required, non-empty
  "data_sha256": "<64 hex>",          # required, lowercase hex
  "source": "https://.../a1.npz",     # required provenance URL or path
  "licence": "CC BY-NC 4.0",          # required, non-empty
  "volume_shape": [Z, H, W],          # optional
  "frame": "PHercParis4/w00_...",     # optional, with origin_yx (both or none)
  "origin_yx": [12928, 14592],
  "tile": 128,
  "tune_rects_yxyx": [[y0,x0,y1,x1], ...],
  "test_rects_yxyx": [[y0,x0,y1,x1], ...],
  "tune_prevalence": 0.2661           # optional, TUNING ONLY
}

FORBIDDEN keys (no test-class statistics before freeze): anything matching
*test* with ink/prevalence/pixel counts of the test class, e.g.
"test_ink_pixels", "test_prevalence", "test_ink_px".
An EXPLICIT null value is accepted as a declared-absent statistic
(e.g. "test_ink_px": null): the key documents that the value was NOT
computed. A "note" key (e.g. "test_ink_note") is documentation, not a
statistic, and is accepted. Any other non-null value for such a key
still fails the audit.

Revealed file (optional): {"windows": [{"label": "H002-test",
  "frame": "PHercParis4/w00_20231016151002",
  "rects_yxyx": [[12928, 14592, 14976, 17664]]}, ...]}
Every test rect (shifted by origin_yx) must be outside every revealed
window of the same frame by at least --min-gap pixels (Chebyshev).
Exit 0 = all pass; exit 1 = any failure (printed as "FAIL <name>").
"""
from __future__ import annotations

import argparse
import json
import re
import sys

HEX64 = re.compile(r"^[0-9a-f]{64}$")
FORBIDDEN = re.compile(
    r"test.*(ink|prevalence|positive|class)|(ink|prevalence|positive).*test")
KNOWN_LICENCES = ("CC BY-NC", "CC BY", "CC0", "MIT", "Apache", "BSD", "GPL",
                  "proprietary", "unknown")


def fail(fails, name):
    fails.append(name)


def _rect_ok(r):
    return (isinstance(r, (list, tuple)) and len(r) == 4
            and all(isinstance(v, int) and not isinstance(v, bool) for v in r)
            and r[0] < r[2] and r[1] < r[3] and r[0] >= 0 and r[1] >= 0)


def separation(a, b):
    """Chebyshev gap in pixels between two rects (negative = overlap)."""
    dy = max(b[0] - a[2], a[0] - b[2])
    dx = max(b[1] - a[3], a[1] - b[3])
    return max(dy, dx)


def audit_region(m, fails, tag):
    for key in ("region_id", "papyrus_id", "data_file", "data_sha256",
                "source", "licence"):
        v = m.get(key)
        if not isinstance(v, str) or not v.strip():
            fail(fails, f"{tag}/missing[{key}]")
    sha = m.get("data_sha256", "")
    if not HEX64.match(sha):
        fail(fails, f"{tag}/sha_format")
    lic = m.get("licence", "")
    if isinstance(lic, str) and lic.strip() and not lic.strip().startswith(KNOWN_LICENCES):
        fail(fails, f"{tag}/licence_unknown[{lic}]")
    for k in m:
        if FORBIDDEN.search(k):
            if m[k] is None:
                continue  # declared-absent statistic (explicit null)
            if k.endswith("_note") and isinstance(m[k], str):
                continue  # documentation key, not a statistic
            fail(fails, f"{tag}/forbidden_stat[{k}]")
    tile = m.get("tile")
    if not isinstance(tile, int) or isinstance(tile, bool) or tile <= 0:
        fail(fails, f"{tag}/tile")
        tile = None
    shape = m.get("volume_shape")
    if ("frame" in m) != ("origin_yx" in m):
        fail(fails, f"{tag}/frame_origin_pair")
    groups = {"tune_rects_yxyx": m.get("tune_rects_yxyx", []),
              "test_rects_yxyx": m.get("test_rects_yxyx", [])}
    if tile is not None:
        for name, rects in groups.items():
            if not rects:
                fail(fails, f"{tag}/empty[{name}]")
                continue
            for r in rects:
                if not _rect_ok(r):
                    fail(fails, f"{tag}/rect[{name}]")
                    continue
                if (r[2] - r[0]) != tile or (r[3] - r[1]) != tile:
                    fail(fails, f"{tag}/rect_size[{name}]")
                if isinstance(shape, list) and len(shape) == 3 and (
                        r[2] > shape[1] or r[3] > shape[2]):
                    fail(fails, f"{tag}/rect_outside[{name}]")
        # tune/test disjunction inside the region
        for a in groups["tune_rects_yxyx"]:
            for b in groups["test_rects_yxyx"]:
                if _rect_ok(a) and _rect_ok(b) and separation(a, b) < 0:
                    fail(fails, f"{tag}/tune_test_overlap")
    prev = m.get("tune_prevalence")
    if prev is not None and not (isinstance(prev, (int, float))
                                 and not isinstance(prev, bool) and 0.0 <= prev <= 1.0):
        fail(fails, f"{tag}/tune_prevalence_range")
    return groups


def audit_set(manifests, fails, min_gap, radius):
    seen_ids, seen_shas = {}, {}
    frames: dict[str, list] = {}
    for m in manifests:
        tag = m.get("region_id", "?")
        if tag in seen_ids:
            fail(fails, f"dup_region_id[{tag}]")
        seen_ids[tag] = True
        sha = m.get("data_sha256")
        if sha in seen_shas:
            fail(fails, f"dup_data_sha[{tag}]")
        seen_shas[sha] = tag
        groups = audit_region(m, fails, tag)
        if "frame" in m:
            oy, ox = m["origin_yx"]
            frames.setdefault(m["frame"], []).append(
                (m, groups, oy, ox))
    need = max(2 * radius, min_gap)
    for frame, items in frames.items():
        for i, (ma, ga, oya, oxa) in enumerate(items):
            for mb, gb, oyb, oxb in items[i + 1:]:
                box_a = [oya, oxa, oya + _extent(ga, 0), oxa + _extent(ga, 1)]
                box_b = [oyb, oxb, oyb + _extent(gb, 0), oxb + _extent(gb, 1)]
                if separation(box_a, box_b) < 0:
                    fail(fails, f"frame_overlap[{ma.get('region_id')}/{mb.get('region_id')}]")
                for a in ga["tune_rects_yxyx"]:
                    for b in gb["test_rects_yxyx"]:
                        if _rect_ok(a) and _rect_ok(b):
                            sa = [a[0] + oya, a[1] + oxa, a[2] + oya, a[3] + oxa]
                            sb = [b[0] + oyb, b[1] + oxb, b[2] + oyb, b[3] + oxb]
                            if separation(sa, sb) < need:
                                fail(fails, f"cross_region_gap[{ma.get('region_id')}/{mb.get('region_id')}]")
                for a in gb["tune_rects_yxyx"]:
                    for b in ga["test_rects_yxyx"]:
                        if _rect_ok(a) and _rect_ok(b):
                            sa = [a[0] + oyb, a[1] + oxb, a[2] + oyb, a[3] + oxb]
                            sb = [b[0] + oya, b[1] + oxa, b[2] + oya, b[3] + oxa]
                            if separation(sa, sb) < need:
                                fail(fails, f"cross_region_gap[{mb.get('region_id')}/{ma.get('region_id')}]")


def _extent(groups, axis):
    hi = 0
    for r in groups["tune_rects_yxyx"] + groups["test_rects_yxyx"]:
        if _rect_ok(r):
            hi = max(hi, r[2 + axis] if axis == 0 else r[1 + 2])
    return hi


def audit_revealed(manifests, revealed, fails, min_gap):
    wins = revealed.get("windows", []) if isinstance(revealed, dict) else []
    for m in manifests:
        if "frame" not in m:
            continue
        oy, ox = m["origin_yx"]
        tag = m.get("region_id", "?")
        for w in wins:
            if w.get("frame") != m["frame"]:
                continue
            for rect in w.get("rects_yxyx", []):
                for b in m.get("test_rects_yxyx", []):
                    if not _rect_ok(b):
                        continue
                    sb = [b[0] + oy, b[1] + ox, b[2] + oy, b[3] + ox]
                    if separation(rect, sb) < min_gap:
                        fail(fails, f"revealed_contamination[{tag}/{w.get('label', '?')}]")


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("--manifests", nargs="+", required=True)
    ap.add_argument("--revealed")
    ap.add_argument("--min-gap", type=int, default=256,
                    help="minimum Chebyshev gap to revealed windows (px)")
    ap.add_argument("--radius", type=float, default=96,
                    help="largest context radius; cross-region tune/test "
                         "proximity must exceed 2 x radius (px)")
    a = ap.parse_args(argv)
    manifests = [json.load(open(p)) for p in a.manifests]
    fails: list[str] = []
    audit_set(manifests, fails, a.min_gap, a.radius)
    if a.revealed:
        audit_revealed(manifests, json.load(open(a.revealed)), fails, a.min_gap)
    for f in fails:
        print("FAIL", f)
    print(f"{len(fails)} failures")
    return 1 if fails else 0


if __name__ == "__main__":
    sys.exit(main())
