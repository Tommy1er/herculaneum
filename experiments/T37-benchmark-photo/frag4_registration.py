#!/usr/bin/env python3
"""T37 - measure Frag4's photo registration, following frag4_registration_protocol.md.

Reads three private local files (raw.tif, align.psd, tex.tif) and the private pin file written
by frag4_alignment_provenance.py --private-npz. Writes aggregates only: no image, crop, window
position or per-window value, because the EduceLab licence forbids redistribution.

Usage: python experiments/T37-benchmark-photo/frag4_registration.py --private-dir DIR \
           --pins PINS.npz --out-json experiments/T37-benchmark-photo/results/frag4_registration.json
"""
from __future__ import annotations

import argparse
import json
import struct
import sys
from multiprocessing.pool import ThreadPool
from pathlib import Path

import numpy as np
from PIL import Image
from scipy import ndimage as nd
from scipy.fft import irfft2, rfft2

sys.path.insert(0, str(Path(__file__).resolve().parent))
from frag4_alignment_provenance import (  # noqa: E402
    NOMINAL_UM_PER_PX, PsdError, find_embedded_psb, git_state, outside_repo, read_psd, sha256_file)

DS = 4                      # native px per reduced px
HALF, STEP, RADIUS = 96, 96, 25   # reduced px: 768 px windows, 384 px step, +-100 px search
MIN_ANCHOR_PX, MIN_VALID = 543.0, 0.9
SCALES = (1.0, 1.5, 2.5, 4.0)
NULL_OFFSETS = ((0, 260), (0, -260), (260, 0), (-260, 0))
Image.MAX_IMAGE_PIXELS = None


# ---------------------------------------------------------------- PSD pixels
def unpack_row(b: bytes, width: int) -> bytes:
    """PackBits, as used by PSD channel compression 1."""
    out, i = bytearray(), 0
    while len(out) < width:
        n = b[i]
        i += 1
        if n < 128:
            out += b[i:i + n + 1]
            i += n + 1
        elif n > 128:
            out += bytes([b[i]]) * (257 - n)
            i += 1
    if len(out) != width:
        raise PsdError("PackBits row does not match the layer width")
    return bytes(out)


def layer_pixels(read, base: int, name: str) -> tuple[np.ndarray, int, int]:
    """Channel 0 of the named layer, with its top and left on the canvas."""
    big = struct.unpack(">H", read(base + 4, 2))[0] == 2
    n, u = (8, ">Q") if big else (4, ">I")
    p = base + 26
    for _ in range(2):
        p += 4 + struct.unpack(">I", read(p, 4))[0]
    p += 2 * n
    count = abs(struct.unpack(">h", read(p, 2))[0])
    p += 2
    records = []
    for _ in range(count):
        top, left, bottom, right, channels = struct.unpack(">iiiiH", read(p, 18))
        p += 18
        sizes = []
        for _ in range(channels):
            sizes.append((struct.unpack(">h", read(p, 2))[0], struct.unpack(u, read(p + 2, n))[0]))
            p += 2 + n
        extra = struct.unpack(">I", read(p + 12, 4))[0]
        x = read(p + 16, extra)
        p += 16 + extra
        q = 4 + struct.unpack(">I", x[:4])[0]
        q += 4 + struct.unpack(">I", x[q:q + 4])[0]
        records.append((x[q + 1:q + 1 + x[q]].decode("latin-1"), top, left, bottom - top, right - left, sizes))
    for layer, top, left, h, w, sizes in records:
        for channel, length in sizes:
            if layer == name and channel == 0:
                kind = struct.unpack(">H", read(p, 2))[0]
                if kind == 0:
                    return np.frombuffer(read(p + 2, h * w), "u1").reshape(h, w), top, left
                if kind != 1:
                    raise PsdError(f"unsupported channel compression {kind}")
                m = 4 if big else 2
                counts = np.frombuffer(read(p + 2, m * h), f">u{m}")
                q, rows = p + 2 + m * h, []
                for c in counts:
                    rows.append(unpack_row(read(q, int(c)), w))
                    q += int(c)
                return np.frombuffer(b"".join(rows), "u1").reshape(h, w), top, left
            p += length
    raise PsdError(f"layer {name!r} not found")


# ---------------------------------------------------------------- matching
def orientation(a: np.ndarray, s: float) -> np.ndarray:
    """Double-angle gradient orientation, contrast-sign invariant, without its local mean."""
    g = nd.gaussian_filter(a, s, order=(0, 1)) + 1j * nd.gaussian_filter(a, s, order=(1, 0))
    m = np.abs(g)
    q = g * g / (m + 1e-6) / np.sqrt(nd.gaussian_filter(m * m, 8 * s) + 1e-6)
    return q - (nd.gaussian_filter(q.real, 12 * s) + 1j * nd.gaussian_filter(q.imag, 12 * s))


def ncc(a: np.ndarray, b: np.ndarray) -> np.ndarray:
    """Normalised correlation of patch a at every position inside the larger patch b."""
    h, r = a.shape[0], b.shape[0] - a.shape[0]
    a = a - a.mean()
    c = irfft2(rfft2(b) * np.conj(rfft2(a, b.shape)), b.shape)[:r + 1, :r + 1]

    def box(q):
        s = np.pad(q.cumsum(0, dtype="f8").cumsum(1), ((1, 0), (1, 0)))
        return s[h:, h:] - s[:-h, h:] - s[h:, :-h] + s[:-h, :-h]
    var = box(b * b) - box(b) ** 2 / a.size
    return c / np.sqrt((a * a).sum() * np.maximum(var, 1e-6))


def subpixel(c: np.ndarray) -> tuple[float, float, float]:
    """Peak score and its (dx, dy) from the centre, refined by a parabola on each axis."""
    i, j = np.unravel_index(int(c.argmax()), c.shape)

    def refine(line, k):
        if not 0 < k < len(line) - 1:
            return float(k)
        l, m, r = line[k - 1:k + 2]
        d = l - 2 * m + r
        return k + (0.5 * (l - r) / d if d < 0 else 0.0)
    mid = c.shape[0] // 2
    return float(c[i, j]), refine(c[i], j) - mid, refine(c[:, j], i) - mid


_F: dict = {}               # feature stacks shared by the worker threads


def _score(job):
    photo, x, y, ox, oy, scales, radius = job
    total, h = 0.0, HALF
    for s in scales:
        for F, G in zip(_F[photo][s], _F["ct"][s]):
            total = total + ncc(F[y - h:y + h, x - h:x + h],
                                G[y + oy - h - radius:y + oy + h + radius, x + ox - h - radius:x + ox + h + radius])
    return subpixel(total / (2 * len(scales)))


def _stack(job):
    a, s = job
    q = orientation(a, s)
    return q.real.astype("f4"), q.imag.astype("f4")


def imposed(x, y, shape):
    """Known smooth displacement (reduced px) used as the positive control."""
    u, v = 2 * np.pi * np.asarray(x) / shape[1], 2 * np.pi * np.asarray(y) / shape[0]
    return 6 + 5 * np.sin(v), -5 + 5 * np.cos(u)


def windows(valid: np.ndarray, anchors: np.ndarray, radius: int) -> np.ndarray:
    cover, m = nd.uniform_filter(valid.astype("f4"), 2 * HALF), HALF + radius
    yy, xx = np.mgrid[m:valid.shape[0] - m:STEP, m:valid.shape[1] - m:STEP]
    xy = np.c_[xx.ravel(), yy.ravel()]
    d = np.hypot(xy[:, None, 0] - anchors[:, 0], xy[:, None, 1] - anchors[:, 1]).min(1) * DS
    return xy[(cover[xy[:, 1], xy[:, 0]] >= MIN_VALID) & (d >= MIN_ANCHOR_PX)]


def spread(px: np.ndarray) -> dict:
    q = np.percentile(px, [50, 90, 95, 100])
    return {k: round(float(v), 2) for k, v in zip(("median_px", "p90_px", "p95_px", "max_px"), q)} | {
        "median_nominal_um": round(float(q[0]) * NOMINAL_UM_PER_PX, 1),
        "p90_nominal_um": round(float(q[1]) * NOMINAL_UM_PER_PX, 1)}


def photo_to_ct(photo: np.ndarray, ct: np.ndarray, anchors: np.ndarray, workers: int) -> dict:
    """Step B. photo and ct are on the same reduced grid; anchors are reduced px."""
    valid = nd.binary_erosion(nd.binary_opening((photo < 205) & (nd.uniform_filter(ct, 9) > 20),
                                                iterations=2), iterations=6)
    ph, tx = np.minimum(photo, 205), np.where(ct > 5, ct, ct[valid].mean())
    yy, xx = np.mgrid[:ph.shape[0], :ph.shape[1]].astype("f4")
    dx, dy = imposed(xx, yy, ph.shape)
    moved = nd.map_coordinates(ph, [yy + dy, xx + dx], order=1, mode="nearest").astype("f4")
    xy, wide = windows(valid, anchors, RADIUS), windows(valid, anchors, 2 * RADIUS)
    cover = nd.uniform_filter(valid.astype("f4"), 2 * HALF)
    m = HALF + RADIUS
    null = [(x, y, ox, oy) for x, y in xy for ox, oy in NULL_OFFSETS
            if m <= y + oy < ph.shape[0] - m and m <= x + ox < ph.shape[1] - m
            and cover[y + oy, x + ox] >= MIN_VALID]
    with ThreadPool(workers) as pool:
        stacks = pool.map(_stack, [(a, s) for a in (ph, moved, tx) for s in SCALES], chunksize=1)
    for i, key in enumerate(("photo", "moved", "ct")):
        _F[key] = dict(zip(SCALES, stacks[4 * i:4 * i + 4]))
    jobs = {"main": [("photo", x, y, 0, 0, SCALES, RADIUS) for x, y in xy],
            "null": [("photo", x, y, ox, oy, SCALES, RADIUS) for x, y, ox, oy in null],
            "moved": [("moved", x, y, 0, 0, SCALES, RADIUS) for x, y in xy],
            "fine": [("photo", x, y, 0, 0, SCALES[:2], RADIUS) for x, y in xy],
            "coarse": [("photo", x, y, 0, 0, SCALES[2:], RADIUS) for x, y in xy],
            "wide": [("photo", x, y, 0, 0, SCALES, 2 * RADIUS) for x, y in wide]}
    with ThreadPool(workers) as pool:
        r = {k: np.array(pool.map(_score, v, chunksize=8)) for k, v in jobs.items()}
    _F.clear()
    threshold = float(np.percentile(r["null"][::2, 0], 99))
    ok = r["main"][:, 0] > threshold
    d = r["main"][:, 1:] * DS
    # moved(x) = photo(x + u): a photo feature at p appears at p - u, so the offset to the CT grows by u.
    want = np.c_[imposed(xy[:, 0], xy[:, 1], ph.shape)] * DS
    both = ok & (r["moved"][:, 0] > threshold)
    err = np.hypot(*(r["moved"][:, 1:] * DS - d - want)[both].T)
    split = np.hypot(*((r["fine"] - r["coarse"])[ok, 1:] * DS).T)
    w = r["wide"][r["wide"][:, 0] > threshold, 1:] * DS
    rate = float(ok.mean()) if len(ok) else 0.0
    measurable = bool(rate >= 0.5 and both.any() and np.median(err) <= 8)
    return {
        "windows": int(len(xy)), "accepted": int(ok.sum()), "accepted_fraction": round(rate, 3),
        "score_threshold": round(threshold, 4), "score_median": round(float(np.median(r["main"][:, 0])), 4),
        "null_pairs": len(null), "null_score_median": round(float(np.median(r["null"][:, 0])), 4),
        "heldout_false_acceptance": round(float((r["null"][1::2, 0] > threshold).mean()), 4),
        "null_displacement": spread(np.hypot(*(r["null"][:, 1:] * DS).T)),
        "displacement": spread(np.hypot(*d[ok].T)) if ok.any() else None,
        "median_vector_px": np.median(d[ok], 0).round(2).tolist() if ok.any() else None,
        "accepted_within_px": {str(t): round(float((np.hypot(*d[ok].T) <= t).mean()), 3) for t in (10, 20, 40)},
        "positive_control": {"windows": int(both.sum()), "error": spread(err) if both.any() else None},
        "scale_split_disagreement": spread(split) if ok.any() else None,
        "wide_search": {"windows": len(wide), "accepted": len(w), "displacement": spread(np.hypot(*w.T)) if len(w) else None},
        "measurable": measurable}


# ---------------------------------------------------------------- step A
def fit(model: str, src: np.ndarray, dst: np.ndarray, centre, scale: float):
    """Least-squares map src -> dst; returns a callable. Coordinates are centred for conditioning."""
    def basis(p):
        x, y = ((p - centre) / scale).T
        o = np.ones_like(x)
        return {"affine": [o, x, y], "quadratic": [o, x, y, x * x, x * y, y * y],
                "cubic": [o, x, y, x * x, x * y, y * y, x**3, x * x * y, x * y * y, y**3]}[model]
    if model == "similarity":
        def rows(p):
            x, y = ((p - centre) / scale).T
            o, z = np.ones_like(x), np.zeros_like(x)
            return np.r_[np.c_[x, -y, o, z], np.c_[y, x, z, o]]
        k = np.linalg.lstsq(rows(src), dst.T.ravel(), rcond=None)[0]
        return (lambda p: (rows(p) @ k).reshape(2, -1).T), k / scale
    k = np.linalg.lstsq(np.c_[tuple(basis(src))], dst, rcond=None)[0]
    return (lambda p: np.c_[tuple(basis(p))] @ k), k


def largest_dark(a: np.ndarray, inner: tuple[slice, slice]) -> tuple[np.ndarray, float]:
    lab, _ = nd.label(nd.binary_opening(a[inner] < 200, iterations=3))
    one = lab == np.bincount(lab.ravel())[1:].argmax() + 1
    cy, cx = nd.center_of_mass(one)
    return np.array([cx + (inner[1].start or 0), cy + (inner[0].start or 0)]), float(one.sum())


def raw_to_embedded(raw: np.ndarray, emb: np.ndarray, k: int = 6, half: int = 32, radius: int = 10) -> dict:
    """Step A. Same photo before and after an unrecorded crop, turn and enlargement."""
    raw, small = raw.astype("f4"), nd.gaussian_filter(emb.astype("f4"), k / 2)[k // 2::k, k // 2::k]
    grid = np.mgrid[:small.shape[0], :small.shape[1]]
    pts = np.c_[grid[1].ravel(), grid[0].ravel()] * float(k) + k // 2
    soft, w = nd.gaussian_filter(raw, 0.7), raw.shape[1]
    c_raw, a_raw = largest_dark(raw, (slice(0, None), slice(w // 4, 3 * w // 4)))
    c_emb, a_emb = largest_dark(small, (slice(0, None), slice(0, None)))
    c_emb, s = c_emb * k + k // 2, np.sqrt(a_raw / (a_emb * k * k))

    def sample(xy):
        return nd.map_coordinates(soft, [xy[:, 1], xy[:, 0]], order=1, mode="nearest").reshape(small.shape)

    def rotated(t):
        c, z = s * np.cos(t), s * np.sin(t)
        return lambda p: (p - c_emb) @ np.array([[c, z], [-z, c]]) + c_raw
    trials = [rotated(t) for t in np.radians(np.arange(0, 360, 3))]
    sub = pts.reshape(*small.shape, 2)[::4, ::4].reshape(-1, 2)
    target = small[::4, ::4].ravel()
    move = max(trials, key=lambda f: np.corrcoef(
        target, nd.map_coordinates(soft, f(sub)[:, ::-1].T, order=1, mode="nearest"))[0, 1])
    hp = lambda q: q - nd.gaussian_filter(q, 8)     # noqa: E731
    A, dark, m = hp(small), nd.uniform_filter((small < 200).astype("f4"), 2 * half), half + radius
    yy, xx = np.mgrid[m:small.shape[0] - m:half, m:small.shape[1] - m:half]
    keep = dark[yy, xx] >= 0.95
    at = np.c_[xx[keep], yy[keep]]
    src = at * float(k) + k // 2
    centre, scale = src.mean(0), float(np.ptp(src, axis=0).max() / 2)
    for _ in range(4):
        B = hp(sample(move(pts)))
        got = np.array([subpixel(ncc(A[y - half:y + half, x - half:x + half], B[y - m:y + m, x - m:x + m]))
                        for x, y in at])
        good = (got[:, 0] > 0.6) & (np.abs(got[:, 1:]).max(1) < radius - 1)
        dst = move(src + got[:, 1:] * k)
        move, sim = fit("similarity", src[good], dst[good], centre, scale)
    px = 1 / float(np.hypot(sim[0], sim[1]))
    out = {"blocks": int(len(at)), "used": int(good.sum()), "block_ncc_median": round(float(np.median(got[good, 0])), 3),
           "enlargement": round(px, 3), "rotation_deg": round(float(np.degrees(np.arctan2(sim[1], sim[0]))), 3),
           "embedded_px_per_raw_px_um": round(px * NOMINAL_UM_PER_PX, 2), "residual_after": {}}
    fold = (np.arange(good.sum()) % 5)
    for model in ("similarity", "affine", "quadratic", "cubic"):
        p, q, e = src[good], dst[good], np.empty(int(good.sum()))
        for f in range(5):                                   # five-fold: fit elsewhere, check here
            t = fold == f
            e[t] = np.hypot(*(fit(model, p[~t], q[~t], centre, scale)[0](p[t]) - q[t]).T) * px
        out["residual_after"][model] = spread(e)
    return out


def main() -> None:
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("--private-dir", type=Path, required=True)
    ap.add_argument("--pins", type=Path, required=True)
    ap.add_argument("--out-json", type=Path, required=True)
    ap.add_argument("--workers", type=int, default=3)
    args = ap.parse_args()
    folder = outside_repo(args.private_dir)
    state = git_state()
    files = {n: folder / n for n in ("raw.tif", "align.psd", "tex.tif")}
    data = np.memmap(files["align.psd"], dtype="u1", mode="r")

    def read(start, length):
        return data[start:start + length].tobytes()
    base, _ = find_embedded_psb(read, read_psd(read))
    embedded, _, _ = layer_pixels(read, base, "photo")
    warped, top, left = layer_pixels(read, 0, "photo")
    ct = np.array(Image.open(files["tex.tif"])).astype("f4") / 257
    canvas = np.full(ct.shape, 255, "f4")
    y0, x0 = max(top, 0), max(left, 0)
    y1, x1 = min(top + warped.shape[0], ct.shape[0]), min(left + warped.shape[1], ct.shape[1])
    canvas[y0:y1, x0:x1] = warped[y0 - top:y1 - top, x0 - left:x1 - left]
    small = [nd.uniform_filter(a, DS)[DS // 2::DS, DS // 2::DS] for a in (canvas, ct)]
    pins = np.load(args.pins)["pin_target"] / DS
    result = {"task": "T37 Frag4 registration", **state,
              "script_sha256": sha256_file(Path(__file__)),
              "protocol_sha256": sha256_file(Path(__file__).with_name("frag4_registration_protocol.md")),
              "inputs_sha256": {n: sha256_file(p) for n, p in files.items()},
              "nominal_um_per_px": NOMINAL_UM_PER_PX,
              "raw_to_embedded": raw_to_embedded(np.array(Image.open(files["raw.tif"]).convert("L")), embedded),
              "photo_to_ct": photo_to_ct(small[0], small[1], pins, args.workers)}
    args.out_json.write_text(json.dumps(result, indent=1, ensure_ascii=False) + "\n")
    print(json.dumps(result, indent=1))


if __name__ == "__main__":
    main()
