"""Tests for scripts/audit_t23_manifest.py (T23 audit tool, Adam)."""
import importlib.util
import json
import subprocess
import sys
import tempfile
import os
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]
_spec = importlib.util.spec_from_file_location("audit_t23", ROOT / "scripts" / "audit_t23_manifest.py")
A = importlib.util.module_from_spec(_spec)
_spec.loader.exec_module(A)


def base_manifest(**over):
    m = {
        "region_id": "A1", "papyrus_id": "PHercParis4",
        "data_file": "a1.npz", "data_sha256": "a" * 64,
        "source": "https://dl.ashbu.tardis.ed.ac.uk/a1.npz",
        "licence": "CC BY-NC 4.0",
        "volume_shape": [65, 2048, 3072],
        "frame": "PHercParis4/w00_20231016151002", "origin_yx": [0, 0],
        "tile": 128,
        "tune_rects_yxyx": [[0, 0, 128, 128], [0, 128, 128, 256]],
        "test_rects_yxyx": [[1024, 0, 1152, 128]],
        "tune_prevalence": 0.27,
    }
    m.update(over)
    return m


def run_audit(manifests, revealed=None, min_gap=256, radius=96):
    fails = []
    A.audit_set(manifests, fails, min_gap, radius)
    if revealed is not None:
        A.audit_revealed(manifests, revealed, fails, min_gap)
    return fails


def test_clean_manifest_passes():
    assert run_audit([base_manifest()]) == []


def test_two_papyri_distinct_frames_pass():
    b = base_manifest(region_id="B1", papyrus_id="PHerc1722", data_sha256="b" * 64,
                      data_file="b1.npz", frame="PHerc1722/s01", origin_yx=[500, 500])
    assert run_audit([base_manifest(), b]) == []


def test_duplicate_region_id_fails():
    assert any("dup_region_id" in f for f in run_audit([base_manifest(), base_manifest()]))


def test_duplicate_sha_fails():
    b = base_manifest(region_id="B1", papyrus_id="PHerc1722", data_file="b1.npz")
    assert any("dup_data_sha" in f for f in run_audit([base_manifest(), b]))


def test_missing_licence_fails():
    m = base_manifest()
    del m["licence"]
    assert any("missing[licence]" in f for f in run_audit([m]))


def test_unknown_licence_fails():
    assert any("licence_unknown" in f for f in run_audit([base_manifest(licence="do-whatever")]))


def test_test_statistic_forbidden():
    assert any("forbidden_stat" in f for f in run_audit([base_manifest(test_ink_pixels=123)]))
    assert any("forbidden_stat" in f for f in run_audit([base_manifest(test_prevalence=0.1)]))


def test_declared_null_statistic_allowed():
    # explicit null = declared-absent statistic; documents non-computation
    assert run_audit([base_manifest(test_ink_px=None)]) == []
    assert run_audit([base_manifest(test_prevalence=None)]) == []


def test_declared_null_must_be_null():
    # a present, non-null value under a forbidden key still fails
    assert any("forbidden_stat" in f for f in run_audit([base_manifest(test_ink_px=0)]))


def test_documentation_note_key_allowed():
    # "test_ink_note" documents the absence of test statistics; it is not one
    assert run_audit([base_manifest(test_ink_note="NOT inspected before freeze")]) == []


def test_tune_test_overlap_fails():
    m = base_manifest(test_rects_yxyx=[[0, 128, 128, 256]])
    assert any("tune_test_overlap" in f for f in run_audit([m]))


def test_bad_rect_fails():
    assert any("rect_size" in f for f in run_audit([base_manifest(test_rects_yxyx=[[0, 0, 100, 128]])]))
    assert any("rect" in f for f in run_audit([base_manifest(test_rects_yxyx=[[0, 0, 128]])]))
    assert any("rect_outside" in f for f in run_audit([base_manifest(test_rects_yxyx=[[2000, 0, 2128, 128]])]))


def test_sha_format_fails():
    assert any("sha_format" in f for f in run_audit([base_manifest(data_sha256="AB" * 32)]))


def test_frame_overlap_fails():
    b = base_manifest(region_id="B1", data_sha256="b" * 64, data_file="b1.npz",
                      origin_yx=[64, 64])
    assert any("frame_overlap" in f for f in run_audit([base_manifest(), b]))


def test_cross_region_tune_test_proximity_fails():
    # B shifted right by 300 px and down by 896 px so that B's tune band sits
    # at the same height as A's test band: horizontal gap = 300 - 128 = 172 px.
    b = base_manifest(region_id="B1", data_sha256="b" * 64, data_file="b1.npz",
                      origin_yx=[896, 300])
    # need = max(2 * radius, min_gap): 192 with min_gap=64, radius=96 -> 172 fails
    assert any("cross_region_gap" in f for f in
               run_audit([base_manifest(), b], min_gap=64, radius=96))
    # need = 80 with min_gap=64, radius=40 -> gap 172 passes
    assert run_audit([base_manifest(), b], min_gap=64, radius=40) == []


def test_revealed_window_contamination_fails():
    revealed = {"windows": [{"label": "H002-test", "frame": "PHercParis4/w00_20231016151002",
                             "rects_yxyx": [[1024, 0, 1152, 128]]}]}
    fails = run_audit([base_manifest()], revealed=revealed, min_gap=256)
    assert any("revealed_contamination" in f for f in fails)
    # a test band far away passes
    m = base_manifest(test_rects_yxyx=[[1600, 0, 1728, 128]])
    assert run_audit([m], revealed=revealed, min_gap=256) == []


def test_cli_end_to_end():
    with tempfile.TemporaryDirectory() as d:
        p = os.path.join(d, "m.json")
        json.dump(base_manifest(), open(p, "w"))
        r = subprocess.run([sys.executable, str(ROOT / "scripts" / "audit_t23_manifest.py"),
                            "--manifests", p], capture_output=True, text=True)
        assert r.returncode == 0, r.stdout
        bad = os.path.join(d, "bad.json")
        json.dump(base_manifest(test_ink_pixels=1), open(bad, "w"))
        r2 = subprocess.run([sys.executable, str(ROOT / "scripts" / "audit_t23_manifest.py"),
                             "--manifests", bad], capture_output=True, text=True)
        assert r2.returncode == 1 and "forbidden_stat" in r2.stdout
