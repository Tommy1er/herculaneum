"""T29: external F1 probability maps in the multi-region engine (synthetic only)."""

from __future__ import annotations

import copy
import dataclasses
import json
import subprocess
import sys
from pathlib import Path

import numpy as np
import pytest

from herculaneum import engine, multiregion as mr

ROOT = Path(__file__).resolve().parents[1]
SPLIT = {"tile": 32, "test_fraction": 0.25, "axis": 1, "gap": 12}
GRID = [
    {"method": "B1", "layers": [[2, 6]], "params": {"polarity": [1, -1]}},
    {"method": "external", "name": "F1", "maps": ["good", "flat"]},
]
PLAN = {"seed": 3, "n_resamples": 200, "block_tiles": [1], "primary": ["F1", "B1"],
        "secondary": [["F1", "all_ink"]]}
SPECS = [("A1", "PA", 1, 256), ("A2", "PA", 2, 320), ("B1", "PB", 3, 256)]
MODEL = "ab" * 32


def window(path, seed, w, h=96, delta=6):
    rng = np.random.default_rng(seed)
    ink = np.zeros((h, w), bool)
    for y in range(8, h - 8, 16):
        ink[y:y + 4, 4:w - 4] = True
    ink &= rng.random((h, w)) < 0.7
    vol = 150 + rng.normal(0, 10, (8, h, w))
    vol[2:6] -= delta * ink  # weak signal: B1 is mediocre
    np.savez(path, volume=np.clip(vol, 0, 255).astype(np.uint8), ink=ink, supervision=np.ones((h, w), bool))
    return path


def prob_map(ink, seed, quality):
    """quality 1: a sharp detector; 0: uninformative noise."""
    rng = np.random.default_rng(100 + seed)
    logit = quality * 4.0 * (ink.astype(float) - 0.5) + rng.normal(0, 1.0, ink.shape)
    return (1 / (1 + np.exp(-logit))).astype(np.float32)


def build(tmp: Path, radius=8, maps_for=("good", "flat"), weighting="papyrus"):
    regions = []
    for rid, pid, seed, w in SPECS:
        p = window(tmp / f"{rid}.npz", seed, w)
        regions.append({"region_id": rid, "papyrus_id": pid, "data_file": p.name,
                        "data_sha256": engine.file_sha256(p)})
    cfg = {"experiment": "T29-TEST", "min_papyri": 2, "selection": {"weighting": weighting},
           "threshold_percentiles": 49, "split": SPLIT, "regions": regions,
           "grid": copy.deepcopy(GRID), "uncertainty": PLAN, "external_maps": {}}
    loaded = mr.load_regions({**cfg, "grid": GRID[:1], "external_maps": {}}, tmp)
    masks = mr._tile_masks(loaded)
    for mid, quality in (("good", 1.0), ("flat", 0.0)):
        if mid not in maps_for:
            continue
        files = {}
        for r, (rid, _, seed, _) in zip(loaded, SPECS):
            full = prob_map(r.data.ink, seed, quality)
            tune = np.where(masks[rid][0], full, np.nan).astype(np.float32)
            np.save(tmp / f"{mid}_{rid}_full.npy", full)
            np.save(tmp / f"{mid}_{rid}_tune.npy", tune)
            files[rid] = {"region_data_sha256": r.data.sha256,
                          "tune_file": f"{mid}_{rid}_tune.npy",
                          "tune_sha256": engine.file_sha256(tmp / f"{mid}_{rid}_tune.npy"),
                          "full_file": f"{mid}_{rid}_full.npy",
                          "full_sha256": engine.file_sha256(tmp / f"{mid}_{rid}_full.npy")}
        cfg["external_maps"][mid] = {"model_id": f"synthetic-{mid}", "model_sha256": MODEL,
                                     "context_radius_px": radius, "regions": files}
    return cfg


def resave(tmp, cfg, mid, rid, which, array):
    f = cfg["external_maps"][mid]["regions"][rid]
    np.save(tmp / f[f"{which}_file"], array)
    f[f"{which}_sha256"] = engine.file_sha256(tmp / f[f"{which}_file"])


@pytest.fixture
def setup(tmp_path):
    cfg = build(tmp_path)
    return cfg, mr.load_regions(cfg, tmp_path), tmp_path


# ----------------------------------------------------------- end to end ---

def test_freeze_evaluate_uncertainty_with_external_maps(setup):
    cfg, regions, tmp = setup
    tune = mr.load_external_maps(cfg, regions, tmp, "tune")
    report = mr.check(regions, cfg, tune)
    assert report["candidates"] == 4 and report["max_context_radius_px"] == 8
    frozen = mr.freeze(regions, cfg, tune)
    f1 = frozen["selected"]["F1"]
    assert f1["source"] == "external" and f1["map_id"] == "good" and f1["context_radius_px"] == 8
    assert [c["method"] for c in frozen["all_candidates_in_order"]] == ["B1", "B1", "F1", "F1"]
    assert frozen["external_maps_manifest_sha256"]
    full = mr.load_external_maps(frozen["config"], regions, tmp, "full")
    scores = mr.evaluate(regions, frozen, tmp / "scores.json", maps=full)
    assert scores["aggregate_f05"]["F1"] > scores["aggregate_f05"]["B1"]
    u = mr.uncertainty(frozen, scores, tmp / "u.json")
    prim = u["analyses"][0]
    assert (prim["candidate"], prim["reference"]) == ("F1", "B1") and prim["percentile_95"][0] > 0


def test_threshold_uses_tuning_pixels_only(setup):
    cfg, regions, tmp = setup
    tune = mr.load_external_maps(cfg, regions, tmp, "tune")
    frozen = mr.freeze(regions, cfg, tune)
    good = next(c for c in frozen["all_candidates_in_order"] if c.get("map_id") == "good")
    pooled = np.concatenate([tune.get("good", r.region_id)[mr._tile_masks([r])[r.region_id][0]
                                                          & r.data.supervision] for r in regions])
    assert good["threshold"] in set(np.percentile(pooled, np.arange(1, 50)).tolist())


def test_freeze_needs_tuning_maps_and_never_full_ones(setup):
    cfg, regions, tmp = setup
    with pytest.raises(ValueError, match="load them first"):
        mr.freeze(regions, cfg)
    full = mr.load_external_maps(cfg, regions, tmp, "full")
    with pytest.raises(ValueError, match="needs 'tune'"):
        mr.freeze(regions, cfg, full)
    for f in tmp.glob("*_full.npy"):  # the full archive is not needed to freeze
        f.unlink()
    mr.freeze(regions, cfg, mr.load_external_maps(cfg, regions, tmp, "tune"))


def test_evaluate_needs_full_maps_of_the_frozen_manifest(setup):
    cfg, regions, tmp = setup
    frozen = mr.freeze(regions, cfg, mr.load_external_maps(cfg, regions, tmp, "tune"))
    with pytest.raises(ValueError, match="needs 'full'"):
        mr.evaluate(regions, frozen, None, maps=mr.load_external_maps(cfg, regions, tmp, "tune"))
    other = copy.deepcopy(cfg)
    other["external_maps"]["good"]["model_sha256"] = "cd" * 32  # model swapped after the freeze
    with pytest.raises(ValueError, match="another external_maps manifest"):
        mr.evaluate(regions, frozen, None, maps=mr.load_external_maps(other, regions, tmp, "full"))


def test_freeze_invariant_to_full_maps_and_test_labels(tmp_path):
    out = []
    for name in ("a", "b"):
        d = tmp_path / name
        d.mkdir()
        cfg = build(d)
        regions = mr.load_regions(cfg, d)
        if name == "b":  # change the reserved half of every full map
            for r in regions:
                m = mr._tile_masks([r])[r.region_id][1]
                full = np.load(d / f"good_{r.region_id}_full.npy")
                full[m] = 1 - full[m]
                resave(d, cfg, "good", r.region_id, "full", full)
        f = mr.freeze(regions, cfg, mr.load_external_maps(cfg, regions, d, "tune"))
        out.append([(c["method"], c.get("map_id"), c["threshold"], c["tune_f05"])
                    for c in f["all_candidates_in_order"]])
    assert out[0] == out[1]


# ------------------------------------------------------- archive guards ---

def test_tuning_file_with_test_values_refused(setup):
    cfg, regions, tmp = setup
    resave(tmp, cfg, "good", "A1", "tune", np.load(tmp / "good_A1_full.npy"))
    with pytest.raises(ValueError, match="outside tuning tiles"):
        mr.load_external_maps(cfg, regions, tmp, "tune")


@pytest.mark.parametrize("value", [np.inf, -np.inf])
@pytest.mark.parametrize("phase", ["tune", "full"])
def test_tuning_map_rejects_infinity_outside_tuning_tiles(setup, value, phase):
    cfg, regions, tmp = setup
    tune = np.load(tmp / "good_A1_tune.npy")
    tune.flat[np.flatnonzero(np.isnan(tune))[0]] = value
    resave(tmp, cfg, "good", "A1", "tune", tune)
    with pytest.raises(ValueError, match="outside tuning tiles"):
        mr.load_external_maps(cfg, regions, tmp, phase)


def test_full_map_must_equal_tuning_map_on_tuning_tiles(setup):
    cfg, regions, tmp = setup
    full = np.load(tmp / "good_A2_full.npy").astype(np.float64)
    m = mr._tile_masks(regions)["A2"][0]
    full[m] = np.clip(full[m] + 1e-5, 0, 1)  # rerun with a different result
    resave(tmp, cfg, "good", "A2", "full", full)
    with pytest.raises(ValueError, match="differs from the frozen tuning map"):
        mr.load_external_maps(cfg, regions, tmp, "full")
    cfg["external_maps"]["good"]["tune_full_atol"] = 1e-4  # declared before the freeze
    mr.load_external_maps(cfg, regions, tmp, "full")


@pytest.mark.parametrize("bad, match", [
    (lambda a: np.nan_to_num(a).astype(np.uint8), "float32/float64"),
    (lambda a: a[:, :-1], "shape"),
    (lambda a: np.where(np.isnan(a), a, a * 2), r"outside \[0, 1\]"),
])
def test_bad_map_files_refused(setup, bad, match):
    cfg, regions, tmp = setup
    resave(tmp, cfg, "good", "B1", "tune", bad(np.load(tmp / "good_B1_tune.npy")))
    with pytest.raises(ValueError, match=match):
        mr.load_external_maps(cfg, regions, tmp, "tune")


def test_sha_and_alignment_checked(setup):
    cfg, regions, tmp = setup
    bad = copy.deepcopy(cfg)
    bad["external_maps"]["good"]["regions"]["A1"]["tune_sha256"] = "0" * 64
    with pytest.raises(ValueError, match="differs from the declared"):
        mr.load_external_maps(bad, regions, tmp, "tune")
    bad = copy.deepcopy(cfg)
    bad["external_maps"]["good"]["regions"]["A1"]["region_data_sha256"] = cfg["regions"][1]["data_sha256"]
    with pytest.raises(ValueError, match="computed on another window"):
        mr.validate_regions_spec(bad)


# ------------------------------------------------------- static checks ---

@pytest.mark.parametrize("mutate, match", [
    (lambda c: c["grid"][1].update(name="B1"), "new method name"),
    (lambda c: c["grid"][1].update(maps=["good", "nope"]), "not declared"),
    (lambda c: c["external_maps"]["good"].pop("model_sha256"), "model_sha256"),
    (lambda c: c["external_maps"]["good"]["regions"].pop("B1"), "regions without a map"),
    (lambda c: c["external_maps"]["good"].update(tune_full_atol=0.1), "tune_full_atol"),
    (lambda c: c["external_maps"]["good"]["regions"]["A1"].update(full_file="good_A1_tune.npy"),
     "two files"),
])
def test_manifest_refusals(setup, mutate, match):
    cfg, _, _ = setup
    bad = copy.deepcopy(cfg)
    mutate(bad)
    with pytest.raises(ValueError, match=match):
        mr.validate_regions_spec(bad)


def test_model_radius_enters_the_gap_guard(tmp_path):
    cfg = build(tmp_path, radius=20)  # > gap 12
    regions = mr.load_regions(cfg, tmp_path)
    with pytest.raises(ValueError, match="gap"):
        mr.check(regions, cfg, mr.load_external_maps(cfg, regions, tmp_path, "tune"))


def test_engine_only_configs_unchanged(tmp_path):
    cfg = build(tmp_path, maps_for=())
    cfg["grid"] = GRID[:1]
    cfg["uncertainty"] = {**PLAN, "primary": ["B1", "all_ink"], "secondary": []}
    regions = mr.load_regions(cfg, tmp_path)
    frozen = mr.freeze(regions, cfg)
    assert frozen["external_maps_manifest_sha256"] is None
    assert all("source" not in c for c in frozen["all_candidates_in_order"])


def test_cli_with_maps_dir(setup):
    cfg, _, tmp = setup
    (tmp / "config.json").write_text(json.dumps(cfg), encoding="utf-8")
    script = str(ROOT / "scripts" / "run_multiregion.py")
    run = lambda *a: subprocess.run([sys.executable, script, *a], capture_output=True, text=True)  # noqa: E731
    base = ["--data-dir", str(tmp)]
    assert run("freeze", "--config", str(tmp / "config.json"), *base, "--out", str(tmp / "f.json")).returncode != 0
    r = run("freeze", "--config", str(tmp / "config.json"), *base, "--maps-dir", str(tmp),
            "--out", str(tmp / "frozen.json"))
    assert r.returncode == 0, r.stderr
    r = run("evaluate", "--frozen", str(tmp / "frozen.json"), *base, "--maps-dir", str(tmp),
            "--out", str(tmp / "scores.json"))
    assert r.returncode == 0, r.stderr
    assert "F1" in r.stdout


def test_maps_bound_to_the_split_they_were_checked_on(setup):
    cfg, regions, tmp = setup
    tune = mr.load_external_maps(cfg, regions, tmp, "tune")
    cfg2 = copy.deepcopy(cfg)
    cfg2["split"]["test_fraction"] = 0.4  # other tuning/test tiles
    regions2 = mr.load_regions(cfg2, tmp)
    with pytest.raises(ValueError, match="split changed after loading"):
        mr.check(regions2, cfg2, tune)
    with pytest.raises(ValueError, match="split changed after loading"):
        mr.freeze(regions2, cfg2, tune)
    frozen = mr.freeze(regions, cfg, tune)
    full = mr.load_external_maps(cfg, regions, tmp, "full")
    stale = dataclasses.replace(full, tiles_sha256="0" * 64)
    with pytest.raises(ValueError, match="split changed after loading"):
        mr.evaluate(regions, frozen, None, maps=stale)


def test_evaluate_checks_the_manifest_recorded_at_freeze(setup):
    cfg, regions, tmp = setup
    frozen = mr.freeze(regions, cfg, mr.load_external_maps(cfg, regions, tmp, "tune"))
    frozen["config"]["external_maps"]["good"]["model_sha256"] = "d" * 64  # config edited after freeze
    full = mr.load_external_maps(frozen["config"], regions, tmp, "full")
    with pytest.raises(ValueError, match="manifest recorded at freeze"):
        mr.evaluate(regions, frozen, None, maps=full)


def test_maps_checked_against_the_region_actually_loaded(setup):
    cfg, regions, tmp = setup
    r0 = regions[0]  # another window with the same id, shape and split
    other = [dataclasses.replace(r0, data=dataclasses.replace(r0.data, sha256="c" * 64))] + regions[1:]
    with pytest.raises(ValueError, match="computed on another window than the region loaded"):
        mr.load_external_maps(cfg, other, tmp, "tune")


# ------------------------------------- with tuning-only archives (T23, #70) ---

def with_tune_archives(cfg, tmp):
    """Tuning-only archive per region: same window, ink kept on tuning tiles only."""
    cfg = copy.deepcopy(cfg)
    for spec, r in zip(cfg["regions"], mr.load_regions(cfg, tmp)):
        tune, _ = mr.region_tiles(r)
        p = tmp / f"{spec['region_id']}_tune_only.npz"
        np.savez(p, volume=r.data.volume, ink=r.data.ink & mr.tiles_mask(r.data.shape, tune),
                 supervision=r.data.supervision)
        spec["tune_data_file"], spec["tune_data_sha256"] = p.name, engine.file_sha256(p)
    return cfg


def test_maps_with_tune_archives_match_the_full_archive_path(setup):
    cfg0, full0, tmp = setup
    cfg = with_tune_archives(cfg0, tmp)
    tune_regions = mr.load_regions(cfg, tmp, "tune")
    maps = mr.load_external_maps(cfg, tune_regions, tmp, "tune")  # maps declare the full window's SHA
    frozen = mr.freeze(tune_regions, cfg, maps)
    ref = mr.freeze(full0, cfg0, mr.load_external_maps(cfg0, full0, tmp, "tune"))
    assert frozen["selected"] == ref["selected"]
    full = mr.load_regions(cfg, tmp)
    scores = mr.evaluate(full, frozen, tmp / "scores.json",
                         maps=mr.load_external_maps(frozen["config"], full, tmp, "full"),
                         tune_regions=tune_regions)
    assert scores["pooled"] == mr.evaluate(
        full0, ref, None, maps=mr.load_external_maps(cfg0, full0, tmp, "full"))["pooled"]
    with pytest.raises(ValueError, match="full maps go with the full archives"):
        mr.load_external_maps(cfg, tune_regions, tmp, "full")
    other = copy.deepcopy(cfg)
    other["regions"][0]["tune_data_sha256"] = "0" * 64
    with pytest.raises(ValueError, match="tuning archive loaded is not the one declared"):
        mr.load_external_maps(other, tune_regions, tmp, "tune")


def test_cli_with_maps_and_tune_archives(setup):
    cfg0, _, tmp = setup
    cfg = with_tune_archives(cfg0, tmp)
    (tmp / "config.json").write_text(json.dumps(cfg), encoding="utf-8")
    script = str(ROOT / "scripts" / "run_multiregion.py")
    run = lambda *a: subprocess.run([sys.executable, script, *a], capture_output=True, text=True)  # noqa: E731
    base = ["--data-dir", str(tmp), "--maps-dir", str(tmp)]
    held = tmp / "held"
    held.mkdir()
    for s in cfg["regions"]:  # full archives absent until evaluation
        (tmp / s["data_file"]).rename(held / s["data_file"])
    r = run("freeze", "--config", str(tmp / "config.json"), *base, "--out", str(tmp / "frozen.json"))
    assert r.returncode == 0, r.stderr
    for s in cfg["regions"]:
        (held / s["data_file"]).rename(tmp / s["data_file"])
    r = run("evaluate", "--frozen", str(tmp / "frozen.json"), *base, "--out", str(tmp / "scores.json"))
    assert r.returncode == 0, r.stderr
    assert "F1" in r.stdout
