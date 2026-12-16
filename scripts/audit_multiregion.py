#!/usr/bin/env python3
"""Independent multi-region auditor for H003 runs (T34 — AURA + GLM).

Recomputes a frozen multi-region experiment from the raw npz windows and the
published JSON artifacts, WITHOUT importing ``herculaneum``: the tile logic,
the score methods, the metrics, the aggregation and the stratified bootstrap
are reimplemented below, each citing the engine source it mirrors, so that a
bug shared with the engine cannot hide the engine's own bug.

Checks, all against frozen.json / scores.json / uncertainty.json:
  0. mode: a certificate needs scores AND uncertainty (``--partial`` accepts a
     missing uncertainty file and says the result is not a certificate;
     ``--freeze-only`` audits a freeze before any evaluation, tuning labels only);
  1. schema: engine tag, experiment, weighting (= config), known methods, and
     strict bijections: one published entry per region and per method, no
     duplicate, no unknown id, counts that are JSON integers (never a float or
     bool of equal value);
  2. the frozen digest recomputed from frozen.json equals the digest recorded
     in scores.json and uncertainty.json (one freeze binds all artifacts);
  3. per region: the data file named by the config and its SHA-256, npz layout,
     tiles recomputed from the frozen split, tuning supervision/ink pixel
     counts, layers; geometry within a region AND across regions of one frame
     (frame/origin_yx: windows disjoint, tuning/test >= max(2 x radius, 1 px));
     the "no common frame" notes recomputed; papyrus coverage;
  3b. the selection itself re-derived from tuning labels only: grid expansion,
     thresholds at percentiles 1..n of the pooled tuning scores, F0.5 under the
     frozen weighting, ties (1e-12, first wins), every candidate row and the
     selected one per method;
  3c. external candidates (config.external_maps, T32): the manifest digest
      recorded at freeze, the manifest schema (external_maps.validate_manifest
      mirrored), every map file (SHA-256, window shape, probabilities in
      [0, 1]), the NaN cloisonnement of the tuning maps and the tune/full
      coherence on the tuning tiles; external predictions are recomputed from
      the FULL maps, never trusted from the published counts;
  4. per region and per method (including the all_no_ink / all_ink trivial
     baselines): test counts, per-tile counts, internal identity, prevalence;
  5. pooled scores and AP, by-papyrus scores, aggregated F0.5, totals;
  6. uncertainty: plan echoed and valid, every analysis row (delta, CI, blocks,
     per-region deltas, reading, warning) reproduced with the same seed from the
     RECOMPUTED blocks, never from the published ones.

Usage:
    python scripts/audit_multiregion.py --frozen FROZEN.json --scores SCORES.json \
        --uncertainty UNCERTAINTY.json --data-dir DIR [--report REPORT.json]
    python scripts/audit_multiregion.py --frozen FROZEN.json --scores SCORES.json \
        --partial --data-dir DIR            # counts only: not a certificate
    python scripts/audit_multiregion.py --frozen FROZEN.json --freeze-only \
        --data-dir DIR                      # T33, before any evaluation

Exit code 0 = every check passed, 1 = at least one failure. Validated against
the engine on synthetic runs only (tests/test_audit_multiregion.py, mutation
tests included); it must not be pointed at reserved data before the T30
authorization (``--freeze-only`` reads no test label).
"""
from __future__ import annotations

import argparse
import hashlib
import json
import math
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
MAX_ATOL = 1e-3            # external_maps.py:47 (tune_full_atol ceiling)
EXTERNAL_SOURCE = "external"  # external_maps.py:46
EXTERNAL_RESERVED = {"all_ink", "all_no_ink"}  # external_maps.py:48
AUDIT_VERSION = "t34-1.3"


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


def expand_grid(grid):
    """engine.expand_grid (engine.py:185): ordered candidates, order decides ties."""
    import itertools
    out = []
    for block in grid:
        method = block["method"]
        if method not in METHODS:
            raise ValueError(f"unknown method {method!r}")
        names = list(block.get("params", {}))
        values = [block["params"][n] for n in names]
        for layers in block["layers"]:
            for combo in itertools.product(*values):
                out.append({"order": len(out), "method": method,
                            "layers": [int(layers[0]), int(layers[1])],
                            "params": dict(zip(names, combo))})
    return out


# ------------------------------------------------------ external maps (T32) ---

def _hex64(x) -> bool:
    return isinstance(x, str) and len(x) == 64 and all(ch in "0123456789abcdef" for ch in x)


def external_manifest_digest(config: dict) -> str:
    """external_maps.manifest_digest (external_maps.py:126-127), canonical JSON."""
    blob = json.dumps(config.get("external_maps", {}), sort_keys=True, separators=(",", ":"))
    return hashlib.sha256(blob.encode()).hexdigest()


def external_grid_names(config: dict) -> list:
    """Block names of the external grid blocks, in listed order (external_maps.py:109)."""
    return [b.get("name") for b in config.get("grid", []) if b.get("method") == EXTERNAL_SOURCE]


def expand_candidates(config: dict) -> list:
    """xm.expand_candidates (external_maps.py:127-139): engine blocks and external
    blocks in listed order; external rows carry source/map_id and layers=None."""
    out = []
    for block in config.get("grid", []):
        if block.get("method") == EXTERNAL_SOURCE:
            for mid in block.get("maps", []) or []:
                out.append({"order": len(out), "method": block.get("name"), "source": EXTERNAL_SOURCE,
                            "map_id": mid, "layers": None, "params": {"map_id": mid}})
        else:
            out.extend({**c, "order": len(out)} for c in expand_grid([block]))
    return out


def candidate_radius(c: dict, config: dict) -> float:
    """xm.candidate_radius (external_maps.py:140-142) + engine context_radius."""
    if c.get("source") == EXTERNAL_SOURCE:
        return float(config["external_maps"][c["map_id"]]["context_radius_px"])
    return context_radius(c)


def validate_external(A, config: dict) -> dict:
    """xm.validate_manifest (external_maps.py:52-124), mirrored fail-closed (no file read)."""
    ext = config.get("external_maps", {})
    blocks = [b for b in config.get("grid", []) if b.get("method") == EXTERNAL_SOURCE]
    region_ids = sorted(cr.get("region_id") for cr in config.get("regions", []))
    data_sha = {cr.get("region_id"): cr.get("data_sha256") for cr in config.get("regions", [])}
    problems = []
    if not isinstance(ext, dict):
        problems.append("external_maps must be an object {map_id: spec}")
        ext = {}
    if blocks and not ext:
        problems.append("grid has an external block but config.external_maps is empty")
    for mid, spec in (ext.items() if isinstance(ext, dict) else []):
        if not isinstance(spec, dict):
            problems.append(f"{mid}: spec must be an object")
            continue
        if not isinstance(spec.get("model_id"), str) or not spec["model_id"]:
            problems.append(f"{mid}: model_id is required")
        if not _hex64(spec.get("model_sha256")):
            problems.append(f"{mid}: model_sha256 (64 lowercase hex) is required")
        rad = spec.get("context_radius_px")
        if isinstance(rad, bool) or not isinstance(rad, (int, float)) or not math.isfinite(rad) or rad < 0:
            problems.append(f"{mid}: context_radius_px must be a number >= 0")
        atol = spec.get("tune_full_atol", 0.0)
        if isinstance(atol, bool) or not isinstance(atol, (int, float)) or not 0 <= atol <= MAX_ATOL:
            problems.append(f"{mid}: tune_full_atol must be in [0, {MAX_ATOL}]")
        regs = spec.get("regions")
        if not isinstance(regs, dict):
            problems.append(f"{mid}: regions must be an object {{region_id: files}}")
            continue
        if sorted(regs) != region_ids:
            problems.append(f"{mid}: regions must cover exactly the config regions")
        for rid, f in regs.items():
            if not isinstance(f, dict):
                problems.append(f"{mid}/{rid}: files must be an object")
                continue
            for k in ("tune_file", "full_file"):
                if not isinstance(f.get(k), str) or not f[k].endswith(".npy"):
                    problems.append(f"{mid}/{rid}: {k} must be a .npy file name")
            if f.get("tune_file") == f.get("full_file"):
                problems.append(f"{mid}/{rid}: tuning and full maps must be two files")
            for k in ("tune_sha256", "full_sha256", "region_data_sha256"):
                if not _hex64(f.get(k)):
                    problems.append(f"{mid}/{rid}: {k} (64 lowercase hex) is required")
            if f.get("region_data_sha256") != data_sha.get(rid):
                problems.append(f"{mid}/{rid}: region_data_sha256 differs from the region's data_sha256")
    names = external_grid_names(config)
    engine_names = {b.get("method") for b in config.get("grid", []) if b.get("method") != EXTERNAL_SOURCE}
    for name in names:
        if not isinstance(name, str) or not name or name in METHODS or name in EXTERNAL_RESERVED \
                or name == EXTERNAL_SOURCE:
            problems.append(f"external grid block needs a new method name, got {name!r}")
        if names.count(name) > 1:
            problems.append(f"external method name {name!r} used twice")
        block = next(b for b in config.get("grid", []) if b.get("name") == name)
        maps = block.get("maps")
        if not isinstance(maps, list) or not maps or len(set(maps)) != len(maps):
            problems.append(f"{name!r}: maps must be a non-empty list without repeats")
        else:
            for mid in maps:
                if mid not in ext:
                    problems.append(f"{name!r}: map {mid!r} is not declared in external_maps")
    clash = sorted(set(names) & engine_names)
    if clash:
        problems.append(f"external method names clash with engine methods of the grid: {clash}")
    A.add("external.schema", not problems,
          "external_maps manifest validates like external_maps.validate_manifest "
          "(model fingerprints, per-region files, SHAs, window binding, name clashes)",
          "ok", problems[:5] or "ok")
    return ext if isinstance(ext, dict) else {}


def load_external_maps(A, config: dict, state: dict, maps_dir, mode: str) -> None:
    """xm.load_maps (external_maps.py:145-219), mirrored: the tuning maps are opened
    in every mode (freeze included, full files never); the evaluation modes also
    open the full maps and require them to equal the tuning maps on tuning tiles."""
    ext = config.get("external_maps", {})
    if not ext:
        return
    if maps_dir is None:
        A.fail("external.maps_supplied",
               "the frozen config declares external maps: pass --maps-dir with the map files")
        return
    maps_dir = Path(maps_dir)
    for mid, spec in ext.items():
        atol = float(spec.get("tune_full_atol", 0.0))
        regs = spec.get("regions", {})
        if not isinstance(regs, dict):
            continue
        for rid, f in regs.items():
            st = state.get(rid)
            if st is None or not isinstance(f, dict) or not _hex64(f.get("tune_sha256")):
                continue
            shape = st["ink"].shape
            tune_mask = tiles_mask(shape, st["tune"])
            test_mask = tiles_mask(shape, st["test"])

            def _read(name: str, sha: str):
                p = maps_dir / name
                if not p.is_file():
                    raise FileNotFoundError(f"{name} not found in {maps_dir}")
                if file_sha256(p) != sha:
                    raise ValueError(f"SHA-256 {file_sha256(p)} differs from the declared {sha}")
                a = np.load(p, allow_pickle=False)
                if a.dtype not in (np.float32, np.float64) or a.ndim != 2 or tuple(a.shape) != tuple(shape):
                    raise ValueError(f"expected a float32/float64 2D map of the window shape, "
                                     f"got {a.dtype} {a.shape}")
                return a.astype(np.float64)

            try:
                tune = _read(f["tune_file"], f["tune_sha256"])
            except Exception as e:
                A.fail(f"external.{mid}.{rid}.tune_file", f"tuning map could not be loaded/verified: {e}")
                continue
            if not np.isnan(tune[~tune_mask]).all():
                A.fail(f"external.{mid}.{rid}.tune_file_nan_outside",
                       "the tuning map holds values outside the tuning tiles (any non-NaN "
                       "value, finite or infinite, is refused; it must be NaN there, so the "
                       "freeze never saw test predictions — mirrors external_maps #79)")
            else:
                A.add(f"external.{mid}.{rid}.tune_file_nan_outside", True,
                      "the tuning map is NaN everywhere outside the tuning tiles")
            v = tune[tune_mask]
            A.add(f"external.{mid}.{rid}.tune_probabilities",
                  bool(np.isfinite(v).all()) and (v.size == 0 or (float(v.min()) >= 0.0 and float(v.max()) <= 1.0)),
                  "tuning map values are probabilities in [0, 1] on the tuning tiles")
            st.setdefault("ext_tune", {})[mid] = tune
            if mode == "freeze":
                continue  # the engine never opens the full maps before the evaluation
            try:
                full = _read(f["full_file"], f["full_sha256"])
            except Exception as e:
                A.fail(f"external.{mid}.{rid}.full_file", f"full map could not be loaded/verified: {e}")
                continue
            v = full[tune_mask | test_mask]
            A.add(f"external.{mid}.{rid}.full_probabilities",
                  bool(np.isfinite(v).all()) and (v.size == 0 or (float(v.min()) >= 0.0 and float(v.max()) <= 1.0)),
                  "full map values are probabilities in [0, 1] wherever a prediction is used")
            if tune_mask.any() and (not np.isfinite(full[tune_mask]).all()
                                    or not np.isfinite(tune[tune_mask]).all()
                                    or float(np.abs(full[tune_mask] - tune[tune_mask]).max()) > atol):
                A.fail(f"external.{mid}.{rid}.full_equals_tune",
                       f"the full map differs from the frozen tuning map on tuning tiles "
                       f"(max |diff| > {atol}): the model was rerun or saw the test band")
            else:
                A.add(f"external.{mid}.{rid}.full_equals_tune", True,
                      "the full map equals the frozen tuning map on every tuning tile "
                      f"(within tune_full_atol = {atol})")
            st.setdefault("ext_full", {})[mid] = full


def counts_at(scores, labels, thresholds):
    """multiregion._counts_at (multiregion.py:398): [n_thr, 4] counts of ``score > t``."""
    pos, neg = np.sort(scores[labels]), np.sort(scores[~labels])
    tp = pos.size - np.searchsorted(pos, thresholds, side="right")
    fp = neg.size - np.searchsorted(neg, thresholds, side="right")
    return np.stack([tp, fp, pos.size - tp, neg.size - fp], axis=1).astype(np.int64)


# ----------------------------------------------------------- strict types ---

def is_count(v) -> bool:
    """A published count must be a JSON integer >= 0 (not a bool, not a float of equal value)."""
    return isinstance(v, int) and not isinstance(v, bool) and v >= 0


def is_count_rows(rows) -> bool:
    return (isinstance(rows, list)
            and all(isinstance(r, list) and len(r) == 4 and all(is_count(v) for v in r) for r in rows))


def is_number(v) -> bool:
    return isinstance(v, (int, float)) and not isinstance(v, bool)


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
    """Compare one metrics row: counts as exact JSON integers, floats tightly, ap both None or close."""
    if not isinstance(stored, dict):
        return False, "row missing or not an object"
    for k in COUNT_COLUMNS:
        if not is_count(stored.get(k)):
            return False, f"{k}: published {stored.get(k)!r} is not a nonnegative integer"
        if stored[k] != rep[k]:
            return False, f"{k}: expected {rep[k]}, published {stored[k]}"
    for k in ("precision", "recall", "f1", "f05"):
        if not is_number(stored.get(k)) or not close(rep[k], stored[k], 1e-12):
            return False, f"{k}: expected {rep[k]!r}, published {stored.get(k)!r}"
    ra, rb = rep.get("ap"), stored.get("ap")
    if (ra is None) != (rb is None):
        return False, f"ap: expected {ra!r}, published {rb!r}"
    if ra is not None and (not is_number(rb) or not close(ra, rb, 1e-12)):
        return False, f"ap: expected {ra!r}, published {rb!r}"
    return True, ""


def _ids(rows):
    return [x.get("region_id") if isinstance(x, dict) else None for x in rows]


def check_geometry(A, regions_spec, state, radius):
    """multiregion.check_geometry (multiregion.py:222), as checks instead of exceptions.

    Within a region: explicit tiles -> every tuning/test pair >= max(2 x radius, 1 px);
    band split -> gap >= max(radius, 1 px). Across regions of one frame (placed with
    origin_yx): windows disjoint and every tuning/test pair >= max(2 x radius, 1 px).
    Returns the "no common frame" notes, recomputed.
    """
    need = max(2.0 * radius, 1)
    placed = {}
    for fr in regions_spec:
        rid = fr["region_id"]
        st = state.get(rid)
        if st is None or "test" not in st:
            continue
        tune, test = st["tune"], st["test"]
        if "tune_rects_yxyx" in fr["split"] or "test_rects_yxyx" in fr["split"]:
            ok_g = all(separation(a, b) >= need for a in tune for b in test)
        else:
            ok_g = fr["split"]["gap"] >= max(radius, 1)
        A.add(f"region.{rid}.geometry_guard", ok_g,
              "tuning/test separation respects max(2 x radius, 1 px) (explicit) or gap >= max(radius, 1 px) (band)")
        frame, origin = fr.get("frame"), fr.get("origin_yx")
        if frame is None and origin is None:
            continue
        if (not isinstance(frame, str) or not isinstance(origin, list) or len(origin) != 2
                or not all(isinstance(v, int) and not isinstance(v, bool) for v in origin)):
            A.fail(f"region.{rid}.frame_origin", "frame and origin_yx must be a string and two integers, or both null",
                   observed=[frame, origin])
            continue
        oy, ox = origin
        h, w = st["ink"].shape
        shift = lambda t: (t[0] + oy, t[1] + oy, t[2] + ox, t[3] + ox)  # noqa: E731
        placed.setdefault(frame, []).append(
            (rid, (oy, oy + h, ox, ox + w), [shift(t) for t in tune], [shift(t) for t in test]))
    for frame, items in placed.items():
        for i, (ra, box_a, tune_a, test_a) in enumerate(items):
            for rb, box_b, tune_b, test_b in items[i + 1:]:
                A.add(f"geometry.{frame}.{ra}-{rb}.windows_disjoint", separation(box_a, box_b) >= 0,
                      "two windows of one frame must not overlap", ">= 0 px", separation(box_a, box_b))
                gaps = [separation(a, b) for tu, te in ((tune_a, test_b), (tune_b, test_a)) for a in tu for b in te]
                A.add(f"geometry.{frame}.{ra}-{rb}.tune_test_gap", all(g >= need for g in gaps),
                      "tuning tiles of one region vs test tiles of the other: >= max(2 x radius, 1 px)",
                      f">= {need:g} px", min(gaps) if gaps else None)
    notes = []
    by_pap = {}
    for fr in regions_spec:
        by_pap.setdefault(fr["papyrus_id"], []).append(fr)
    for pap, rs in by_pap.items():
        if len(rs) > 1:
            frames = {r.get("frame") for r in rs}
            if None in frames or len(frames) > 1:
                notes.append(f"papyrus {pap!r}: regions {[r['region_id'] for r in rs]} have no common frame; "
                             "overlap between them is not checkable by the engine (manifest audit T23)")
    return notes


def rederive_selection(regions_spec, state, config, weighting):
    """multiregion.freeze selection loop (multiregion.py:406-470), from tuning labels only.

    Returns (rows in candidate order, best row per method, used_for_selection per
    region). Raises ValueError where the engine's freeze would refuse.
    """
    candidates = expand_candidates(config)
    papyrus_of = {fr["region_id"]: fr["papyrus_id"] for fr in regions_spec}
    sel = [fr["region_id"] for fr in regions_spec if state[fr["region_id"]]["tune_mask"].any()]
    if not sel or not any(state[r]["tune_labels"].any() for r in sel):
        raise ValueError("tuning tiles contain no annotated ink: the engine would refuse to freeze")
    if weighting != "pooled":
        empty = [r for r in sel if not state[r]["tune_labels"].any()]
        if empty:
            raise ValueError(f"weighting {weighting!r}: tuning regions without annotated ink {empty}")
    if weighting == "papyrus":
        tuned = {papyrus_of[r] for r in sel if state[r]["tune_labels"].any()}
        tested = {fr["papyrus_id"] for fr in regions_spec if state[fr["region_id"]]["test"]}
        allp = {fr["papyrus_id"] for fr in regions_spec}
        if allp - tuned or allp - tested:
            raise ValueError(f"weighting 'papyrus': papyri without tuning ink {sorted(allp - tuned)}, "
                             f"without test tiles {sorted(allp - tested)}")
    n_thr = config.get("threshold_percentiles", 99)
    if not isinstance(n_thr, int) or isinstance(n_thr, bool) or not 1 <= n_thr <= 100:
        raise ValueError(f"threshold_percentiles must be an integer in 1..100, got {n_thr!r}")
    images = {r: {} for r in sel}
    rows, best, best_f = [], {}, {}
    for c in candidates:
        per = {}
        for r in sel:
            if c.get("source") == EXTERNAL_SOURCE:
                m = state[r].get("ext_tune", {}).get(c["map_id"])
                if m is None:
                    raise ValueError(f"external map {c['map_id']!r} not loaded for region {r}")
            else:
                key = tuple(c["layers"])
                if key not in images[r]:
                    images[r][key] = layer_mean01(state[r]["volume"], key)
                m = np.asarray(METHODS[c["method"]](images[r][key], **c["params"]), dtype=np.float64)
            mask = state[r]["tune_mask"]
            per[r] = (np.asarray(m, dtype=np.float64)[mask], state[r]["tune_labels"][mask])
        pooled = np.concatenate([s for s, _ in per.values()])
        thresholds = np.percentile(pooled, np.arange(1, n_thr + 1))
        counts = {r: counts_at(s, lab, thresholds) for r, (s, lab) in per.items()}
        best_t, best_fc = float(thresholds[0]), -1.0
        for i, t in enumerate(thresholds):
            f = aggregate_f05({r: v[i] for r, v in counts.items()}, papyrus_of, weighting)
            if f > best_fc + 1e-12:
                best_t, best_fc = float(t), float(f)
        row = {**c, "context_radius_px": candidate_radius(c, config), "threshold": best_t, "tune_f05": round(best_fc, 6)}
        rows.append(row)
        if c["method"] not in best_f or best_fc > best_f[c["method"]] + 1e-12:
            best_f[c["method"]], best[c["method"]] = best_fc, row
    return rows, best, {fr["region_id"]: fr["region_id"] in sel for fr in regions_spec}


def _row_diff(expected, published):
    """First differing key between two candidate rows (exact float equality)."""
    if not isinstance(published, dict):
        return "missing"
    for k in sorted(set(expected) | set(published)):
        if k not in expected or k not in published:
            return f"{k}: key present on one side only"
        a, b = expected[k], published[k]
        if isinstance(a, float) or isinstance(b, float):
            if not is_number(b) or float(a) != float(b):
                return f"{k}: expected {a!r}, published {b!r}"
        elif a != b:
            return f"{k}: expected {a!r}, published {b!r}"
    return ""


MODES = ("certificate", "partial", "freeze")


def run_audit(frozen_path, scores_path, data_dir, uncertainty_path=None, report_path=None, *,
              mode=None, maps_dir=None):
    """Run every check; return (ok, report dict). Never raises for a data mismatch.

    mode = "certificate" (default when scores are given): scores AND uncertainty
    are required; "partial": the uncertainty file may be missing, the report says
    it is not a certificate; "freeze" (default when scores_path is None): audit a
    frozen.json before any evaluation, reading the tuning labels only.
    """
    if mode is None:
        mode = "freeze" if scores_path is None else "certificate"
    if mode not in MODES:
        raise ValueError(f"mode must be one of {MODES}")
    if (mode == "freeze") != (scores_path is None):
        raise ValueError("freeze mode takes no scores file; the other modes need one")
    if mode == "freeze" and uncertainty_path:
        raise ValueError("freeze mode takes no uncertainty file")
    frozen = json.loads(Path(frozen_path).read_text(encoding="utf-8"))
    scores = json.loads(Path(scores_path).read_text(encoding="utf-8")) if scores_path else None
    unc = json.loads(Path(uncertainty_path).read_text(encoding="utf-8")) if uncertainty_path else None
    A = Audit()
    config = frozen.get("config", {})
    plan = config.get("uncertainty")

    # 0. mode ----------------------------------------------------------------
    if mode == "certificate":
        A.add("mode.uncertainty_supplied", unc is not None,
              "a certificate needs uncertainty.json (use --partial for a counts-only audit)")
        A.add("mode.plan_preregistered", isinstance(plan, dict),
              "a certificate needs the uncertainty plan in the frozen config")

    if plan is not None:  # any mode, freeze-only included: a freeze whose plan cannot run is not OK
        A.add("uncertainty.plan_valid", plan_is_valid(plan, config),
              "plan as the engine validates it: integer seed >= 0, integer n_resamples >= 100, distinct "
              "integer block_tiles >= 1, distinct non-repeated pairs of known methods, known weighting")

    # 1. schema -------------------------------------------------------------
    A.add("schema.engine_tag", frozen.get("engine") == "multiregion"
          and (scores is None or scores.get("engine") == "multiregion"),
          "every artifact must declare engine = multiregion")
    weighting = frozen.get("weighting")
    A.add("schema.weighting_config", weighting == config.get("selection", {}).get("weighting", "pooled"),
          "frozen weighting equals the config selection weighting",
          config.get("selection", {}).get("weighting", "pooled"), weighting)
    if scores is not None:
        A.add("schema.experiment", frozen.get("experiment") == scores.get("experiment"),
              "experiment id consistent between frozen and scores",
              frozen.get("experiment"), scores.get("experiment"))
        A.add("schema.weighting", weighting in WEIGHTINGS and scores.get("weighting") == weighting,
              "weighting known and echoed by the scores", weighting, scores.get("weighting"))
    else:
        A.add("schema.weighting", weighting in WEIGHTINGS, "weighting known", list(WEIGHTINGS), weighting)
    selected = frozen.get("selected", {})
    ext_names = set(external_grid_names(config))
    unknown = sorted(m for m in selected if m not in METHODS and m not in ext_names)
    A.add("schema.methods_known", not unknown, "every selected method is reimplemented in the auditor "
          "or is a declared external block name", sorted(list(METHODS) + sorted(ext_names)), unknown or "ok")
    if unknown:
        selected = {m: c for m, c in selected.items() if m in METHODS or m in ext_names}
    bad_ext_sel = {m: c.get("map_id") for m, c in selected.items()
                   if m in ext_names and (c.get("source") != EXTERNAL_SOURCE
                                          or c.get("map_id") not in config.get("external_maps", {}))}
    A.add("external.selected_known", not bad_ext_sel,
          "every selected external method carries source='external' and a declared map_id",
          "ok", bad_ext_sel or "ok")

    # 2. frozen digest ------------------------------------------------------
    digest = frozen_digest(frozen)
    if scores is not None:
        A.add("digest.frozen_vs_scores", scores.get("frozen_sha256") == digest,
              "scores.json must carry the digest of this exact freeze", digest, scores.get("frozen_sha256"))
    if unc is not None:
        A.add("digest.frozen_vs_uncertainty", unc.get("frozen_sha256") == digest,
              "uncertainty.json must carry the same frozen digest", digest, unc.get("frozen_sha256"))

    # 2b. external maps: manifest digest and schema (no file read yet) --------
    if config.get("external_maps") or external_grid_names(config):
        A.add("external.manifest_digest",
              frozen.get("external_maps_manifest_sha256") == external_manifest_digest(config),
              "external_maps manifest digest recomputed (external_maps.py:126-127) equals the frozen record",
              external_manifest_digest(config), frozen.get("external_maps_manifest_sha256"))
        validate_external(A, config)

    # 3. per region: config echo, raw data, tiles, tuning pixels --------------
    regions_spec = frozen.get("regions", [])
    config_regions = config.get("regions", [])
    config_split_top = config.get("split")
    rids = _ids(regions_spec)
    A.add("schema.region_ids_unique", len(set(rids)) == len(rids) and None not in rids,
          "frozen region ids are present and unique", "unique", rids)

    def _origin(cr):
        o = cr.get("origin_yx")
        return list(o) if o else None

    A.add("schema.config_echo",
          rids == _ids(config_regions)
          and all(fr.get("data_sha256") == cr.get("data_sha256")
                  and isinstance(cr.get("data_file"), str)
                  and fr.get("data_file") == Path(cr["data_file"]).name  # engine.load_npz keeps path.name
                  and fr.get("split") == cr.get("split", config_split_top)
                  and fr.get("papyrus_id") == cr.get("papyrus_id")
                  and fr.get("frame") == cr.get("frame")
                  and fr.get("origin_yx") == _origin(cr)
                  for fr, cr in zip(regions_spec, config_regions)),
          "frozen regions echo the config (ids, SHA-256, files, effective splits, papyri, frame, origin)")
    min_papyri = config.get("min_papyri", 1)

    radius = None
    try:
        radius = max(candidate_radius(c, config) for c in expand_candidates(config))
        A.add("freeze.max_context_radius", close(radius, frozen.get("max_context_radius_px", -1), 1e-12),
              "max context radius recomputed from the config grid (external context_radius_px included)",
              radius, frozen.get("max_context_radius_px"))
    except Exception as e:
        A.fail("freeze.max_context_radius", f"radius recomputation from the config grid failed: {e}")

    data_dir = Path(data_dir)
    state = {}
    for fr in regions_spec:
        rid = fr["region_id"]
        cfg = next((cr for cr in config_regions if cr.get("region_id") == rid), {})
        # freeze-only audits the tuning-only archive when declared (cloisonnement: no full archive needed)
        use_tune = (mode == "freeze") and bool(cfg.get("tune_data_file"))
        fname = cfg.get("tune_data_file") if use_tune else cfg.get("data_file")
        fsha = cfg.get("tune_data_sha256") if use_tune else cfg.get("data_sha256")
        fr_sha = fr.get("tune_data_sha256") if use_tune else fr.get("data_sha256")
        try:  # the file named by the config, checked against the SHA-256 of the config
            volume, ink, sup, sha = load_window(data_dir / fname, fsha)
        except Exception as e:
            A.fail(f"region.{rid}.data_loaded", f"raw window named by the config could not be loaded/verified: {e}")
            continue
        published_sha = scores.get("data_sha256", {}).get(rid) if scores is not None else sha
        A.add(f"region.{rid}.data_sha256", sha == fr_sha and sha == published_sha,
              "tuning-only archive SHA-256 equals the config and the frozen (freeze mode)" if use_tune
              else "data file SHA-256 equals the config, the frozen and the published one", sha,
              [fr_sha, published_sha])
        try:
            tune, test = region_tiles(fr, ink.shape)
        except Exception as e:
            A.fail(f"region.{rid}.tiles_valid", f"tile recomputation failed: {e}")
            continue
        if use_tune:  # the engine refuses tune archives carrying held-out ink (_check_tune_archive);
            # the independent auditor must catch the same defect before masking hides it
            raw_mask = tiles_mask(ink.shape, tune)
            outside_ink = int((np.asarray(ink)[~raw_mask] > 0).sum())
            A.add(f"region.{rid}.tune_archive_clean", outside_ink == 0,
                  "tuning-only archive holds no ink outside the tuning tiles", outside_ink, [0])
        tune_mask = tiles_mask(ink.shape, tune) & sup
        tune_labels = ink & tune_mask
        if mode == "freeze":  # never keep a test label in memory before the evaluation
            ink = tune_labels
        state[rid] = {"volume": volume, "ink": ink, "sup": sup, "tune": tune, "test": test,
                      "tune_mask": tune_mask, "tune_labels": tune_labels}
        A.add(f"region.{rid}.tiles_match_frozen",
              rects(test) == fr.get("test_rects_yxyx") and rects(tune) == fr.get("tune_rects_yxyx"),
              "tiles recomputed from the frozen split equal the frozen rects")
        A.add(f"region.{rid}.tile_px", int(fr["split"]["tile"]) == fr.get("tile_px"),
              "tile_px consistent with the split", int(fr["split"]["tile"]), fr.get("tile_px"))
        A.add(f"region.{rid}.tuning_pixels",
              is_count(fr.get("tune_supervised_px")) and is_count(fr.get("tune_ink_px"))
              and int(tune_mask.sum()) == fr.get("tune_supervised_px")
              and int(tune_labels.sum()) == fr.get("tune_ink_px"),
              "tuning supervised/ink pixels recomputed from the raw window",
              [int(tune_mask.sum()), int(tune_labels.sum())],
              [fr.get("tune_supervised_px"), fr.get("tune_ink_px")])
        bad_layers = [c["order"] for c in frozen.get("all_candidates_in_order", [])
                      if c.get("layers") is not None
                      and not 0 <= c["layers"][0] < c["layers"][1] <= volume.shape[0]]
        A.add(f"region.{rid}.layers_within_volume", not bad_layers,
              "every candidate's layers fit the volume Z", "ok", bad_layers or "ok")

    # 3a2. external map files (tuning maps in every mode, full maps otherwise)
    if config.get("external_maps"):
        load_external_maps(A, config, state, maps_dir, mode)

    # geometry, within and across regions (frame / origin_yx)
    if radius is not None:
        notes = check_geometry(A, regions_spec, state, radius)
        A.add("geometry.notes", notes == frozen.get("geometry_notes"),
              "'no common frame' notes recomputed (regions whose overlap is NOT checkable here)",
              notes, frozen.get("geometry_notes"))
    else:
        notes = None

    # papyrus coverage mirrored from check_papyrus_coverage (multiregion.py:314), supervision only
    cover = {}
    for fr in regions_spec:
        st = state.get(fr["region_id"])
        if st is None:
            continue
        c = cover.setdefault(fr["papyrus_id"], {"tune": 0, "test": 0})
        c["tune"] += int(st["tune_mask"].sum())
        c["test"] += int((tiles_mask(st["sup"].shape, st["test"]) & st["sup"]).sum()) if st["test"] else 0
    orphans = sorted(p for p, c in cover.items() if c["test"] and not c["tune"])
    A.add("coverage.no_orphans", not orphans,
          "no papyrus with supervised test pixels and no supervised tuning pixel", "ok", orphans or "ok")
    both = sorted(p for p, c in cover.items() if c["test"] and c["tune"])
    A.add("coverage.min_papyri", is_count(min_papyri) and min_papyri >= 1 and len(both) >= min_papyri,
          "papyri with supervised tuning AND test pixels meet min_papyri",
          f">= {min_papyri}", f"{len(both)}: {both}")

    # 3b. the selection itself, re-derived from tuning labels only ------------
    complete = len(state) == len(regions_spec) and bool(regions_spec)
    if not complete:
        A.fail("freeze.rederived", "selection not re-derived: at least one region could not be loaded")
    else:
        try:
            rows, best, used = rederive_selection(regions_spec, state, config, weighting)
            published = frozen.get("all_candidates_in_order", [])
            diffs = [f"#{i}: {d}" for i, (e, p) in enumerate(zip(rows, published)) if (d := _row_diff(e, p))]
            A.add("freeze.candidates_rederived", len(rows) == len(published) and not diffs,
                  "every candidate's threshold and tuning F0.5 re-derived (percentile grid, weighting, ties)",
                  len(rows), diffs[:5] or len(published))
            A.add("freeze.selected_methods", list(best) == list(frozen.get("selected", {})),
                  "selected methods, in order of first appearance in the grid", list(best),
                  list(frozen.get("selected", {})))
            sel_diffs = {m: d for m, row in best.items() if (d := _row_diff(row, frozen.get("selected", {}).get(m)))}
            A.add("freeze.selected_rederived", not sel_diffs,
                  "each method's selected candidate (params, layers, threshold, tune F0.5) re-derived",
                  "ok", sel_diffs or "ok")
            used_pub = {fr["region_id"]: fr.get("used_for_selection") for fr in regions_spec}
            A.add("freeze.used_for_selection", used_pub == used,
                  "regions with supervised tuning pixels are the ones used for selection", used, used_pub)
        except Exception as e:
            A.fail("freeze.rederived", f"selection re-derivation failed: {e}")

    methods = ["all_no_ink", "all_ink", *selected.keys()]
    papyrus_of = {fr["region_id"]: fr["papyrus_id"] for fr in regions_spec}
    blocks_rep = []
    if scores is not None:
        blocks_rep = _audit_scores(A, scores, regions_spec, state, selected, methods, papyrus_of, weighting,
                                   complete)
    if unc is not None:
        _audit_uncertainty(A, unc, frozen, plan, blocks_rep, papyrus_of, weighting, complete)

    ok = not A.failed
    report = {
        "tool": "audit_multiregion",
        "version": AUDIT_VERSION,
        "mode": mode,
        "certificate": ok and mode == "certificate",
        "inputs": {"frozen": str(frozen_path), "scores": str(scores_path) if scores_path else None,
                   "uncertainty": str(uncertainty_path) if uncertainty_path else None, "data_dir": str(data_dir),
                   "maps_dir": str(maps_dir) if maps_dir else None},
        "frozen_sha256_recomputed": digest,
        "geometry_not_checkable": notes,
        "n_checks": len(A.checks),
        "n_failed": len(A.failed),
        "ok": ok,
        "failed": [c["id"] for c in A.failed],
        "checks": A.checks,
    }
    if report_path:
        Path(report_path).write_text(json.dumps(report, indent=2), encoding="utf-8")
    return ok, report


def _audit_scores(A, scores, regions_spec, state, selected, methods, papyrus_of, weighting, complete):
    """Sections 4-5: recompute the evaluation; return the recomputed block entries."""
    rids = [fr["region_id"] for fr in regions_spec]
    # bijections: one published entry per region / method, no extra, no duplicate
    by_region = scores.get("by_region", [])
    A.add("schema.by_region_ids", isinstance(by_region, list) and _ids(by_region) == rids,
          "by_region lists every frozen region once, in frozen order", rids,
          _ids(by_region) if isinstance(by_region, list) else by_region)
    bc = scores.get("block_counts", {})
    A.add("schema.block_columns", bc.get("columns") == list(COUNT_COLUMNS),
          "block_counts.columns", list(COUNT_COLUMNS), bc.get("columns"))
    blocks_pub = bc.get("regions", [])
    blocks_pub = blocks_pub if isinstance(blocks_pub, list) else []
    A.add("schema.data_sha256_keys", sorted(scores.get("data_sha256", {})) == sorted(rids),
          "data_sha256 has exactly the frozen regions", sorted(rids), sorted(scores.get("data_sha256", {})))
    for key in ("pooled", "aggregate_f05"):
        A.add(f"schema.{key}_methods", list(scores.get(key, {})) == methods,
              f"{key} has exactly the baselines and the selected methods", methods, list(scores.get(key, {})))

    region_counts = {m: {} for m in methods}
    pooled_truth = {m: [] for m in methods}
    pooled_score = {m: [] for m in methods}
    scored, blocks_rep = [], []
    n_total = n_ink_total = 0
    for fr in regions_spec:
        rid = fr["region_id"]
        st = state.get(rid)
        if st is None:
            continue
        ink, sup = st["ink"], st["sup"]
        test_eval = tiles_mask(ink.shape, st["test"]) & sup
        stored_region = next((x for x in by_region if isinstance(x, dict) and x.get("region_id") == rid), None)
        if stored_region is not None:
            A.add(f"region.{rid}.papyrus_published", stored_region.get("papyrus_id") == fr["papyrus_id"],
                  "by_region papyrus equals the frozen papyrus", fr["papyrus_id"], stored_region.get("papyrus_id"))
        if not test_eval.any():
            A.add(f"region.{rid}.empty_test", stored_region is not None
                  and stored_region.get("test_pixels") == 0 and is_count(stored_region.get("test_pixels"))
                  and "scores" not in stored_region,
                  "a region without supervised test pixel is published with test_pixels = 0 and no scores")
            continue
        scored.append(rid)
        preds = {"all_no_ink": np.zeros(ink.shape, bool), "all_ink": np.ones(ink.shape, bool)}
        maps = {"all_no_ink": np.zeros(ink.shape), "all_ink": np.ones(ink.shape)}
        for m, c in selected.items():
            try:
                if c.get("source") == EXTERNAL_SOURCE:
                    got = st.get("ext_full", {}).get(c["map_id"])
                    if got is None:
                        raise ValueError("full external map not loaded (see the external.* failures above)")
                    maps[m] = got
                else:
                    maps[m] = np.asarray(METHODS[m](layer_mean01(st["volume"], c["layers"]), **c["params"]),
                                         dtype=np.float64)
            except Exception as e:
                A.fail(f"region.{rid}.{m}.score_map", f"score map could not be computed: {e}")
                maps[m] = np.zeros(ink.shape)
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
        for m in methods:
            rows = []
            for t in sup_tiles:
                sl = (slice(t[0], t[1]), slice(t[2], t[3]))
                rr = binary_scores(preds[m][sl], ink[sl], test_eval[sl])
                rows.append([int(rr[k]) for k in COUNT_COLUMNS])
            A.add(f"region.{rid}.{m}.tile_identity_recomputed",
                  np.asarray(rows, dtype=np.int64).sum(axis=0).tolist() == region_counts[m][rid].tolist(),
                  "recomputed per-tile counts add up to the recomputed region counts")
            tile_rows[m] = rows
        blocks_rep.append({"region_id": rid, "papyrus_id": fr["papyrus_id"], "tile_px": int(fr["split"]["tile"]),
                           "tiles_yxyx": rects(sup_tiles), "counts": tile_rows})
        n = int(test_eval.sum())
        n_total += n
        n_ink_total += n_ink
        # compare against the published artifacts
        if stored_region is None:
            A.fail(f"region.{rid}.published_row", "no by_region entry in scores.json")
        else:
            A.add(f"region.{rid}.totals",
                  is_count(stored_region.get("test_pixels")) and is_count(stored_region.get("test_ink_pixels"))
                  and stored_region.get("test_pixels") == n and stored_region.get("test_ink_pixels") == n_ink
                  and stored_region.get("test_prevalence") == round(n_ink / n, 6),
                  "test pixels, ink pixels and prevalence recomputed",
                  [n, n_ink, round(n_ink / n, 6)],
                  [stored_region.get("test_pixels"), stored_region.get("test_ink_pixels"),
                   stored_region.get("test_prevalence")])
            stored_scores = stored_region.get("scores", {})
            A.add(f"region.{rid}.methods", list(stored_scores) == methods,
                  "by_region scores have exactly the baselines and the selected methods", methods, list(stored_scores))
            for m in methods:
                ok_s, why = _same_scores_row(scores_rep[m], stored_scores.get(m))
                A.add(f"region.{rid}.{m}.scores", ok_s, f"published region row reproduced ({m})" + (f": {why}" if why else ""))
        matches = [x for x in blocks_pub if isinstance(x, dict) and x.get("region_id") == rid]
        if len(matches) != 1:
            A.fail(f"region.{rid}.published_blocks", f"expected exactly one block_counts entry, found {len(matches)}")
            continue
        stored_blocks = matches[0]
        A.add(f"region.{rid}.block_entry",
              stored_blocks.get("papyrus_id") == fr["papyrus_id"]
              and sorted(stored_blocks) == sorted(["region_id", "papyrus_id", "tile_px", "tiles_yxyx",
                                                   "test_tiles_without_supervision", "counts"])
              and list(stored_blocks.get("counts", {})) == methods,
              "block entry: frozen papyrus, known keys only, exactly the evaluated methods")
        A.add(f"region.{rid}.sup_tiles",
              stored_blocks.get("tiles_yxyx") == rects(sup_tiles)
              and is_count(stored_blocks.get("test_tiles_without_supervision"))
              and stored_blocks.get("test_tiles_without_supervision") == len(st["test"]) - len(sup_tiles)
              and is_count(stored_blocks.get("tile_px"))
              and stored_blocks.get("tile_px") == int(fr["split"]["tile"]),
              "supervised test tiles, their rects and the unsupervised count reproduced")
        for m in methods:
            rows_stored = stored_blocks.get("counts", {}).get(m)
            A.add(f"region.{rid}.{m}.per_tile_counts", is_count_rows(rows_stored) and rows_stored == tile_rows[m],
                  "per-tile counts recomputed pixel by pixel (integers only)", tile_rows[m], rows_stored)
    extra = sorted({x.get("region_id") if isinstance(x, dict) else repr(x) for x in blocks_pub} - set(scored),
                   key=str)
    A.add("schema.block_regions", _ids(blocks_pub) == scored,
          "block_counts lists every scored region once, in frozen order, and nothing else",
          scored, extra or _ids(blocks_pub))

    # 5. aggregates ----------------------------------------------------------
    A.add("totals.test_pixels", is_count(scores.get("test_pixels")) and scores.get("test_pixels") == n_total,
          "total test pixels recomputed", n_total, scores.get("test_pixels"))
    A.add("totals.test_ink_pixels", is_count(scores.get("test_ink_pixels")) and scores.get("test_ink_pixels") == n_ink_total,
          "total test ink pixels recomputed", n_ink_total, scores.get("test_ink_pixels"))
    A.add("totals.prevalence",
          scores.get("test_prevalence") == (round(n_ink_total / n_total, 6) if n_total else None),
          "total prevalence recomputed",
          round(n_ink_total / n_total, 6) if n_total else None, scores.get("test_prevalence"))
    if not complete:
        A.fail("totals.complete", "aggregates not certified: at least one region could not be recomputed")
    paps = sorted({papyrus_of[rid] for rid in scored})
    A.add("schema.by_papyrus_keys", sorted(scores.get("by_papyrus", {})) == paps
          and all(list(v) == methods for v in scores.get("by_papyrus", {}).values() if isinstance(v, dict)),
          "by_papyrus has exactly the scored papyri, each with exactly the evaluated methods",
          paps, sorted(scores.get("by_papyrus", {})))
    for m in methods:
        tot = np.sum([region_counts[m][rid] for rid in scored], axis=0) if scored else np.zeros(4, np.int64)
        row = binary_scores_from_counts(tot)
        if m in selected and scored:
            truth = np.concatenate(pooled_truth[m])
            row["ap"] = average_precision_tied(truth, np.concatenate(pooled_score[m])) if truth.any() else None
        ok_s, why = _same_scores_row(row, scores.get("pooled", {}).get(m))
        A.add(f"pooled.{m}.scores", ok_s, f"pooled row reproduced ({m})" + (f": {why}" if why else ""))
        agg = round(aggregate_f05(region_counts[m], papyrus_of, weighting, scored), 6) if scored else None
        pub = scores.get("aggregate_f05", {}).get(m)
        A.add(f"aggregate.{m}.f05", is_number(pub) and pub == agg,
              "aggregated F0.5 recomputed under the frozen weighting", agg, pub)
        for pap in paps:
            rs = [rid for rid in scored if papyrus_of[rid] == pap]
            rowp = binary_scores_from_counts(np.sum([region_counts[m][rid] for rid in rs], axis=0))
            ok_s, why = _same_scores_row(rowp, scores.get("by_papyrus", {}).get(pap, {}).get(m))
            A.add(f"papyrus.{pap}.{m}.scores", ok_s,
                  f"by-papyrus row reproduced ({pap}/{m})" + (f": {why}" if why else ""))
    return blocks_rep


def plan_is_valid(plan, config) -> bool:
    """engine.validate_uncertainty_plan (engine.py:299) + multiregion.validate_uncertainty_plan (multiregion.py:388)."""
    if not isinstance(plan, dict):
        return False
    seed, n_res, sizes = plan.get("seed"), plan.get("n_resamples"), plan.get("block_tiles")
    known = ({b.get("method") for b in config.get("grid", [])
              if isinstance(b, dict) and b.get("method") != EXTERNAL_SOURCE}
             | set(external_grid_names(config)) | {"all_ink", "all_no_ink"})
    pairs = [plan.get("primary")] + list(plan.get("secondary", []) or [])
    ok_pairs = all(isinstance(p, list) and len(p) == 2 and p[0] != p[1] and set(p) <= known for p in pairs)
    return bool(is_count(seed) and is_count(n_res) and n_res >= 100
                and isinstance(sizes, list) and sizes and len(set(sizes)) == len(sizes)
                and all(is_count(k) and k >= 1 for k in sizes)
                and ok_pairs and len({tuple(p) for p in pairs}) == len(pairs)
                and plan.get("weighting", config.get("selection", {}).get("weighting", "pooled")) in WEIGHTINGS)


def _audit_uncertainty(A, unc, frozen, plan, blocks_rep, papyrus_of, weighting, complete):
    """Section 6: every bootstrap row, re-run on the RECOMPUTED blocks (never the published ones)."""
    A.add("uncertainty.plan_present", isinstance(plan, dict),
          "the frozen config must contain the pre-registered uncertainty plan")
    if not isinstance(plan, dict):
        return
    A.add("uncertainty.schema", unc.get("engine") == "multiregion" and unc.get("experiment") == frozen.get("experiment"),
          "uncertainty.json declares engine = multiregion and the frozen experiment")
    A.add("uncertainty.plan_echo", unc.get("plan") == plan, "uncertainty.json echoes the frozen plan verbatim")
    uw = plan.get("weighting", weighting)
    A.add("uncertainty.weighting", unc.get("weighting") == uw,
          "uncertainty weighting consistent with the plan", uw, unc.get("weighting"))
    seed, n_res, sizes = plan.get("seed"), plan.get("n_resamples"), plan.get("block_tiles")
    if not plan_is_valid(plan, frozen.get("config", {})):
        return  # already reported as uncertainty.plan_valid
    if not complete:
        A.fail("uncertainty.complete", "bootstrap not certified: at least one region could not be recomputed")
        return
    pairs = [("primary", plan["primary"])] + [("secondary", p) for p in plan.get("secondary", [])]
    analyses = unc.get("analyses", [])
    expected_rows = len(sizes) * len(pairs)
    A.add("uncertainty.rows_count", isinstance(analyses, list) and len(analyses) == expected_rows,
          "one analysis row per block size and comparison, nothing else", expected_rows,
          len(analyses) if isinstance(analyses, list) else analyses)
    idx = 0
    for k in sizes:
        for role, (cand, ref) in pairs:
            cid = f"uncertainty.k{k}.{role}.{cand}-vs-{ref}"
            row = analyses[idx] if isinstance(analyses, list) and idx < len(analyses) else None
            idx += 1
            if not isinstance(row, dict):
                A.fail(cid, "missing analysis row in uncertainty.json")
                continue
            try:
                a = {b["region_id"]: regroup(b, k, cand) for b in blocks_rep}
                bb = {b["region_id"]: regroup(b, k, ref) for b in blocks_rep}
                rep = stratified_paired_bootstrap(a, bb, papyrus_of, uw, seed=seed, n_resamples=n_res)
                pct = row.get("percentile_95")
                ok_r = (isinstance(pct, list) and len(pct) == 2 and all(is_number(v) for v in pct)
                        and is_number(row.get("delta_f05"))
                        and close(rep["delta_f05"], row["delta_f05"], 1e-12)
                        and close(rep["percentile_95"][0], pct[0], 1e-12)
                        and close(rep["percentile_95"][1], pct[1], 1e-12)
                        and row.get("n_resamples") == n_res and row.get("seed") == seed
                        and row.get("weighting") == uw
                        and row.get("n_blocks") == rep["n_blocks"]
                        and row.get("n_blocks_total") == sum(rep["n_blocks"].values())
                        and row.get("role") == role and row.get("candidate") == cand
                        and row.get("reference") == ref and row.get("block_tiles") == k)
                by_r = row.get("by_region")
                ok_r = ok_r and isinstance(by_r, dict) and list(by_r) == list(a)
                for rid in a:
                    d = by_r.get(rid, {}) if isinstance(by_r, dict) else {}
                    dr = float(f05_of(a[rid].sum(axis=0)) - f05_of(bb[rid].sum(axis=0)))
                    ok_r = ok_r and d.get("n_blocks") == len(a[rid]) and is_number(d.get("delta_f05")) \
                        and close(dr, d["delta_f05"], 1e-12)
                lo, hi = rep["percentile_95"]
                ok_r = ok_r and row.get("reading") == ("interval above zero" if lo > 0 else
                                                       "interval below zero" if hi < 0 else "interval contains zero")
                ok_r = ok_r and (("warning" in row) == (sum(rep["n_blocks"].values()) < MIN_BLOCKS_WARNING))
                A.add(cid, ok_r, "bootstrap row reproduced from the recomputed blocks "
                                 "(same seed, same RNG consumption, per-region deltas, reading, warning)")
            except Exception as e:
                A.fail(cid, f"bootstrap reproduction failed: {e}")


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(description=__doc__,
                                 formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--frozen", required=True, help="frozen.json produced by run_multiregion.py freeze")
    ap.add_argument("--scores", help="scores.json produced by run_multiregion.py evaluate")
    ap.add_argument("--uncertainty", help="uncertainty.json produced by run_multiregion.py uncertainty")
    ap.add_argument("--data-dir", required=True, help="directory holding the regions' npz windows")
    ap.add_argument("--maps-dir", help="directory holding the external maps (.npy) when the frozen "
                    "config declares external_maps (tuning maps in --freeze-only, full maps otherwise)")
    ap.add_argument("--report", help="write the full check list to this JSON file")
    group = ap.add_mutually_exclusive_group()
    group.add_argument("--partial", action="store_true",
                       help="accept a missing --uncertainty; the result is NOT a certificate")
    group.add_argument("--freeze-only", action="store_true",
                       help="audit frozen.json before the evaluation (T33): reads tuning labels only")
    args = ap.parse_args(argv)
    if args.freeze_only and (args.scores or args.uncertainty):
        ap.error("--freeze-only takes neither --scores nor --uncertainty")
    if not args.freeze_only and not args.scores:
        ap.error("--scores is required (or --freeze-only before the evaluation)")
    mode = "freeze" if args.freeze_only else "partial" if args.partial else "certificate"
    ok, report = run_audit(args.frozen, args.scores, args.data_dir, args.uncertainty, args.report, mode=mode,
                           maps_dir=args.maps_dir)
    print(f"audit_multiregion {AUDIT_VERSION} [{mode}]: "
          f"{report['n_checks'] - report['n_failed']}/{report['n_checks']} checks passed")
    print(f"frozen SHA-256 (recomputed): {report['frozen_sha256_recomputed']}")
    for note in report["geometry_not_checkable"] or []:
        print(f"  NOTE {note}")
    for c in report["checks"]:
        if not c["ok"]:
            extra = ""
            if "expected" in c:
                extra = f" (expected={c['expected']!r}, observed={c.get('observed')!r})"
            print(f"  FAIL {c['id']}: {c['detail']}{extra}")
    if not ok:
        print("AUDIT FAILED")
    elif mode == "certificate":
        print("AUDIT OK")
    else:
        print(f"AUDIT OK ({mode} audit, not a certificate of the results)")
    return 0 if ok else 1


if __name__ == "__main__":
    sys.exit(main())
