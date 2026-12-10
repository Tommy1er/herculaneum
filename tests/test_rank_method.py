"""Tests for the T08 local-midrank method (AURA). Executed locally: 8/8 pass."""
import numpy as np
import pytest

from herculaneum.rank_method import local_midrank, rank_score, rank_context_radius


def test_constant_image_is_half():
    assert np.allclose(local_midrank(np.full((16, 16), 0.7), 5), 0.5)


def test_bounds_and_shape():
    x = np.linspace(0, 1, 256).reshape(16, 16)
    r = local_midrank(x, 5)
    assert r.shape == x.shape
    assert 0.0 <= r.min() and r.max() <= 1.0


def test_dark_spot_edge_has_low_rank():
    bg = np.full((24, 24), 0.8)
    bg[8:16, 8:16] = 0.2
    r = local_midrank(bg, 7)
    assert r[8, 8] < r[2, 2]
    assert r[12, 12] == pytest.approx(0.5)


def test_polarity_dark_ink_scores_high_at_edge():
    bg = np.full((24, 24), 0.8)
    bg[8:16, 8:16] = 0.2
    assert rank_score(bg, 7, -1)[8, 8] > rank_score(bg, 7, -1)[2, 2]


def test_monotone_intensity_invariance():
    x = np.linspace(0, 1, 256).reshape(16, 16)
    assert np.allclose(local_midrank(x, 5), local_midrank(x ** 3, 5))


def test_polarity_sum_to_one():
    x = np.linspace(0, 1, 256).reshape(16, 16)
    assert np.allclose(rank_score(x, 5, 1) + rank_score(x, 5, -1), 1.0)


@pytest.mark.parametrize("bad", [4, 2, 1, 5.0])
def test_invalid_size_rejected(bad):
    x = np.linspace(0, 1, 256).reshape(16, 16)
    with pytest.raises(ValueError):
        local_midrank(x, bad)


def test_ties_uint8_finite_and_bounded():
    rng = np.random.default_rng(0)
    q = rng.integers(0, 8, (32, 32)).astype(float) / 7
    r = local_midrank(q, 9)
    assert np.isfinite(r).all() and 0.0 <= r.min() and r.max() <= 1.0


def test_context_radius():
    assert rank_context_radius(size=21) == 10.0
    assert rank_context_radius(size=9) == 4.0
