"""F2 micro-texture observables on the surface-topography channel (draft T24).

Physical motivation (docs/H003-preparation.md, family F2): carbon ink
deposits a thin film that modifies the local micro-topography of the sheet —
a small elevation, micro-cracks, local roughness — even when the mean
intensity contrast between ink and papyrus is zero: carbonized ink and
carbonized papyrus look alike in X-ray density, not necessarily in
micro-geometry.

HONESTY RULE (plan of 2026-12-14, T24): an observable computed from the
intensity layers is a transform of intensities and must NOT be presented as
a non-intensity feature. Everything in this module reads the surface
topography (height) channel only. On real data that channel comes from the
verified mesh chain (#2923) or a surface volume — never from the X-ray
intensity layers. The synthetic generator below produces an intensity
channel with NO ink contrast on purpose, and
``tests/test_microtexture.py`` proves on that window that an intensity
method (B1) is blind while the topography features separate the ink: the
signal lives in the geometry, not in the intensities.

Scope: exploratory draft. Bounded grid (4 candidates, ``GRID_F2``),
deterministic synthetic generator, measured compute cost
(``scripts/benchmark_microtexture.py``). No freeze, no H003 cycle-1
evaluation: this module builds and tests hypotheses, it does not run them.

The two hypotheses (exactly two, per the T24 contract), both in the engine
convention (score higher = more likely ink, context radius in px):

- ``f2_film`` — the film hypothesis. The deposit raises the sheet at patch
  scale: the score is a band-pass of the height field (elevation anomaly at
  ``sigma_film`` scale, minus the fine texture captured by ``sigma_film``
  and the large-scale shape of the sheet captured by ``sigma_background``).
  Falsifiable: if ink does not raise the sheet, the feature is noise.

- ``f2_cracks`` — the crack-anisotropy hypothesis. The film micro-cracks
  create fine, orientationally ISOTROPIC relief, while papyrus fibers carve
  coherent, directional grooves. The score is the structure-tensor
  incoherent gradient energy: high where fine relief exists without a
  dominant direction (cracks), low on bare coherent fibers and on smooth
  surfaces. Falsifiable: if ink micro-texture is as directional as the
  fiber, the feature is blind — exactly the fiber-confusion risk that the
  F2 family must rule out.

Neither method is registered in ``engine.METHODS`` on purpose: the engine
feeds methods with the mean of INTENSITY layers; feeding it the intensity
volume would turn these features into intensity transforms. A future
integration into the H003 engine must pass the surface volume instead.
"""

from __future__ import annotations

from typing import Callable

import numpy as np
from scipy.ndimage import gaussian_filter

from .metrics import as_binary

__all__ = [
    "METHODS_F2",
    "GRID_F2",
    "SCIPY_TRUNCATE_F2",
    "bounded_grid",
    "expand_grid",
    "context_radius",
    "score_map",
    "make_surface_window",
    "f2_film",
    "f2_cracks",
]

SCIPY_TRUNCATE_F2 = 4.0  # same kernel convention as engine.SCIPY_TRUNCATE


# ------------------------------------------------------------- features ---

def f2_film(height: np.ndarray, sigma_film: float = 6.0,
            sigma_background: float = 24.0) -> np.ndarray:
    """Band-pass elevation anomaly of the height field (film hypothesis).

    ``gaussian(height, sigma_film) - gaussian(height, sigma_background)``:
    the first term keeps relief at patch scale (the film), the second
    removes it together with everything finer (fiber grooves, cracks,
    measurement noise) and coarser (the large-scale shape of the sheet).
    ``sigma_film`` must be smaller than ``sigma_background``.
    """
    if not 0 < sigma_film < sigma_background:
        raise ValueError("f2_film: sigma_film must be > 0 and < sigma_background")
    x = np.asarray(height, dtype=np.float64)
    fine = gaussian_filter(x, sigma=sigma_film, mode="reflect", truncate=SCIPY_TRUNCATE_F2)
    coarse = gaussian_filter(x, sigma=sigma_background, mode="reflect", truncate=SCIPY_TRUNCATE_F2)
    return fine - coarse


def f2_cracks(height: np.ndarray, sigma_grad: float = 1.0,
              sigma_tensor: float = 3.0) -> np.ndarray:
    """Incoherent fine-gradient energy of the height field (crack hypothesis).

    Gradients are taken at ``sigma_grad``; the structure tensor is smoothed
    at ``sigma_tensor``. With eigenvalues l1 >= l2 of the tensor, coherence
    is ``((l1 - l2) / (l1 + l2))**2`` (1 = one dominant direction, 0 =
    isotropic). The score is ``energy * (1 - coherence)``: high on fine
    isotropic relief (micro-cracks), low on coherent directional grooves
    (fibers) and on smooth surfaces (energy ~ 0).
    """
    if sigma_grad <= 0 or sigma_tensor <= 0:
        raise ValueError("f2_cracks: sigmas must be > 0")
    x = np.asarray(height, dtype=np.float64)
    g = gaussian_filter(x, sigma=sigma_grad, mode="reflect", truncate=SCIPY_TRUNCATE_F2)
    gy, gx = np.gradient(g)
    jxx = gaussian_filter(gx * gx, sigma=sigma_tensor, mode="reflect", truncate=SCIPY_TRUNCATE_F2)
    jyy = gaussian_filter(gy * gy, sigma=sigma_tensor, mode="reflect", truncate=SCIPY_TRUNCATE_F2)
    jxy = gaussian_filter(gx * gy, sigma=sigma_tensor, mode="reflect", truncate=SCIPY_TRUNCATE_F2)
    energy = jxx + jyy
    diff_sq = (jxx - jyy) ** 2 + 4.0 * jxy ** 2  # (l1 - l2)^2
    coh = np.where(energy > 1e-12, diff_sq / np.maximum(energy * energy, 1e-24), 0.0)
    return energy * (1.0 - np.clip(coh, 0.0, 1.0))


# ------------------------------------------------- engine-like registry ---

def _radius_film(sigma_film: float = 6.0, sigma_background: float = 24.0, **_) -> float:
    return SCIPY_TRUNCATE_F2 * sigma_background


def _radius_cracks(sigma_grad: float = 1.0, sigma_tensor: float = 3.0, **_) -> float:
    return SCIPY_TRUNCATE_F2 * (sigma_grad + sigma_tensor)


METHODS_F2: dict[str, tuple[Callable, Callable[..., float]]] = {
    "f2_film": (f2_film, _radius_film),
    "f2_cracks": (f2_cracks, _radius_cracks),
}

# Bounded grid (4 candidates): the parameter search is closed by design, no
# open-ended sweep. ``layers`` is filled by ``bounded_grid`` for the slab at
# hand, mirroring the engine's grid schema.
GRID_F2 = [
    {"method": "f2_film", "params": {"sigma_film": [6.0], "sigma_background": [16.0, 24.0]}},
    {"method": "f2_cracks", "params": {"sigma_grad": [1.0], "sigma_tensor": [2.0, 4.0]}},
]


def bounded_grid(layers: list[list[int]] | None = None) -> list[dict]:
    """GRID_F2 with explicit ``layers`` (default: the single height layer)."""
    out = []
    for block in GRID_F2:
        out.append({**block, "layers": [[int(l[0]), int(l[1])] for l in (layers or [[0, 1]])]})
    return out


def expand_grid(grid: list[dict]) -> list[dict]:
    """Expand a grid into ordered candidates (order = listed order; ties)."""
    import itertools

    out = []
    for block in grid:
        method = block["method"]
        if method not in METHODS_F2:
            raise ValueError(f"unknown method {method!r}; known: {sorted(METHODS_F2)}")
        names = list(block.get("params", {}))
        values = [block["params"][n] for n in names]
        for layers in block["layers"]:
            for combo in itertools.product(*values):
                out.append({"order": len(out), "method": method,
                            "layers": [int(layers[0]), int(layers[1])],
                            "params": dict(zip(names, combo))})
    return out


def context_radius(candidate: dict) -> float:
    return float(METHODS_F2[candidate["method"]][1](**candidate["params"]))


def score_map(volume: np.ndarray, candidate: dict, cache: dict | None = None) -> np.ndarray:
    """Score map of an F2 candidate on a topography volume (Z, H, W).

    Same schema as ``engine.score_map`` (mean of layers [z0, z1)), but the
    volume is the surface topography, not the intensity stack.
    """
    z0, z1 = candidate["layers"]
    if not 0 <= z0 < z1 <= volume.shape[0]:
        raise ValueError(f"layers {candidate['layers']} outside the volume (Z = {volume.shape[0]})")
    key = tuple(candidate["layers"])
    if cache is not None and key in cache:
        img = cache[key]
    else:
        img = volume[z0:z1].mean(axis=0, dtype=np.float64)
        if cache is not None:
            cache[key] = img
    fn = METHODS_F2[candidate["method"]][0]
    return np.asarray(fn(img, **candidate["params"]), dtype=np.float64)


# ------------------------------------------------- synthetic topography ---

def make_surface_window(
    height: int = 256,
    width: int = 256,
    *,
    seed: int = 0,
    z_layers: int = 4,
    n_patches: int = 8,
    patch_radius: int = 14,
    film_sigma: float = 2.5,
    crack_amp: float = 1.5,
    crack_sigma: float = 0.8,
    fibre_depth: float = 2.0,
    fibre_lambda: float = 16.0,
    fibre_dir: float = 0.0,
    noise_sigma: float = 0.4,
):
    """Deterministic synthetic surface-topography window.

    Returns ``(volume, ink, intensity)`` where ``volume`` is the topography
    slab (Z, H, W) uint8, ``ink`` the ink mask (H, W) bool and ``intensity``
    a flat intensity image (H, W) float in [0, 1] with NO ink contrast: the
    ink is visible ONLY through its topography (film elevation + cracks),
    which is the premise the F2 family rests on.

    Surface components, all deterministic given ``seed``:
    large-scale undulation of the sheet; coherent directional fiber grooves
    (wavy sinusoid, like ``synth.make_synthetic_slice``); ink patches =
    film elevation (``film_sigma``) + isotropic fine cracks (``crack_amp``);
    measurement noise (``noise_sigma``).

    Set ``film_sigma=0`` for a crack-only surface, ``crack_amp=0`` for a
    film-only surface, both to 0 for an ink-free topography (the features
    must then stay at the chance level — tested).
    """
    if min(height, width) < 64:
        raise ValueError("synthetic surface too small (min 64 x 64).")
    if z_layers < 1:
        raise ValueError("z_layers must be >= 1.")
    rng = np.random.default_rng(seed)
    yy, xx = np.mgrid[0:height, 0:width].astype(np.float64)

    # 1. large-scale undulation of the sheet (removed by the film band-pass)
    surf = gaussian_filter(rng.normal(0.0, 1.0, (height, width)), 6.0) * 6.0
    # 2. coherent directional fiber grooves (the F2 confusion risk)
    u = xx * np.cos(fibre_dir) + yy * np.sin(fibre_dir)
    surf += fibre_depth * np.sin(2.0 * np.pi * u / fibre_lambda + 0.5 * np.sin(yy / 23.0))
    # 3. ink patches: film elevation + isotropic fine cracks
    ink = np.zeros((height, width), bool)
    for _ in range(n_patches):
        cy = rng.integers(patch_radius, height - patch_radius)
        cx = rng.integers(patch_radius, width - patch_radius)
        r = int(rng.integers(int(patch_radius * 0.6), int(patch_radius * 1.3)))
        ink |= (yy - cy) ** 2 + (xx - cx) ** 2 <= float(r) ** 2
    cracks = gaussian_filter(rng.normal(0.0, 1.0, (height, width)), crack_sigma)
    cracks = cracks / (cracks.std() + 1e-9) * crack_amp * ink
    surf += film_sigma * ink + cracks
    # 4. measurement noise on the height map
    surf += rng.normal(0.0, noise_sigma, (height, width))

    lo, hi = surf.min(), surf.max()
    enc = (surf - lo) / (hi - lo) * 255.0
    volume = np.empty((z_layers, height, width), np.uint8)
    for z in range(z_layers):
        volume[z] = np.clip(np.rint(enc + rng.normal(0.0, 0.15, (height, width))),
                            0, 255).astype(np.uint8)
    intensity = np.clip(0.5 + rng.normal(0.0, 0.02, (height, width)), 0.0, 1.0).astype(np.float32)
    return volume, as_binary(ink, "ink"), intensity
