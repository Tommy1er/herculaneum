"""T08 — independent ink score by local midrank (order statistics).

AURA's alternative H001 method, pre-registered before any test on the T17
reserved region. Non-parametric family, distinct from B1 (raw intensity),
C1 (Gaussian high-pass) and the GLM baselines (background subtraction /
texture energy): the score is the local percentile of a pixel within its
square neighbourhood, computed on the layer-mean image (same input as the
other methods, same supervised pixels).

Defining property: invariant to any strictly monotone intensity transform
(no intensity normalisation, no linear filtering). Robust to outliers and to
the heavy ties of uint8-derived layer means (midrank handles ties).

Like any local-contrast method it responds to local anomalies (thin ink
strokes); a large uniform region has midrank 0.5. Pure NumPy, CPU-only,
deterministic (no RNG). Fits the engine METHODS interface: score on a 2D
image in [0, 1], context radius (size - 1) / 2 px.
"""
from __future__ import annotations

import numpy as np

__all__ = ["local_midrank", "rank_score", "rank_context_radius"]


def local_midrank(img: np.ndarray, size: int) -> np.ndarray:
    """Local midrank in [0, 1]: (less + 0.5 * equal) / (size**2 - 1).

    ``size`` odd >= 3; reflect padding at the edges; the centre pixel is
    excluded from its own neighbourhood. Constant image -> 0.5 everywhere.
    """
    img = np.asarray(img, dtype=np.float64)
    if img.ndim != 2:
        raise ValueError("img must be 2D")
    if not isinstance(size, (int, np.integer)) or size < 3 or size % 2 == 0:
        raise ValueError("size must be an odd integer >= 3")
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
    return (less + 0.5 * equal) / (size * size - 1)


def rank_score(img: np.ndarray, size: int, polarity: int = 1) -> np.ndarray:
    """Ink score: higher = more likely ink. polarity +1 = ink brighter,
    -1 = ink darker (same convention as B1/C1)."""
    if polarity not in (1, -1):
        raise ValueError("polarity must be 1 or -1")
    r = local_midrank(img, size)
    return r if polarity == 1 else 1.0 - r


def rank_context_radius(size: int = 9, **p) -> float:
    """Context radius in px for the engine gap guard."""
    return (size - 1) / 2.0
