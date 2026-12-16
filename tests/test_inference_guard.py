"""T35 guard: an inference recipe must not read the reserved CT (synthetic)."""
import numpy as np
import pytest
from scipy.ndimage import uniform_filter

from herculaneum import inference_guard as ig
from herculaneum.tiles import spatial_split

Z, H, W, TILE, GAP = 6, 32, 128, 16, 8


@pytest.fixture
def window():
    rng = np.random.default_rng(3)
    vol = rng.integers(0, 256, size=(Z, H, W), dtype=np.uint8)
    tune, test = spatial_split((H, W), TILE, test_fraction=0.25, axis=1, gap=GAP)
    return vol, tune, test


def local_mean(v):  # no x/y context
    return v.mean(axis=0) / 255.0


def box(v, r=3):  # x/y context radius r < GAP
    return uniform_filter(v.astype(np.float64).mean(axis=0), size=2 * r + 1, mode="nearest") / 255.0


def global_norm(v):  # the T32 example: normalised over the whole window
    f = v.astype(np.float64)
    return ((f - f.mean()) / f.std()).mean(axis=0)


def test_local_recipe_passes(window):
    vol, tune, test = window
    rep = ig.check_tune_independence(local_mean, vol, tune, test)
    assert rep["passed"] and rep["repeat"]["max_abs_diff"] == 0
    for kind in ig.MUTATIONS:
        m = rep["mutations"][kind]
        assert m["voxels_changed"] > 0 and m["max_abs_diff"] == 0 and m["tuning_pixels_moved"] == 0
        assert m["map_sha256"] == rep["reference_sha256"]


def test_context_within_the_gap_passes_for_test_scope_only(window):
    vol, tune, test = window
    assert ig.check_tune_independence(box, vol, tune, test, scope="test")["passed"]
    # stricter scope: the box filter reads the gap next to the tuning tiles
    assert not ig.check_tune_independence(box, vol, tune, test, scope="outside_tune")["passed"]


def test_global_normalisation_is_detected(window):
    vol, tune, test = window
    rep = ig.check_tune_independence(global_norm, vol, tune, test)
    assert not rep["passed"]
    assert all(not m["passed"] and m["tuning_pixels_moved"] > 0 for m in rep["mutations"].values())


def test_context_larger_than_the_gap_is_detected(window):
    vol, tune, test = window
    # tuning and test tiles are 32 px apart in this window
    wide = lambda v: box(v, r=5 * GAP)
    assert not ig.check_tune_independence(wide, vol, tune, test)["passed"]


def test_nondeterministic_recipe_fails_at_zero_tolerance_and_reports_noise(window):
    vol, tune, test = window
    rng = np.random.default_rng(0)
    noisy = lambda v: local_mean(v) + rng.normal(0, 1e-6, size=(H, W))
    rep = ig.check_tune_independence(noisy, vol, tune, test)
    assert not rep["passed"] and not rep["repeat"]["deterministic"]
    assert 0 < rep["repeat"]["max_abs_diff"] < 1e-4
    assert ig.check_tune_independence(noisy, vol, tune, test, atol=1e-3)["passed"]


def test_recipe_cannot_keep_state_through_its_input(window):
    vol, tune, test = window
    before = vol.copy()

    def scribble(v):
        out = local_mean(v)
        v[:] = 0  # the guard hands a copy; the caller's volume stays intact
        return out

    assert ig.check_tune_independence(scribble, vol, tune, test)["passed"]
    assert np.array_equal(vol, before)


def test_mutations_touch_only_the_scope_and_are_reproducible(window):
    vol, tune, test = window
    m = ig.mutation_mask((H, W), tune, test, "test")
    for kind in ig.MUTATIONS:
        a, b = ig.mutate(vol, m, kind), ig.mutate(vol, m, kind)
        assert np.array_equal(a, b)
        assert np.array_equal(a[:, ~m], vol[:, ~m])
        assert (a[:, m] != vol[:, m]).any()


def test_noop_constant_mutation_is_refused(window):
    vol, tune, test = window
    vol = vol.copy()
    vol[:, ig.mutation_mask((H, W), tune, test, "test")] = 255
    with pytest.raises(ValueError, match="changed no voxel"):
        ig.check_tune_independence(local_mean, vol, tune, test, mutations=("constant",))


def test_wrong_map_shape_and_non_finite_tuning_scores_are_refused(window):
    vol, tune, test = window
    with pytest.raises(ValueError, match="shape"):
        ig.check_tune_independence(lambda v: local_mean(v)[:, :10], vol, tune, test)
    with pytest.raises(ValueError, match="non-finite"):
        ig.check_tune_independence(lambda v: np.full((H, W), np.nan), vol, tune, test)


def test_nan_outside_tuning_is_fine_but_nan_after_mutation_fails(window):
    vol, tune, test = window
    tune_m = ig.tiles_mask((H, W), tune)

    def masked(v):
        out = local_mean(v)
        out[~tune_m] = np.nan
        return out

    assert ig.check_tune_independence(masked, vol, tune, test)["passed"]

    def breaks(v):
        out = local_mean(v)
        if (v[:, :, -1] == 255).all():
            out[:] = np.nan
        return out

    rep = ig.check_tune_independence(breaks, vol, tune, test)
    assert not rep["mutations"]["constant"]["passed"] and not rep["passed"]


def test_check_region_uses_the_frozen_split(window):
    from herculaneum.engine import WindowData
    from herculaneum.multiregion import Region

    vol, _, _ = window
    data = WindowData(vol, np.zeros((H, W), bool), np.ones((H, W), bool), "0" * 64, "w")
    split = {"tile": TILE, "test_fraction": 0.25, "axis": 1, "gap": GAP}
    rep = ig.check_region(global_norm, Region("r1", "P1", data, split))
    assert rep["region_id"] == "r1" and rep["region_data_sha256"] == "0" * 64 and not rep["passed"]
    assert ig.check_region(box, Region("r1", "P1", data, split))["passed"]


def test_reused_output_buffer_cannot_hide_reserved_dependence(window):
    output = np.empty((H, W), dtype=np.float64)

    def reuse(v):
        output.fill(v.mean() / 255.0)
        return output

    report = ig.check_tune_independence(reuse, *window)
    assert report["repeat"]["deterministic"]
    assert report["mutations"]["constant"]["tuning_pixels_moved"] == report["tuning_pixels"]
    assert not report["passed"]


@pytest.mark.parametrize("atol", [np.inf, -np.inf, np.nan])
def test_nonfinite_tolerance_rejected(window, atol):
    with pytest.raises(ValueError, match="finite"):
        ig.check_tune_independence(local_mean, *window, atol=atol)


def test_empty_mutation_iterator_rejected(window):
    with pytest.raises(ValueError, match="at least one mutation"):
        ig.check_tune_independence(local_mean, *window, mutations=iter(()))


def test_report_records_the_recipe_output_dtype(window):
    rep = ig.check_tune_independence(lambda v: local_mean(v).astype(np.float32), *window)
    assert rep["output_dtype"] == "float32" and rep["passed"]
    assert ig.check_tune_independence(local_mean, *window)["output_dtype"] == "float64"
