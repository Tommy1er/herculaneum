"""Tests for T17 holdout window selection, deterministic NPZ, and anti-leakage guarantees."""

from __future__ import annotations

import json
import subprocess
import sys
from pathlib import Path

import numpy as np
import pytest

from herculaneum import engine, holdout
from herculaneum.tiles import spatial_split

ROOT = Path(__file__).resolve().parents[1]


def _make_fake_arrays(seed: int = 0, flip_test_ink: bool = False):
    rng = np.random.default_rng(seed)
    z, h, w = 8, 128, 256
    vol = rng.integers(80, 200, size=(z, h, w), dtype=np.uint8)
    ink_2d = np.zeros((h, w), dtype=np.uint8)
    ink_2d[16:48, 16:240] = 255
    if flip_test_ink:
        # Flip right quarter (test band)
        ink_2d[:, 3 * w // 4:] = 255 - ink_2d[:, 3 * w // 4:]
    ink_3d = np.zeros((z, h, w), dtype=np.uint8)
    ink_3d[4] = ink_2d
    sup_3d = np.zeros((z, h, w), dtype=np.uint8)
    sup_3d[4] = 255
    return vol, ink_3d, sup_3d


def test_boxes_clear_chebyshev():
    a = (0, 100, 0, 100)
    assert holdout.boxes_clear(a, (150, 250, 0, 100), clearance=50)
    assert not holdout.boxes_clear(a, (149, 250, 0, 100), clearance=50)
    assert holdout.boxes_clear(a, (0, 100, 150, 250), clearance=50)
    assert not holdout.boxes_clear(a, (50, 150, 50, 150), clearance=0)


def test_select_disjoint_window_row_major_and_clearance():
    # Scale=32, full 512x1024 -> coarse 16x32
    coarse = np.full((16, 32), 255, dtype=np.uint8)
    # Exclude top-left 128x256 with clearance 128 -> x0 >= 384 or y0 >= 256
    y0, x0 = holdout.select_disjoint_window(
        coarse,
        full_shape_hw=(512, 1024),
        scale=32,
        window_hw=(128, 256),
        step=128,
        excluded_boxes_yxyx=[(0, 128, 0, 256)],
        clearance_px=128,
    )
    assert (y0, x0) == (0, 384)

    # Zero out supervision in row 0..3 (y < 128) -> (128, 384) is first clear in row-major order
    coarse[:4, :] = 0
    y0_2, x0_2 = holdout.select_disjoint_window(
        coarse,
        full_shape_hw=(512, 1024),
        scale=32,
        window_hw=(128, 256),
        step=128,
        excluded_boxes_yxyx=[(0, 128, 0, 256)],
        clearance_px=128,
    )
    assert (y0_2, x0_2) == (128, 384)

    # Zero out supervision in row 0..7 (y < 256) -> (256, 0) is clear in y
    coarse[:8, :] = 0
    y0_3, x0_3 = holdout.select_disjoint_window(
        coarse,
        full_shape_hw=(512, 1024),
        scale=32,
        window_hw=(128, 256),
        step=128,
        excluded_boxes_yxyx=[],
        clearance_px=0,
    )
    assert (y0_3, x0_3) == (256, 0)


def test_select_disjoint_window_raises_when_none():
    coarse = np.zeros((16, 32), dtype=np.uint8)
    with pytest.raises(ValueError, match="no 100%-supervised window"):
        holdout.select_disjoint_window(
            coarse,
            full_shape_hw=(512, 1024),
            scale=32,
            window_hw=(128, 256),
            step=128,
            excluded_boxes_yxyx=[],
            clearance_px=0,
        )


def test_write_deterministic_npz_identical_sha_and_engine_compatible(tmp_path):
    rng = np.random.default_rng(1)
    vol = rng.integers(0, 256, size=(8, 64, 64), dtype=np.uint8)
    ink = rng.random((64, 64)) > 0.8
    sup = np.ones((64, 64), dtype=bool)

    p1 = tmp_path / "a.npz"
    p2 = tmp_path / "b.npz"
    sha1 = holdout.write_deterministic_npz(p1, volume=vol, ink=ink, supervision=sup)
    sha2 = holdout.write_deterministic_npz(p2, volume=vol, ink=ink, supervision=sup)
    assert sha1 == sha2
    assert p1.read_bytes() == p2.read_bytes()

    loaded = engine.load_npz(p1, expected_sha256=sha1)
    assert np.array_equal(loaded.volume, vol)
    assert np.array_equal(loaded.ink, ink)
    assert np.array_equal(loaded.supervision, sup)

    # Cross-platform ZIP metadata regression check (Codex P2: fixed create_system=3)
    import zipfile

    with zipfile.ZipFile(p1, "r") as zf:
        infos = zf.infolist()
        assert [i.filename for i in infos] == ["volume.npy", "ink.npy", "supervision.npy"]
        for info in infos:
            assert info.create_system == 3
            assert info.date_time == holdout.FIXED_ZIP_DATE
            assert info.external_attr == 0o644 << 16


def test_ct_zero_block_diagnostic():
    vol = np.full((8, 128, 256), 100, dtype=np.uint8)
    # Zero out one 32x32 block in tune (x=[0,32)) and one in test (x=[224,256))
    vol[:, 0:32, 0:32] = 0
    vol[:, 0:32, 224:256] = 0
    split = {"tile": 32, "test_fraction": 0.25, "axis": 1, "gap": 16}
    diag = holdout.ct_zero_block_diagnostic(vol, split)
    assert diag["tune_all_zero_blocks"] == 1
    assert diag["test_all_zero_blocks"] == 1
    assert diag["gap_all_zero_blocks"] == 0
    assert diag["total_all_zero_blocks"] == 2
    assert diag["ink_labels_accessed"] is False


def test_fetch_window_blockwise_validates_grid_and_domains():
    vol, ink_3d, sup_3d = _make_fake_arrays()
    v, i, s, diag = holdout.fetch_window_blockwise(
        volume_array=vol,
        ink_array=ink_3d,
        supervision_array=sup_3d,
        y0=0,
        x0=0,
        height=128,
        width=256,
        block_rows=48,
    )
    assert np.array_equal(v, vol)
    assert np.array_equal(i, ink_3d[4] == 255)
    assert np.array_equal(s, sup_3d[4] == 255)
    assert diag["blocks_fetched"] == 3
    assert "layer 4 only" in diag["ink_layers"]

    # Non-binary ink value must fail
    bad_ink = ink_3d.copy()
    bad_ink[4, 0, 0] = 128
    with pytest.raises(ValueError, match="unexpected values"):
        holdout.fetch_window_blockwise(
            volume_array=vol,
            ink_array=bad_ink,
            supervision_array=sup_3d,
            y0=0,
            x0=0,
            height=128,
            width=256,
            block_rows=64,
        )

    # Shape mismatch must fail
    with pytest.raises(ValueError, match="do not share a grid"):
        holdout.fetch_window_blockwise(
            volume_array=vol[:, :64, :],
            ink_array=ink_3d,
            supervision_array=sup_3d,
            y0=0,
            x0=0,
            height=64,
            width=64,
        )


def test_manifest_tune_only_npz_and_alignment_never_leak_test_labels(tmp_path):
    split = {"tile": 32, "test_fraction": 0.25, "axis": 1, "gap": 16}

    vol_a, ink_a3, sup_a3 = _make_fake_arrays(seed=7, flip_test_ink=False)
    vol_b, ink_b3, sup_b3 = _make_fake_arrays(seed=7, flip_test_ink=True)
    assert not np.array_equal(ink_a3, ink_b3)

    va, ia, sa, da = holdout.fetch_window_blockwise(
        volume_array=vol_a, ink_array=ink_a3, supervision_array=sup_a3,
        y0=0, x0=0, height=128, width=256, block_rows=64,
    )
    vb, ib, sb, db = holdout.fetch_window_blockwise(
        volume_array=vol_b, ink_array=ink_b3, supervision_array=sup_b3,
        y0=0, x0=0, height=128, width=256, block_rows=64,
    )

    sha_a = holdout.write_deterministic_npz(tmp_path / "a.npz", volume=va, ink=ia, supervision=sa)
    sha_b = holdout.write_deterministic_npz(tmp_path / "b.npz", volume=vb, ink=ib, supervision=sb)
    assert sha_a != sha_b

    # Tune-only NPZs MUST be bit-for-bit identical even though test labels flipped!
    tune_tiles, _ = spatial_split(ia.shape, split["tile"], test_fraction=split["test_fraction"],
                                  axis=split["axis"], gap=split["gap"])
    tsha_a = holdout.write_deterministic_npz(
        tmp_path / "a_tune.npz", volume=va, ink=holdout.tune_only_ink(ia, tune_tiles), supervision=sa
    )
    tsha_b = holdout.write_deterministic_npz(
        tmp_path / "b_tune.npz", volume=vb, ink=holdout.tune_only_ink(ib, tune_tiles), supervision=sb
    )
    assert tsha_a == tsha_b

    ma = holdout.build_manifest(
        fragment_id="SYNTH", surface_id="s0", segment_url="https://example.test",
        y0=0, x0=0, volume=va, ink=ia, supervision=sa, split=split,
        selection_rule="test", excluded_rois_yxyx=[], diagnostics=da,
        npz_path=tmp_path / "a.npz", npz_file_sha256=sha_a, tune_only_npz_sha256=tsha_a,
    )
    mb = holdout.build_manifest(
        fragment_id="SYNTH", surface_id="s0", segment_url="https://example.test",
        y0=0, x0=0, volume=vb, ink=ib, supervision=sb, split=split,
        selection_rule="test", excluded_rois_yxyx=[], diagnostics=db,
        npz_path=tmp_path / "b.npz", npz_file_sha256=sha_b, tune_only_npz_sha256=tsha_b,
    )

    assert ma["split_preview"]["test_ink_px"] is None
    assert ma["counts"]["ink_in_supervised"] is None
    assert ma["split_preview"] == mb["split_preview"]
    assert ma["counts"] == mb["counts"]

    # Alignment PNGs (if Pillow is installed) MUST be identical across flipped test labels.
    PIL = pytest.importorskip("PIL")
    _ = PIL
    holdout.render_tune_alignment(
        va, ia, sa, split,
        overview_path=tmp_path / "a_ov.png", zoom_path=tmp_path / "a_zm.png", z_slice=(2, 6), zoom_size=64
    )
    holdout.render_tune_alignment(
        vb, ib, sb, split,
        overview_path=tmp_path / "b_ov.png", zoom_path=tmp_path / "b_zm.png", z_slice=(2, 6), zoom_size=64
    )
    assert (tmp_path / "a_ov.png").read_bytes() == (tmp_path / "b_ov.png").read_bytes()
    assert (tmp_path / "a_zm.png").read_bytes() == (tmp_path / "b_zm.png").read_bytes()


def test_cli_smoke_end_to_end(tmp_path):
    out = tmp_path / "smoke.json"
    proc = subprocess.run(
        [
            sys.executable,
            str(ROOT / "scripts" / "acquire_holdout.py"),
            "smoke",
            "--layers", "8",
            "--height", "128",
            "--width", "384",
            "--seed", "42",
            "--out", str(out),
        ],
        capture_output=True,
        text=True,
        check=True,
    )
    report = json.loads(out.read_text(encoding="utf-8"))
    assert report["deterministic_npz_verified"] is True
    assert report["candidates_evaluated"] > 0
    assert "B1" in report["synthetic_scores_summary"]
    assert "glm_combination" in report["synthetic_scores_summary"]
    assert proc.returncode == 0


@pytest.mark.parametrize("field", ["ink_array", "supervision_array"])
def test_mask_values_checked_before_uint8_conversion(field):
    volume = np.zeros((1, 2, 2), dtype=np.uint8)
    sources = dict(volume_array=volume, ink_array=volume, supervision_array=volume)
    sources[field] = np.array([[[256, 511], [0, 255]]], dtype=np.uint16)
    with pytest.raises(ValueError, match="binary source values"):
        holdout.fetch_window_blockwise(**sources, y0=0, x0=0, height=2, width=2)


def test_zero_volume_chunks_detects_silent_zero_fill():
    vol = np.full((4, 256, 128), 7, dtype=np.uint8)
    vol[:, 128:, :] = 0  # chunk (1, 0) fully zero
    assert holdout.zero_volume_chunks(vol) == [(1, 0)]
    # finer grid: the same zero region spans two 128x64 chunks
    assert holdout.zero_volume_chunks(vol, chunk_h=128, chunk_w=64) == [(1, 0), (1, 1)]


def test_zero_volume_chunks_partial_zero_not_flagged():
    vol = np.full((4, 128, 128), 7, dtype=np.uint8)
    vol[0, 0, 0] = 0  # a single zero voxel is not a zero chunk
    assert holdout.zero_volume_chunks(vol) == []


def test_zero_volume_chunks_rejects_invalid_input():
    with pytest.raises(ValueError, match="3D"):
        holdout.zero_volume_chunks(np.zeros((128, 128), dtype=np.uint8))
    with pytest.raises(ValueError, match="positive"):
        holdout.zero_volume_chunks(np.zeros((4, 128, 128), dtype=np.uint8), chunk_h=0)


def test_zero_volume_chunks_partial_edge_blocks():
    # Non-multiple window (160 = 128 + 32): the bottom strip is four PARTIAL
    # 32x128 edge blocks; fully zero ones must be reported, not rejected.
    vol = np.full((4, 160, 512), 7, dtype=np.uint8)
    vol[:, 128:160, :] = 0
    assert holdout.zero_volume_chunks(vol) == [(1, 0), (1, 1), (1, 2), (1, 3)]
    # A partial edge block with a single non-zero voxel is NOT flagged.
    vol2 = np.full((4, 160, 512), 7, dtype=np.uint8)
    vol2[:, 128:160, 0:128] = 0
    vol2[0, 128, 0] = 7
    assert holdout.zero_volume_chunks(vol2) == []
    # Full-chunk detection still works inside a non-multiple window.
    vol3 = np.full((4, 160, 512), 7, dtype=np.uint8)
    vol3[:, 0:128, 256:384] = 0
    assert holdout.zero_volume_chunks(vol3) == [(0, 2)]


def test_manifest_non_multiple_window_160x512(tmp_path):
    # Regression (Codex review of #28): a 160x512 window with 32-px tiles and a
    # 16-px gap has valid tuning/test tiles; manifest generation must succeed
    # (previously zero_volume_chunks raised ValueError AFTER the NPZ was written).
    rng = np.random.default_rng(0)
    z, h, w = 8, 160, 512
    vol = rng.integers(80, 200, size=(z, h, w), dtype=np.uint8)
    ink = np.zeros((z, h, w), dtype=np.uint8)
    ink[4, 16:48, 16:480] = 255
    sup = np.zeros((z, h, w), dtype=np.uint8)
    sup[4] = 255
    va, ia, sa, da = holdout.fetch_window_blockwise(
        volume_array=vol, ink_array=ink, supervision_array=sup,
        y0=0, x0=0, height=h, width=w, block_rows=32,
    )
    sha = holdout.write_deterministic_npz(tmp_path / "a.npz", volume=va, ink=ia, supervision=sa)
    kwargs = dict(
        fragment_id="SYNTH", surface_id="s0", segment_url="https://example.test",
        y0=0, x0=0, ink=ia, supervision=sa,
        split={"tile": 32, "test_fraction": 0.25, "axis": 1, "gap": 16},
        selection_rule="test", excluded_rois_yxyx=[], diagnostics=da,
        npz_path=tmp_path / "a.npz", npz_file_sha256=sha,
    )
    manifest = holdout.build_manifest(volume=va, **kwargs)
    assert manifest["split_preview"]["tune_tile_count"] > 0
    assert manifest["split_preview"]["test_tile_count"] > 0
    assert manifest["volume_integrity"]["zero_chunk_count"] == 0
    # Silent zero-fill of one full chunk (0,1) and one partial edge block (1,3).
    va_zeroed = va.copy()
    va_zeroed[:, 0:128, 128:256] = 0
    va_zeroed[:, 128:160, 384:512] = 0
    manifest2 = holdout.build_manifest(volume=va_zeroed, **kwargs)
    assert manifest2["volume_integrity"]["zero_chunk_count"] == 2
    assert manifest2["volume_integrity"]["zero_chunks_byx"] == [[0, 1], [1, 3]]


def test_manifest_records_volume_integrity(tmp_path):
    vol, ink_3d, sup_3d = _make_fake_arrays()
    va, ia, sa, da = holdout.fetch_window_blockwise(
        volume_array=vol, ink_array=ink_3d, supervision_array=sup_3d,
        y0=0, x0=0, height=128, width=256, block_rows=64,
    )
    va_zeroed = va.copy()
    va_zeroed[:, :, 128:256] = 0  # chunk (0, 1) silently zero-filled
    sha = holdout.write_deterministic_npz(
        tmp_path / "a.npz", volume=va_zeroed, ink=ia, supervision=sa
    )
    manifest = holdout.build_manifest(
        fragment_id="SYNTH", surface_id="s0", segment_url="https://example.test",
        y0=0, x0=0, volume=va_zeroed, ink=ia, supervision=sa,
        split={"tile": 32, "test_fraction": 0.25, "axis": 1, "gap": 16},
        selection_rule="test", excluded_rois_yxyx=[], diagnostics=da,
        npz_path=tmp_path / "a.npz", npz_file_sha256=sha,
    )
    integrity = manifest["volume_integrity"]
    assert integrity["zero_chunk_count"] == 1
    assert integrity["zero_chunks_byx"] == [[0, 1]]


class _ChunkedArray:
    """Minimal zarr-like wrapper exposing .chunks (used by fetch diagnostics)."""

    def __init__(self, arr, chunks):
        self._arr = arr
        self.shape = arr.shape
        self.chunks = chunks
        self.dtype = arr.dtype

    def __getitem__(self, item):
        return self._arr[item]


def test_zero_volume_chunks_offset_grid_source_alignment():
    # Window 192 tall at global y0=64: source chunk boundaries fall at local
    # 64; offset 64 yields a leading PARTIAL block [0, 64) then a full block.
    vol = np.full((4, 192, 256), 9, dtype=np.uint8)
    assert holdout.zero_volume_chunks(vol, offset_y=64) == []
    vol[:, 0:64, :] = 0  # tail of the previous source chunk: spans BOTH
    # x-blocks at by=0, so both partial edge blocks are flagged
    assert holdout.zero_volume_chunks(vol, offset_y=64) == [(0, 0), (0, 1)]
    vol[:, 0:64, :] = 9
    vol[:, 64:192, 0:128] = 0  # one FULL source chunk silently zero-filled
    assert holdout.zero_volume_chunks(vol, offset_y=64) == [(1, 0)]
    with pytest.raises(ValueError, match="offsets must satisfy"):
        holdout.zero_volume_chunks(vol, offset_y=128)


def test_manifest_volume_integrity_follows_source_chunks(tmp_path):
    # Counter-review limit 1: a misaligned window must still flag a fully
    # zero-filled SOURCE chunk, because the detection grid follows the source
    # chunk grid with the proper offset.
    # Source segment is 256 px tall (two 128 px chunks); the window
    # [64, 256) starts mid-chunk and is 192 px tall, so its bottom edge
    # coincides with the segment bottom and the zeroed region below is
    # exactly one full source chunk (source rows 128:256, cols 0:128).
    z, h, w = 4, 256, 256
    window_h = 192
    vol = np.full((z, h, w), 9, dtype=np.uint8)
    ink = np.zeros((z, h, w), dtype=np.uint8)
    ink[2, 32:64, 32:224] = 255
    sup = np.zeros((z, h, w), dtype=np.uint8)
    sup[2] = 255
    va, ia, sa, da = holdout.fetch_window_blockwise(
        volume_array=_ChunkedArray(vol, (z, 128, 128)),
        ink_array=_ChunkedArray(ink, (z, 128, 128)),
        supervision_array=_ChunkedArray(sup, (z, 128, 128)),
        y0=64, x0=0, height=window_h, width=w, block_rows=64,
    )
    assert da["chunk_grid_aligned"] is False
    va_zeroed = va.copy()
    va_zeroed[:, 64:192, 0:128] = 0  # one full source chunk, silently zero
    sha = holdout.write_deterministic_npz(
        tmp_path / "a.npz", volume=va_zeroed, ink=ia, supervision=sa
    )
    manifest = holdout.build_manifest(
        fragment_id="SYNTH", surface_id="s0", segment_url="https://example.test",
        y0=64, x0=0, volume=va_zeroed, ink=ia, supervision=sa,
        split={"tile": 32, "test_fraction": 0.25, "axis": 1, "gap": 16},
        selection_rule="test", excluded_rois_yxyx=[], diagnostics=da,
        npz_path=tmp_path / "a.npz", npz_file_sha256=sha,
    )
    integrity = manifest["volume_integrity"]
    assert integrity["chunk_hw"] == [128, 128]
    assert integrity["grid_offsets_yx"] == [64, 0]
    assert integrity["source_grid_aligned"] is False
    assert integrity["zero_chunk_count"] == 1
    assert integrity["zero_chunks_byx"] == [[1, 0]]
