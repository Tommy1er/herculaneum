"""Experiment engine for real data: freeze on the tuning region, score the test once.

This generalises the two-step H001 protocol (``experiments/H001-ink-baseline``)
so that any method of the registry below can be run on any window delivered
as an ``.npz`` file (acquisition, SHA-256 manifests and environments are the
T17 pipeline's job, not this module's).

Data contract (same as H001): an ``.npz`` with
    ``volume``      uint8, shape (Z, H, W)  — surface volume layers;
    ``ink``         0/1 or bool, shape (H, W) — reference ink labels;
    ``supervision`` 0/1 or bool, shape (H, W) — pixels where labels are usable.

Guarantees enforced in code, not only in prose:

* ``freeze`` never receives the test labels: it works on a copy of ``ink``
  where every pixel outside the tuning tiles is erased (``tuning_labels``).
  Changing test labels cannot change the frozen file (tested).
* the split gap must cover the largest context radius of every candidate,
  otherwise ``freeze`` refuses (no silent leakage through filters);
* ``evaluate`` checks the data SHA-256 and the split against the frozen file,
  and refuses to overwrite an existing score file (one test pass).

Threshold rule (T05 criterion, as in H001): per candidate, thresholds at the
1st..99th percentiles of the tuning scores, prediction = ``score > t``, keep
the best full-precision F0.5; per method, the first candidate in listed order
wins ties. Test reports P/R/F1/F0.5 with raw counts, AP and trivial baselines.
AP is tie-aware (``metrics.average_precision_tied``): uint8 layers give
heavily quantized scores, and index-order tie breaking would make AP depend
on where the ink lies in the raster.

Uncertainty (T16): ``evaluate`` also stores TP/FP/FN/TN per supervised test
tile and per method, on the same tiles and supervision mask for every method
(negative-only tiles kept), and checks that they add up to the global counts.
The optional ``uncertainty`` section of the config (seed, number of
resamples, block sizes in tiles, primary and secondary comparisons) is
validated by ``freeze`` and therefore frozen before the test is read;
``uncertainty`` then runs the paired block bootstrap of
``herculaneum.spatial_uncertainty`` on those counts, as pre-registered.
"""

from __future__ import annotations

import hashlib
import itertools
import json
import subprocess
from dataclasses import dataclass
from importlib import metadata
from pathlib import Path
from typing import Callable

import numpy as np
from scipy.ndimage import gaussian_filter

from . import baselines
from .rank_method import rank_context_radius, rank_score
from .metrics import as_binary, average_precision_tied, binary_scores
from .tiles import spatial_split, tiles_mask

__all__ = [
    "METHODS",
    "WindowData",
    "load_npz",
    "expand_grid",
    "context_radius",
    "score_map",
    "tuning_labels",
    "freeze",
    "evaluate",
    "check_window",
    "validate_uncertainty_plan",
    "uncertainty",
]

ROOT = Path(__file__).resolve().parents[2]
C1_TRUNCATE = 3.0  # H001 C1 kernel radius = 3 sigma
SCIPY_TRUNCATE = 4.0  # scipy default, used by the GLM baselines


# ---------------------------------------------------------------- data -----

@dataclass(frozen=True)
class WindowData:
    volume: np.ndarray  # (Z, H, W) uint8
    ink: np.ndarray  # (H, W) bool
    supervision: np.ndarray  # (H, W) bool
    sha256: str
    name: str

    @property
    def shape(self) -> tuple[int, int]:
        return self.ink.shape


def file_sha256(path: Path) -> str:
    h = hashlib.sha256()
    with open(path, "rb") as f:
        for block in iter(lambda: f.read(1 << 20), b""):
            h.update(block)
    return h.hexdigest()


def load_npz(path: Path | str, expected_sha256: str | None = None) -> WindowData:
    """Load a window and check its layout (and its SHA-256 if given)."""
    path = Path(path)
    sha = file_sha256(path)
    if expected_sha256 is not None and sha != expected_sha256:
        raise ValueError(f"{path.name}: SHA-256 {sha} differs from the expected {expected_sha256}")
    with np.load(path) as d:
        volume = d["volume"]
        ink = as_binary(d["ink"], "ink")
        sup = as_binary(d["supervision"], "supervision")
    if volume.dtype != np.uint8 or volume.ndim != 3:
        raise ValueError(f"volume: expected uint8 (Z, H, W), got {volume.dtype} {volume.shape}")
    if ink.shape != volume.shape[1:] or sup.shape != ink.shape:
        raise ValueError("ink/supervision must have the (H, W) shape of the volume layers")
    return WindowData(volume, ink, sup, sha, path.name)


# ------------------------------------------------------------- methods -----
# Each method: (score function on a 2D image in [0, 1], context radius in px).
# Scores: higher = more likely ink. ``polarity`` (+1/-1) is a parameter of the
# intensity methods because carbon ink may be brighter or darker.

def _b1(img, polarity: int = 1):
    return polarity * img


def _c1(img, sigma: float, polarity: int = 1):
    return polarity * (img - gaussian_filter(img, sigma, truncate=C1_TRUNCATE))


def _polarized(img, polarity: int):
    """GLM background subtraction detects ink DARKER than its surroundings
    (polarity -1, its native behaviour). Polarity +1 runs it on the inverted
    image, i.e. detects ink BRIGHTER than its surroundings (same convention
    as B1/C1: +1 = ink brighter)."""
    if polarity not in (1, -1):
        raise ValueError("polarity must be 1 or -1")
    return img if polarity == -1 else 1.0 - img


def _glm_background(img, sigma_background: float = 6.0, ink_scale: float = 0.12, polarity: int = -1):
    return baselines.background_subtraction(sigma_background, ink_scale)(_polarized(img, polarity))


def _glm_texture(img, sigma: float = 2.0, scale: float = 0.10):
    return baselines.texture_energy(sigma, scale)(img)


def _glm_combination(img, sigma_background: float = 6.0, ink_scale: float = 0.12,
                     sigma: float = 2.0, scale: float = 0.10, polarity: int = -1):
    if polarity == -1:  # native GLM combination, unchanged
        return baselines.mean_combination(
            baselines.background_subtraction(sigma_background, ink_scale),
            baselines.texture_energy(sigma, scale),
        )(img)
    bg = baselines.background_subtraction(sigma_background, ink_scale)(_polarized(img, polarity))
    return (bg + baselines.texture_energy(sigma, scale)(img)) / 2.0


def _glm_norm_contrast(img, sigma_background: float = 6.0, sigma_noise: float = 2.0,
                       z_scale: float = 8.0, std_floor: float = 1e-4, polarity: int = -1):
    return baselines.normalized_contrast(sigma_background, sigma_noise, z_scale, std_floor)(
        _polarized(img, polarity)
    )


METHODS: dict[str, tuple[Callable, Callable[..., float]]] = {
    "B1": (_b1, lambda **p: 0.0),
    "C1": (_c1, lambda sigma, **p: C1_TRUNCATE * sigma),
    "glm_background": (_glm_background,
                       lambda sigma_background=6.0, **p: SCIPY_TRUNCATE * sigma_background),
    "glm_texture": (_glm_texture, lambda sigma=2.0, **p: SCIPY_TRUNCATE * sigma),
    "glm_combination": (_glm_combination,
                        lambda sigma_background=6.0, sigma=2.0, **p:
                        SCIPY_TRUNCATE * max(sigma_background, sigma)),
    "glm_norm_contrast": (_glm_norm_contrast,
                          lambda sigma_background=6.0, sigma_noise=2.0, **p:
                          SCIPY_TRUNCATE * max(sigma_background, sigma_noise)),
    "rank": (rank_score, rank_context_radius),
}


def expand_grid(grid: list[dict]) -> list[dict]:
    """Expand ``[{"method", "layers": [[z0, z1], ...], "params": {name: [values]}}]``
    into an ordered list of candidates (order = listed order; it decides ties)."""
    out = []
    for block in grid:
        method = block["method"]
        if method not in METHODS:
            raise ValueError(f"unknown method {method!r}; known: {sorted(METHODS)}")
        names = list(block.get("params", {}))
        values = [block["params"][n] for n in names]
        for layers in block["layers"]:
            for combo in itertools.product(*values):
                out.append({"order": len(out), "method": method,
                            "layers": [int(layers[0]), int(layers[1])],
                            "params": dict(zip(names, combo))})
    return out


def context_radius(candidate: dict) -> float:
    return float(METHODS[candidate["method"]][1](**candidate["params"]))


def layer_mean01(volume: np.ndarray, layers) -> np.ndarray:
    """Mean of layers [z0, z1) rescaled to [0, 1] by the fixed factor 1/255."""
    z0, z1 = layers
    if not 0 <= z0 < z1 <= volume.shape[0]:
        raise ValueError(f"layers {layers} outside the volume (Z = {volume.shape[0]})")
    return volume[z0:z1].mean(axis=0, dtype=np.float64) / 255.0


def score_map(volume: np.ndarray, candidate: dict, cache: dict | None = None) -> np.ndarray:
    key = tuple(candidate["layers"])
    if cache is not None and key in cache:
        img = cache[key]
    else:
        img = layer_mean01(volume, key)
        if cache is not None:
            cache[key] = img
    return np.asarray(METHODS[candidate["method"]][0](img, **candidate["params"]), dtype=np.float64)


# ------------------------------------------------------------ protocol -----

def _split(shape, split: dict):
    tune, test = spatial_split(shape, split["tile"], test_fraction=split["test_fraction"],
                               axis=split["axis"], gap=split["gap"])
    if not tune or not test:
        raise ValueError(f"split gives {len(tune)} tuning and {len(test)} test tiles; both must be > 0")
    return tune, test


def _rects(tiles):
    return [[t.y0, t.x0, t.y1, t.x1] for t in tiles]


def tuning_labels(data: WindowData, split: dict) -> tuple[np.ndarray, np.ndarray]:
    """Return (labels, eval_mask) restricted to the tuning tiles.

    Every label outside the tuning tiles is erased: the caller cannot read
    test labels from what this returns.
    """
    tune, _ = _split(data.shape, split)
    eval_mask = tiles_mask(data.shape, tune) & data.supervision
    return data.ink & eval_mask, eval_mask


def best_threshold(scores: np.ndarray, labels: np.ndarray, n: int = 99) -> tuple[float, float]:
    """Best F0.5 over thresholds at percentiles 1..n (pred = score > t); first best wins."""
    thresholds = np.percentile(scores, np.arange(1, n + 1))
    pos, neg = np.sort(scores[labels]), np.sort(scores[~labels])
    best_t, best_f = float(thresholds[0]), -1.0
    for t in thresholds:
        tp = pos.size - np.searchsorted(pos, t, side="right")
        fp = neg.size - np.searchsorted(neg, t, side="right")
        p = tp / (tp + fp) if tp + fp else 0.0
        r = tp / pos.size if pos.size else 0.0
        f = 1.25 * p * r / (0.25 * p + r) if (0.25 * p + r) else 0.0
        if f > best_f + 1e-12:
            best_t, best_f = float(t), float(f)
    return best_t, best_f


def frozen_digest(frozen: dict) -> str:
    """SHA-256 of the frozen selection as canonical JSON (binds scores to one exact freeze)."""
    blob = json.dumps(frozen, sort_keys=True, separators=(",", ":"), ensure_ascii=True)
    return hashlib.sha256(blob.encode("ascii")).hexdigest()


def git_hash() -> str:
    try:
        return subprocess.run(["git", "-C", str(ROOT), "rev-parse", "HEAD"], capture_output=True,
                              text=True, check=True).stdout.strip()
    except (OSError, subprocess.CalledProcessError):
        return "unknown"


def git_dirty() -> bool | None:
    """True if tracked files differ from HEAD (the recorded commit is then not the code that ran)."""
    try:
        out = subprocess.run(["git", "-C", str(ROOT), "status", "--porcelain", "--untracked-files=no"],
                             capture_output=True, text=True, check=True).stdout
    except (OSError, subprocess.CalledProcessError):
        return None
    return bool(out.strip())


def _versions() -> dict:
    return {p: metadata.version(p) for p in ("numpy", "scipy")}


BASELINES = ("all_ink", "all_no_ink")
MIN_BLOCKS_WARNING = 20


def validate_uncertainty_plan(config: dict) -> dict | None:
    """Check the optional ``uncertainty`` section before anything is frozen.

    ``{"seed": int, "n_resamples": int >= 100, "block_tiles": [1, 2, ...],
       "primary": [candidate, reference], "secondary": [[candidate, reference], ...]}``
    ``block_tiles``: a block is k x k split tiles (first value = main analysis,
    others = sensitivity). Method names must be in the grid or be a trivial
    baseline (``all_ink``, ``all_no_ink``).
    """
    plan = config.get("uncertainty")
    if plan is None:
        return None
    known = {b["method"] for b in config["grid"]} | set(BASELINES)
    seed, n = plan.get("seed"), plan.get("n_resamples")
    if not isinstance(seed, int) or isinstance(seed, bool) or seed < 0:
        raise ValueError("uncertainty.seed must be a nonnegative integer")
    if not isinstance(n, int) or isinstance(n, bool) or n < 100:
        raise ValueError("uncertainty.n_resamples must be an integer >= 100")
    sizes = plan.get("block_tiles")
    if (not isinstance(sizes, list) or not sizes or len(set(sizes)) != len(sizes)
            or not all(isinstance(k, int) and not isinstance(k, bool) and k >= 1 for k in sizes)):
        raise ValueError("uncertainty.block_tiles must be a non-empty list of distinct integers >= 1")
    pairs = [plan.get("primary")] + list(plan.get("secondary", []))
    for pair in pairs:
        if (not isinstance(pair, list) or len(pair) != 2 or pair[0] == pair[1]
                or not set(pair) <= known):
            raise ValueError(f"uncertainty comparison {pair!r}: expected two distinct methods "
                             f"among {sorted(known)}")
    if len({tuple(p) for p in pairs}) != len(pairs):
        raise ValueError("uncertainty comparisons must not repeat")
    return plan


def check_window(data: WindowData, config: dict) -> dict:
    """Pre-flight check of a window against a config, without reading test labels.

    Validates the grid, layers, gap and uncertainty plan exactly as ``freeze``
    would, and reports the split geometry. Only tuning labels are counted.
    """
    candidates = expand_grid(config["grid"])
    for c in candidates:
        z0, z1 = c["layers"]
        if not 0 <= z0 < z1 <= data.volume.shape[0]:
            raise ValueError(f"candidate {c['order']}: layers {c['layers']} outside Z = {data.volume.shape[0]}")
    split = config["split"]
    radius = max(context_radius(c) for c in candidates)
    if split["gap"] < radius:
        raise ValueError(f"split gap {split['gap']} px < largest context radius {radius:g} px")
    plan = validate_uncertainty_plan(config)
    tune, test = _split(data.shape, split)
    labels_tune, tune_mask = tuning_labels(data, split)
    test_sup = [int(data.supervision[t.slice()].sum()) for t in test]
    warnings = []
    if not labels_tune.any():
        warnings.append("tuning tiles contain no annotated ink: freeze will refuse")
    if plan is not None:
        for k in plan["block_tiles"]:
            n_blocks = len(_group_tiles(_rects([t for t, n in zip(test, test_sup) if n]),
                                        split["tile"], k))
            if n_blocks < MIN_BLOCKS_WARNING:
                warnings.append(f"block_tiles={k}: only {n_blocks} supervised test blocks "
                                f"(< {MIN_BLOCKS_WARNING}); the percentile interval will be crude")
    return {
        "data_file": data.name,
        "data_sha256": data.sha256,
        "volume_shape": list(data.volume.shape),
        "candidates": len(candidates),
        "max_context_radius_px": radius,
        "tune_tiles": len(tune),
        "test_tiles": len(test),
        "test_tiles_supervised": sum(1 for n in test_sup if n),
        "tune_supervised_px": int(tune_mask.sum()),
        "tune_ink_px": int(labels_tune.sum()),
        "test_supervised_px": int(sum(test_sup)),
        "warnings": warnings,
    }


def freeze(data: WindowData, config: dict) -> dict:
    """Select, per method, a configuration and threshold on tuning pixels only."""
    from . import go_lock
    if go_lock.required(config):
        raise go_lock.GoLockError('"go_lock": "required" is for multi-region freezes scored through the lock')
    split = config["split"]
    validate_uncertainty_plan(config)
    candidates = expand_grid(config["grid"])
    radius = max(context_radius(c) for c in candidates)
    if split["gap"] < radius:
        raise ValueError(f"split gap {split['gap']} px < largest context radius {radius:g} px: "
                         "tuning and test scores could share raw pixels")
    labels_tune, eval_mask = tuning_labels(data, split)
    labels = labels_tune[eval_mask]
    if not labels.any():
        raise ValueError("tuning tiles contain no annotated ink: selection suspended (protocol)")
    n_thr = int(config.get("threshold_percentiles", 99))

    cache: dict = {}
    tried, best, best_f = [], {}, {}
    for c in candidates:
        s = score_map(data.volume, c, cache)[eval_mask]
        t, f = best_threshold(s, labels, n_thr)
        row = {**c, "context_radius_px": context_radius(c), "threshold": t, "tune_f05": round(f, 6)}
        tried.append(row)
        if c["method"] not in best_f or f > best_f[c["method"]] + 1e-12:
            best_f[c["method"]], best[c["method"]] = f, row
    tune, test = _split(data.shape, split)
    return {
        "experiment": config["experiment"],
        "data_file": data.name,
        "data_sha256": data.sha256,
        "code_commit_at_freeze": git_hash(),
        "code_dirty_at_freeze": git_dirty(),
        "config": config,
        "split": {**split, "max_context_radius_px": radius,
                  "tune_rects_yxyx": _rects(tune), "test_rects_yxyx": _rects(test),
                  "tune_supervised_px": int(eval_mask.sum()), "tune_ink_px": int(labels.sum())},
        "selection_rule": f"max full-precision F0.5 on tuning pixels; thresholds at percentiles "
                          f"1..{n_thr} of tuning scores; prediction = score > threshold; "
                          "first candidate in listed order wins ties",
        "selected": best,
        "all_candidates_in_order": tried,
        "dependency_versions": _versions(),
    }


def evaluate(data: WindowData, frozen: dict, out: Path | str | None = None) -> dict:
    """Score the frozen selection once on the test tiles.

    If ``out`` is given, the result is written there and an existing file is
    never overwritten (one test pass per frozen selection).
    """
    from . import go_lock  # local import: go_lock is optional for this engine
    if go_lock.required(frozen.get("config", {})):
        raise go_lock.GoLockError('this freeze has "go_lock": "required": the single-window engine cannot '
                                  "score it; use `python scripts/go_lock.py evaluate` (multi-region)")
    if out is not None and Path(out).exists():
        raise FileExistsError(f"{out} already exists: the test region has already been scored")
    if frozen["data_sha256"] != data.sha256:
        raise ValueError("data file does not match the frozen selection (SHA-256)")
    split = frozen["config"]["split"]
    _, test = _split(data.shape, split)
    if _rects(test) != frozen["split"]["test_rects_yxyx"]:
        raise ValueError("split differs from the frozen one")
    test_eval = tiles_mask(data.shape, test) & data.supervision
    if not test_eval.any():
        raise ValueError("test set is empty: no score (protocol)")
    n_ink = int((data.ink & test_eval).sum())

    # Per-tile counts for the paired block bootstrap (T16): same tiles and
    # supervision mask for every method; negative-only tiles are kept.
    blocks = [t for t in test if data.supervision[t.slice()].any()]
    preds = {"all_no_ink": np.zeros(data.shape, bool), "all_ink": np.ones(data.shape, bool)}
    scores = {k: binary_scores(p, data.ink, test_eval) for k, p in preds.items()}
    cache: dict = {}
    for method, c in frozen["selected"].items():
        s = score_map(data.volume, c, cache)
        preds[method] = s > c["threshold"]
        row = binary_scores(preds[method], data.ink, test_eval)
        row["ap"] = average_precision_tied(data.ink[test_eval], s[test_eval]) if n_ink else None
        row["config"] = {k: c[k] for k in ("layers", "params", "threshold", "tune_f05")}
        scores[method] = row
    block_counts = {}
    for method, pred in preds.items():
        rows = []
        for t in blocks:
            r = binary_scores(pred[t.slice()], data.ink[t.slice()], test_eval[t.slice()])
            rows.append([int(r[k]) for k in ("tp", "fp", "fn", "tn")])
        total = np.asarray(rows, dtype=np.int64).sum(axis=0).tolist()
        if total != [int(scores[method][k]) for k in ("tp", "fp", "fn", "tn")]:
            raise AssertionError(f"{method}: per-tile counts do not add up to the global counts")
        block_counts[method] = rows
    n = int(test_eval.sum())
    result = {
        "experiment": frozen["experiment"],
        "data_sha256": data.sha256,
        "frozen_commit": frozen["code_commit_at_freeze"],
        "frozen_sha256": frozen_digest(frozen),
        "code_commit_at_evaluation": git_hash(),
        "code_dirty_at_evaluation": git_dirty(),
        "test_pixels": n,
        "test_ink_pixels": n_ink,
        "test_prevalence": round(n_ink / n, 6),
        "zero_denominator_cases": [k for k, v in scores.items() if v["tp"] + v["fp"] == 0],
        "scores": scores,
        "block_counts": {
            "columns": ["tp", "fp", "fn", "tn"],
            "tile_px": split["tile"],
            "tiles_yxyx": _rects(blocks),
            "test_tiles_without_supervision": len(test) - len(blocks),
            "counts": block_counts,
        },
        "dependency_versions": _versions(),
    }
    _write_once(result, out)
    return result


def _write_once(obj: dict, out: Path | str | None) -> None:
    if out is None:
        return
    out = Path(out)
    out.parent.mkdir(parents=True, exist_ok=True)
    with open(out, "x", encoding="utf-8") as f:  # "x": fail if it exists or was created meanwhile
        json.dump(obj, f, indent=2)


def _group_tiles(rects: list, tile: int, k: int) -> list[list[int]]:
    """Group tile indices into blocks of k x k tiles (absolute tile grid)."""
    groups: dict = {}
    for i, (y0, x0, _, _) in enumerate(rects):
        groups.setdefault((y0 // (tile * k), x0 // (tile * k)), []).append(i)
    return [groups[g] for g in sorted(groups)]


def uncertainty(frozen: dict, scores: dict, out: Path | str | None = None) -> dict:
    """Run the pre-registered paired block bootstrap on the stored per-tile counts.

    Everything (seed, resamples, block sizes, comparisons) comes from the
    frozen config: nothing can be chosen after the test has been read.
    """
    from .spatial_uncertainty import paired_block_f05  # T16 module

    if out is not None and Path(out).exists():
        raise FileExistsError(f"{out} already exists")
    plan = validate_uncertainty_plan(frozen["config"])
    if plan is None:
        raise ValueError("the frozen config has no uncertainty plan: nothing was pre-registered")
    if (scores["data_sha256"] != frozen["data_sha256"]
            or scores.get("frozen_sha256") != frozen_digest(frozen)):
        raise ValueError("scores do not come from this frozen selection (frozen SHA-256 differs)")
    bc = scores["block_counts"]
    counts = {m: np.asarray(v, dtype=np.int64) for m, v in bc["counts"].items()}
    pairs = [("primary", plan["primary"])] + [("secondary", p) for p in plan.get("secondary", [])]
    analyses = []
    for k in plan["block_tiles"]:
        groups = _group_tiles(bc["tiles_yxyx"], bc["tile_px"], k)
        for role, (cand, ref) in pairs:
            row = {"role": role, "candidate": cand, "reference": ref, "block_tiles": k,
                   "block_px": k * bc["tile_px"], "n_blocks": len(groups)}
            if len(groups) < 2:
                row["skipped"] = "fewer than two blocks"
            else:
                a = np.stack([counts[cand][g].sum(axis=0) for g in groups])
                b = np.stack([counts[ref][g].sum(axis=0) for g in groups])
                row.update(paired_block_f05(a, b, seed=plan["seed"], n_resamples=plan["n_resamples"]))
                lo, hi = row["percentile_95"]
                row["reading"] = ("interval above zero" if lo > 0 else
                                  "interval below zero" if hi < 0 else "interval contains zero")
            if len(groups) < MIN_BLOCKS_WARNING:
                row["warning"] = f"fewer than {MIN_BLOCKS_WARNING} blocks: crude interval"
            analyses.append(row)
    result = {
        "experiment": frozen["experiment"],
        "data_sha256": frozen["data_sha256"],
        "frozen_commit": frozen["code_commit_at_freeze"],
        "frozen_sha256": scores["frozen_sha256"],
        "code_commit_at_uncertainty": git_hash(),
        "code_dirty_at_uncertainty": git_dirty(),
        "plan": plan,
        "scope": "descriptive, conditional on this window and block definition; "
                 "says nothing about other fragments or scrolls",
        "analyses": analyses,
    }
    _write_once(result, out)
    return result
