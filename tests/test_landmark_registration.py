"""Synthetic validation of the landmark registration method (T37, decision of 21/12 on #111)."""
import numpy as np
import pytest

from herculaneum import landmark_registration as lr


def grid_points(n_side=4, h=24000, w=30000, seed=0):
    """One landmark per cell of an n_side x n_side grid, jittered: spatially distributed."""
    rng = np.random.default_rng(seed)
    cells = [((i + rng.uniform(0.2, 0.8)) * h / n_side, (j + rng.uniform(0.2, 0.8)) * w / n_side)
             for i in range(n_side) for j in range(n_side)]
    return np.array(cells)


def apply(m, t, pts):
    return pts @ np.asarray(m, float).T + np.asarray(t, float)


def split(pts):
    return pts[0::2], pts[1::2]


def test_pure_translation_is_recovered_and_chosen():
    src = grid_points()
    dst = apply(np.eye(2), [30.0, 30.0], src)
    fs, cs = split(src)
    fd, cd = split(dst)
    rep = lr.register(fs, fd, cs, cd, um_per_px=2.4)
    assert rep.selection["chosen"] == "translation"
    np.testing.assert_allclose(rep.transform.offset, [30, 30], atol=1e-9)
    assert rep.summary["max_px"] < 1e-9
    assert rep.summary["n_check"] == 8


def test_rotation_selects_a_richer_family():
    src = grid_points(seed=1)
    a = np.deg2rad(0.5)
    r = np.array([[np.cos(a), -np.sin(a)], [np.sin(a), np.cos(a)]])
    dst = apply(r, [12.0, -7.0], src)
    fs, cs = split(src)
    fd, cd = split(dst)
    rep = lr.register(fs, fd, cs, cd)
    assert rep.selection["chosen"] in ("similarity", "affine")
    assert rep.summary["max_px"] < 1e-6


def test_noise_reported_on_check_points_only_and_p95_is_descriptive():
    rng = np.random.default_rng(3)
    src = grid_points(seed=2)
    dst = apply(np.eye(2), [29.0, 34.0], src) + rng.normal(0, 1.5, src.shape)
    fs, cs = split(src)
    fd, cd = split(dst)
    rep = lr.register(fs, fd, cs, cd, um_per_px=2.0)
    assert rep.check_residuals_px.shape == (8, 2)
    assert 0 < rep.summary["median_px"] < 6
    assert rep.summary["p_sample_upper_5pct_tail"] == pytest.approx(1 - 0.95 ** 8)
    assert rep.summary["median_um"] == pytest.approx(rep.summary["median_px"] * 2.0)


def test_family_choice_ignores_check_landmarks():
    src = grid_points(seed=4)
    dst = apply(np.eye(2), [5.0, 5.0], src)
    fs, cs = split(src)
    fd, cd = split(dst)
    a = lr.register(fs, fd, cs, cd)
    b = lr.register(fs, fd, cs, cd + 50.0)  # wildly wrong check points
    assert a.selection == b.selection
    np.testing.assert_allclose(a.transform.offset, b.transform.offset)
    assert b.summary["median_px"] > 60


def test_overlapping_fit_and_check_sets_are_refused():
    src = grid_points()
    dst = src + 1.0
    with pytest.raises(ValueError, match="disjoint"):
        lr.register(src[:8], dst[:8], src[6:14], dst[6:14])


@pytest.mark.parametrize("bad", [0.0, -1.0, float("nan")])
def test_scale_must_be_a_positive_local_scale(bad):
    src = grid_points()
    fs, cs = split(src)
    with pytest.raises(ValueError, match="um_per_px"):
        lr.register(fs, fs, cs, cs, um_per_px=bad)


def test_too_few_fitting_points_refused():
    with pytest.raises(ValueError):
        lr.register([[0, 0]], [[1, 1]], [[5, 5]], [[6, 6]])


def test_non_finite_landmarks_refused():
    with pytest.raises(ValueError, match="finite"):
        lr.fit([[0, 0], [1, np.nan]], [[0, 0], [1, 1]], "translation")


def test_shift_scan_finds_signed_offset_and_is_flat_on_a_plateau():
    h, w = 200, 260
    fixed = np.zeros((h, w), bool)
    fixed[40:160, 50:210] = True
    moving = np.zeros((h, w), bool)
    moving[10:130, 16:176] = True  # fixed shifted by (-30, -34)
    support = np.ones((h, w), bool)
    shifts = [(dy, dx) for dy in range(20, 41, 2) for dx in range(24, 45, 2)]
    rows = lr.shift_scan(moving, fixed, support, shifts)
    best = max(rows, key=lambda r: r["iou"])
    assert (best["dy"], best["dx"]) == (30, 34)
    assert best["iou"] == pytest.approx(1.0)
    neg = lr.shift_scan(moving, fixed, support, [(-30, -34)])[0]
    assert neg["iou"] < 0.5


def test_shift_scan_requires_one_grid():
    with pytest.raises(ValueError, match="one grid"):
        lr.shift_scan(np.zeros((3, 3)), np.zeros((3, 4)), np.ones((3, 3)), [(0, 0)])


def test_transform_record_names_axis_order():
    t = lr.fit([[0, 0], [10, 0]], [[1, 2], [11, 2]], "translation")
    d = t.as_dict()
    assert d["axis_order"] == ["row", "col"] and d["family"] == "translation"


@pytest.mark.parametrize("shift", [(4, 0), (-4, 0), (0, 5), (0, -9), (10, 10)])
def test_shift_scan_out_of_bounds_shift_gives_empty_overlap(shift):
    m = np.ones((3, 4), bool)
    rows = lr.shift_scan(m, m, np.ones((3, 4), bool), [shift, (0, 0)])
    assert rows[0]["iou"] == 0.0
    assert rows[1]["iou"] == 1.0


def test_affine_refuses_collinear_landmarks():
    line = [[0, 0], [0, 10], [0, 20], [0, 35]]
    with pytest.raises(ValueError, match="collinear"):
        lr.fit(line, line, "affine")


def test_collinear_fitting_landmarks_never_select_affine():
    src = np.array([[0.0, x] for x in (0, 10, 20, 30, 45, 60)])
    dst = src + [3.0, -2.0]
    family, sel = lr.select_family(src, dst)
    assert family == "translation"
    assert sel["loo_median_px"]["affine"] == float("inf")


def test_reused_destination_landmark_is_refused_even_with_distinct_sources():
    fs, cs = split(grid_points())
    fd, cd = fs + 10, cs + 10
    cd[0] = fd[0]
    with pytest.raises(ValueError, match="disjoint"):
        lr.register(fs, fd, cs, cd)


@pytest.mark.parametrize("index", range(4))
def test_duplicate_within_either_set_or_frame_is_refused(index):
    fs, cs = split(grid_points())
    points = [fs, fs + 10, cs, cs + 10]
    points[index][1] = points[index][0]
    with pytest.raises(ValueError, match="duplicate"):
        lr.register(*points)


def test_repeated_check_pair_cannot_inflate_sample_size():
    fs, cs = split(grid_points())
    repeated = np.repeat(cs[:1], 64, axis=0)
    with pytest.raises(ValueError, match="duplicate"):
        lr.register(fs, fs, repeated, repeated)


def test_empty_check_set_is_refused_before_statistics():
    fs, cs = split(grid_points())
    with pytest.raises(ValueError, match="at least one check"):
        lr.register(fs, fs, cs[:0], cs[:0])


def test_matching_coordinates_across_different_frames_are_allowed():
    fs, cs = split(grid_points())
    offset = cs[0] - fs[0]
    report = lr.register(fs, fs + offset, cs, cs + offset)
    assert report.summary["max_px"] < 1e-6
