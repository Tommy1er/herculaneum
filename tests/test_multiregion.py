"""Tests for the multi-region engine (src/herculaneum/multiregion.py, task T20).

Synthetic data only: these tests check the chain (no leak, aggregation,
one pass, compatibility with the single-window engine), not performance.
"""

from __future__ import annotations

import copy
import json
from pathlib import Path

import numpy as np
import pytest

from herculaneum import engine, multiregion as mr
from herculaneum.spatial_uncertainty import paired_block_f05

ROOT = Path(__file__).resolve().parents[1]

GRID = [
    {"method": "B1", "layers": [[2, 6], [0, 8]], "params": {"polarity": [1, -1]}},
    {"method": "C1", "layers": [[2, 6]], "params": {"sigma": [2.0], "polarity": [1, -1]}},
    {"method": "glm_norm_contrast", "layers": [[2, 6]],
     "params": {"sigma_background": [3.0], "sigma_noise": [1.0], "z_scale": [8.0]}},
]
SPLIT = {"tile": 32, "test_fraction": 0.25, "axis": 1, "gap": 12}
PLAN = {"seed": 7, "n_resamples": 200, "block_tiles": [1, 2],
        "primary": ["glm_norm_contrast", "B1"], "secondary": [["B1", "all_ink"]]}


def make_window(path: Path, seed=0, h=96, w=256, stripe=16, keep=0.7, delta=25, flip_test=False,
                unsupervised_from_x=None):
    rng = np.random.default_rng(seed)
    ink = np.zeros((h, w), bool)
    for y in range(8, h - 8, stripe):
        ink[y:y + 4, 4:w - 4] = True
    ink &= rng.random((h, w)) < keep
    base = 150 + rng.normal(0, 8, (8, h, w))
    base[2:6] -= delta * ink
    volume = np.clip(base, 0, 255).astype(np.uint8)
    if flip_test:  # change only the labels of the test band (right quarter)
        ink = ink.copy()
        ink[:, 3 * w // 4:] = ~ink[:, 3 * w // 4:]
    supervision = np.ones((h, w), bool)
    if unsupervised_from_x is not None:  # no annotation right of this column
        supervision[:, unsupervised_from_x:] = False
    np.savez(path, volume=volume, ink=ink, supervision=supervision)
    return path


def build(tmp: Path, specs, weighting="pooled", plan=PLAN, min_papyri=2, **window_kw):
    regions = []
    for spec in specs:
        spec = dict(spec)
        kw = {**window_kw, **spec.pop("window", {})}
        p = make_window(tmp / f"{spec['region_id']}.npz", **kw)
        regions.append({"data_file": p.name, "data_sha256": engine.file_sha256(p), **spec})
    cfg = {"experiment": "T20-TEST", "min_papyri": min_papyri, "selection": {"weighting": weighting},
           "threshold_percentiles": 49, "split": SPLIT, "regions": regions, "grid": GRID}
    if plan is not None:
        cfg["uncertainty"] = plan
    return cfg


TWO = [
    {"region_id": "A1", "papyrus_id": "PA", "window": {"seed": 1}},
    {"region_id": "A2", "papyrus_id": "PA", "window": {"seed": 2, "w": 320, "keep": 0.4}},
    {"region_id": "B1", "papyrus_id": "PB", "window": {"seed": 3, "h": 128, "stripe": 32, "delta": 15}},
]


@pytest.fixture
def setup(tmp_path):
    cfg = build(tmp_path, TWO)
    return cfg, mr.load_regions(cfg, tmp_path), tmp_path


# ------------------------------------------------------------ guards ----

def test_duplicate_region_id_and_reused_data_refused(tmp_path):
    cfg = build(tmp_path, TWO)
    bad = copy.deepcopy(cfg)
    bad["regions"][1]["region_id"] = "A1"
    with pytest.raises(ValueError, match="duplicate region_id"):
        mr.validate_regions_spec(bad)
    bad = copy.deepcopy(cfg)
    bad["regions"][1]["data_sha256"] = bad["regions"][0]["data_sha256"]
    with pytest.raises(ValueError, match="already used"):
        mr.validate_regions_spec(bad)


def test_min_papyri_enforced(tmp_path):
    cfg = build(tmp_path, TWO[:2])
    with pytest.raises(ValueError, match="distinct papyri"):
        mr.validate_regions_spec(cfg)
    mr.validate_regions_spec({**cfg, "min_papyri": 1})


def test_missing_data_file_is_explicit(tmp_path):
    cfg = build(tmp_path, TWO)
    (tmp_path / cfg["regions"][2]["data_file"]).unlink()
    with pytest.raises(FileNotFoundError, match="'B1'"):
        mr.load_regions(cfg, tmp_path)


def test_wrong_sha_refused(tmp_path):
    cfg = build(tmp_path, TWO)
    cfg["regions"][0]["data_sha256"] = "0" * 64
    with pytest.raises(ValueError, match="SHA-256"):
        mr.load_regions(cfg, tmp_path)


def test_overlap_refused_when_geometry_known(tmp_path):
    specs = copy.deepcopy(TWO)
    specs[0].update(frame="PA/seg1", origin_yx=[0, 0])
    specs[1].update(frame="PA/seg1", origin_yx=[0, 200])  # A1 is 256 wide: overlap
    cfg = build(tmp_path, specs)
    with pytest.raises(ValueError, match="overlap"):
        mr.freeze(mr.load_regions(cfg, tmp_path), cfg)


def test_tune_test_proximity_across_regions_refused(tmp_path):
    specs = copy.deepcopy(TWO)
    specs[0].update(frame="PA/seg1", origin_yx=[0, 0])
    specs[1].update(frame="PA/seg1", origin_yx=[0, 260])  # A1 test band ends at 256, A2 tune starts at 260
    cfg = build(tmp_path, specs)
    with pytest.raises(ValueError, match="closer than"):
        mr.freeze(mr.load_regions(cfg, tmp_path), cfg)
    specs[1]["origin_yx"] = [0, 256 + 2 * 12]  # radius 12 (C1 sigma 2 x 3 / G1 sigma 3 x 4) -> 24 px
    cfg = build(tmp_path, specs)
    frozen = mr.freeze(mr.load_regions(cfg, tmp_path), cfg)
    assert not any("PA" in n for n in frozen["geometry_notes"])


def test_same_papyrus_without_common_frame_is_reported(setup):
    cfg, regions, _ = setup
    report = mr.check(regions, cfg)
    assert any("papyrus 'PA'" in n and "not checkable" in n for n in report["geometry_notes"])


def test_explicit_tiles_need_twice_the_radius(tmp_path):
    specs = copy.deepcopy(TWO)
    specs[2]["split"] = {"tile": 32, "tune_rects_yxyx": [[0, 0, 32, 32]], "test_rects_yxyx": [[0, 40, 32, 72]]}
    cfg = build(tmp_path, specs)
    with pytest.raises(ValueError, match=r"closer than max\(2 x radius"):
        mr.freeze(mr.load_regions(cfg, tmp_path), cfg)
    specs[2]["split"]["test_rects_yxyx"] = [[0, 64, 32, 96], [32, 64, 64, 96]]
    cfg = build(tmp_path, specs)
    frozen = mr.freeze(mr.load_regions(cfg, tmp_path), cfg)
    assert frozen["regions"][2]["test_rects_yxyx"] == [[0, 64, 32, 96], [32, 64, 64, 96]]


def test_gap_smaller_than_radius_refused(tmp_path):
    cfg = build(tmp_path, TWO)
    cfg["split"] = {**SPLIT, "gap": 4}
    with pytest.raises(ValueError, match="gap"):
        mr.freeze(mr.load_regions(cfg, tmp_path), cfg)


# ------------------------------------------------------------- freeze ---

def test_freeze_never_reads_test_labels(tmp_path):
    (tmp_path / "a").mkdir()
    (tmp_path / "b").mkdir()
    a = build(tmp_path / "a", TWO)
    b = build(tmp_path / "b", TWO, flip_test=True)
    fa = mr.freeze(mr.load_regions(a, tmp_path / "a"), a)
    fb = mr.freeze(mr.load_regions(b, tmp_path / "b"), b)
    for f in (fa, fb):  # data SHA differs (labels changed); everything else must be identical
        for k in ("code_commit_at_freeze", "code_dirty_at_freeze", "config"):
            f.pop(k)
        for r in f["regions"]:
            r.pop("data_sha256")
    assert fa == fb


def test_common_selection_and_weightings(tmp_path):
    out = {}
    for w in mr.WEIGHTINGS:
        d = tmp_path / w
        d.mkdir()
        cfg = build(d, TWO, weighting=w)
        out[w] = mr.freeze(mr.load_regions(cfg, d), cfg)
        assert set(out[w]["selected"]) == {"B1", "C1", "glm_norm_contrast"}
        assert out[w]["selected"]["B1"]["params"]["polarity"] == -1  # ink is darker
        assert all(r["used_for_selection"] for r in out[w]["regions"])
    assert out["pooled"]["weighting"] == "pooled"


def test_aggregate_f05_definitions():
    counts = {"r1": np.array([90, 10, 10, 890]), "r2": np.array([1, 9, 9, 81]),
              "r3": np.array([5, 5, 5, 85])}
    pap = {"r1": "P", "r2": "P", "r3": "Q"}
    f = lambda tp, fp, fn: 1.25 * tp / (1.25 * tp + fp + 0.25 * fn)  # noqa: E731
    assert mr.aggregate_f05(counts, pap, "pooled") == pytest.approx(f(96, 24, 24))
    assert mr.aggregate_f05(counts, pap, "region") == pytest.approx(np.mean([f(90, 10, 10), f(1, 9, 9), f(5, 5, 5)]))
    assert mr.aggregate_f05(counts, pap, "papyrus") == pytest.approx(np.mean([f(91, 19, 19), f(5, 5, 5)]))


def test_region_weighting_refuses_tuning_region_without_ink(tmp_path):
    cfg = build(tmp_path, TWO, weighting="region")
    p = tmp_path / cfg["regions"][2]["data_file"]
    with np.load(p) as d:
        vol = d["volume"]
    ink = np.zeros(vol.shape[1:], bool)
    ink[:, -40:] = True  # ink only in the test band
    np.savez(p, volume=vol, ink=ink, supervision=np.ones_like(ink))
    cfg["regions"][2]["data_sha256"] = engine.file_sha256(p)
    with pytest.raises(ValueError, match="without annotated ink"):
        mr.freeze(mr.load_regions(cfg, tmp_path), cfg)
    cfg["selection"]["weighting"] = "pooled"
    mr.freeze(mr.load_regions(cfg, tmp_path), cfg)


# ----------------------------------------------------------- evaluate ---

def test_evaluate_once_for_the_whole_set(setup):
    cfg, regions, tmp = setup
    frozen = mr.freeze(regions, cfg)
    out = tmp / "scores.json"
    res = mr.evaluate(regions, frozen, out)
    with pytest.raises(FileExistsError):
        mr.evaluate(regions, frozen, out)
    with pytest.raises(ValueError, match="exactly the frozen regions"):
        mr.evaluate(regions[:2], frozen, tmp / "other.json")
    with pytest.raises(ValueError, match="exactly the frozen regions"):
        mr.evaluate(regions[::-1], frozen, tmp / "other.json")
    assert res["frozen_sha256"] == mr.frozen_digest(frozen)
    # per-region counts add up to the pooled counts; block counts add up to region counts
    for m, row in res["pooled"].items():
        tot = np.sum([[r["scores"][m][k] for k in mr.COUNT_COLUMNS] for r in res["by_region"]], axis=0)
        assert tot.tolist() == [row[k] for k in mr.COUNT_COLUMNS]
    for blk, reg in zip(res["block_counts"]["regions"], res["by_region"]):
        for m, rows in blk["counts"].items():
            assert np.sum(rows, axis=0).tolist() == [reg["scores"][m][k] for k in mr.COUNT_COLUMNS]
    assert set(res["by_papyrus"]) == {"PA", "PB"}
    assert res["aggregate_f05"]["B1"] == pytest.approx(res["pooled"]["B1"]["f05"], abs=1e-6)
    assert res["pooled"]["B1"]["f05"] > res["pooled"]["all_ink"]["f05"]


def test_evaluate_refuses_changed_data_or_split(setup):
    cfg, regions, tmp = setup
    frozen = mr.freeze(regions, cfg)
    f2 = copy.deepcopy(frozen)
    f2["regions"][0]["data_sha256"] = "f" * 64
    with pytest.raises(ValueError, match="SHA-256"):
        mr.evaluate(regions, f2)
    f3 = copy.deepcopy(frozen)
    f3["regions"][1]["test_rects_yxyx"] = f3["regions"][1]["test_rects_yxyx"][:-1]
    with pytest.raises(ValueError, match="tiles differ"):
        mr.evaluate(regions, f3)


def test_aggregation_with_different_sizes_and_prevalences(setup):
    cfg, regions, tmp = setup
    res = mr.evaluate(regions, mr.freeze(regions, cfg))
    prev = [r["test_prevalence"] for r in res["by_region"]]
    sizes = [r["test_pixels"] for r in res["by_region"]]
    assert len(set(prev)) == 3 and len(set(sizes)) >= 2
    f = {r["region_id"]: r["scores"]["B1"]["f05"] for r in res["by_region"]}
    counts = {r["region_id"]: np.array([r["scores"]["B1"][k] for k in mr.COUNT_COLUMNS])
              for r in res["by_region"]}
    pap = {"A1": "PA", "A2": "PA", "B1": "PB"}
    assert mr.aggregate_f05(counts, pap, "region") == pytest.approx(np.mean(list(f.values())))
    assert mr.aggregate_f05(counts, pap, "papyrus") == pytest.approx(
        np.mean([res["by_papyrus"]["PA"]["B1"]["f05"], res["by_papyrus"]["PB"]["B1"]["f05"]]))


TEST_ONLY = {"tile": 32, "tune_rects_yxyx": [],
             "test_rects_yxyx": [[y, x, y + 32, x + 32] for y in (0, 32, 64) for x in (0, 32, 64)]}


def test_test_only_region_with_explicit_tiles(tmp_path):
    specs = copy.deepcopy(TWO)
    specs[1]["split"] = TEST_ONLY  # papyrus PA keeps tuning tiles through A1
    cfg = build(tmp_path, specs)
    regions = mr.load_regions(cfg, tmp_path)
    frozen = mr.freeze(regions, cfg)
    assert [r["used_for_selection"] for r in frozen["regions"]] == [True, False, True]
    res = mr.evaluate(regions, frozen)
    assert res["by_region"][1]["test_pixels"] == 9 * 32 * 32


def test_test_papyrus_without_tuning_refused(tmp_path):
    specs = copy.deepcopy(TWO)
    specs[2]["split"] = TEST_ONLY  # PB only on test
    cfg = build(tmp_path, specs)
    regions = mr.load_regions(cfg, tmp_path)
    for step in (mr.check, mr.freeze):
        with pytest.raises(ValueError, match="no supervised tuning pixel"):
            step(regions, cfg)


def test_min_papyri_counts_papyri_in_tuning_and_test(tmp_path):
    specs = copy.deepcopy(TWO)
    specs[2]["split"] = {**TEST_ONLY, "tune_rects_yxyx": TEST_ONLY["test_rects_yxyx"], "test_rects_yxyx": []}
    cfg = build(tmp_path, specs)  # PB only on tuning: one papyrus with both
    regions = mr.load_regions(cfg, tmp_path)
    with pytest.raises(ValueError, match="< min_papyri"):
        mr.freeze(regions, cfg)
    cfg["min_papyri"] = 1
    assert mr.check(regions, cfg)["papyrus_coverage"]["PB"] == {"tune_tiles": 9, "test_tiles": 0,
                                                             "tune_supervised_px": 9 * 32 * 32, "test_supervised_px": 0}


def test_evaluate_refuses_changed_frame_or_origin(tmp_path):
    specs = copy.deepcopy(TWO)
    specs[0].update(frame="PA/seg", origin_yx=[0, 0])
    specs[1].update(frame="PA/seg", origin_yx=[200, 0])
    cfg = build(tmp_path, specs)
    regions = mr.load_regions(cfg, tmp_path)
    frozen = mr.freeze(regions, cfg)
    moved = copy.deepcopy(cfg)
    moved["regions"][1]["origin_yx"] = [400, 0]
    with pytest.raises(ValueError, match="frame or origin_yx"):
        mr.evaluate(mr.load_regions(moved, tmp_path), frozen)


# -------------------------------------------------------- uncertainty ---

def test_uncertainty_stratified_and_one_shot(setup):
    cfg, regions, tmp = setup
    frozen = mr.freeze(regions, cfg)
    scores = mr.evaluate(regions, frozen, tmp / "s.json")
    u = mr.uncertainty(frozen, scores, tmp / "u.json")
    with pytest.raises(FileExistsError):
        mr.uncertainty(frozen, scores, tmp / "u.json")
    assert len(u["analyses"]) == 2 * 2
    prim = u["analyses"][0]
    assert prim["role"] == "primary" and set(prim["n_blocks"]) == {"A1", "A2", "B1"}
    assert prim["delta_f05"] == pytest.approx(
        scores["pooled"]["glm_norm_contrast"]["f05"] - scores["pooled"]["B1"]["f05"])
    bad = copy.deepcopy(scores)
    bad["frozen_sha256"] = "0" * 64
    with pytest.raises(ValueError, match="frozen SHA-256"):
        mr.uncertainty(frozen, bad)


def test_bootstrap_keeps_region_composition():
    # Region r1 always favours the candidate, r2 always the reference. A
    # stratified bootstrap keeps both in every resample: the region-weighted
    # difference is constant, so the interval collapses to a point.
    a = {"r1": np.tile([10, 0, 0, 10], (5, 1)), "r2": np.tile([0, 0, 10, 10], (5, 1))}
    b = {"r1": np.tile([0, 0, 10, 10], (5, 1)), "r2": np.tile([10, 0, 0, 10], (5, 1))}
    out = mr.stratified_paired_bootstrap(a, b, {"r1": "P", "r2": "Q"}, "region", seed=1, n_resamples=200)
    assert out["delta_f05"] == 0.0 and out["percentile_95"] == [0.0, 0.0]


# -------------------------------------------------- engine compatibility ---

def test_one_region_reproduces_the_single_window_engine(tmp_path):
    cfg = build(tmp_path, [{"region_id": "W", "papyrus_id": "P", "window": {"seed": 5}}], min_papyri=1)
    regions = mr.load_regions(cfg, tmp_path)
    frozen = mr.freeze(regions, cfg)
    single = {k: cfg[k] for k in ("experiment", "split", "threshold_percentiles", "grid", "uncertainty")}
    data = regions[0].data
    ef = engine.freeze(data, single)
    assert frozen["selected"] == ef["selected"]
    assert frozen["all_candidates_in_order"] == ef["all_candidates_in_order"]
    es = engine.evaluate(data, ef)
    ms = mr.evaluate(regions, frozen)
    for m, row in es["scores"].items():
        assert [ms["by_region"][0]["scores"][m][k] for k in mr.COUNT_COLUMNS] == [row[k] for k in mr.COUNT_COLUMNS]
        if row.get("ap") is not None:
            assert ms["pooled"][m]["ap"] == pytest.approx(row["ap"])
    assert ms["block_counts"]["regions"][0]["counts"] == es["block_counts"]["counts"]
    eu = engine.uncertainty(ef, es)
    mu = mr.uncertainty(frozen, ms)
    for a, b in zip(eu["analyses"], mu["analyses"]):
        assert (a["candidate"], a["reference"], a["block_tiles"]) == (b["candidate"], b["reference"], b["block_tiles"])
        assert a["delta_f05"] == pytest.approx(b["delta_f05"])
        assert a["percentile_95"] == pytest.approx(b["percentile_95"])


def test_h002_published_uncertainty_replayed_from_stored_counts():
    """Non-regression on the historical H002 artefacts, from the published
    per-tile counts only: no data file, no test label is read again."""
    res = ROOT / "experiments" / "H002-real-holdout" / "results"
    frozen = json.loads((res / "frozen.json").read_text(encoding="utf-8"))
    scores = json.loads((res / "scores.json").read_text(encoding="utf-8"))
    published = json.loads((res / "uncertainty.json").read_text(encoding="utf-8"))
    assert scores["frozen_sha256"] == engine.frozen_digest(frozen)
    plan = frozen["config"]["uncertainty"]
    bc = scores["block_counts"]
    region = {"region_id": "H002", "tile_px": bc["tile_px"], "tiles_yxyx": bc["tiles_yxyx"],
              "counts": bc["counts"]}
    for pub in published["analyses"]:
        if "skipped" in pub:
            continue
        a = {"H002": mr._regroup(region, pub["block_tiles"], pub["candidate"])}
        b = {"H002": mr._regroup(region, pub["block_tiles"], pub["reference"])}
        out = mr.stratified_paired_bootstrap(a, b, {"H002": "P"}, "pooled", seed=plan["seed"],
                                             n_resamples=plan["n_resamples"])
        assert out["delta_f05"] == pytest.approx(pub["delta_f05"], abs=1e-12)
        assert out["percentile_95"] == pytest.approx(pub["percentile_95"], abs=1e-12)
        ref = paired_block_f05(a["H002"], b["H002"], seed=plan["seed"], n_resamples=plan["n_resamples"])
        assert out["percentile_95"] == pytest.approx(ref["percentile_95"], abs=1e-12)


def test_cli_end_to_end(tmp_path):
    import subprocess
    import sys

    cfg = build(tmp_path, TWO)
    (tmp_path / "config.json").write_text(json.dumps(cfg), encoding="utf-8")
    script = str(ROOT / "scripts" / "run_multiregion.py")
    run = lambda *a: subprocess.run([sys.executable, script, *a], capture_output=True, text=True)  # noqa: E731
    r = run("check", "--config", str(tmp_path / "config.json"), "--data-dir", str(tmp_path))
    assert r.returncode == 0, r.stderr
    assert json.loads(r.stdout)["papyri"] == ["PA", "PB"]
    res = tmp_path / "results"
    assert run("freeze", "--config", str(tmp_path / "config.json"), "--data-dir", str(tmp_path),
               "--out", str(res / "frozen.json")).returncode == 0
    assert run("freeze", "--config", str(tmp_path / "config.json"), "--data-dir", str(tmp_path),
               "--out", str(res / "frozen.json")).returncode != 0  # one freeze
    assert run("evaluate", "--frozen", str(res / "frozen.json"), "--data-dir", str(tmp_path),
               "--out", str(res / "scores.json")).returncode == 0
    assert run("evaluate", "--frozen", str(res / "frozen.json"), "--data-dir", str(tmp_path),
               "--out", str(res / "scores.json")).returncode != 0  # one test pass
    r = run("uncertainty", "--frozen", str(res / "frozen.json"), "--scores", str(res / "scores.json"),
            "--out", str(res / "uncertainty.json"))
    assert r.returncode == 0, r.stderr
    assert "primary" in r.stdout


# ------------------------------------------------- T22 contract (#61) ---

T22_TEMPLATE = ROOT / "tests" / "h003_t22_config_template.json"  # copy of #61 e8b06a3


def make_window65(path: Path, seed=0, h=256, w=768, delta=20, mutate_test_volume=False):
    """65-layer window (the T22 layer windows [30,35) and [24,41) need it)."""
    rng = np.random.default_rng(seed)
    ink = np.zeros((h, w), bool)
    for y in range(12, h - 12, 24):
        ink[y:y + 6, 8:w - 8] = True
    ink &= rng.random((h, w)) < 0.7
    base = 150 + rng.normal(0, 8, (65, h, w))
    base[28:38] -= delta * ink
    if mutate_test_volume:  # noise in the test quarter only (band split, axis 1)
        base[:, :, 3 * w // 4:] = rng.uniform(0, 255, (65, h, w - 3 * w // 4))
    volume = np.clip(base, 0, 255).astype(np.uint8)
    np.savez(path, volume=volume, ink=ink, supervision=np.ones((h, w), bool))
    return path


def t22_config(tmp: Path, specs, **window_kw):
    cfg = json.loads(T22_TEMPLATE.read_text(encoding="utf-8"))
    assert cfg["regions"] == []  # the template itself is not executable
    for spec in specs:
        spec = dict(spec)
        kw = {**window_kw, **spec.pop("window", {})}
        p = make_window65(tmp / f"{spec['region_id']}.npz", **kw)
        cfg["regions"].append({"data_file": p.name, "data_sha256": engine.file_sha256(p), **spec})
    return cfg


T22_SPECS = [
    {"region_id": "PA-r1", "papyrus_id": "PA", "window": {"seed": 11}},
    {"region_id": "PA-r2", "papyrus_id": "PA", "window": {"seed": 12, "w": 1024}},
    {"region_id": "PB-r1", "papyrus_id": "PB", "window": {"seed": 13, "delta": 12}},
]


def test_t22_template_matches_its_source_when_present():
    src = ROOT / "experiments" / "H003-cycle1" / "config.template.json"
    if not src.exists():
        pytest.skip("experiments/H003-cycle1 not merged yet (#61)")
    assert json.loads(src.read_text(encoding="utf-8")) == json.loads(T22_TEMPLATE.read_text(encoding="utf-8"))


def test_t22_template_runs_end_to_end(tmp_path):
    cfg = t22_config(tmp_path, T22_SPECS)
    regions = mr.load_regions(cfg, tmp_path)
    frozen = mr.freeze(regions, cfg)
    assert frozen["weighting"] == "papyrus"
    tried = frozen["all_candidates_in_order"]
    assert sum(c["method"] == "B1" for c in tried) == 4
    assert sum(c["method"] == "glm_norm_contrast" for c in tried) == 4
    assert set(frozen["selected"]) == {"B1", "glm_norm_contrast"}  # one config + one threshold per method
    assert all(r["used_for_selection"] for r in frozen["regions"])
    scores = mr.evaluate(regions, frozen, tmp_path / "scores.json")
    assert {"all_ink", "all_no_ink", "B1", "glm_norm_contrast"} <= set(scores["pooled"])
    u = mr.uncertainty(frozen, scores, tmp_path / "uncertainty.json")
    rows = [(a["role"], a["candidate"], a["reference"], a["block_tiles"]) for a in u["analyses"]]
    assert rows[0] == ("primary", "glm_norm_contrast", "B1", 1)  # 128 px primary
    assert ("primary", "glm_norm_contrast", "B1", 2) in rows  # 256 px sensitivity
    assert ("secondary", "glm_norm_contrast", "all_ink", 1) in rows
    assert ("secondary", "B1", "all_ink", 1) in rows
    assert u["analyses"][0]["delta_f05"] == pytest.approx(
        scores["aggregate_f05"]["glm_norm_contrast"] - scores["aggregate_f05"]["B1"], abs=1e-6)


def test_t22_freeze_ignores_test_band_voxels(tmp_path):
    # The engine loads the whole NPZ; with gap >= radius the tuning scores
    # never read the test band, so noise there must not move the freeze.
    out = []
    for name, mutate in (("a", False), ("b", True)):
        d = tmp_path / name
        d.mkdir()
        cfg = t22_config(d, T22_SPECS, mutate_test_volume=mutate)
        f = mr.freeze(mr.load_regions(cfg, d), cfg)
        for k in ("code_commit_at_freeze", "code_dirty_at_freeze", "config"):
            f.pop(k)
        for r in f["regions"]:
            r.pop("data_sha256")
        out.append(f)
    assert out[0] == out[1]


def test_papyrus_weighting_needs_tuning_and_test_for_each_papyrus(tmp_path):
    specs = copy.deepcopy(TWO)
    specs[2]["split"] = {"tile": 32, "tune_rects_yxyx": [],
                         "test_rects_yxyx": [[y, x, y + 32, x + 32] for y in (0, 32, 64) for x in (0, 32, 64)]}
    cfg = build(tmp_path, specs, weighting="papyrus")
    with pytest.raises(ValueError, match="each papyrus needs both"):
        mr.freeze(mr.load_regions(cfg, tmp_path), cfg)


# ------------------------------------------- Codex review on e961406 ---

def test_zero_radius_grid_still_needs_a_gap(tmp_path):
    # B1 only: context radius 0. Adjacent tiles would share a pixel border.
    specs = copy.deepcopy(TWO)
    specs[2]["split"] = {"tile": 32, "tune_rects_yxyx": [[0, 0, 32, 32]], "test_rects_yxyx": [[0, 32, 32, 64]]}
    cfg = build(tmp_path, specs)
    cfg["grid"] = [GRID[0]]
    cfg["uncertainty"] = {**PLAN, "primary": ["B1", "all_ink"], "secondary": []}
    with pytest.raises(ValueError, match="closer than"):
        mr.freeze(mr.load_regions(cfg, tmp_path), cfg)
    cfg["split"] = {**SPLIT, "gap": 0}
    cfg["regions"][2].pop("split")
    with pytest.raises(ValueError, match="gap"):
        mr.freeze(mr.load_regions(cfg, tmp_path), cfg)


def test_papyrus_with_unsupervised_test_tiles_does_not_count(tmp_path):
    # PB's only region has no annotation in its test band: PB has no supervised
    # test pixel, so only PA remains and min_papyri = 2 must refuse (freeze and evaluate).
    specs = copy.deepcopy(TWO)
    specs[2]["window"]["unsupervised_from_x"] = 160
    cfg = build(tmp_path, specs)
    regions = mr.load_regions(cfg, tmp_path)
    with pytest.raises(ValueError, match="min_papyri"):
        mr.freeze(regions, cfg)
    with pytest.raises(ValueError, match="min_papyri"):
        mr.check(regions, cfg)
    ok = build(tmp_path / "ok" if (tmp_path / "ok").mkdir() is None else tmp_path, TWO)
    frozen = mr.freeze(mr.load_regions(ok, tmp_path / "ok"), ok)
    with pytest.raises(ValueError, match="min_papyri"):  # data swapped after the freeze
        mr.evaluate(regions, frozen)


# ------------------------------------------------- tuning-only archives ----

def add_tune_archives(cfg: dict, tmp: Path, leak_region: str | None = None, change_volume: str | None = None):
    """Write a tuning-only archive per region (ink kept on tuning tiles only), as T23 does."""
    cfg = copy.deepcopy(cfg)
    for spec, r in zip(cfg["regions"], mr.load_regions(cfg, tmp)):
        tune, _ = mr.region_tiles(r)
        ink = r.data.ink & mr.tiles_mask(r.data.shape, tune)
        if spec["region_id"] == leak_region:
            ink = r.data.ink.copy()  # labels left on the test band
        volume = r.data.volume.copy()
        if spec["region_id"] == change_volume:
            volume[0, 0, 0] ^= 1
        p = tmp / f"{spec['region_id']}_tune_only.npz"
        save = np.savez_compressed if spec["region_id"] == leak_region else np.savez  # distinct bytes
        save(p, volume=volume, ink=ink, supervision=r.data.supervision)
        spec["tune_data_file"], spec["tune_data_sha256"] = p.name, engine.file_sha256(p)
    return cfg


def test_tune_archive_freeze_then_full_evaluate(setup):
    cfg0, full0, tmp = setup
    cfg = add_tune_archives(cfg0, tmp)
    tune = mr.load_regions(cfg, tmp, "tune")
    full = mr.load_regions(cfg, tmp)
    frozen = mr.freeze(tune, cfg)
    # same selection as a freeze on the full archives: freeze only reads tuning labels
    ref = mr.freeze(full0, cfg0)
    for m, c in frozen["selected"].items():
        assert (c["layers"], c["params"], c["threshold"]) == (
            ref["selected"][m]["layers"], ref["selected"][m]["params"], ref["selected"][m]["threshold"])
    for f, spec in zip(frozen["regions"], cfg["regions"]):
        assert f["data_sha256"] == spec["data_sha256"]
        assert f["tune_data_sha256"] == spec["tune_data_sha256"]
        assert f["archive_at_freeze"] == "tune"
    res = mr.evaluate(full, frozen, tmp / "scores.json", tune_regions=tune)
    ref_res = mr.evaluate(full0, ref, tmp / "ref.json")
    assert res["pooled"] == ref_res["pooled"]


def test_tune_archive_required_when_declared(setup):
    cfg0, _, tmp = setup
    cfg = add_tune_archives(cfg0, tmp)
    full = mr.load_regions(cfg, tmp)
    with pytest.raises(ValueError, match="freeze must load them"):
        mr.freeze(full, cfg)
    with pytest.raises(ValueError, match="not declared"):
        mr.freeze(mr.load_regions(cfg, tmp, "tune"), cfg0)
    with pytest.raises(ValueError, match="no tuning-only archive declared"):
        mr.load_regions(cfg0, tmp, "tune")
    tune = mr.load_regions(cfg, tmp, "tune")
    frozen = mr.freeze(tune, cfg)
    with pytest.raises(ValueError, match="pass them as tune_regions"):
        mr.evaluate(full, frozen)
    with pytest.raises(ValueError, match="scores the full archives"):
        mr.evaluate(tune, frozen, None, tune_regions=tune)


def test_tune_archive_with_test_labels_refused(setup):
    cfg0, _, tmp = setup
    cfg = add_tune_archives(cfg0, tmp, leak_region="A2")
    with pytest.raises(ValueError, match="A2: the tuning-only archive holds ink labels outside tuning tiles"):
        mr.freeze(mr.load_regions(cfg, tmp, "tune"), cfg)


def test_full_archive_must_extend_the_tune_archive(setup):
    cfg0, _, tmp = setup
    cfg = add_tune_archives(cfg0, tmp, change_volume="B1")
    tune = mr.load_regions(cfg, tmp, "tune")
    frozen = mr.freeze(tune, cfg)
    with pytest.raises(ValueError, match="B1: the full archive's volume differs"):
        mr.evaluate(mr.load_regions(cfg, tmp), frozen, None, tune_regions=tune)
    # a tuning archive other than the frozen one is refused
    cfg2 = add_tune_archives(cfg0, tmp)
    with pytest.raises(ValueError, match="tuning archive missing or different"):
        mr.evaluate(mr.load_regions(cfg, tmp), frozen, None, tune_regions=mr.load_regions(cfg2, tmp, "tune"))


def test_tune_archive_spec_validation(setup):
    cfg0, _, tmp = setup
    cfg = add_tune_archives(cfg0, tmp)
    bad = copy.deepcopy(cfg)
    del bad["regions"][0]["tune_data_sha256"]
    with pytest.raises(ValueError, match="give both"):
        mr.validate_regions_spec(bad)
    for key, value in (("tune_data_sha256", cfg["regions"][0]["data_sha256"]),
                       ("tune_data_file", cfg["regions"][0]["data_file"]),
                       ("tune_data_sha256", cfg["regions"][1]["tune_data_sha256"])):
        bad = copy.deepcopy(cfg)
        bad["regions"][0][key] = value
        with pytest.raises(ValueError, match="its own file|already used"):
            mr.validate_regions_spec(bad)
    partial = copy.deepcopy(cfg)
    for key in ("tune_data_file", "tune_data_sha256"):
        del partial["regions"][1][key]
    with pytest.raises(ValueError, match="every region or for none"):
        mr.validate_regions_spec(partial)


def test_freeze_records_the_archives_actually_loaded(setup):
    cfg0, _, tmp = setup
    cfg = add_tune_archives(cfg0, tmp)
    tune = mr.load_regions(cfg, tmp, "tune")
    other = copy.deepcopy(cfg)
    other["regions"][0]["tune_data_sha256"] = "e" * 64  # revised config, same region ids
    with pytest.raises(ValueError, match="A1: the archive loaded is not the one config.regions declares"):
        mr.freeze(tune, other)
    other = copy.deepcopy(cfg0)
    other["regions"][2]["data_sha256"] = "e" * 64
    with pytest.raises(ValueError, match="B1: the archive loaded is not the one"):
        mr.freeze(mr.load_regions(cfg0, tmp), other)


def test_cli_with_tune_archives(tmp_path):
    import subprocess
    import sys
    cfg = add_tune_archives(build(tmp_path, TWO), tmp_path)
    (tmp_path / "cfg.json").write_text(json.dumps(cfg))
    run = [sys.executable, str(ROOT / "scripts" / "run_multiregion.py")]
    for args in (["check", "--config", "cfg.json", "--data-dir", "."],
                 ["freeze", "--config", "cfg.json", "--data-dir", ".", "--out", "frozen.json"],
                 ["evaluate", "--frozen", "frozen.json", "--data-dir", ".", "--out", "scores.json"]):
        subprocess.run(run + args, cwd=tmp_path, check=True, capture_output=True, text=True)
    frozen = json.loads((tmp_path / "frozen.json").read_text())
    assert all(r["archive_at_freeze"] == "tune" for r in frozen["regions"])
    assert json.loads((tmp_path / "scores.json").read_text())["frozen_sha256"] == mr.frozen_digest(frozen)


def test_per_region_checks_still_run_with_tune_archives(setup):
    cfg0, _, tmp = setup
    for cfg in (cfg0, add_tune_archives(cfg0, tmp)):
        bad = copy.deepcopy(cfg)
        bad["regions"][0]["origin_yx"] = [0, 0]  # frame missing
        with pytest.raises(ValueError, match="give both frame and origin_yx"):
            mr.validate_regions_spec(bad)


def test_freeze_records_archive_basenames(setup):
    """Nested paths in config.regions are recorded as basenames, as engine.load_npz does."""
    cfg0, _, tmp = setup
    cfg = add_tune_archives(cfg0, tmp)
    (tmp / "sub").mkdir()
    for spec in cfg["regions"]:
        for k in ("data_file", "tune_data_file"):
            (tmp / spec[k]).rename(tmp / "sub" / spec[k])
            spec[k] = f"sub/{spec[k]}"
    frozen = mr.freeze(mr.load_regions(cfg, tmp, "tune"), cfg)
    for f, spec in zip(frozen["regions"], cfg["regions"]):
        assert f["data_file"] == Path(spec["data_file"]).name
        assert f["tune_data_file"] == Path(spec["tune_data_file"]).name
