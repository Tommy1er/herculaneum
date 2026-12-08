import numpy as np
import pytest

from herculaneum.metrics import binary_scores
from herculaneum.spatial_uncertainty import paired_block_f05


def test_identical_methods_have_zero_interval():
    counts = [[3, 2, 1, 5], [0, 1, 0, 8]]
    out = paired_block_f05(counts, counts, seed=7, n_resamples=200)
    assert out["delta_f05"] == 0
    assert out["percentile_95"] == [0, 0]


def test_micro_difference_and_reproducible_interval():
    truth = np.array([[1, 1, 0, 0], [1, 0, 0, 0]])
    a = np.array([[1, 1, 0, 0], [0, 0, 0, 0]])
    b = np.ones_like(a)
    def counts(pred):
        return [[binary_scores(p, t)[k] for k in ("tp", "fp", "fn", "tn")]
                for p, t in zip(pred, truth)]
    x = paired_block_f05(counts(a), counts(b), seed=11, n_resamples=200)
    expected = binary_scores(a, truth)["f05"] - binary_scores(b, truth)["f05"]
    assert x["delta_f05"] == pytest.approx(expected)
    assert x == paired_block_f05(counts(a), counts(b), seed=11, n_resamples=200)


@pytest.mark.parametrize("bad", [
    [[1, 0, 0, 1]], [[1, 0, 0, 1], [0, 0, 0, 0]],
    [[1, 0, 0, 1], [1, 0, 0, 1.5]],
    [[1, 0, 0, 1], [1, -1, 0, 2]],
    [[1, 0, 0, 1], [1, 0, 0, 1]],
])
def test_reject_invalid_or_mismatched_blocks(bad):
    reference = [[1, 0, 0, 1], [0, 0, 0, 2]]
    with pytest.raises(ValueError):
        paired_block_f05(bad, reference, seed=1, n_resamples=100)


def test_negative_only_blocks_are_retained():
    a = [[1, 0, 0, 1], [0, 0, 0, 2]]
    b = [[1, 0, 0, 1], [0, 2, 0, 0]]
    out = paired_block_f05(a, b, seed=8, n_resamples=200)
    assert out["n_blocks"] == 2
    assert out["delta_f05"] > 0
    assert out["percentile_95"][0] == 0
