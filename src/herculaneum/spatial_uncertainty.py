"""Paired spatial-block bootstrap for fixed binary predictions.

Each row contains TP, FP, FN, TN for the same disjoint supervised block
in both methods. Resample whole paired blocks, never individual pixels.
Intervals are descriptive and conditional on the observed region and
block definition; they do not establish generalisation across fragments.
"""
from __future__ import annotations

import numpy as np


def _counts(values, name):
    a = np.asarray(values)
    if a.ndim != 2 or a.shape[1] != 4 or a.shape[0] < 2:
        raise ValueError(f"{name}: expected at least two rows of TP, FP, FN, TN")
    if not np.issubdtype(a.dtype, np.integer) or (a < 0).any():
        raise ValueError(f"{name}: counts must be nonnegative integers")
    return a.astype(np.int64)


def _f05(counts):
    tp, fp, fn, _ = np.moveaxis(counts, -1, 0)
    # Equivalent to F-beta from precision/recall, including zero denominators.
    num = 1.25 * tp
    den = num + fp + 0.25 * fn
    return np.divide(num, den, out=np.zeros_like(num, dtype=float), where=den != 0)


def paired_block_f05(candidate, reference, *, seed: int, n_resamples: int = 2000):
    """Return micro-F0.5 difference and a paired percentile interval.

    Rows must be identically ordered, non-overlapping spatial blocks of
    comparable size, with identical evaluated truth and supervision.
    The caller must choose block size before examining the holdout, retain
    all supervised blocks (including negative-only ones), and verify pairing.
    Matching class totals are checked but cannot prove pixel alignment.
    Empty supervised blocks are rejected. No model/threshold selection here.
    """
    a, b = _counts(candidate, "candidate"), _counts(reference, "reference")
    if a.shape != b.shape:
        raise ValueError("paired methods must contain the same blocks")
    if not np.array_equal(a[:, 0] + a[:, 2], b[:, 0] + b[:, 2]) or not np.array_equal(
        a[:, 1] + a[:, 3], b[:, 1] + b[:, 3]
    ):
        raise ValueError("paired blocks must share positive and negative truth totals")
    if (a.sum(axis=1) == 0).any():
        raise ValueError("blocks must contain supervised pixels")
    if not isinstance(n_resamples, int) or n_resamples < 100:
        raise ValueError("n_resamples must be an integer >= 100")
    rng = np.random.default_rng(seed)
    diffs = np.empty(n_resamples, dtype=float)
    n = len(a)
    for i in range(n_resamples):
        ix = rng.integers(0, n, size=n)
        diffs[i] = _f05(a[ix].sum(axis=0)) - _f05(b[ix].sum(axis=0))
    lo, hi = np.quantile(diffs, [0.025, 0.975])
    return {
        "delta_f05": float(_f05(a.sum(axis=0)) - _f05(b.sum(axis=0))),
        "percentile_95": [float(lo), float(hi)],
        "n_blocks": n,
        "n_resamples": n_resamples,
        "seed": seed,
    }
