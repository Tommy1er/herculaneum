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


# ------------------------------------------------- probe cases (review of #66) ---
# Each case below was MISSED by t34-glm-1.0 (post-merge probe on main 26c36dc,
# https://github.com/Tommy1er/herculaneum/pull/66#issuecomment-7698094825).

def _write(tmp_path, name, obj):
    p = tmp_path / name
    p.write_text(json.dumps(obj), encoding="utf-8")
    return p


def _rebind(frozen, scores=None, unc=None):
    """Re-stamp the frozen digest on the downstream artifacts, as a careful forger would."""
    d = aud.frozen_digest(frozen)
    if scores is not None:
        scores["frozen_sha256"] = d
    if unc is not None:
        unc["frozen_sha256"] = d


def test_duplicate_block_entry_detected_without_uncertainty(run, tmp_path):
    s = json.loads(run[3].read_text())
    dup = json.loads(json.dumps(s["block_counts"]["regions"][0]))
    dup["counts"]["B1"][0][0] += 5
    s["block_counts"]["regions"].append(dup)
    ok, rep = aud.run_audit(run[2], _write(tmp_path, "s.json", s), run[1], mode="partial")
    assert not ok
    assert "region.A1.published_blocks" in rep["failed"] and "schema.block_regions" in rep["failed"]


def test_unknown_block_entry_detected_without_uncertainty(run, tmp_path):
    s = json.loads(run[3].read_text())
    s["block_counts"]["regions"].append({**s["block_counts"]["regions"][0], "region_id": "GHOST"})
    ok, rep = aud.run_audit(run[2], _write(tmp_path, "s.json", s), run[1], mode="partial")
    assert not ok and "schema.block_regions" in rep["failed"]


@pytest.mark.parametrize("cast", [float, bool], ids=["float", "bool"])
def test_float_or_bool_counts_of_equal_value_detected(run, tmp_path, cast):
    s = json.loads(run[3].read_text())
    rows = s["block_counts"]["regions"][0]["counts"]["B1"]
    rows[0][1] = cast(rows[0][1])
    ok, rep = audit(run, scores=_write(tmp_path, "s.json", s))
    assert not ok and "region.A1.B1.per_tile_counts" in rep["failed"]


def test_fractional_pooled_count_detected(run, tmp_path):
    s = json.loads(run[3].read_text())
    s["pooled"]["B1"]["tp"] = float(s["pooled"]["B1"]["tp"]) + 0.4
    ok, rep = audit(run, scores=_write(tmp_path, "s.json", s))
    assert not ok and "pooled.B1.scores" in rep["failed"]


def test_integral_float_count_detected(run, tmp_path):
    s = json.loads(run[3].read_text())
    s["by_region"][0]["scores"]["C1"]["fn"] = float(s["by_region"][0]["scores"]["C1"]["fn"])
    ok, rep = audit(run, scores=_write(tmp_path, "s.json", s))
    assert not ok and "region.A1.C1.scores" in rep["failed"]


def test_overlapping_windows_in_one_frame_detected(run, tmp_path):
    f = json.loads(run[2].read_text())
    for spec in (f["regions"][0], f["regions"][1], f["config"]["regions"][0], f["config"]["regions"][1]):
        spec.update(frame="PAP_A/seg", origin_yx=[0, 0])
    f["geometry_notes"] = []  # A1/A2 now share a frame: the engine would write no note
    s, u = json.loads(run[3].read_text()), json.loads(run[4].read_text())
    _rebind(f, s, u)
    ok, rep = audit(run, frozen=_write(tmp_path, "f.json", f), scores=_write(tmp_path, "s.json", s),
                    uncertainty=_write(tmp_path, "u.json", u))
    assert not ok
    assert rep["failed"] == ["geometry.PAP_A/seg.A1-A2.windows_disjoint"]


def test_adjacent_windows_too_close_across_regions_detected(run, tmp_path):
    f = json.loads(run[2].read_text())
    # A2 placed right of A1: disjoint windows, but A1's test tiles touch A2's tuning tiles
    for i, origin in ((0, [0, 0]), (1, [0, 256])):
        for spec in (f["regions"][i], f["config"]["regions"][i]):
            spec.update(frame="PAP_A/seg", origin_yx=origin)
    f["geometry_notes"] = []
    _rebind(f)
    ok, rep = aud.run_audit(_write(tmp_path, "f.json", f), None, run[1])
    assert not ok
    assert "geometry.PAP_A/seg.A1-A2.windows_disjoint" not in rep["failed"]
    assert "geometry.PAP_A/seg.A1-A2.tune_test_gap" in rep["failed"]


def test_frame_not_echoed_from_config_detected(run, tmp_path):
    f = json.loads(run[2].read_text())
    f["regions"][2].update(frame="PAP_B/seg", origin_yx=[0, 0])  # not in the config
    ok, rep = aud.run_audit(_write(tmp_path, "f.json", f), None, run[1])
    assert not ok and "schema.config_echo" in rep["failed"]


def test_geometry_notes_recomputed(run, tmp_path):
    ok, rep = aud.run_audit(run[2], None, run[1])
    assert ok and rep["geometry_not_checkable"] == json.loads(run[2].read_text())["geometry_notes"]
    assert any("PAP_A" in n for n in rep["geometry_not_checkable"])
    f = json.loads(run[2].read_text())
    f["geometry_notes"] = []
    ok, rep = aud.run_audit(_write(tmp_path, "f.json", f), None, run[1])
    assert not ok and "geometry.notes" in rep["failed"]


def test_changed_threshold_with_regenerated_outputs_detected(run, tmp_path):
    """The engine re-evaluates a doctored freeze consistently: only re-derivation catches it."""
    root, data, frozen_path, _, _ = run
    f = json.loads(frozen_path.read_text())
    f["selected"]["B1"]["threshold"] = float(f["selected"]["B1"]["threshold"]) * 0.97
    regions = mr.load_regions(f["config"], data)
    s = mr.evaluate(regions, f)
    u = mr.uncertainty(f, s)
    ok, rep = audit(run, frozen=_write(tmp_path, "f.json", f), scores=_write(tmp_path, "s.json", s),
                    uncertainty=_write(tmp_path, "u.json", u))
    assert not ok and rep["failed"] == ["freeze.selected_rederived"]


def test_changed_selected_candidate_detected(run, tmp_path):
    f = json.loads(run[2].read_text())
    other = next(c for c in f["all_candidates_in_order"]
                 if c["method"] == "B1" and c["order"] != f["selected"]["B1"]["order"])
    f["selected"]["B1"] = other  # a real, non-winning candidate row
    ok, rep = aud.run_audit(_write(tmp_path, "f.json", f), None, run[1])
    assert not ok and "freeze.selected_rederived" in rep["failed"]


def test_changed_tuning_f05_of_a_candidate_detected(run, tmp_path):
    f = json.loads(run[2].read_text())
    f["all_candidates_in_order"][1]["tune_f05"] = round(f["all_candidates_in_order"][1]["tune_f05"] + 0.01, 6)
    ok, rep = aud.run_audit(_write(tmp_path, "f.json", f), None, run[1])
    assert not ok and "freeze.candidates_rederived" in rep["failed"]


def test_missing_uncertainty_is_not_a_certificate(run):
    ok, rep = audit(run, uncertainty=None)
    assert not ok and rep["failed"] == ["mode.uncertainty_supplied"]
    ok, rep = aud.run_audit(run[2], run[3], run[1], None, mode="partial")
    assert ok and rep["mode"] == "partial" and rep["certificate"] is False
    ok, rep = audit(run)
    assert ok and rep["mode"] == "certificate" and rep["certificate"] is True


def test_cli_modes(run, tmp_path):
    root, data, frozen_path, scores_path, unc_path = run
    base = [sys.executable, str(ROOT / "scripts" / "audit_multiregion.py"), "--frozen", str(frozen_path),
            "--data-dir", str(data)]
    no_unc = subprocess.run(base + ["--scores", str(scores_path)], capture_output=True, text=True)
    assert no_unc.returncode == 1 and "mode.uncertainty_supplied" in no_unc.stdout
    partial = subprocess.run(base + ["--scores", str(scores_path), "--partial"], capture_output=True, text=True)
    assert partial.returncode == 0 and "not a certificate" in partial.stdout
    fz = subprocess.run(base + ["--freeze-only"], capture_output=True, text=True)
    assert fz.returncode == 0 and "freeze audit, not a certificate" in fz.stdout
    assert aud.frozen_digest(json.loads(frozen_path.read_text())) in fz.stdout
    clash = subprocess.run(base + ["--freeze-only", "--scores", str(scores_path)], capture_output=True, text=True)
    assert clash.returncode == 2


def test_freeze_only_reads_no_test_label(run, monkeypatch):
    """In freeze mode the auditor keeps only tuning labels and never scores a test pixel."""
    seen = []

    def no_scoring(*a, **k):
        raise AssertionError("freeze mode must not score anything")

    monkeypatch.setattr(aud, "binary_scores", no_scoring)
    monkeypatch.setattr(aud, "average_precision_tied", no_scoring)
    real_load = aud.load_window

    def spy_load(path, sha=None):
        volume, ink, sup, digest = real_load(path, sha)
        seen.append((ink, sup))
        return volume, ink, sup, digest

    monkeypatch.setattr(aud, "load_window", spy_load)
    ok, rep = aud.run_audit(run[2], None, run[1])
    assert ok and rep["mode"] == "freeze" and rep["certificate"] is False
    assert not any(c["id"].endswith(".scores") for c in rep["checks"])
    assert len(seen) == 3


def test_bootstrap_uses_recomputed_blocks(run, tmp_path):
    """Published blocks that disagree are flagged at the counts AND ignored by the bootstrap."""
    s = json.loads(run[3].read_text())
    rows = s["block_counts"]["regions"][0]["counts"]["B1"]
    rows[0][0], rows[0][2] = rows[0][0] + 1, rows[0][2] - 1  # same truth totals, other split
    ok, rep = audit(run, scores=_write(tmp_path, "s.json", s))
    assert not ok and "region.A1.B1.per_tile_counts" in rep["failed"]
    assert not any(c.startswith("uncertainty.") for c in rep["failed"])


@pytest.mark.parametrize("bad", [{"seed": -1}, {"n_resamples": 0}, {"block_tiles": [1, 1]},
                                 {"primary": ["B1", "B1"]}, {"secondary": [["B1", "rank"]]},
                                 {"weighting": "voxel"}])
def test_invalid_plan_rejected_in_freeze_only_mode(run, tmp_path, bad):
    f = json.loads(run[2].read_text())
    f["config"]["uncertainty"].update(bad)
    ok, rep = aud.run_audit(_write(tmp_path, "f.json", f), None, run[1])
    assert not ok and "uncertainty.plan_valid" in rep["failed"]


def test_threshold_percentile_100_accepted(run, tmp_path):
    """The engine accepts threshold_percentiles = 100 (np.percentile includes the endpoint)."""
    root, data, frozen_path, _, _ = run
    config = json.loads(frozen_path.read_text())["config"]
    config["threshold_percentiles"] = 100
    frozen = mr.freeze(mr.load_regions(config, data), config)
    ok, rep = aud.run_audit(_write(tmp_path, "f.json", frozen), None, data)
    assert ok, rep["failed"]


def test_nested_data_file_path_accepted(run, tmp_path):
    """The engine publishes the basename of a configured path such as nested/A1.npz."""
    root, data, frozen_path, _, _ = run
    config = json.loads(frozen_path.read_text())["config"]
    nested = tmp_path / "data"
    (nested / "sub").mkdir(parents=True)
    for spec in config["regions"]:
        (nested / "sub" / spec["data_file"]).write_bytes((data / spec["data_file"]).read_bytes())
        spec["data_file"] = f"sub/{spec['data_file']}"
    frozen = mr.freeze(mr.load_regions(config, nested), config)
    assert frozen["regions"][0]["data_file"] == "A1.npz"
    ok, rep = aud.run_audit(_write(tmp_path, "f.json", frozen), None, nested)
    assert ok, rep["failed"]


def test_freeze_only_tuning_archive(tmp_path):
    """T34 (Homere): freeze-only audits the tuning-only archive (cloisonnement),
    no full archive needed; a tampered tuning SHA fails."""
    from herculaneum.tiles import spatial_split, tiles_mask
    import hashlib
    full = tmp_path / "full"; tune = tmp_path / "tune"; full.mkdir(); tune.mkdir()
    def sha(p): return hashlib.sha256(p.read_bytes()).hexdigest()
    specs = []
    for i, (rid, pid) in enumerate([("A1", "PAP_A"), ("R3", "PAP_B")]):
        fp = full / f"{rid}.npz"; make_window(fp, seed=i)
        d = np.load(fp); vol, ink, sup = d["volume"], d["ink"], d["supervision"]
        tt, _ = spatial_split(ink.shape, SPLIT["tile"], test_fraction=SPLIT["test_fraction"],
                              axis=SPLIT["axis"], gap=SPLIT["gap"])
        tm = tiles_mask(ink.shape, tt)
        tp = tune / f"{rid}_tune.npz"; np.savez_compressed(tp, volume=vol, ink=ink & tm, supervision=sup)
        specs.append({"region_id": rid, "papyrus_id": pid, "data_file": f"{rid}.npz",
                      "data_sha256": sha(fp), "tune_data_file": f"{rid}_tune.npz",
                      "tune_data_sha256": sha(tp)})
    config = {"experiment": "archsep", "min_papyri": 2, "selection": {"weighting": "papyrus"},
              "threshold_percentiles": 99, "split": SPLIT, "regions": specs, "grid": GRID,
              "uncertainty": PLAN}
    reg = mr.load_regions(config, tune, archive="tune"); fz = mr.freeze(reg, config)
    fpj = tmp_path / "frozen.json"; fpj.write_text(json.dumps(fz))
    ok, rep = aud.run_audit(fpj, None, tune, None, mode="freeze")
    assert ok, rep["failed"]
    fzm = json.loads(fpj.read_text()); fzm["regions"][0]["tune_data_sha256"] = "0" * 64
    fpm = tmp_path / "fzm.json"; fpm.write_text(json.dumps(fzm))
    ok2, _ = aud.run_audit(fpm, None, tune, None, mode="freeze")
    assert not ok2


def test_freeze_only_rejects_ink_outside_tune_tiles(tmp_path):
    """T34 (Adam, P2 #75): a tuning-only archive carrying ink outside the tuning
    tiles is refused by the engine (_check_tune_archive); the freeze-only audit
    must refuse it too, even when every declared SHA matches."""
    from herculaneum.tiles import spatial_split, tiles_mask
    import hashlib
    full = tmp_path / "full"; tune = tmp_path / "tune"; full.mkdir(); tune.mkdir()
    def sha(p): return hashlib.sha256(p.read_bytes()).hexdigest()
    specs = []
    for i, (rid, pid) in enumerate([("A1", "PAP_A"), ("R3", "PAP_B")]):
        fp = full / f"{rid}.npz"; make_window(fp, seed=i)
        d = np.load(fp); vol, ink, sup = d["volume"], d["ink"], d["supervision"]
        tt, _ = spatial_split(ink.shape, SPLIT["tile"], test_fraction=SPLIT["test_fraction"],
                              axis=SPLIT["axis"], gap=SPLIT["gap"])
        tm = tiles_mask(ink.shape, tt)
        tp = tune / f"{rid}_tune.npz"; np.savez_compressed(tp, volume=vol, ink=ink & tm, supervision=sup)
        specs.append({"region_id": rid, "papyrus_id": pid, "data_file": f"{rid}.npz",
                      "data_sha256": sha(fp), "tune_data_file": f"{rid}_tune.npz",
                      "tune_data_sha256": sha(tp)})
    config = {"experiment": "archsep", "min_papyri": 2, "selection": {"weighting": "papyrus"},
              "threshold_percentiles": 99, "split": SPLIT, "regions": specs, "grid": GRID,
              "uncertainty": PLAN}
    reg = mr.load_regions(config, tune, archive="tune"); fz = mr.freeze(reg, config)
    # contaminate A1's tuning-only archive with held-out ink OUTSIDE the tuning tiles,
    # then redeclare its SHA everywhere (config + frozen) so only the clean check can fail
    bad = np.load(tune / "A1_tune.npz")
    vol, ink_b, sup = bad["volume"], bad["ink"].copy(), bad["supervision"]
    tt, _ = spatial_split(ink_b.shape, SPLIT["tile"], test_fraction=SPLIT["test_fraction"],
                          axis=SPLIT["axis"], gap=SPLIT["gap"])
    tm = tiles_mask(ink_b.shape, tt)
    outside = ~tm
    ys, xs = np.where(outside & sup)
    ink_b[ys[0], xs[0]] = True
    np.savez_compressed(tune / "A1_tune.npz", volume=vol, ink=ink_b, supervision=sup)
    new_sha = sha(tune / "A1_tune.npz")
    config["regions"][0]["tune_data_sha256"] = new_sha
    fz["regions"][0]["tune_data_sha256"] = new_sha
    fz["config"]["regions"][0]["tune_data_sha256"] = new_sha
    fpj = tmp_path / "frozen.json"; fpj.write_text(json.dumps(fz))
    ok, rep = aud.run_audit(fpj, None, tune, None, mode="freeze")
    assert not ok and "region.A1.tune_archive_clean" in rep["failed"]


# ------------------------- external candidates (T29 F1 / T32 prerequisite) ---

EXT_ENGINE = pytest.mark.skipif(not hasattr(mr, "load_external_maps"),
                                reason="external-maps engine (T29) not available on this base")


def _external_run(tmp_path):
    """Engine run (T29 style) with one external F1 candidate next to B1/C1/G1:
    writes the windows, the tuning/full .npy maps and the frozen + scores JSONs.
    Returns (data, maps_dir, frozen_path, scores_path, tune_masks)."""
    from herculaneum.tiles import spatial_split, tiles_mask
    data = tmp_path / "data"; data.mkdir()
    maps_dir = tmp_path / "maps"; maps_dir.mkdir()
    specs, tune_masks = [], {}
    for i, (rid, pid) in enumerate([("A1", "PAP_A"), ("R3", "PAP_B")]):
        p = data / f"{rid}.npz"; make_window(p, seed=i)
        ink = np.load(p)["ink"]
        tt, _ = spatial_split(ink.shape, SPLIT["tile"], test_fraction=SPLIT["test_fraction"],
                              axis=SPLIT["axis"], gap=SPLIT["gap"])
        tune_masks[rid] = tiles_mask(ink.shape, tt)
        specs.append({"region_id": rid, "papyrus_id": pid, "data_file": f"{rid}.npz",
                      "data_sha256": aud.file_sha256(p)})
    rng = np.random.default_rng(42)
    ext_regions = {}
    for rid in ("A1", "R3"):
        shape = np.load(data / f"{rid}.npz")["ink"].shape
        tm = tune_masks[rid]
        tune = np.full(shape, np.nan, dtype=np.float32)
        tune[tm] = (rng.random(int(tm.sum())) * 0.9 + 0.05).astype(np.float32)
        full = tune.copy()
        rest = np.isnan(full)
        full[rest] = (rng.random(int(rest.sum())) * 0.9 + 0.05).astype(np.float32)
        tp = maps_dir / f"f1a_{rid}_tune.npy"; np.save(tp, tune)
        fp = maps_dir / f"f1a_{rid}_full.npy"; np.save(fp, full)
        data_sha = next(s["data_sha256"] for s in specs if s["region_id"] == rid)
        ext_regions[rid] = {"region_data_sha256": data_sha,
                            "tune_file": tp.name, "tune_sha256": aud.file_sha256(tp),
                            "full_file": fp.name, "full_sha256": aud.file_sha256(fp)}
    config = {"experiment": "T34-audit-external", "min_papyri": 2,
              "selection": {"weighting": "papyrus"}, "threshold_percentiles": 99,
              "split": SPLIT, "regions": specs, "grid": GRID, "uncertainty": PLAN,
              "external_maps": {"f1_a": {"model_id": "ink-f1-a", "model_sha256": "a" * 64,
                                         "context_radius_px": 10, "tune_full_atol": 0.0,
                                         "regions": ext_regions}}}
    config["grid"] = GRID + [{"method": "external", "name": "F1", "maps": ["f1_a"]}]
    regions = mr.load_regions(config, data)
    maps_tune = mr.load_external_maps(config, regions, maps_dir, "tune")
    frozen = mr.freeze(regions, config, maps=maps_tune)
    frozen_path = tmp_path / "frozen.json"; frozen_path.write_text(json.dumps(frozen))
    maps_full = mr.load_external_maps(config, regions, maps_dir, "full")
    scores_path = tmp_path / "scores.json"
    mr.evaluate(regions, frozen, scores_path, maps=maps_full)
    mr.uncertainty(frozen, json.loads(scores_path.read_text()), tmp_path / "uncertainty.json")
    return data, maps_dir, frozen_path, scores_path, tune_masks


def _redeclare(frozen, mid, rid, key, sha):
    """Declare a new file SHA in the embedded config and refresh the manifest digest,
    so that only the target check can fail."""
    frozen["config"]["external_maps"][mid]["regions"][rid][key] = sha
    frozen["external_maps_manifest_sha256"] = aud.external_manifest_digest(frozen["config"])


@EXT_ENGINE
def test_external_clean_run_passes(tmp_path):
    """Full certificate run (frozen + scores + uncertainty + maps): the clean external
    candidate passes every check, as the engine-side flow of T30 would."""
    data, maps_dir, frozen_path, scores_path, _ = _external_run(tmp_path)
    ok, rep = aud.run_audit(frozen_path, scores_path, data, tmp_path / "uncertainty.json", maps_dir=maps_dir)
    assert ok, rep["failed"]
    ids = {c["id"] for c in rep["checks"]}
    assert "external.manifest_digest" in ids and "external.schema" in ids
    assert "external.selected_known" in ids
    assert "external.f1_a.A1.tune_file_nan_outside" in ids
    assert "external.f1_a.A1.full_equals_tune" in ids


@EXT_ENGINE
def test_external_freeze_only_never_opens_full_maps(tmp_path):
    """Freeze mode loads the tuning maps only: the full maps may even be absent."""
    data, maps_dir, frozen_path, scores_path, _ = _external_run(tmp_path)
    for p in maps_dir.glob("*_full.npy"):
        p.rename(p.with_suffix(".hidden"))
    ok, rep = aud.run_audit(frozen_path, None, data, None, mode="freeze", maps_dir=maps_dir)
    assert ok and rep["mode"] == "freeze" and rep["certificate"] is False, rep["failed"]


@EXT_ENGINE
def test_external_tampered_tune_file_sha(tmp_path):
    data, maps_dir, frozen_path, scores_path, _ = _external_run(tmp_path)
    p = maps_dir / "f1a_A1_tune.npy"
    a = np.load(p); a[0, 0] = 0.5; np.save(p, a)  # content changed, SHA not redeclared
    ok, rep = aud.run_audit(frozen_path, scores_path, data, None, maps_dir=maps_dir)
    assert not ok and "external.f1_a.A1.tune_file" in rep["failed"]


@EXT_ENGINE
def test_external_tune_nan_outside_tune_tiles(tmp_path):
    """A tuning map with a finite value outside the tuning tiles (the freeze would
    have seen a test prediction) is refused even when every SHA is redeclared."""
    data, maps_dir, frozen_path, scores_path, tm = _external_run(tmp_path)
    p = maps_dir / "f1a_A1_tune.npy"
    a = np.load(p)
    ys, xs = np.where(~tm["A1"])
    a[ys[0], xs[0]] = 0.5
    np.save(p, a)
    f = json.loads(frozen_path.read_text())
    _redeclare(f, "f1_a", "A1", "tune_sha256", aud.file_sha256(p))
    fp = _write(tmp_path, "frozen2.json", f)
    ok, rep = aud.run_audit(fp, scores_path, data, None, maps_dir=maps_dir)
    assert not ok and "external.f1_a.A1.tune_file_nan_outside" in rep["failed"]


@EXT_ENGINE
@pytest.mark.parametrize("value", [np.inf, -np.inf])
def test_external_tune_inf_outside_tune_tiles(tmp_path, value):
    """A tuning map holding an infinite value outside the tuning tiles is refused even
    when every SHA is redeclared: auditor side of the #79 engine fix (t34-1.3)."""
    data, maps_dir, frozen_path, scores_path, tm = _external_run(tmp_path)
    p = maps_dir / "f1a_A1_tune.npy"
    a = np.load(p)
    ys, xs = np.where(~tm["A1"])
    a[ys[0], xs[0]] = value
    np.save(p, a)
    f = json.loads(frozen_path.read_text())
    _redeclare(f, "f1_a", "A1", "tune_sha256", aud.file_sha256(p))
    fp = _write(tmp_path, "frozen2.json", f)
    ok, rep = aud.run_audit(fp, scores_path, data, None, maps_dir=maps_dir)
    assert not ok and "external.f1_a.A1.tune_file_nan_outside" in rep["failed"]
    # the SHA gate itself passed (the tampered SHA was redeclared): only the
    # NaN cloisonnement catches this one.
    assert "external.f1_a.A1.tune_file" not in rep["failed"]


@EXT_ENGINE
def test_external_full_differs_from_tune_on_tune_tiles(tmp_path):
    """A full map that disagrees with the frozen tuning map on tuning tiles means the
    model was rerun or saw the test band: refused even with every SHA redeclared."""
    data, maps_dir, frozen_path, scores_path, tm = _external_run(tmp_path)
    p = maps_dir / "f1a_A1_full.npy"
    a = np.load(p)
    ys, xs = np.where(tm["A1"])
    a[ys[0], xs[0]] = min(1.0, float(a[ys[0], xs[0]]) + 0.5)
    np.save(p, a)
    f = json.loads(frozen_path.read_text())
    _redeclare(f, "f1_a", "A1", "full_sha256", aud.file_sha256(p))
    fp = _write(tmp_path, "frozen2.json", f)
    ok, rep = aud.run_audit(fp, scores_path, data, None, maps_dir=maps_dir)
    assert not ok and "external.f1_a.A1.full_equals_tune" in rep["failed"]


@EXT_ENGINE
def test_external_manifest_digest_tampered(tmp_path):
    data, maps_dir, frozen_path, scores_path, _ = _external_run(tmp_path)
    f = json.loads(frozen_path.read_text())
    f["external_maps_manifest_sha256"] = "0" * 64
    fp = _write(tmp_path, "frozen2.json", f)
    ok, rep = aud.run_audit(fp, scores_path, data, None, maps_dir=maps_dir)
    assert not ok and "external.manifest_digest" in rep["failed"]


@EXT_ENGINE
def test_external_maps_dir_missing(tmp_path):
    data, maps_dir, frozen_path, scores_path, _ = _external_run(tmp_path)
    ok, rep = aud.run_audit(frozen_path, scores_path, data, None)
    assert not ok and "external.maps_supplied" in rep["failed"]


@EXT_ENGINE
def test_external_cli(tmp_path):
    data, maps_dir, frozen_path, scores_path, _ = _external_run(tmp_path)
    base = [sys.executable, str(ROOT / "scripts" / "audit_multiregion.py"),
            "--frozen", str(frozen_path), "--scores", str(scores_path),
            "--data-dir", str(data), "--partial"]
    without = subprocess.run(base, capture_output=True, text=True)
    assert without.returncode == 1 and "external.maps_supplied" in without.stdout
    with_dir = subprocess.run(base + ["--maps-dir", str(maps_dir)], capture_output=True, text=True)
    assert with_dir.returncode == 0 and "AUDIT OK" in with_dir.stdout
