"""T35 guard: does an external inference recipe read the reserved CT?

A tuning map that equals the full map on tuning tiles (T29 check) does not
show that it was computed without the reserved band: a global
normalisation over the whole window gives identical tuning maps from
identical volumes, and still depends on the reserved voxels.

This module runs the whole recipe (CT -> probability map) on the region's
volume, then again after replacing only the reserved voxels, first by a
constant, then by deterministic noise, and compares the maps on tuning
pixels before any NaN masking. Two unmutated runs give the numerical noise
of the recipe. Any difference beyond the tolerance fixed in advance
suspends the recipe (docs/controle-fuite-CT.md).

The guard detects a dependence that the mutations reveal; it cannot prove
there is none for every possible input. The context radius must still be
checked by reading the recipe (tiling, attention windows, interpolation).
Nothing here reads ink labels.
"""
from __future__ import annotations

import hashlib
from collections.abc import Callable

import numpy as np

from .tiles import Tile, tiles_mask

Infer = Callable[[np.ndarray], np.ndarray]

SCOPES = ("test", "outside_tune")
MUTATIONS = ("constant", "noise")
DEFAULT_SEED = 20261216  # proposed in experiments/H003-cycle2/README.md (T32, PR #72)


def _map_digest(m: np.ndarray, mask: np.ndarray) -> str:
    """SHA-256 of the map's values on ``mask`` (float64, C order)."""
    return hashlib.sha256(np.ascontiguousarray(m[mask], dtype=np.float64).tobytes()).hexdigest()


def mutation_mask(shape: tuple[int, int], tune: list[Tile], test: list[Tile], scope: str) -> np.ndarray:
    """(H, W) mask of the columns whose voxels are replaced.

    ``test``: the reserved test tiles. ``outside_tune``: every pixel outside
    the tuning tiles (stricter: only a recipe with no x/y context passes).
    """
    if scope not in SCOPES:
        raise ValueError(f"scope must be one of {SCOPES}")
    tune_m = tiles_mask(shape, tune)
    m = tiles_mask(shape, test) if scope == "test" else ~tune_m
    if (m & tune_m).any():
        raise ValueError("the mutated area overlaps tuning tiles")
    if not m.any():
        raise ValueError("nothing to mutate: no reserved pixel in this scope")
    return m


def mutate(volume: np.ndarray, mask: np.ndarray, kind: str, seed: int = DEFAULT_SEED,
           constant=None) -> np.ndarray:
    """Copy of ``volume`` (Z, H, W) with the columns under ``mask`` replaced.

    ``constant``: the dtype's maximum for integers (255 for uint8), else
    the volume's maximum + 1. ``noise``: uniform over the dtype's range for
    integers, normal with the volume's mean and spread otherwise; drawn from
    ``numpy.random.default_rng(seed)``, so it is the same on every run.
    """
    if kind not in MUTATIONS:
        raise ValueError(f"mutation must be one of {MUTATIONS}")
    out = np.array(volume, copy=True)
    n = int(mask.sum()) * volume.shape[0]
    if kind == "constant":
        if constant is None:
            constant = (np.iinfo(volume.dtype).max if np.issubdtype(volume.dtype, np.integer)
                        else float(volume.max()) + 1.0)
        out[:, mask] = constant
    else:
        rng = np.random.default_rng(seed)
        if np.issubdtype(volume.dtype, np.integer):
            info = np.iinfo(volume.dtype)
            vals = rng.integers(info.min, int(info.max) + 1, size=n, endpoint=False)
        else:
            vals = rng.normal(float(volume.mean()), float(volume.std()) or 1.0, size=n)
        out[:, mask] = vals.astype(volume.dtype).reshape(volume.shape[0], -1)
    return out


def _run(infer: Infer, volume: np.ndarray, shape) -> tuple[np.ndarray, str]:
    raw = np.asarray(infer(np.array(volume, copy=True)))
    if raw.shape != tuple(shape):
        raise ValueError(f"the recipe returned a map of shape {raw.shape}, expected {tuple(shape)}")
    # Inference may reuse its output buffer. Preserve each run independently.
    return np.array(raw, dtype=np.float64, copy=True), str(raw.dtype)


def check_tune_independence(infer: Infer, volume: np.ndarray, tune: list[Tile], test: list[Tile], *,
                            scope: str = "test", atol: float = 0.0, seed: int = DEFAULT_SEED,
                            mutations=MUTATIONS) -> dict:
    """Run the recipe on the volume and on mutated copies; compare on tuning pixels.

    ``infer`` maps a (Z, H, W) volume to an (H, W) score map. It receives a
    fresh copy on every call, so it cannot pass state through the input;
    disable its caches. ``atol`` is the tolerance fixed before the check (0
    for a deterministic recipe). Returns a JSON-ready report; ``passed`` is
    True only if the two unmutated runs agree and no mutation moves a tuning
    score by more than ``atol``.
    """
    if volume.ndim != 3:
        raise ValueError("volume must be (Z, H, W)")
    if not np.isfinite(atol) or atol < 0:
        raise ValueError("atol must be >= 0 and finite")
    mutations = tuple(mutations)
    if not mutations:
        raise ValueError("at least one mutation is required")
    shape = volume.shape[1:]
    tune_m = tiles_mask(shape, tune)
    if not tune_m.any():
        raise ValueError("no tuning pixel")
    mut_m = mutation_mask(shape, tune, test, scope)

    ref, out_dtype = _run(infer, volume, shape)
    again, _ = _run(infer, volume, shape)
    if not np.isfinite(ref[tune_m]).all():
        raise ValueError("the recipe returned non-finite scores on tuning pixels")
    noise = float(np.max(np.abs(again[tune_m] - ref[tune_m])))
    report = {
        "scope": scope, "atol": atol, "seed": seed, "output_dtype": out_dtype,
        "tuning_pixels": int(tune_m.sum()), "mutated_columns": int(mut_m.sum()),
        "reference_sha256": _map_digest(ref, tune_m),
        "repeat": {"max_abs_diff": noise, "deterministic": noise <= atol},
        "mutations": {},
    }
    for kind in mutations:
        vol = mutate(volume, mut_m, kind, seed)
        changed = int(np.count_nonzero(vol != volume))
        if changed == 0:
            raise ValueError(f"the {kind!r} mutation changed no voxel (pick another constant)")
        m, _ = _run(infer, vol, shape)
        if not np.isfinite(m[tune_m]).all():
            diff = np.inf
            moved = int(tune_m.sum())
        else:
            d = np.abs(m[tune_m] - ref[tune_m])
            diff, moved = float(d.max()), int(np.count_nonzero(d > atol))
        report["mutations"][kind] = {
            "voxels_changed": changed, "max_abs_diff": diff,
            "tuning_pixels_moved": moved, "map_sha256": _map_digest(m, tune_m),
            "passed": diff <= atol,
        }
    report["passed"] = bool(report["repeat"]["deterministic"]
                            and all(v["passed"] for v in report["mutations"].values()))
    return report


def check_region(infer: Infer, region, **kw) -> dict:
    """``check_tune_independence`` on a multi-region ``Region`` (its frozen split).

    Uses the volume only; works on a tuning-only archive as well, since the
    volume is the same in both archives.
    """
    from .multiregion import region_tiles  # local import: multiregion imports engine

    tune, test = region_tiles(region)
    rep = check_tune_independence(infer, region.data.volume, tune, test, **kw)
    rep["region_id"] = region.region_id
    rep["region_data_sha256"] = region.data.sha256
    return rep
