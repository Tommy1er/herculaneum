"""Landmark registration between two 2D frames, with held-out check landmarks (T37).

Built for the MAN5_outer_3 geometry question (ScrollPrize/villa#2369) and for photo/CT
alignment of the EduceLab fragments, following the 21/12 decision on PR #111:

- landmarks are class-independent features (edges, cracks, holes), never ink pixels;
- the transform family is chosen on the *fitting* landmarks only, by a rule fixed here
  (leave-one-out median residual, simplest family on ties within ``tie_px``);
- the *check* landmarks stay untouched until acceptance; every residual is reported and
  the p95 is descriptive only;
- physical units come from a local surface scale supplied by the caller (µm per pixel
  of the frame being measured), never from the scanner voxel pitch;
- a signed-shift / small-rotation scan on a common valid support compares candidate
  placements (for instance the (30, 30) hypothesis of villa#2369) without any label.

Points are (row, col) arrays of shape (n, 2). A transform maps source to destination.
"""
from __future__ import annotations

from dataclasses import dataclass, field

import numpy as np

FAMILIES = ("translation", "similarity", "affine")
_MIN_POINTS = {"translation": 1, "similarity": 2, "affine": 3}


@dataclass(frozen=True)
class Transform:
    family: str
    matrix: np.ndarray  # 2x2 linear part
    offset: np.ndarray  # length-2 translation

    def apply(self, pts: np.ndarray) -> np.ndarray:
        pts = _as_points(pts)
        return pts @ self.matrix.T + self.offset

    def as_dict(self) -> dict:
        return {"family": self.family, "matrix": self.matrix.tolist(), "offset": self.offset.tolist(),
                "axis_order": ["row", "col"]}


@dataclass
class Report:
    transform: Transform
    selection: dict
    check_residuals_px: np.ndarray  # (n, 2) signed residual vectors, destination - mapped source
    um_per_px: float | None
    summary: dict = field(default_factory=dict)


def _as_points(pts) -> np.ndarray:
    a = np.asarray(pts, dtype=float)
    if a.ndim != 2 or a.shape[1] != 2:
        raise ValueError(f"expected an (n, 2) array of (row, col) points, got shape {a.shape}")
    if not np.all(np.isfinite(a)):
        raise ValueError("landmarks must be finite")
    return a


def fit(src, dst, family: str) -> Transform:
    """Least-squares transform of ``family`` mapping ``src`` to ``dst``."""
    src, dst = _as_points(src), _as_points(dst)
    if src.shape != dst.shape:
        raise ValueError("source and destination landmarks must pair one to one")
    if family not in FAMILIES:
        raise ValueError(f"unknown family {family!r}; expected one of {FAMILIES}")
    if len(src) < _MIN_POINTS[family]:
        raise ValueError(f"{family} needs at least {_MIN_POINTS[family]} landmarks, got {len(src)}")
    if family == "translation":
        return Transform(family, np.eye(2), (dst - src).mean(axis=0))
    if family == "affine":
        a = np.hstack([src, np.ones((len(src), 1))])
        if np.linalg.matrix_rank(a) < 3:
            raise ValueError("affine needs landmarks that are not collinear (rank-deficient design)")
        sol, *_ = np.linalg.lstsq(a, dst, rcond=None)
        return Transform(family, sol[:2].T, sol[2])
    # similarity (Umeyama, no reflection)
    mu_s, mu_d = src.mean(axis=0), dst.mean(axis=0)
    s0, d0 = src - mu_s, dst - mu_d
    var_s = (s0 ** 2).sum() / len(src)
    if var_s == 0:
        raise ValueError("similarity needs landmarks that are not all identical")
    u, sig, vt = np.linalg.svd(d0.T @ s0 / len(src))
    d = np.eye(2)
    if np.linalg.det(u @ vt) < 0:
        d[1, 1] = -1.0
    r = u @ d @ vt
    scale = np.trace(np.diag(sig) @ d) / var_s
    m = scale * r
    return Transform(family, m, mu_d - m @ mu_s)


def leave_one_out_median(src, dst, family: str) -> float:
    src, dst = _as_points(src), _as_points(dst)
    if len(src) <= _MIN_POINTS[family]:
        return float("inf")
    errs = []
    for i in range(len(src)):
        keep = np.arange(len(src)) != i
        try:
            t = fit(src[keep], dst[keep], family)
        except ValueError:
            return float("inf")  # underdetermined on this subset: the family is unavailable
        errs.append(float(np.linalg.norm(t.apply(src[i:i + 1])[0] - dst[i])))
    return float(np.median(errs))


def select_family(src, dst, tie_px: float = 0.5) -> tuple[str, dict]:
    """Choose the family on fitting landmarks only: lowest leave-one-out median residual,
    the simplest family winning when it is within ``tie_px`` of the best."""
    scores = {f: leave_one_out_median(src, dst, f) for f in FAMILIES}
    best = min(scores.values())
    if not np.isfinite(best):
        raise ValueError("too few fitting landmarks to compare transform families")
    chosen = next(f for f in FAMILIES if scores[f] <= best + tie_px)
    return chosen, {"rule": f"leave-one-out median, simplest within {tie_px} px", "loo_median_px": scores,
                    "chosen": chosen}


def register(fit_src, fit_dst, check_src, check_dst, *, um_per_px: float | None = None,
             tie_px: float = 0.5) -> Report:
    """Select and fit on the fitting landmarks, then measure on the untouched check landmarks."""
    fit_src, fit_dst = _as_points(fit_src), _as_points(fit_dst)
    check_src, check_dst = _as_points(check_src), _as_points(check_dst)
    if check_src.shape != check_dst.shape:
        raise ValueError("check landmarks must pair one to one")
    if fit_src.shape != fit_dst.shape:
        raise ValueError("fitting landmarks must pair one to one")
    if len(check_src) == 0:
        raise ValueError("at least one check landmark is required")
    # Coordinates identify a point only within their own frame.
    for frame, fitting, checking in (("source", fit_src, check_src),
                                     ("destination", fit_dst, check_dst)):
        fit_points = set(map(tuple, fitting))
        check_points = set(map(tuple, checking))
        if len(fit_points) != len(fitting) or len(check_points) != len(checking):
            raise ValueError(f"duplicate landmark in {frame} coordinates")
        if fit_points & check_points:
            raise ValueError(f"fitting and check landmarks must be disjoint in the {frame} frame")
    if um_per_px is not None and not (np.isfinite(um_per_px) and um_per_px > 0):
        raise ValueError("um_per_px must be a positive local surface scale")
    family, selection = select_family(fit_src, fit_dst, tie_px)
    t = fit(fit_src, fit_dst, family)
    res = check_dst - t.apply(check_src)
    norms = np.linalg.norm(res, axis=1)
    summary = {"n_fit": int(len(fit_src)), "n_check": int(len(check_src)),
               "median_px": float(np.median(norms)), "p95_px_descriptive": float(np.percentile(norms, 95)),
               "max_px": float(norms.max()),
               "p_sample_upper_5pct_tail": float(1 - 0.95 ** len(check_src))}
    if um_per_px is not None:
        summary.update({k.replace("_px", "_um"): v * um_per_px for k, v in list(summary.items())
                        if k.endswith("_px") or k.endswith("_px_descriptive")})
    return Report(t, selection, res, um_per_px, summary)


def _shift(mask: np.ndarray, dy: int, dx: int) -> np.ndarray:
    out = np.zeros_like(mask)
    h, w = mask.shape
    if abs(dy) >= h or abs(dx) >= w:
        return out  # no overlap left: an empty mask, not an error
    ys, yd = (slice(0, h - dy), slice(dy, h)) if dy >= 0 else (slice(-dy, h), slice(0, h + dy))
    xs, xd = (slice(0, w - dx), slice(dx, w)) if dx >= 0 else (slice(-dx, w), slice(0, w + dx))
    out[yd, xd] = mask[ys, xs]
    return out


def shift_scan(moving: np.ndarray, fixed: np.ndarray, support: np.ndarray, shifts) -> list[dict]:
    """IoU of a binary geometry mask (e.g. papyrus support, crack map) against another after each
    signed integer shift (dy, dx), counted on ``support`` only. No ink label enters this scan."""
    moving, fixed, support = (np.asarray(a, bool) for a in (moving, fixed, support))
    if not (moving.shape == fixed.shape == support.shape):
        raise ValueError("moving, fixed and support masks must share one grid; pad explicitly first")
    rows = []
    for dy, dx in shifts:
        m = _shift(moving, int(dy), int(dx)) & support
        f = fixed & support
        union = (m | f).sum()
        rows.append({"dy": int(dy), "dx": int(dx), "iou": float((m & f).sum() / union) if union else float("nan")})
    return rows
