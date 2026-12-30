#!/usr/bin/env python3
"""T37 - exploratory follow-up to frag4_registration.py.

Does the offset depend on fibre scale? Do the accepted windows differ from the refused ones?
Does the result hold on windows that do not overlap?
Written after seeing the protocol's result, so it only qualifies it. Aggregates only.
Usage: same --private-dir, --pins and --out-json as frag4_registration.py.
"""
from __future__ import annotations

import argparse
import json
from multiprocessing.pool import ThreadPool
from pathlib import Path

import numpy as np
from PIL import Image
from scipy import ndimage as nd

import frag4_registration as fr


def compare(values: np.ndarray, ok: np.ndarray) -> dict:
    """Medians of both groups, and the chance that an accepted window exceeds a refused one."""
    a, b = values[ok], values[~ok]
    higher = (a[:, None] > b).mean() + 0.5 * (a[:, None] == b).mean()
    return {"accepted_median": round(float(np.median(a)), 3), "refused_median": round(float(np.median(b)), 3),
            "prob_accepted_higher": round(float(higher), 3)}


def disjoint_subsets(xy: np.ndarray, ok: np.ndarray, px: np.ndarray) -> list[dict]:
    """Every other row and column: windows in a subset share no pixel."""
    col, row = (((xy - xy.min(0)) // fr.STEP) % 2).T
    out = []
    for r, c in ((0, 0), (0, 1), (1, 0), (1, 1)):
        q = (row == r) & (col == c)
        out.append({"windows": int(q.sum()), "accepted": int((q & ok).sum()),
                    "displacement": fr.spread(px[q & ok]) if (q & ok).any() else None})
    return out


def main() -> None:
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("--private-dir", type=Path, required=True)
    ap.add_argument("--pins", type=Path, required=True)
    ap.add_argument("--out-json", type=Path, required=True)
    args = ap.parse_args()
    folder, state = fr.outside_repo(args.private_dir), fr.git_state()
    data = np.memmap(folder / "align.psd", dtype="u1", mode="r")
    warped, top, left = fr.layer_pixels(lambda a, n: data[a:a + n].tobytes(), 0, "photo")
    ct = np.array(Image.open(folder / "tex.tif")).astype("f4") / 257
    canvas = np.full(ct.shape, 255, "f4")
    y0, x0 = max(top, 0), max(left, 0)
    y1, x1 = min(top + warped.shape[0], ct.shape[0]), min(left + warped.shape[1], ct.shape[1])
    canvas[y0:y1, x0:x1] = warped[y0 - top:y1 - top, x0 - left:x1 - left]
    photo, ct = (nd.uniform_filter(a, fr.DS)[fr.DS // 2::fr.DS, fr.DS // 2::fr.DS] for a in (canvas, ct))
    valid = nd.binary_erosion(nd.binary_opening((photo < 205) & (nd.uniform_filter(ct, 9) > 20),
                                                iterations=2), iterations=6)
    ph, tx = np.minimum(photo, 205), np.where(ct > 5, ct, ct[valid].mean())
    xy = fr.windows(valid, np.load(args.pins)["pin_target"] / fr.DS, fr.RADIUS)
    m = fr.HALF + fr.RADIUS
    cover = nd.uniform_filter(valid.astype("f4"), 2 * fr.HALF)
    null = [(x, y, ox, oy) for x, y in xy for ox, oy in fr.NULL_OFFSETS
            if m <= y + oy < ph.shape[0] - m and m <= x + ox < ph.shape[1] - m
            and cover[y + oy, x + ox] >= fr.MIN_VALID]
    for key, a in (("photo", ph), ("ct", tx)):
        fr._F[key] = {s: fr._stack((a, s)) for s in fr.SCALES}
    def texture(a):              # rms of detail finer than about 64 native px, averaged over the window
        a = np.where(valid, a, a[valid].mean())
        power = nd.uniform_filter((a - nd.gaussian_filter(a, 16)) ** 2, 2 * fr.HALF)
        return np.sqrt(np.maximum(power, 0))
    pins = np.load(args.pins)["pin_target"] / fr.DS
    at = xy[:, 1], xy[:, 0]
    features = {"photo_texture_rms": texture(ph)[at], "ct_texture_rms": texture(tx)[at], "papyrus_cover": cover[at],
                "nearest_anchor_px": np.hypot(xy[:, None, 0] - pins[:, 0], xy[:, None, 1] - pins[:, 1]).min(1) * fr.DS}
    rows, selection, subsets = [], None, None
    with ThreadPool(3) as pool:
        for scales in (fr.SCALES, *((s,) for s in fr.SCALES)):
            r = np.array(pool.map(fr._score, [("photo", x, y, 0, 0, scales, fr.RADIUS) for x, y in xy], 8))
            n = np.array(pool.map(fr._score, [("photo", *q, scales, fr.RADIUS) for q in null], 8))
            ok = r[:, 0] > np.percentile(n[::2, 0], 99)
            d = r[:, 1:] * fr.DS
            mid = np.median(d[ok], 0)
            if scales == fr.SCALES:
                selection = {k: compare(v, ok) for k, v in features.items()}
                subsets = disjoint_subsets(xy, ok, np.hypot(*d.T))
            rows.append({"scale_native_px": [s * fr.DS for s in scales], "accepted": int(ok.sum()),
                         "median_vector_px": mid.round(2).tolist(),
                         "after_removing_median_vector": fr.spread(np.hypot(*(d[ok] - mid).T))})
    args.out_json.write_text(json.dumps({"task": "T37 Frag4 registration, exploratory", **state,
                                         "script_sha256": fr.sha256_file(Path(__file__)),
                                         "windows": len(xy), "by_scale": rows, "accepted_vs_refused": selection,
                                         "disjoint_subsets": subsets}, indent=1) + "\n")
    print(json.dumps([selection, subsets], indent=1))


if __name__ == "__main__":
    main()
