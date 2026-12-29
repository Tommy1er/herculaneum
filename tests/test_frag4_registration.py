"""Synthetic checks of the Frag4 registration measurement: no Frag4 data involved."""
import sys
from pathlib import Path

import numpy as np
import pytest
from scipy import ndimage as nd

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "experiments" / "T37-benchmark-photo"))
import frag4_registration as fr  # noqa: E402

SHAPE = (1100, 900)


def fibres(seed):
    rng = np.random.default_rng(seed)
    a = nd.gaussian_filter(rng.normal(size=SHAPE), (1, 7)) + nd.gaussian_filter(rng.normal(size=SHAPE), (7, 1))
    return a / a.std()


def pair(shift, shared=True):
    """A photo of contrast opposite to the CT, displaced by shift (reduced px)."""
    ct, other = fibres(1), fibres(2)
    base = nd.shift(ct if shared else other, (-shift[1], -shift[0]), order=1, mode="reflect")
    noise = np.random.default_rng(3).normal(size=SHAPE)
    return (120 - 15 * base + 5 * noise).astype("f4"), (110 + 20 * ct).astype("f4")


def test_packbits_row():
    assert fr.unpack_row(bytes([2, 1, 2, 3, 254, 9, 128]), 6) == bytes([1, 2, 3, 9, 9, 9])
    with pytest.raises(fr.PsdError):
        fr.unpack_row(bytes([254, 9]), 2)


def test_known_shift_is_recovered_despite_inverted_contrast():
    r = fr.photo_to_ct(*pair((5, -3)), np.array([[-999.0, -999.0]]), 2)
    assert r["measurable"] and r["accepted_fraction"] == 1
    assert np.allclose(r["median_vector_px"], [20, -12], atol=1.5)
    assert r["positive_control"]["error"]["median_px"] < 3


def test_unrelated_images_are_not_measurable():
    r = fr.photo_to_ct(*pair((0, 0), shared=False), np.array([[-999.0, -999.0]]), 2)
    assert not r["measurable"] and r["accepted_fraction"] < 0.3


def test_windows_never_contain_an_anchor():
    anchors = np.array([[450.0, 550.0]])
    xy = fr.windows(np.ones(SHAPE, bool), anchors, fr.RADIUS)
    assert len(xy) and (np.abs(xy - anchors[0]).max(1) >= fr.HALF).all()


def test_raw_to_embedded_recovers_a_turned_enlargement():
    raw = np.full((700, 1000), 250.0)
    raw[100:600, 350:650] = 110 + 15 * fibres(4)[:500, :300]
    raw[100:180, 560:650] = 250
    yy, xx = np.mgrid[0:3600, 0:2400].astype(float)
    t, s = np.radians(183), 1 / 6
    x = s * (np.cos(t) * (xx - 1200) - np.sin(t) * (yy - 1800)) + 500
    y = s * (np.sin(t) * (xx - 1200) + np.cos(t) * (yy - 1800)) + 350
    r = fr.raw_to_embedded(raw, nd.map_coordinates(raw, [y, x], order=1, mode="nearest"))
    assert r["enlargement"] == pytest.approx(6, abs=0.02)
    assert abs(abs(r["rotation_deg"]) - 177) < 0.1
    assert r["residual_after"]["similarity"]["median_px"] < 2


def test_posthoc_group_comparison_and_disjoint_subsets():
    import frag4_registration_posthoc as post
    ok = np.array([True, True, False, False])
    assert post.compare(np.array([3.0, 4.0, 1.0, 2.0]), ok)["prob_accepted_higher"] == 1
    assert post.compare(np.ones(4), ok)["prob_accepted_higher"] == 0.5
    yy, xx = np.mgrid[121:121 + 4 * fr.STEP:fr.STEP, 121:121 + 4 * fr.STEP:fr.STEP]
    xy = np.c_[xx.ravel(), yy.ravel()]
    subsets = post.disjoint_subsets(xy, np.ones(16, bool), np.ones(16))
    assert [s["windows"] for s in subsets] == [4, 4, 4, 4]
    assert 2 * fr.STEP >= 2 * fr.HALF
