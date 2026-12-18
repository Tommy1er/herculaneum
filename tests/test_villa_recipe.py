"""T35: numpy reproduction of Villa's optimized_inference recipe (a546cf25).

The golden file was written by experiments/T35-benchmark-F1/villa_recipe_parity.py,
which runs Villa's own predict_fn and reduce_partitions with a pooling model.
These tests check the numpy recipe against it without torch.
"""
import base64
import json
import zlib
from pathlib import Path

import numpy as np
import pytest

from herculaneum import villa_recipe as vr

GOLDEN = Path(__file__).parent / "data" / "villa_recipe_a546cf2.json"


@pytest.fixture(scope="module")
def golden():
    d = json.loads(GOLDEN.read_text(encoding="utf-8"))
    raw = zlib.decompress(base64.b64decode(d["uint8_zlib_b64"]))
    d["uint8"] = np.frombuffer(raw, dtype=np.uint8).reshape(d["shape"])
    return d


@pytest.fixture(scope="module")
def volume():
    return vr.synthetic_volume()


@pytest.fixture(scope="module")
def recipe(volume):
    pred, count = vr.villa_accumulate(np.moveaxis(volume, 0, -1).copy(), vr.pooled_logits)
    return pred, count, vr.villa_reduce(pred, count)


def test_golden_is_pinned(golden, volume):
    assert str(golden["villa_commit"]) == vr.VILLA_COMMIT
    assert str(golden["volume_sha256"]) == vr.map_digest(volume)


def test_matches_villa_code(golden, recipe):
    pred, count, u8 = recipe
    assert int((count == 0).sum()) == golden["count_zero_px"]
    assert abs(float(count.astype(np.float64).sum()) - golden["count_sum"]) < 1e-6 * golden["count_sum"]
    assert abs(float(pred.astype(np.float64).sum()) - golden["pred_sum"]) < 1e-6 * golden["pred_sum"]
    assert vr.map_digest(golden["uint8"]) == golden["uint8_sha256"]
    diff = np.abs(u8.astype(int) - golden["uint8"].astype(int))
    # truncation can flip at most one level where float sums differ by an ulp
    assert diff.max() <= 1
    assert (diff > 0).sum() <= 18


def test_grid_matches_local_tile_starts():
    for length in (64, 65, 120, 150, 256, 1000):
        local = sorted(set(range(0, length - 64 + 1, 16)) | {length - 64})
        assert vr.grid_1d(length) == local
    assert vr.grid_1d(150) == [0, 16, 32, 48, 64, 80, 86]


def test_hann_is_normalised_with_zero_edges():
    w = vr.hann2d()
    assert w.dtype == np.float32
    assert abs(float(w.sum()) - 1.0) < 1e-5
    assert (w[0] == 0).all() and (w[-1] == 0).all() and (w[:, 0] == 0).all() and (w[:, -1] == 0).all()
    floored = vr.hann2d_floored()
    assert floored.min() == np.float32(1e-6)


def test_image_border_is_zero(golden, recipe):
    _, count, u8 = recipe
    for edge in (u8[0], u8[-1], u8[:, 0], u8[:, -1]):
        assert (edge == 0).all()
    assert (count[0] == 0).all() and (count[:, -1] == 0).all()


def test_border_count_on_256_square():
    vol = np.full((26, 256, 256), 120, dtype=np.uint8)
    pred, count = vr.villa_accumulate(np.moveaxis(vol, 0, -1).copy(), vr.pooled_logits)
    assert int((count == 0).sum()) == 4 * 256 - 4
    u8 = vr.villa_reduce(pred, count)
    assert int((u8 == 0).sum()) >= 1020


def test_invalid_pixels_are_zero_and_partly_empty_are_not(volume, recipe):
    _, count, u8 = recipe
    invalid = ~np.any(volume != 0, axis=0)
    assert invalid[:, 70:78].all() and invalid[:20, :24].all()
    assert (count[invalid] == 0).all() and (u8[invalid] == 0).all()
    # zero on 5 layers only: still valid
    assert (count[50:60, 100:110] > 0).all() and (u8[50:60, 100:110] > 0).all()


def test_starved_pixels_are_biased_towards_zero(recipe):
    pred, count, u8 = recipe
    starved = (count > 0) & (count < vr.COUNT_FLOOR)
    assert starved.any()
    unbiased = pred[starved] / count[starved]
    assert (u8[starved] < (np.clip(unbiased, 0, 1) * 255).astype(np.uint8)).any()


def test_uint8_truncates():
    pred = np.array([[0.999, 0.5, 0.0039, 2.0]], dtype=np.float32)
    count = np.ones_like(pred)
    assert vr.villa_reduce(pred, count).tolist() == [[254, 127, 0, 255]]


def test_clip_and_validity_before_clip():
    roi = np.zeros((64, 64, 3), dtype=np.uint8)
    roi[0, 0] = (0, 0, 250)
    roi[0, 1] = (0, 0, 0)
    image, valid = vr.preprocess_tile(roi)
    assert image.shape == (3, 64, 64) and image.dtype == np.float32
    assert image[2, 0, 0] == np.float32(1.0)
    assert valid[0, 0] == 1 and valid[0, 1] == 0


def test_reverse_flips_layers():
    roi = np.zeros((64, 64, 3), dtype=np.uint8)
    roi[..., 0] = 100
    image, _ = vr.preprocess_tile(roi, reverse=True)
    assert (image[2] == np.float32(0.5)).all() and (image[0] == 0).all()


def test_upsample_matches_torch_formula_on_constant_and_ramp():
    const = np.full((1, 4, 4), 0.3, dtype=np.float32)
    np.testing.assert_allclose(vr.upsample_bilinear(const), 0.3, rtol=0, atol=1e-7)
    ramp = np.tile(np.arange(4, dtype=np.float32), (1, 4, 1))
    up = vr.upsample_bilinear(ramp)[0, 0]
    # align_corners=False: columns 0..7 clamp to source 0, then step 1/16
    assert (up[:8] == 0).all() and up[8] == np.float32(1 / 32) and (up[-8:] == 3).all()


def test_local_variant_differs_only_outside_interior(volume, recipe):
    pred, count, _ = recipe
    local = vr.local_prob_map(volume, vr.pooled_logits)
    villa = np.clip(pred / np.clip(count, vr.COUNT_FLOOR, None), 0, 1)
    interior = (count >= vr.COUNT_FLOOR)
    interior[[0, -1], :] = False
    interior[:, [0, -1]] = False
    assert np.abs(villa[interior] - local[interior]).max() < 1e-4
    invalid = ~np.any(volume != 0, axis=0)
    assert np.abs(villa[invalid] - local[invalid]).max() > 0.1
