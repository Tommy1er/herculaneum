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


def freeze(data: WindowData, config: dict) -> dict:
    """Select, per method, a configuration and threshold on tuning pixels only."""
    split = config["split"]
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

    scores = {
        "all_no_ink": binary_scores(np.zeros(data.shape, bool), data.ink, test_eval),
        "all_ink": binary_scores(np.ones(data.shape, bool), data.ink, test_eval),
    }
    cache: dict = {}
    for method, c in frozen["selected"].items():
        s = score_map(data.volume, c, cache)
        row = binary_scores(s > c["threshold"], data.ink, test_eval)
        row["ap"] = average_precision_tied(data.ink[test_eval], s[test_eval]) if n_ink else None
        row["config"] = {k: c[k] for k in ("layers", "params", "threshold", "tune_f05")}
        scores[method] = row
    n = int(test_eval.sum())
    result = {
        "experiment": frozen["experiment"],
        "data_sha256": data.sha256,
        "frozen_commit": frozen["code_commit_at_freeze"],
        "code_commit_at_evaluation": git_hash(),
        "code_dirty_at_evaluation": git_dirty(),
        "test_pixels": n,
        "test_ink_pixels": n_ink,
        "test_prevalence": round(n_ink / n, 6),
        "zero_denominator_cases": [k for k, v in scores.items() if v["tp"] + v["fp"] == 0],
        "scores": scores,
        "dependency_versions": _versions(),
    }
    if out is not None:
        out = Path(out)
        out.parent.mkdir(parents=True, exist_ok=True)
        with open(out, "x", encoding="utf-8") as f:  # "x": fail if created meanwhile
            json.dump(result, f, indent=2)
    return result
