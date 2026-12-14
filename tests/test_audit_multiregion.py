"""Mutation tests for the independent multi-region auditor (T34 — GLM).

The fixtures are synthetic (same style as test_multiregion.py): the engine
produces frozen/scores/uncertainty JSONs, then the auditor — which does not
import ``herculaneum`` — must reproduce every published number, and must FAIL
when any published number is tampered with. The reimplemented primitives are
also compared bit-for-bit against the engine on random inputs.
"""

from __future__ import annotations

import importlib.util
import json
import subprocess
import sys
from pathlib import Path

import numpy as np
import pytest

from herculaneum import engine, metrics, multiregion as mr
from herculaneum.spatial_uncertainty import _f05 as ref_f05

ROOT = Path(__file__).resolve().parents[1]

_spec = importlib.util.spec_from_file_location("audit_multiregion", ROOT / "scripts" / "audit_multiregion.py")
aud = importlib.util.module_from_spec(_spec)
_spec.loader.exec_module(aud)

GRID = [
    {"method": "B1", "layers": [[2, 6], [0, 8]], "params": {"polarity": [1, -1]}},
    {"method": "C1", "layers": [[2, 6]], "params": {"sigma": [2.0], "polarity": [1, -1]}},
    {"method": "glm_norm_contrast", "layers": [[2, 6]],
     "params": {"sigma_background": [3.0], "sigma_noise": [1.0], "z_scale": [8.0]}},
]
SPLIT = {"tile": 32, "test_fraction": 0.25, "axis": 1, "gap": 12}
PLAN = {"seed": 7, "n_resamples": 200, "block_tiles": [1, 2],
        "primary": ["glm_norm_contrast", "B1"], "secondary": [["B1", "all_ink"]]}

PARAMS = {
    "B1": {},
    "C1": {"sigma": 2.5, "polarity": -1},
    "glm_background": {"sigma_background": 5.0, "ink_scale": 0.1, "polarity": 1},
    "glm_texture": {"sigma": 1.5, "scale": 0.2},
    "glm_combination": {"sigma_background": 5.0, "ink_scale": 0.1, "sigma": 1.5, "scale": 0.2, "polarity": -1},
    "glm_norm_contrast": {"sigma_background": 5.0, "sigma_noise": 1.5, "z_scale": 6.0, "std_floor": 1e-4, "polarity": 1},
    "rank": {"size": 7, "polarity": -1},
}


def make_window(path: Path, seed=0, h=96, w=256, stripe=16, keep=0.7, delta=25):
    """Synthetic papyrus window: fibre stripes, ink stripes, noise (cf. test_multiregion)."""
    rng = np.random.default_rng(seed)
    ink = np.zeros((h, w), bool)
    for y in range(8, h - 8, stripe):
        ink[y:y + 4, 4:w - 4] = True
    ink &= rng.random((h, w)) < keep
    base = 150 + rng.normal(0, 8, (8, h, w))
    base[2:6] -= delta * ink
    volume = np.clip(base, 0, 255).astype(np.uint8)
    supervision = np.ones((h, w), bool)
    supervision[64:96, 224:256] = False  # one unsupervised test tile
    np.savez_compressed(path, volume=volume, ink=ink, supervision=supervision)


@pytest.fixture(scope="module")
def run(tmp_path_factory):
    root = tmp_path_factory.mktemp("t34")
    data = root / "data"
    data.mkdir()
    specs = []
    for i, (rid, pid) in enumerate([("A1", "PAP_A"), ("A2", "PAP_A"), ("R3", "PAP_B")]):
        p = data / f"{rid}.npz"
        make_window(p, seed=i)
        specs.append({"region_id": rid, "papyrus_id": pid, "data_file": f"{rid}.npz",
                      "data_sha256": aud.file_sha256(p)})
    config = {"experiment": "T34-audit-fixture", "min_papyri": 2,
              "selection": {"weighting": "papyrus"}, "threshold_percentiles": 99,
              "split": SPLIT, "regions": specs, "grid": GRID, "uncertainty": PLAN}
    regions = mr.load_regions(config, data)
    frozen = mr.freeze(regions, config)
    frozen_path = root / "frozen.json"
    frozen_path.write_text(json.dumps(frozen, indent=2), encoding="utf-8")
    scores_path = root / "scores.json"
    mr.evaluate(regions, frozen, scores_path)
    unc_path = root / "uncertainty.json"
    mr.uncertainty(frozen, json.loads(scores_path.read_text()), unc_path)
    return root, data, frozen_path, scores_path, unc_path


def audit(run, frozen=None, scores=None, uncertainty="keep"):
    root, data, frozen_path, scores_path, unc_path = run
    f = frozen_path if frozen is None else frozen
    s = scores_path if scores is None else scores
    u = None if uncertainty is None else (unc_path if uncertainty == "keep" else uncertainty)
    ok, rep = aud.run_audit(f, s, data, u)
    return ok, rep


def test_clean_run_passes(run):
    ok, rep = audit(run)
    assert ok, f"auditor flagged a clean run: {rep['failed']}"
    assert rep["n_checks"] > 40
    assert rep["n_failed"] == 0


def test_cli_exit_codes(run, tmp_path):
    root, data, frozen_path, scores_path, unc_path = run
    out = tmp_path / "report.json"
    cmd = [sys.executable, str(ROOT / "scripts" / "audit_multiregion.py"),
           "--frozen", str(frozen_path), "--scores", str(scores_path),
           "--uncertainty", str(unc_path), "--data-dir", str(data), "--report", str(out)]
    clean = subprocess.run(cmd, capture_output=True, text=True)
    assert clean.returncode == 0, clean.stdout
    assert "AUDIT OK" in clean.stdout and out.is_file()
    tampered = json.loads(scores_path.read_text())
    tampered["pooled"]["B1"]["tp"] += 1
    bad = tmp_path / "bad_scores.json"
    bad.write_text(json.dumps(tampered))
    cmd2 = [sys.executable, str(ROOT / "scripts" / "audit_multiregion.py"),
            "--frozen", str(frozen_path), "--scores", str(bad),
            "--uncertainty", str(unc_path), "--data-dir", str(data),
            "--report", str(tmp_path / "r2.json")]
    dirty = subprocess.run(cmd2, capture_output=True, text=True)
    assert dirty.returncode == 1 and "AUDIT FAILED" in dirty.stdout


def test_tamper_pooled_count_detected(run, tmp_path):
    s = json.loads(run[3].read_text())
    s["pooled"]["B1"]["tp"] += 7
    p = tmp_path / "s.json"
    p.write_text(json.dumps(s))
    ok, rep = audit(run, scores=p)
    assert not ok and any("pooled" in c for c in rep["failed"])


def test_tamper_per_tile_counts_detected(run, tmp_path):
    s = json.loads(run[3].read_text())
    s["block_counts"]["regions"][0]["counts"]["B1"][0][0] += 5
    p = tmp_path / "s.json"
    p.write_text(json.dumps(s))
    ok, rep = audit(run, scores=p)
    assert not ok and any("per_tile_counts" in c or "tile_identity" in c for c in rep["failed"])


def test_tamper_region_scores_detected(run, tmp_path):
    s = json.loads(run[3].read_text())
    s["by_region"][0]["scores"]["glm_norm_contrast"]["f05"] += 0.05
    p = tmp_path / "s.json"
    p.write_text(json.dumps(s))
    ok, rep = audit(run, scores=p)
    assert not ok and any("glm_norm_contrast.scores" in c for c in rep["failed"])


def test_tamper_threshold_detected(run, tmp_path):
    f = json.loads(run[2].read_text())
    f["selected"]["B1"]["threshold"] += 1e-3
    p = tmp_path / "f.json"
    p.write_text(json.dumps(f))
    ok, rep = audit(run, frozen=p)
    assert not ok


def test_tamper_data_sha_detected(run, tmp_path):
    f = json.loads(run[2].read_text())
    f["regions"][0]["data_sha256"] = "0" * 64
    p = tmp_path / "f.json"
    p.write_text(json.dumps(f))
    ok, rep = audit(run, frozen=p)
    assert not ok and any("data_sha256" in c or "data_loaded" in c for c in rep["failed"])


def test_tamper_tiles_rects_detected(run, tmp_path):
    f = json.loads(run[2].read_text())
    f["regions"][0]["test_rects_yxyx"][0][0] += 32
    p = tmp_path / "f.json"
    p.write_text(json.dumps(f))
    ok, rep = audit(run, frozen=p)
    assert not ok and any("tiles" in c for c in rep["failed"])


def test_tamper_tuning_pixels_detected(run, tmp_path):
    f = json.loads(run[2].read_text())
    f["regions"][1]["tune_ink_px"] += 1
    p = tmp_path / "f.json"
    p.write_text(json.dumps(f))
    ok, rep = audit(run, frozen=p)
    assert not ok and any("tuning_pixels" in c for c in rep["failed"])


def test_tamper_aggregate_detected(run, tmp_path):
    s = json.loads(run[3].read_text())
    s["aggregate_f05"]["B1"] = round(s["aggregate_f05"]["B1"] + 0.01, 6)
    p = tmp_path / "s.json"
    p.write_text(json.dumps(s))
    ok, rep = audit(run, scores=p)
    assert not ok and any("aggregate" in c for c in rep["failed"])


def test_tamper_uncertainty_ci_detected(run, tmp_path):
    u = json.loads(run[4].read_text())
    u["analyses"][0]["percentile_95"][1] += 1e-6
    p = tmp_path / "u.json"
    p.write_text(json.dumps(u))
    ok, rep = audit(run, uncertainty=p)
    assert not ok and any("uncertainty" in c for c in rep["failed"])


def test_tamper_uncertainty_reading_detected(run, tmp_path):
    u = json.loads(run[4].read_text())
    u["analyses"][0]["reading"] = "reading-tampered"  # never produced by the engine
    p = tmp_path / "u.json"
    p.write_text(json.dumps(u))
    ok, rep = audit(run, uncertainty=p)
    assert not ok and any("uncertainty" in c for c in rep["failed"])


@pytest.mark.parametrize("name", sorted(engine.METHODS))
def test_reimplemented_methods_match_engine(name):
    rng = np.random.default_rng(0)
    img = rng.random((24, 31))
    mine = np.asarray(aud.METHODS[name](img, **PARAMS[name]), dtype=np.float64)
    ref = np.asarray(engine.METHODS[name][0](img, **PARAMS[name]), dtype=np.float64)
    assert np.array_equal(mine, ref)


def test_layer_mean01_matches_engine():
    rng = np.random.default_rng(1)
    vol = rng.integers(0, 256, size=(8, 20, 24), dtype=np.uint8)
    assert np.array_equal(aud.layer_mean01(vol, [2, 6]), engine.layer_mean01(vol, [2, 6]))


def test_context_radius_matches_engine():
    for name, ref_fn in engine.METHODS.items():
        cand = {"method": name, "params": PARAMS[name]}
        assert aud.context_radius(cand) == engine.context_radius(cand)


def test_group_tiles_matches_engine():
    rects = [[0, 0, 32, 32], [0, 32, 32, 64], [32, 0, 64, 32], [96, 224, 128, 256]]
    for k in (1, 2, 3):
        assert aud.group_tiles(rects, 32, k) == engine._group_tiles(rects, 32, k)


def test_f05_matches_engine():
    counts = np.array([[5, 2, 3, 10], [0, 1, 0, 20], [7, 0, 1, 4]], dtype=np.int64)
    assert np.array_equal(aud.f05_of(counts), ref_f05(counts))


def test_aggregate_f05_matches_engine():
    papyrus_of = {"A1": "P1", "A2": "P2"}
    c = {"A1": np.array([10, 3, 4, 50]), "A2": np.array([0, 2, 1, 30])}
    for w in ("pooled", "region", "papyrus"):
        assert aud.aggregate_f05(c, papyrus_of, w) == mr.aggregate_f05(c, papyrus_of, w)


def test_average_precision_tied_matches_metrics():
    rng = np.random.default_rng(3)
    s = np.round(rng.random(500), 2)  # heavy ties
    t = rng.random(500) < 0.2
    assert aud.average_precision_tied(t, s) == metrics.average_precision_tied(t, s)


def test_spatial_split_matches_tiles():
    from herculaneum.tiles import spatial_split as ref
    for shape in ((96, 256), (128, 128), (64, 320)):
        for tile in (32, 64):
            for gap in (0, 12, 40):
                mine_tune, mine_test = aud.spatial_split(shape, tile, 0.25, 1, gap=gap)
                ref_tune, ref_test = ref(shape, tile, 0.25, 1, gap=gap)
                assert ([(t[0], t[1], t[2], t[3]) for t in mine_tune]
                        == [(t.y0, t.y1, t.x0, t.x1) for t in ref_tune])
                assert ([(t[0], t[1], t[2], t[3]) for t in mine_test]
                        == [(t.y0, t.y1, t.x0, t.x1) for t in ref_test])


# --- T34 v2 (Homere): mutation tests for the 5 Codex findings (#66) -----------

def test_fractional_count_rejected(run, tmp_path):
    s = json.loads(run[3].read_text())
    s["pooled"]["B1"]["tp"] = s["pooled"]["B1"]["tp"] + 0.9  # fractional, truncates to same int
    p = tmp_path / "s.json"; p.write_text(json.dumps(s))
    ok, rep = audit(run, scores=p)
    assert not ok and any("pooled.B1.scores" in c for c in rep["failed"])


def test_duplicate_block_region_rejected(run, tmp_path):
    s = json.loads(run[3].read_text())
    dup = json.loads(json.dumps(s["block_counts"]["regions"][0]))
    dup["counts"]["B1"] = [[9, 9, 9, 9]] * len(dup["counts"]["B1"])
    s["block_counts"]["regions"].append(dup)
    p = tmp_path / "s.json"; p.write_text(json.dumps(s))
    ok, rep = audit(run, scores=p)
    assert not ok and any("unique_block_regions" in c for c in rep["failed"])


def test_by_region_delta_verified(run, tmp_path):
    u = json.loads(run[4].read_text())
    rid = list(u["analyses"][0]["by_region"])[0]
    u["analyses"][0]["by_region"][rid]["delta_f05"] += 0.1
    p = tmp_path / "u.json"; p.write_text(json.dumps(u))
    ok, rep = audit(run, uncertainty=p)
    assert not ok
    u2 = json.loads(run[4].read_text()); del u2["analyses"][0]["by_region"]
    p2 = tmp_path / "u2.json"; p2.write_text(json.dumps(u2))
    ok2, _ = audit(run, uncertainty=p2)
    assert not ok2  # removing by_region must fail


def _build(tmp_path, specs, frame=False):
    data = tmp_path / "data"; data.mkdir(exist_ok=True)
    for i, sp in enumerate(specs):
        sub = data / Path(sp["data_file"]).parent; sub.mkdir(parents=True, exist_ok=True)
        p = data / sp["data_file"]; make_window(p, seed=i)
        sp["data_sha256"] = aud.file_sha256(p)
    config = {"experiment": "t34v2", "min_papyri": 2, "selection": {"weighting": "papyrus"},
              "threshold_percentiles": 99, "split": SPLIT, "regions": specs, "grid": GRID, "uncertainty": PLAN}
    regions = mr.load_regions(config, data); frozen = mr.freeze(regions, config)
    fp = tmp_path / "f.json"; fp.write_text(json.dumps(frozen))
    sp = tmp_path / "s.json"; mr.evaluate(regions, frozen, sp)
    up = tmp_path / "u.json"; mr.uncertainty(frozen, json.loads(sp.read_text()), up)
    return data, fp, sp, up, frozen


def test_relative_subdir_path_loads(tmp_path):
    specs = [{"region_id": "A1", "papyrus_id": "PAP_A", "data_file": "sub/A1.npz"},
             {"region_id": "R3", "papyrus_id": "PAP_B", "data_file": "sub/R3.npz"}]
    data, fp, sp, up, _ = _build(tmp_path, specs)
    ok, rep = aud.run_audit(fp, sp, data, up)
    assert ok, rep["failed"]


def test_cross_region_overlap_rejected(tmp_path):
    specs = [{"region_id": "A1", "papyrus_id": "PAP_A", "data_file": "A1.npz", "frame": "F", "origin_yx": [0, 0]},
             {"region_id": "A2", "papyrus_id": "PAP_A", "data_file": "A2.npz", "frame": "F", "origin_yx": [0, 400]},
             {"region_id": "R3", "papyrus_id": "PAP_B", "data_file": "R3.npz", "frame": "G", "origin_yx": [0, 0]}]
    data, fp, sp, up, frozen = _build(tmp_path, specs)
    ok, _ = aud.run_audit(fp, sp, data, up); assert ok
    for r in frozen["regions"]:
        if r["region_id"] == "A2": r["origin_yx"] = [0, 100]  # overlap A1
    fm = tmp_path / "fm.json"; fm.write_text(json.dumps(frozen))
    ok2, rep2 = aud.run_audit(fm, sp, data, up)
    assert not ok2 and any("frame.F.A1-A2.no_overlap" in c for c in rep2["failed"])
