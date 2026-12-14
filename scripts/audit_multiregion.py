#!/usr/bin/env python3
"""Independent multi-region auditor for H003 runs (T34 — AURA + GLM).

Recomputes a frozen multi-region experiment from the raw npz windows and the
published JSON artifacts, WITHOUT importing ``herculaneum``: the tile logic,
the score methods, the metrics, the aggregation and the stratified bootstrap
are reimplemented below, each citing the engine source it mirrors, so that a
bug shared with the engine cannot hide the engine's own bug.

Checks, all against frozen.json / scores.json / uncertainty.json:
  1. schema basics (engine tag, experiment, weighting, known methods, layers);
  2. the frozen digest recomputed from frozen.json equals the digest recorded
     in scores.json and uncertainty.json (one freeze binds all artifacts);
  3. per region: data file SHA-256, npz layout, tiles recomputed from the
     frozen split and compared to the frozen rects, tuning supervision/ink
     pixel counts, geometry gap guards;
  4. per region and per method (including the all_no_ink / all_ink trivial
     baselines): test counts, per-tile counts, internal identity between the
     two, prevalence;
  5. pooled scores and AP, by-papyrus scores, aggregated F0.5 under the frozen
     weighting, totals;
  6. uncertainty: plan echoed, every analysis row (delta, CI, block counts,
     readings) reproduced with the same seed and the same RNG consumption.

Usage:
    python scripts/audit_multiregion.py --frozen FROZEN.json --scores SCORES.json \
        [--uncertainty UNCERTAINTY.json] --data-dir DIR [--report REPORT.json]

Exit code 0 = every check passed, 1 = at least one failure. Validated against
the engine on synthetic runs only (tests/test_audit_multiregion.py, mutation
tests included); it must not be pointed at reserved data before the T30
authorization.
"""
from __future__ import annotations

import argparse
import hashlib
import json
import sys
from pathlib import Path

import numpy as np
from scipy.ndimage import gaussian_filter

# engine constants mirrored (src/herculaneum/engine.py:76-77, multiregion.py:91-92, engine.py:296)
C1_TRUNCATE = 3.0
SCIPY_TRUNCATE = 4.0
WEIGHTINGS = ("pooled", "region", "papyrus")
COUNT_COLUMNS = ("tp", "fp", "fn", "tn")
MIN_BLOCKS_WARNING = 20
AUDIT_VERSION = "t34-adam-1.1"


# --------------------------------------------------------------- basics ---

def file_sha256(path) -> str:
    """engine.file_sha256 (engine.py:95)."""
    h = hashlib.sha256()
    with open(path, "rb") as f:
        for block in iter(lambda: f.read(1 << 20), b""):
            h.update(block)
    return h.hexdigest()


def frozen_digest(frozen: dict) -> str:
    """engine.frozen_digest (engine.py:267): SHA-256 of the canonical JSON."""
    blob = json.dumps(frozen, sort_keys=True, separators=(",", ":"), ensure_ascii=True)
    return hashlib.sha256(blob.encode("ascii")).hexdigest()


def as_binary(array, name):
    """metrics.as_binary (metrics.py:19)."""
    a = np.asarray(array)
    if a.dtype == bool:
        return a
    if not (np.issubdtype(a.dtype, np.integer) or np.issubdtype(a.dtype, np.floating)):
        raise TypeError(f"{name}: expected a bool or numeric array, got dtype {a.dtype}")
    bad = (a != 0) & (a != 1)
    if bad.any():
        examples = np.unique(a[bad])[:5].tolist()
        raise ValueError(f"{name}: values must be 0/1 or bool, found {examples}")
    return a.astype(bool)


def load_window(path, expected_sha256=None):
    """engine.load_npz (engine.py:103) without importing the package."""
    sha = file_sha256(path)
    if expected_sha256 is not None and sha != expected_sha256:
        raise ValueError(f"{Path(path).name}: SHA-256 {sha} differs from the expected {expected_sha256}")
    with np.load(path) as d:
        volume = d["volume"]
        ink = as_binary(d["ink"], "ink")
        sup = as_binary(d["supervision"], "supervision")
    if volume.dtype != np.uint8 or volume.ndim != 3:
        raise ValueError(f"volume: expected uint8 (Z, H, W), got {volume.dtype} {volume.shape}")
    if ink.shape != volume.shape[1:] or sup.shape != ink.shape:
        raise ValueError("ink/supervision must have the (H, W) shape of the volume layers")
    return volume, ink, sup, sha


# ---------------------------------------------------------------- tiles ---

def grid_tiles(shape, tile):
    """tiles.grid_tiles (tiles.py:27)."""
    h, w = shape
    if tile <= 0:
        raise ValueError("tile must be positive")
    return [(y, y + tile, x, x + tile)
            for y in range(0, h - tile + 1, tile)
            for x in range(0, w - tile + 1, tile)]


def spatial_split(shape, tile, test_fraction=0.25, axis=1, *, gap):
    """tiles.spatial_split (tiles.py:39)."""
    if not 0 < test_fraction < 1:
        raise ValueError("test_fraction must be in (0, 1)")
    if axis not in (0, 1):
        raise ValueError("axis must be 0 (rows) or 1 (columns)")
    if gap < 0:
        raise ValueError("gap must be >= 0")
    length = shape[axis]
    boundary = int(round(length * (1 - test_fraction)))
    tune, test = [], []
    for t in grid_tiles(shape, tile):
        y0, y1, x0, x1 = t
        lo, hi = (y0, y1) if axis == 0 else (x0, x1)
        if hi <= boundary - gap:
            tune.append(t)
        elif lo >= boundary + gap:
            test.append(t)
    return tune, test


def separation(a, b):
    """multiregion._separation (multiregion.py:201): Chebyshev gap, negative = overlap."""
    dy = max(b[0] - a[1], a[0] - b[1])
    dx = max(b[2] - a[3], a[2] - b[3])
    return max(dy, dx)


def explicit_tiles(rects_list, tile, shape, name):
    """multiregion._explicit_tiles (multiregion.py:166)."""
    tiles = []
    for r in rects_list:
        y0, x0, y1, x1 = (int(v) for v in r)
        if y1 - y0 != tile or x1 - x0 != tile:
            raise ValueError(f"{name}: rect {r} is not a {tile} x {tile} tile")
        if y0 < 0 or x0 < 0 or y1 > shape[0] or x1 > shape[1]:
            raise ValueError(f"{name}: rect {r} lies outside the window {tuple(shape)}")
        tiles.append((y0, y1, x0, x1))
    return tiles


def tiles_mask(shape, tiles):
    """tiles.tiles_mask (tiles.py:79)."""
    mask = np.zeros(shape, dtype=bool)
    for y0, y1, x0, x1 in tiles:
        mask[y0:y1, x0:x1] = True
    return mask


def rects(tiles):
    return [[y0, x0, y1, x1] for y0, y1, x0, x1 in tiles]


def region_tiles(spec, shape):
    """multiregion.region_tiles (multiregion.py:178) from a frozen region dict."""
    split = spec["split"]
    if "tune_rects_yxyx" in split or "test_rects_yxyx" in split:
        tile = int(split["tile"])
        tune = explicit_tiles(split.get("tune_rects_yxyx", []), tile, shape, f"{spec['region_id']} tune")
        test = explicit_tiles(split.get("test_rects_yxyx", []), tile, shape, f"{spec['region_id']} test")
        all_t = tune + test
        for i, a in enumerate(all_t):
            for b in all_t[i + 1:]:
                if separation(a, b) < 0:
                    raise ValueError(f"{spec['region_id']}: tiles {a} and {b} overlap")
        if not tune and not test:
            raise ValueError(f"{spec['region_id']}: no tuning and no test tile")
        return tune, test
    tune, test = spatial_split(shape, split["tile"], test_fraction=split["test_fraction"],
                               axis=split["axis"], gap=split["gap"])
    if not tune or not test:
        raise ValueError(f"{spec['region_id']}: split gives empty tuning or test tiles")
    return tune, test


# --------------------------------------------------------------- methods ---

def layer_mean01(volume, layers):
    """engine.layer_mean01 (engine.py:207)."""
    z0, z1 = layers
    if not 0 <= z0 < z1 <= volume.shape[0]:
        raise ValueError(f"layers {layers} outside the volume (Z = {volume.shape[0]})")
    return volume[z0:z1].mean(axis=0, dtype=np.float64) / 255.0


def _polarized(img, polarity):
    """engine._polarized (engine.py:133)."""
    if polarity not in (1, -1):
        raise ValueError("polarity must be 1 or -1")
    return img if polarity == -1 else 1.0 - img


def m_b1(img, polarity=1):
    """engine._b1 (engine.py:125)."""
    return polarity * img


def m_c1(img, sigma, polarity=1):
    """engine._c1 (engine.py:129)."""
    return polarity * (img - gaussian_filter(img, sigma, truncate=C1_TRUNCATE))


def m_glm_background(img, sigma_background=6.0, ink_scale=0.12, polarity=-1):
    """engine._glm_background (engine.py:143) + baselines.background_subtraction (baselines.py:42)."""
    x = _polarized(img, polarity)
    background = gaussian_filter(x, sigma=sigma_background, mode="reflect")
    return np.clip((background - x) / ink_scale, 0.0, 1.0)


def m_glm_texture(img, sigma=2.0, scale=0.10):
    """engine._glm_texture (engine.py:147) + baselines.texture_energy (baselines.py:63)."""
    m = gaussian_filter(img, sigma=sigma, mode="reflect")
    m2 = gaussian_filter(img * img, sigma=sigma, mode="reflect")
    std = np.sqrt(np.clip(m2 - m * m, 0.0, None))
    return np.clip(std / scale, 0.0, 1.0)


def m_glm_combination(img, sigma_background=6.0, ink_scale=0.12, sigma=2.0, scale=0.10, polarity=-1):
    """engine._glm_combination (engine.py:151); mean of two maps in both branches."""
    bg = m_glm_background(img, sigma_background, ink_scale, polarity)
    return (bg + m_glm_texture(img, sigma, scale)) / 2.0


def m_glm_norm_contrast(img, sigma_background=6.0, sigma_noise=2.0, z_scale=8.0, std_floor=1e-4, polarity=-1):
    """engine._glm_norm_contrast (engine.py:162) + baselines.normalized_contrast (baselines.py:83)."""
    x = _polarized(img, polarity)
    background = gaussian_filter(x, sigma=sigma_background, mode="reflect")
    m = gaussian_filter(x, sigma=sigma_noise, mode="reflect")
    m2 = gaussian_filter(x * x, sigma=sigma_noise, mode="reflect")
    std = np.sqrt(np.clip(m2 - m * m, 0.0, None))
    z = (background - x) / np.maximum(std, std_floor)
    return np.clip(z / z_scale, 0.0, 1.0)


def m_rank(img, size=9, polarity=1):
    """rank_method.rank_score (rank_method.py:52) + local_midrank (rank_method.py:26)."""
    img = np.asarray(img, dtype=np.float64)
    if not isinstance(size, (int, np.integer)) or size < 3 or size % 2 == 0:
        raise ValueError("size must be an odd integer >= 3")
    if polarity not in (1, -1):
        raise ValueError("polarity must be 1 or -1")
    r = (size - 1) // 2
    H, W = img.shape
    pad = np.pad(img, r, mode="reflect")
    less = np.zeros((H, W), dtype=np.float64)
    equal = np.zeros((H, W), dtype=np.float64)
    for dy in range(size):
        for dx in range(size):
            if dy == r and dx == r:
                continue
            nb = pad[dy:dy + H, dx:dx + W]
            less += (nb < img)
            equal += (nb == img)
    mid = (less + 0.5 * equal) / (size * size - 1)
    return mid if polarity == 1 else 1.0 - mid


METHODS = {
    "B1": m_b1,
    "C1": m_c1,
    "glm_background": m_glm_background,
    "glm_texture": m_glm_texture,
    "glm_combination": m_glm_combination,
    "glm_norm_contrast": m_glm_norm_contrast,
    "rank": m_rank,
}


def context_radius(candidate: dict) -> float:
    """Radius lambdas of engine.METHODS (engine.py:169-182)."""
    p = candidate.get("params", {})
    m = candidate["method"]
    if m == "B1":
        return 0.0
    if m == "C1":
        return C1_TRUNCATE * p["sigma"]
    if m == "glm_background":
        return SCIPY_TRUNCATE * p.get("sigma_background", 6.0)
    if m == "glm_texture":
        return SCIPY_TRUNCATE * p.get("sigma", 2.0)
    if m == "glm_combination":
        return SCIPY_TRUNCATE * max(p.get("sigma_background", 6.0), p.get("sigma", 2.0))
    if m == "glm_norm_contrast":
        return SCIPY_TRUNCATE * max(p.get("sigma_background", 6.0), p.get("sigma_noise", 2.0))
    if m == "rank":
        return (p.get("size", 9) - 1) / 2.0
    raise KeyError(m)


# --------------------------------------------------------------- metrics ---

def safe_div(num, den):
    """metrics._safe_div (metrics.py:8)."""
    return float(num / den) if den else 0.0


def fbeta(precision, recall, beta):
    """metrics.fbeta (metrics.py:12)."""
    b2 = beta * beta
    return safe_div((1 + b2) * precision * recall, b2 * precision + recall)


def fbeta_pr(tp, fp, fn):
    """multiregion._fbeta_pr (multiregion.py:276)."""
    p = tp / (tp + fp) if tp + fp else 0.0
    r = tp / (tp + fn) if tp + fn else 0.0
    return 1.25 * p * r / (0.25 * p + r) if (0.25 * p + r) else 0.0


def binary_scores(pred, target, valid=None):
    """metrics.binary_scores (metrics.py:42)."""
    pred = as_binary(pred, "pred")
    target = as_binary(target, "target")
    if pred.shape != target.shape:
        raise ValueError(f"shape mismatch: pred {pred.shape} vs target {target.shape}")
    if valid is None:
        valid = np.ones(pred.shape, dtype=bool)
    else:
        valid = as_binary(valid, "valid")
        if valid.shape != pred.shape:
            raise ValueError(f"shape mismatch: valid {valid.shape} vs pred {pred.shape}")
    p, t = pred[valid], target[valid]
    tp = int(np.count_nonzero(p & t))
    fp = int(np.count_nonzero(p & ~t))
    fn = int(np.count_nonzero(~p & t))
    tn = int(np.count_nonzero(~p & ~t))
    precision = safe_div(tp, tp + fp)
    recall = safe_div(tp, tp + fn)
    return {"tp": tp, "fp": fp, "fn": fn, "tn": tn, "precision": precision, "recall": recall,
            "f1": fbeta(precision, recall, 1.0), "f05": fbeta(precision, recall, 0.5)}


def binary_scores_from_counts(c):
    """multiregion.binary_scores_from_counts (multiregion.py:603)."""
    tp, fp, fn, tn = (int(v) for v in c)
    p = tp / (tp + fp) if tp + fp else 0.0
    r = tp / (tp + fn) if tp + fn else 0.0
    f1 = 2 * p * r / (p + r) if p + r else 0.0
    return {"tp": tp, "fp": fp, "fn": fn, "tn": tn, "precision": p, "recall": r,
            "f1": f1, "f05": fbeta_pr(tp, fp, fn)}


def average_precision_tied(y_true, score):
    """metrics.average_precision_tied (metrics.py:169)."""
    t = as_binary(y_true, "y_true")
    s = np.asarray(score, dtype=np.float64)
    if s.shape != t.shape:
        raise ValueError(f"score: shape {s.shape} incompatible with the reference {tuple(t.shape)}")
    if not np.isfinite(s).all():
        raise ValueError("score: contains NaN or inf")
    n_pos = int(np.count_nonzero(t))
    if n_pos == 0:
        raise ValueError("average_precision_tied: y_true contains no positive")
    order = np.argsort(-s.ravel(), kind="stable")
    s_sorted, t_sorted = s.ravel()[order], t.ravel()[order]
    last = np.r_[np.flatnonzero(np.diff(s_sorted)), s_sorted.size - 1]
    tp = np.cumsum(t_sorted)[last]
    precision = tp / (last + 1)
    recall_step = np.diff(np.r_[0, tp]) / n_pos
    return float(np.sum(precision * recall_step))


# -------------------------------------------------- aggregation, bootstrap ---

def aggregate_f05(counts, papyrus_of, weighting, include=None):
    """multiregion.aggregate_f05 (multiregion.py:283). counts[region] = [tp, fp, fn, tn]."""
    regions = include if include is not None else list(counts)
    if not regions:
        raise ValueError("no region to aggregate")
    if weighting == "pooled":
        tp, fp, fn, _ = np.sum([counts[r] for r in regions], axis=0)
        return float(fbeta_pr(tp, fp, fn))
    if weighting == "region":
        return float(np.mean([fbeta_pr(*counts[r][:3]) for r in regions]))
    if weighting == "papyrus":
        paps = {}
        for r in regions:
            paps.setdefault(papyrus_of[r], []).append(counts[r])
        return float(np.mean([fbeta_pr(*np.sum(v, axis=0)[:3]) for v in paps.values()]))
    raise ValueError(f"unknown weighting {weighting!r}")


def group_tiles(rects_list, tile, k):
    """engine._group_tiles (engine.py:498): blocks of k x k tiles on the absolute grid."""
    groups = {}
    for i, (y0, x0, _, _) in enumerate(rects_list):
        groups.setdefault((y0 // (tile * k), x0 // (tile * k)), []).append(i)
    return [groups[g] for g in sorted(groups)]


def f05_of(counts):
    """spatial_uncertainty._f05 (spatial_uncertainty.py:22), works on [..., 4]."""
    tp, fp, fn, _ = np.moveaxis(np.asarray(counts), -1, 0)
    num = 1.25 * tp
    den = num + fp + 0.25 * fn
    return np.divide(num, den, out=np.zeros_like(num, dtype=float), where=den != 0)


def stratified_paired_bootstrap(candidate, reference, papyrus_of, weighting, *, seed, n_resamples):
    """multiregion.stratified_paired_bootstrap (multiregion.py:614), verbatim RNG consumption."""
    if list(candidate) != list(reference):
        raise ValueError("paired methods must contain the same regions in the same order")
    if not isinstance(n_resamples, int) or n_resamples < 100:
        raise ValueError("n_resamples must be an integer >= 100")
    for rid in candidate:
        a, b = np.asarray(candidate[rid]), np.asarray(reference[rid])
        if a.shape != b.shape or a.ndim != 2 or a.shape[1] != 4 or len(a) == 0:
            raise ValueError(f"{rid}: blocks differ between methods or are empty")
        if (not np.array_equal(a[:, 0] + a[:, 2], b[:, 0] + b[:, 2])
                or not np.array_equal(a[:, 1] + a[:, 3], b[:, 1] + b[:, 3])):
            raise ValueError(f"{rid}: paired blocks must share positive and negative truth totals")
        if (a.sum(axis=1) == 0).any():
            raise ValueError(f"{rid}: blocks must contain supervised pixels")

    def stat(ca, cb):
        if weighting == "pooled":
            return float(f05_of(sum(ca.values())) - f05_of(sum(cb.values())))
        return (aggregate_f05(ca, papyrus_of, weighting)
                - aggregate_f05(cb, papyrus_of, weighting))

    full_a = {k: np.asarray(v, np.int64).sum(axis=0) for k, v in candidate.items()}
    full_b = {k: np.asarray(v, np.int64).sum(axis=0) for k, v in reference.items()}
    rng = np.random.default_rng(seed)
    diffs = np.empty(n_resamples)
    arr_a = {k: np.asarray(v, np.int64) for k, v in candidate.items()}
    arr_b = {k: np.asarray(v, np.int64) for k, v in reference.items()}
    for i in range(n_resamples):
        sa, sb = {}, {}
        for rid in arr_a:
            n = len(arr_a[rid])
            ix = rng.integers(0, n, size=n)
            sa[rid], sb[rid] = arr_a[rid][ix].sum(axis=0), arr_b[rid][ix].sum(axis=0)
        diffs[i] = stat(sa, sb)
    lo, hi = np.quantile(diffs, [0.025, 0.975])
    return {"delta_f05": stat(full_a, full_b), "percentile_95": [float(lo), float(hi)],
            "n_blocks": {k: len(v) for k, v in arr_a.items()}, "n_resamples": n_resamples,
            "seed": seed, "weighting": weighting}


def regroup(block_region, k, method):
    """multiregion._regroup (multiregion.py:663)."""
    groups = group_tiles(block_region["tiles_yxyx"], block_region["tile_px"], k)
    c = np.asarray(block_region["counts"][method], dtype=np.int64)
    return np.stack([c[g].sum(axis=0) for g in groups])


# ----------------------------------------------------------- audit runner ---

def close(a, b, tol=1e-9):
    return abs(float(a) - float(b)) <= tol


class Audit:
    """Collects named checks; every check is a row in the report."""

    def __init__(self):
        self.checks = []

    def add(self, cid, ok, detail, expected=None, observed=None):
        row = {"id": cid, "ok": bool(ok), "detail": detail}
        if expected is not None:
            row["expected"] = expected
        if observed is not None:
            row["observed"] = observed
        self.checks.append(row)

    def fail(self, cid, detail, expected=None, observed=None):
        self.add(cid, False, detail, expected, observed)

    @property
    def failed(self):
        return [c for c in self.checks if not c["ok"]]


def _same_scores_row(rep, stored):
    """Compare one metrics row (ints exactly, floats tightly, ap both None or close)."""
    for k in ("tp", "fp", "fn", "tn"):
        v = stored.get(k)
        if isinstance(v, bool) or not isinstance(v, int) or v < 0:
            return False, f"{k}: published count must be a non-negative JSON integer, got {v!r}"
        if int(rep[k]) != v:
            return False, f"{k}: expected {int(rep[k])}, published {v}"
    for k in ("precision", "recall", "f1", "f05"):
        if not close(rep[k], stored[k], 1e-12):
            return False, f"{k}: expected {rep[k]!r}, published {stored[k]!r}"
    ra, rb = rep.get("ap"), stored.get("ap")
    if (ra is None) != (rb is None):
        return False, f"ap: expected {ra!r}, published {rb!r}"
    if ra is not None and not close(ra, rb, 1e-12):
        return False, f"ap: expected {ra!r}, published {rb!r}"
    return True, ""


def check_cross_region_geometry(A, regions_spec, config_regions, state, max_radius_px):
    """multiregion.check_geometry (multiregion.py:222) mirrored ACROSS regions:
    same-frame windows must be disjoint and the tuning tiles of one region at
    least 2 x radius from the test tiles of another (frame coordinates)."""
    cfg = {r.get("region_id"): r for r in config_regions}
    need = max(2.0 * float(max_radius_px), 1)
    by_frame: dict = {}
    for fr in regions_spec:
        spec = cfg.get(fr.get("region_id"), {})
        if not spec.get("frame") or spec.get("origin_yx") is None:
            continue
        st = state.get(fr.get("region_id"))
        if st is None or "test" not in st:
            continue
        oy, ox = (int(v) for v in spec["origin_yx"])
        h, w = st["ink"].shape
        box = [oy, oy + h, ox, ox + w]
        shifted = [(t[0] + oy, t[1] + oy, t[2] + ox, t[3] + ox) for t in st["tune"] + st["test"]]
        n_tune = len(st["tune"])
        by_frame.setdefault(spec["frame"], []).append(
            (fr["region_id"], box, shifted[:n_tune], shifted[n_tune:]))
    for frame, items in by_frame.items():
        for i in range(len(items)):
            for j in range(i + 1, len(items)):
                ra, box_a, tune_a, test_a = items[i]
                rb, box_b, tune_b, test_b = items[j]
                if separation(box_a, box_b) < 0:
                    A.fail(f"cross_geometry.{ra}/{rb}.overlap",
                           f"windows of {ra} and {rb} overlap in frame {frame!r}")
                pairs = [(x, y, f"{ra}/{rb}") for x in tune_a for y in test_b] \
                    + [(x, y, f"{rb}/{ra}") for x in tune_b for y in test_a]
                for a, b, tag in pairs:
                    if separation(a, b) < need:
                        A.fail(f"cross_geometry.{tag}.gap",
                               f"a tuning tile of {tag.split('/')[0]} is within {need:g} px of a "
                               f"test tile of {tag.split('/')[1]} in frame {frame!r}")


def run_audit(frozen_path, scores_path, data_dir, uncertainty_path=None, report_path=None):
    """Run every check; return (ok, report dict). Never raises for a data mismatch."""
    frozen = json.loads(Path(frozen_path).read_text(encoding="utf-8"))
    scores = json.loads(Path(scores_path).read_text(encoding="utf-8"))
    unc = json.loads(Path(uncertainty_path).read_text(encoding="utf-8")) if uncertainty_path else None
    A = Audit()

    # 1. schema -------------------------------------------------------------
    A.add("schema.engine_tag", frozen.get("engine") == "multiregion" and scores.get("engine") == "multiregion",
          "both artifacts must declare engine = multiregion")
    A.add("schema.experiment", frozen.get("experiment") == scores.get("experiment"),
          "experiment id consistent between frozen and scores",
          frozen.get("experiment"), scores.get("experiment"))
    weighting = frozen.get("weighting")
    A.add("schema.weighting", weighting in WEIGHTINGS and scores.get("weighting") == weighting,
          "weighting known and echoed by the scores", weighting, scores.get("weighting"))
    selected = frozen.get("selected", {})
    unknown = sorted(m for m in selected if m not in METHODS)
    A.add("schema.methods_known", not unknown, "every selected method is reimplemented in the auditor",
          sorted(METHODS), unknown or "ok")

    # 2. frozen digest ------------------------------------------------------
    digest = None
    try:
        digest = frozen_digest(frozen)
        A.add("digest.frozen_vs_scores", scores.get("frozen_sha256") == digest,
              "scores.json must carry the digest of this exact freeze", digest, scores.get("frozen_sha256"))
        if unc is not None:
            A.add("digest.frozen_vs_uncertainty", unc.get("frozen_sha256") == digest,
                  "uncertainty.json must carry the same frozen digest", digest, unc.get("frozen_sha256"))
    except Exception as e:  # pragma: no cover - defensive
        A.fail("digest.computed", f"digest recomputation failed: {e}")

    # 3. per region: raw data, tiles, tuning pixels -------------------------
    regions_spec = frozen.get("regions", [])
    config_regions = frozen.get("config", {}).get("regions", [])
    config_split_top = frozen.get("config", {}).get("split")
    cfg_file = {r.get("region_id"): r.get("data_file") for r in config_regions}
    A.add("schema.config_echo",
          [r.get("region_id") for r in regions_spec] == [r.get("region_id") for r in config_regions]
          and all(fr.get("data_sha256") == cr.get("data_sha256")
                  and str(Path(cr.get("data_file") or "").name) == fr.get("data_file")
                  and fr.get("split") == cr.get("split", config_split_top)
                  and fr.get("papyrus_id") == cr.get("papyrus_id")
                  for fr, cr in zip(regions_spec, config_regions)),
          "frozen regions echo the config (ids, SHA-256, files, effective splits, papyri)")
    min_papyri = int(frozen.get("config", {}).get("min_papyri", 1))

    try:
        max_radius_recomputed = max(context_radius(c) for c in frozen.get("all_candidates_in_order", []))
        A.add("freeze.max_context_radius", close(max_radius_recomputed, frozen.get("max_context_radius_px", -1), 1e-12),
              "max context radius recomputed from the candidate list",
              max_radius_recomputed, frozen.get("max_context_radius_px"))
        bad_radius = [m for m, c in selected.items()
                      if not close(context_radius(c), c.get("context_radius_px", -1), 1e-12)]
        A.add("freeze.selected_radius_fields", not bad_radius,
              "context_radius_px of every selected candidate recomputed", "ok", bad_radius or "ok")
    except Exception as e:
        A.fail("freeze.radius_fields", f"radius recomputation failed: {e}")

    data_dir = Path(data_dir)
    state = {}
    for fr in regions_spec:
        rid = fr["region_id"]
        load_path = data_dir / fr["data_file"]
        cfg_rel = cfg_file.get(rid)
        if cfg_rel and (data_dir / cfg_rel).is_file():
            load_path = data_dir / cfg_rel
        try:
            volume, ink, sup, sha = load_window(load_path, fr.get("data_sha256"))
        except Exception as e:
            A.fail(f"region.{rid}.data_loaded", f"raw window could not be loaded/verified: {e}")
            continue
        A.add(f"region.{rid}.data_sha256",
              sha == fr.get("data_sha256") and sha == scores.get("data_sha256", {}).get(rid),
              "data file SHA-256 equals the frozen and the published one", sha,
              [fr.get("data_sha256"), scores.get("data_sha256", {}).get(rid)])
        state[rid] = {"volume": volume, "ink": ink, "sup": sup}
        try:
            tune, test = region_tiles(fr, ink.shape)
        except Exception as e:
            A.fail(f"region.{rid}.tiles_valid", f"tile recomputation failed: {e}")
            continue
        state[rid].update(tune=tune, test=test)
        A.add(f"region.{rid}.tiles_match_frozen",
              rects(test) == fr.get("test_rects_yxyx") and rects(tune) == fr.get("tune_rects_yxyx"),
              "tiles recomputed from the frozen split equal the frozen rects")
        A.add(f"region.{rid}.tile_px", int(fr["split"]["tile"]) == fr.get("tile_px"),
              "tile_px consistent with the split", int(fr["split"]["tile"]), fr.get("tile_px"))
        tmask = tiles_mask(ink.shape, tune)
        sup_t = tmask & sup
        lab_t = ink & sup_t
        A.add(f"region.{rid}.tuning_pixels",
              int(sup_t.sum()) == fr.get("tune_supervised_px") and int(lab_t.sum()) == fr.get("tune_ink_px"),
              "tuning supervised/ink pixels recomputed from the raw window",
              [int(sup_t.sum()), int(lab_t.sum())],
              [fr.get("tune_supervised_px"), fr.get("tune_ink_px")])
        # geometry guards mirrored from check_geometry (multiregion.py:222), using the frozen max radius
        need = max(2.0 * float(frozen.get("max_context_radius_px", 0.0)), 1)
        if "tune_rects_yxyx" in fr["split"] or "test_rects_yxyx" in fr["split"]:
            ok_g = all(separation(a, b) >= need for a in tune for b in test)
        else:
            ok_g = fr["split"]["gap"] >= max(float(frozen.get("max_context_radius_px", 0.0)), 1)
        A.add(f"region.{rid}.geometry_guard", ok_g,
              "tuning/test separation respects max(2 x radius, 1 px) (explicit) or gap >= max(radius, 1 px) (band)")

    # 4. per region: recompute the whole evaluation --------------------------
    methods = ["all_no_ink", "all_ink", *selected.keys()]
    papyrus_of = {fr["region_id"]: fr["papyrus_id"] for fr in regions_spec}
    region_counts = {m: {} for m in methods}
    pooled_truth = {m: [] for m in methods}
    pooled_score = {m: [] for m in methods}
    per_region_rep = {}
    n_total = n_ink_total = 0
    for fr in regions_spec:
        rid = fr["region_id"]
        if rid not in state or "test" not in state[rid]:
            continue
        st = state[rid]
        ink, sup = st["ink"], st["sup"]
        test_eval = tiles_mask(ink.shape, st["test"]) & sup
        if not test_eval.any():
            per_region_rep[rid] = {"region_id": rid, "papyrus_id": fr["papyrus_id"], "test_pixels": 0}
            continue
        preds = {"all_no_ink": np.zeros(ink.shape, bool), "all_ink": np.ones(ink.shape, bool)}
        maps = {"all_no_ink": np.zeros(ink.shape), "all_ink": np.ones(ink.shape)}
        bad_layers = [m for m, c in selected.items() if not 0 <= c["layers"][0] < c["layers"][1] <= st["volume"].shape[0]]
        A.add(f"region.{rid}.layers_within_volume", not bad_layers,
              "every selected candidate's layers fit the volume Z", "ok", bad_layers or "ok")
        for m, c in selected.items():
            maps[m] = np.asarray(METHODS[m](layer_mean01(st["volume"], c["layers"]), **c["params"]), dtype=np.float64)
            preds[m] = maps[m] > c["threshold"]
        n_ink = int((ink & test_eval).sum())
        scores_rep = {}
        for m in methods:
            row = binary_scores(preds[m], ink, test_eval)
            if m in selected:
                row["ap"] = average_precision_tied(ink[test_eval], maps[m][test_eval]) if n_ink else None
            scores_rep[m] = row
            region_counts[m][rid] = np.array([row[k] for k in COUNT_COLUMNS], dtype=np.int64)
            pooled_truth[m].append(ink[test_eval])
            pooled_score[m].append(maps[m][test_eval])
        sup_tiles = [t for t in st["test"] if sup[t[0]:t[1], t[2]:t[3]].any()]
        tile_rows = {}
        identity_ok = True
        for m in methods:
            rows = []
            for t in sup_tiles:
                sl = (slice(t[0], t[1]), slice(t[2], t[3]))
                rr = binary_scores(preds[m][sl], ink[sl], test_eval[sl])
                rows.append([int(rr[k]) for k in COUNT_COLUMNS])
            if np.asarray(rows, dtype=np.int64).sum(axis=0).tolist() != region_counts[m][rid].tolist():
                identity_ok = False
            tile_rows[m] = rows
        n = int(test_eval.sum())
        n_total += n
        n_ink_total += n_ink
        per_region_rep[rid] = {"region_id": rid, "papyrus_id": fr["papyrus_id"], "test_pixels": n,
                               "test_ink_pixels": n_ink, "test_prevalence": round(n_ink / n, 6),
                               "scores": scores_rep}
        # compare against the published artifacts
        stored_region = next((x for x in scores.get("by_region", []) if x.get("region_id") == rid), None)
        if stored_region is None:
            A.fail(f"region.{rid}.published_row", "no by_region entry in scores.json")
        else:
            A.add(f"region.{rid}.totals",
                  stored_region.get("test_pixels") == n and stored_region.get("test_ink_pixels") == n_ink
                  and stored_region.get("test_prevalence") == round(n_ink / n, 6),
                  "test pixels, ink pixels and prevalence recomputed",
                  [n, n_ink, round(n_ink / n, 6)],
                  [stored_region.get("test_pixels"), stored_region.get("test_ink_pixels"),
                   stored_region.get("test_prevalence")])
            for m in methods:
                ok_s, why = _same_scores_row(scores_rep[m], stored_region.get("scores", {}).get(m, {}))
                A.add(f"region.{rid}.{m}.scores", ok_s, f"published region row reproduced ({m})" + (f": {why}" if why else ""))
        stored_blocks = next((x for x in scores.get("block_counts", {}).get("regions", [])
                              if x.get("region_id") == rid), None)
        if stored_blocks is None:
            A.fail(f"region.{rid}.published_blocks", "no block_counts entry in scores.json")
        else:
            A.add(f"region.{rid}.sup_tiles",
                  stored_blocks.get("tiles_yxyx") == rects(sup_tiles)
                  and stored_blocks.get("test_tiles_without_supervision") == len(st["test"]) - len(sup_tiles)
                  and stored_blocks.get("tile_px") == int(fr["split"]["tile"]),
                  "supervised test tiles, their rects and the unsupervised count reproduced")
            for m in methods:
                rows_stored = stored_blocks.get("counts", {}).get(m)
                ok_rows = rows_stored == tile_rows[m]
                A.add(f"region.{rid}.{m}.per_tile_counts", ok_rows,
                      "per-tile counts recomputed pixel by pixel", tile_rows[m], rows_stored)
                if rows_stored is not None:
                    s = np.asarray(rows_stored, dtype=np.int64).sum(axis=0).tolist()
                    A.add(f"region.{rid}.{m}.tile_identity",
                          s == [int(region_counts[m][rid][i]) for i in range(4)],
                          "published per-tile counts add up to the published region counts",
                          [int(region_counts[m][rid][i]) for i in range(4)], s)
        state[rid].update(tile_rows=tile_rows, sup_tile_rects=rects(sup_tiles))

    check_cross_region_geometry(A, regions_spec, config_regions, state,
                                frozen.get("max_context_radius_px", 0.0))

    # 5. aggregates ----------------------------------------------------------
    scored = [rid for rid, x in per_region_rep.items() if x.get("test_pixels")]
    A.add("totals.test_pixels", scores.get("test_pixels") == n_total,
          "total test pixels recomputed", n_total, scores.get("test_pixels"))
    A.add("totals.test_ink_pixels", scores.get("test_ink_pixels") == n_ink_total,
          "total test ink pixels recomputed", n_ink_total, scores.get("test_ink_pixels"))
    A.add("totals.prevalence",
          scores.get("test_prevalence") == (round(n_ink_total / n_total, 6) if n_total else None),
          "total prevalence recomputed",
          round(n_ink_total / n_total, 6) if n_total else None, scores.get("test_prevalence"))
    for m in methods:
        tot = np.sum([region_counts[m][rid] for rid in scored], axis=0) if scored else np.zeros(4, np.int64)
        row = binary_scores_from_counts(tot)
        if m in selected and scored:
            truth = np.concatenate(pooled_truth[m]) if pooled_truth[m] else np.array([])
            if truth.any():
                row["ap"] = average_precision_tied(truth, np.concatenate(pooled_score[m]))
        stored = scores.get("pooled", {}).get(m)
        if stored is None:
            A.fail(f"pooled.{m}.published", "no pooled entry in scores.json")
        else:
            ok_s, why = _same_scores_row(row, stored)
            A.add(f"pooled.{m}.scores", ok_s, f"pooled row reproduced ({m})" + (f": {why}" if why else ""))
        agg = round(aggregate_f05(region_counts[m], papyrus_of, weighting, scored), 6) if scored else None
        A.add(f"aggregate.{m}.f05", scores.get("aggregate_f05", {}).get(m) == agg,
              "aggregated F0.5 recomputed under the frozen weighting", agg,
              scores.get("aggregate_f05", {}).get(m))
        for pap in sorted({papyrus_of[rid] for rid in scored}):
            rs = [rid for rid in scored if papyrus_of[rid] == pap]
            rowp = binary_scores_from_counts(np.sum([region_counts[m][rid] for rid in rs], axis=0))
            stored_p = scores.get("by_papyrus", {}).get(pap, {}).get(m)
            if stored_p is None:
                A.fail(f"papyrus.{pap}.{m}.published", f"no by_papyrus[{pap!r}] entry in scores.json")
                continue
            ok_s, why = _same_scores_row(rowp, stored_p)
            A.add(f"papyrus.{pap}.{m}.scores", ok_s,
                  f"by-papyrus row reproduced ({pap}/{m})" + (f": {why}" if why else ""))

    # papyrus coverage mirrored from check_papyrus_coverage (multiregion.py:318-340)
    cover = {}
    for fr in regions_spec:
        rid = fr["region_id"]
        st = state.get(rid)
        if st is None or "test" not in st:
            continue
        c = cover.setdefault(fr["papyrus_id"], {"tune": 0, "test": 0})
        c["tune"] += int((tiles_mask(st["ink"].shape, st["tune"]) & st["sup"]).sum()) if st["tune"] else 0
        c["test"] += int((tiles_mask(st["ink"].shape, st["test"]) & st["sup"]).sum()) if st["test"] else 0
    orphans = sorted(p for p, c in cover.items() if c["test"] and not c["tune"])
    A.add("coverage.no_orphans", not orphans,
          "no papyrus with supervised test pixels and no supervised tuning pixel", "ok", orphans or "ok")
    both = sorted(p for p, c in cover.items() if c["test"] and c["tune"])
    A.add("coverage.min_papyri", len(both) >= min_papyri,
          "papyri with supervised tuning AND test pixels meet min_papyri",
          f">= {min_papyri}", f"{len(both)}: {both}")

    # 6. uncertainty ----------------------------------------------------------
    A.add("uncertainty.provided", unc is not None,
          "uncertainty.json is required for T34 certification (re-run with --uncertainty)")
    if unc is not None:
        plan = frozen.get("config", {}).get("uncertainty")
        A.add("uncertainty.plan_present", plan is not None,
              "the frozen config must contain the pre-registered uncertainty plan")
        if plan:
            A.add("uncertainty.plan_echo", unc.get("plan") == plan,
                  "uncertainty.json echoes the frozen plan verbatim")
            uw = plan.get("weighting", weighting)
            A.add("uncertainty.weighting", unc.get("weighting") == uw,
                  "uncertainty weighting consistent with the plan", uw, unc.get("weighting"))
            A.add("uncertainty.n_resamples", isinstance(plan.get("n_resamples"), int) and plan["n_resamples"] >= 100,
                  "n_resamples is an integer >= 100", plan.get("n_resamples"))
            pairs = [("primary", plan["primary"])] + [("secondary", p) for p in plan.get("secondary", [])]
            blocks = scores.get("block_counts", {}).get("regions", [])
            ids_b = [b.get("region_id") for b in blocks]
            A.add("block_counts.regions_unique", len(ids_b) == len(set(ids_b)),
                  "block_counts.regions ids are unique", "unique",
                  sorted({b for b in ids_b if ids_b.count(b) > 1}) or "ok")
            A.add("block_counts.regions_match_scored", set(ids_b) == set(scored),
                  "block_counts.regions cover exactly the scored regions",
                  sorted(set(scored)), sorted(set(ids_b)))
            blocks_audit = []
            for rid in scored:
                st = state.get(rid)
                if st is None or "tile_rows" not in st:
                    continue
                fr_b = next(x for x in regions_spec if x.get("region_id") == rid)
                blocks_audit.append({"region_id": rid, "tile_px": int(fr_b["split"]["tile"]),
                                     "tiles_yxyx": st["sup_tile_rects"], "counts": st["tile_rows"]})
            analyses = unc.get("analyses", [])
            idx = 0
            for k in plan.get("block_tiles", []):
                for role, pair in pairs:
                    cand, ref = pair
                    cid = f"uncertainty.k{k}.{role}.{cand}-vs-{ref}"
                    if idx >= len(analyses):
                        A.fail(cid, "missing analysis row in uncertainty.json")
                        idx += 1
                        continue
                    row = analyses[idx]
                    idx += 1
                    try:
                        a = {b["region_id"]: regroup(b, k, cand) for b in blocks_audit}
                        bb = {b["region_id"]: regroup(b, k, ref) for b in blocks_audit}
                        rep = stratified_paired_bootstrap(a, bb, papyrus_of, uw,
                                                          seed=plan["seed"], n_resamples=plan["n_resamples"])
                        ok_r = (close(rep["delta_f05"], row.get("delta_f05"), 1e-12)
                                and close(rep["percentile_95"][0], row.get("percentile_95", [None, None])[0], 1e-12)
                                and close(rep["percentile_95"][1], row.get("percentile_95", [None, None])[1], 1e-12)
                                and rep["n_resamples"] == row.get("n_resamples")
                                and rep["n_blocks"] == row.get("n_blocks")
                                and sum(rep["n_blocks"].values()) == row.get("n_blocks_total")
                                and row.get("role") == role and row.get("candidate") == cand and row.get("reference") == ref
                                and row.get("block_tiles") == k)
                        ok_r = ok_r and set(row.get("by_region", {})) == set(rep["n_blocks"])
                        for rid, d in row.get("by_region", {}).items():
                            rr = rep["n_blocks"].get(rid)
                            ok_r = ok_r and rr == d.get("n_blocks")
                            if rid in a and rid in bb:
                                exp_d = float(f05_of(a[rid].sum(axis=0)) - f05_of(bb[rid].sum(axis=0)))
                                ok_r = ok_r and close(exp_d, d.get("delta_f05"), 1e-12)
                        lo, hi = rep["percentile_95"]
                        ok_r = ok_r and row.get("reading") == ("interval above zero" if lo > 0 else
                                                               "interval below zero" if hi < 0 else "interval contains zero")
                        A.add(cid, ok_r,
                              "bootstrap row reproduced (same seed, same RNG consumption, same blocks)")
                    except Exception as e:
                        A.fail(cid, f"bootstrap reproduction failed: {e}")
            A.add("uncertainty.rows_count", idx == len(analyses),
                  "every published analysis row was audited", idx, len(analyses))

    report = {
        "tool": "audit_multiregion",
        "version": AUDIT_VERSION,
        "inputs": {"frozen": str(frozen_path), "scores": str(scores_path),
                   "uncertainty": uncertainty_path, "data_dir": str(data_dir)},
        "frozen_sha256_recomputed": digest,
        "n_checks": len(A.checks),
        "n_failed": len(A.failed),
        "ok": not A.failed,
        "failed": [c["id"] for c in A.failed],
        "checks": A.checks,
    }
    if report_path:
        Path(report_path).write_text(json.dumps(report, indent=2), encoding="utf-8")
    return report["ok"], report


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(description=__doc__,
                                 formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--frozen", required=True, help="frozen.json produced by run_multiregion.py freeze")
    ap.add_argument("--scores", required=True, help="scores.json produced by run_multiregion.py evaluate")
    ap.add_argument("--uncertainty", help="uncertainty.json produced by run_multiregion.py uncertainty")
    ap.add_argument("--data-dir", required=True, help="directory holding the regions' npz windows")
    ap.add_argument("--report", help="write the full check list to this JSON file")
    args = ap.parse_args(argv)
    ok, report = run_audit(args.frozen, args.scores, args.data_dir, args.uncertainty, args.report)
    print(f"audit_multiregion {AUDIT_VERSION}: "
          f"{report['n_checks'] - report['n_failed']}/{report['n_checks']} checks passed")
    for c in report["checks"]:
        if not c["ok"]:
            extra = ""
            if "expected" in c:
                extra = f" (expected={c['expected']!r}, observed={c.get('observed')!r})"
            print(f"  FAIL {c['id']}: {c['detail']}{extra}")
    print("AUDIT OK" if ok else "AUDIT FAILED")
    return 0 if ok else 1


if __name__ == "__main__":
    sys.exit(main())
