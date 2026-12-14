"""Tests for herculaneum.microtexture (draft T24, F2 family).

Synthetic topography only: the tests check that the two micro-texture
hypotheses separate simulated ink (film relief / isotropic cracks) from
fiber texture and noise on the HEIGHT channel, that they stay at the chance
level when the corresponding relief is absent, that the intensity channel
carries no ink contrast (honesty rule), and that the bounded grid is cheap
and deterministic. Numbers here say nothing about real scans.
"""

from __future__ import annotations

import time

import numpy as np
import pytest

from herculaneum import microtexture as mt
from herculaneum.metrics import average_precision_tied

# Measured on the fixed seeds below (see PR evidence); margins are wide on
# purpose because the assertions guard the mechanism, not fine tuning.
AP_GOOD = 0.75      # feature must clearly separate ink from fiber/noise
AP_CHANCE = 0.15    # prevalence ~3-8 % on these windows: anything below is chance
AP_FILM_EDGE = 0.50  # film boundary ring partially excites the crack feature


def ap(volume, ink, method, params):
    score = mt.score_map(volume, {"order": 0, "method": method, "layers": [0, volume.shape[0]],
                                  "params": params})
    return average_precision_tied(ink, score)


# ------------------------------------------------------------ generator ---

def test_generator_deterministic():
    a = mt.make_surface_window(seed=11)
    b = mt.make_surface_window(seed=11)
    assert np.array_equal(a[0], b[0]) and np.array_equal(a[1], b[1]) and np.array_equal(a[2], b[2])
    c = mt.make_surface_window(seed=12)
    assert not np.array_equal(a[0], c[0])


def test_generator_shapes_and_flat_intensity():
    volume, ink, intensity = mt.make_surface_window(128, 160, seed=3)
    assert volume.shape == (4, 128, 160) and volume.dtype == np.uint8
    assert ink.shape == (128, 160) and ink.dtype == np.bool_
    assert 0.0 < ink.mean() < 0.5
    # intensity carries no ink contrast by construction (honesty rule)
    assert abs(float(intensity[ink].mean()) - float(intensity[~ink].mean())) < 0.05


# ------------------------------------------------------- film hypothesis ---

def test_film_separates_film_relief_from_fibre_and_noise():
    # nominal and film-only surfaces, several seeds / fibre configs
    cases = [dict(seed=1), dict(seed=2, crack_amp=0.0), dict(seed=5, fibre_depth=3.0),
             dict(seed=6, fibre_dir=1.2), dict(seed=7, patch_radius=10),
             dict(seed=8, noise_sigma=0.8)]
    for kw in cases:
        volume, ink, _ = mt.make_surface_window(**kw)
        assert ap(volume, ink, "f2_film", {"sigma_film": 6.0, "sigma_background": 16.0}) >= AP_GOOD
        assert ap(volume, ink, "f2_film", {"sigma_film": 6.0, "sigma_background": 24.0}) >= AP_GOOD


def test_film_feature_stays_at_chance_without_film_relief():
    for kw in (dict(seed=3, film_sigma=0.0),          # cracks only
               dict(seed=4, film_sigma=0.0, crack_amp=0.0)):  # ink-free topography
        volume, ink, _ = mt.make_surface_window(**kw)
        assert ap(volume, ink, "f2_film", {"sigma_film": 6.0, "sigma_background": 24.0}) <= AP_CHANCE


def test_film_bandpass_requires_film_below_background():
    volume, ink, _ = mt.make_surface_window(seed=1)
    with pytest.raises(ValueError, match="sigma_film"):
        mt.f2_film(volume[0].astype(np.float64), sigma_film=30.0, sigma_background=24.0)


# ----------------------------------------------------- crack hypothesis ---

def test_cracks_separate_isotropic_cracks_from_directional_fibre():
    for kw in (dict(seed=3, film_sigma=0.0), dict(seed=1), dict(seed=5, fibre_depth=3.0),
               dict(seed=6, fibre_dir=1.2), dict(seed=8, noise_sigma=0.8)):
        volume, ink, _ = mt.make_surface_window(**kw)
        assert ap(volume, ink, "f2_cracks", {"sigma_grad": 1.0, "sigma_tensor": 2.0}) >= AP_GOOD
        assert ap(volume, ink, "f2_cracks", {"sigma_grad": 1.0, "sigma_tensor": 4.0}) >= AP_GOOD


def test_crack_feature_specificity():
    # film-only surface: the crack feature must not mistake coherent film
    # boundaries and fibers for cracks; ink-free topography: chance level.
    volume, ink, _ = mt.make_surface_window(seed=2, crack_amp=0.0)
    film_only = ap(volume, ink, "f2_cracks", {"sigma_grad": 1.0, "sigma_tensor": 3.0})
    volume2, ink2, _ = mt.make_surface_window(seed=3, film_sigma=0.0)
    cracked = ap(volume2, ink2, "f2_cracks", {"sigma_grad": 1.0, "sigma_tensor": 3.0})
    assert film_only <= AP_FILM_EDGE < cracked
    volume3, ink3, _ = mt.make_surface_window(seed=4, film_sigma=0.0, crack_amp=0.0)
    assert ap(volume3, ink3, "f2_cracks", {"sigma_grad": 1.0, "sigma_tensor": 3.0}) <= AP_CHANCE


# --------------------------------------------------------- honesty rule ---

def test_ink_signal_lives_in_topography_not_intensity():
    """Same window: B1 on the flat intensity channel is blind, the film
    feature on the topography channel separates the ink. A transform of
    these intensities cannot be presented as a non-intensity observable."""
    volume, ink, intensity = mt.make_surface_window(seed=1)
    img = intensity.astype(np.float64)
    for score in (img, 1.0 - img):  # B1 polarity +1 and -1
        assert average_precision_tied(ink, score) <= AP_CHANCE
    assert ap(volume, ink, "f2_film", {"sigma_film": 6.0, "sigma_background": 24.0}) >= AP_GOOD


# ------------------------------------------------- grid, cost, registry ---

def test_bounded_grid_has_exactly_four_candidates():
    candidates = mt.expand_grid(mt.bounded_grid([[0, 4]]))
    assert len(candidates) == 4  # bounded by design: 2 film + 2 cracks
    assert {c["method"] for c in candidates} == {"f2_film", "f2_cracks"}
    for c in candidates:
        assert mt.context_radius(c) > 0
        assert 0 <= c["layers"][0] < c["layers"][1] <= 4
    again = mt.expand_grid(mt.bounded_grid([[0, 4]]))
    assert candidates == again


def test_expand_grid_rejects_unknown_method():
    with pytest.raises(ValueError, match="unknown method"):
        mt.expand_grid([{"method": "C1", "layers": [[0, 1]]}])


def test_score_map_layers_and_determinism():
    volume, ink, _ = mt.make_surface_window(seed=1)
    c = mt.expand_grid(mt.bounded_grid([[0, 4]]))[0]
    s1 = mt.score_map(volume, c)
    s2 = mt.score_map(volume, c)
    assert np.array_equal(s1, s2) and s1.shape == ink.shape and np.isfinite(s1).all()
    with pytest.raises(ValueError, match="outside the volume"):
        mt.score_map(volume, {**c, "layers": [0, 9]})
    cache = {}
    a = mt.score_map(volume, mt.expand_grid(mt.bounded_grid([[0, 4]]))[1], cache)
    b = mt.score_map(volume, mt.expand_grid(mt.bounded_grid([[0, 4]]))[1], cache)
    assert np.array_equal(a, b)


def test_measured_cost_of_the_bounded_grid():
    """The bounded grid on 512 x 512 x 4 stays cheap (F2 promise). Prints
    the measured per-megapixel cost; the generous bound guards regressions,
    it is not a performance claim."""
    volume, _, _ = mt.make_surface_window(512, 512, seed=13)
    candidates = mt.expand_grid(mt.bounded_grid([[0, 4]]))
    t0 = time.perf_counter()
    for c in candidates:
        mt.score_map(volume, c)
    seconds = time.perf_counter() - t0
    per_mp = seconds / (512 * 512 / 1e6)
    print(f"bounded F2 grid (4 candidates, 512x512x4): {seconds:.3f} s -> {per_mp:.2f} s/MP")
    assert per_mp < 2.0
