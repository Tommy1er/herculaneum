"""Packaging raw F1 outputs as T29 external maps, and the synthetic F1 chain (synthetic only)."""

from __future__ import annotations

import importlib.util
import json
import subprocess
import sys
from pathlib import Path

import numpy as np
import pytest

from herculaneum import engine, multiregion as mr

ROOT = Path(__file__).resolve().parents[1]


def _module(name):
    spec = importlib.util.spec_from_file_location(name, ROOT / "scripts" / f"{name}.py")
    mod = importlib.util.module_from_spec(spec)
    sys.path.insert(0, str(ROOT / "scripts"))
    spec.loader.exec_module(mod)
    return mod


pk = _module("package_external_maps")
chain = _module("synthetic_f1_chain")


@pytest.fixture
def built(tmp_path):
    r = chain.build(tmp_path)
    return tmp_path, r


def _cfg_without_maps(tmp):
    cfg = json.loads((tmp / "config.json").read_text())
    cfg.pop("external_maps")
    return cfg


def _package(tmp, cfg, out, **kw):
    args = dict(map_id="f1_synth", model_id="x", model_sha256="ab" * 32, context_radius_px=8)
    args.update(kw)
    return pk.package(cfg, tmp / "data", tmp / "runs" / "tune", tmp / "runs" / "full", out, **args)


def test_chain_runs_end_to_end_through_the_engine(built):
    tmp, r = built
    for name in ("config.json", "frozen.json", "scores.json", "uncertainty.json", "maps/f1_synth.manifest.json"):
        assert (tmp / name).is_file()
    assert r["frozen"]["selected"]["F1"]["source"] == "external"
    assert r["frozen"]["external_maps_manifest_sha256"]
    assert r["scores"]["aggregate_f05"]["F1"] > r["scores"]["aggregate_f05"]["B1"]
    assert r["uncertainty"]["analyses"][0]["candidate"] == "F1"


def test_tuning_files_are_nan_outside_tuning_tiles_and_full_files_match(built):
    tmp, r = built
    regions = mr.load_regions(r["config"], tmp / "data")
    masks = mr._tile_masks(regions)
    spec = r["config"]["external_maps"]["f1_synth"]
    for rid, f in spec["regions"].items():
        tune = np.load(tmp / "maps" / f["tune_file"])
        full = np.load(tmp / "maps" / f["full_file"])
        raw = np.load(tmp / "runs" / "full" / f"{rid}.npy")
        tm = masks[rid][0]
        assert np.isnan(tune[~tm]).all() and np.array_equal(tune[tm], raw[tm])
        assert np.array_equal(full, raw)
        assert f["tune_sha256"] == engine.file_sha256(tmp / "maps" / f["tune_file"])
        assert f["region_data_sha256"] == next(s["data_sha256"] for s in r["config"]["regions"]
                                                if s["region_id"] == rid)


def test_packaging_reads_no_ink_label(built, monkeypatch, tmp_path_factory):
    tmp, _ = built
    real = np.load
    opened = []

    def spy(path, *a, **k):
        res = real(path, *a, **k)
        if str(path).endswith(".npz"):
            class Guard:
                def __enter__(self):
                    return self

                def __exit__(self, *e):
                    res.close()

                def __getitem__(self, key):
                    opened.append(key)
                    if key != "volume":
                        raise AssertionError(f"packaging read {key!r}")
                    return res[key]
            return Guard()
        return res

    monkeypatch.setattr(pk.np, "load", spy)
    _package(tmp, _cfg_without_maps(tmp), tmp_path_factory.mktemp("out"))
    assert opened and set(opened) == {"volume"}


def test_full_run_that_differs_on_tuning_tiles_is_refused(built, tmp_path_factory):
    tmp, r = built
    cfg = _cfg_without_maps(tmp)
    masks = mr._tile_masks(mr.load_regions(r["config"], tmp / "data"))
    p = tmp / "runs" / "full" / "S2.npy"
    a = np.load(p)
    y, x = np.argwhere(masks["S2"][0])[0]
    a[y, x] = a[y, x] + 5e-4 if a[y, x] < 0.5 else a[y, x] - 5e-4
    np.save(p, a)
    out = tmp_path_factory.mktemp("out")
    with pytest.raises(ValueError, match="S2.*differs from the tuning run"):
        _package(tmp, cfg, out)
    assert not any(out.iterdir())  # nothing written
    res = _package(tmp, cfg, out, tune_full_atol=1e-3)  # declared before the freeze: accepted
    assert 0 < res["max_tune_full_diff"]["S2"] <= 1e-3
    assert res["external_maps"]["f1_synth"]["tune_full_atol"] == 1e-3


def test_test_band_change_is_allowed_and_kept_out_of_the_tuning_file(built, tmp_path_factory):
    tmp, r = built
    cfg = _cfg_without_maps(tmp)
    masks = mr._tile_masks(mr.load_regions(r["config"], tmp / "data"))
    p = tmp / "runs" / "tune" / "S1.npy"
    a = np.load(p)
    a[masks["S1"][1]] = 0.123  # the tuning run says anything on test tiles: dropped
    np.save(p, a)
    out = tmp_path_factory.mktemp("out")
    res = _package(tmp, cfg, out)
    tune = np.load(out / res["external_maps"]["f1_synth"]["regions"]["S1"]["tune_file"])
    assert np.isnan(tune[masks["S1"][1]]).all()


@pytest.mark.parametrize("bad", ["nan_on_test", "above_one", "shape", "missing", "int"])
def test_bad_runs_are_refused(built, tmp_path_factory, bad):
    tmp, r = built
    cfg = _cfg_without_maps(tmp)
    masks = mr._tile_masks(mr.load_regions(r["config"], tmp / "data"))
    p = tmp / "runs" / "full" / "S3.npy"
    a = np.load(p)
    if bad == "nan_on_test":
        a[np.argwhere(masks["S3"][1])[0][0], np.argwhere(masks["S3"][1])[0][1]] = np.nan
    elif bad == "above_one":
        a[masks["S3"][1]] = 1.5
    elif bad == "shape":
        a = a[:, :-1]
    elif bad == "int":
        a = (a > 0.5).astype(np.int64)
    if bad == "missing":
        p.unlink()
    else:
        np.save(p, a)
    out = tmp_path_factory.mktemp("out")
    with pytest.raises((ValueError, FileNotFoundError)):
        _package(tmp, cfg, out)
    assert not any(out.iterdir())


def test_archive_with_wrong_sha_is_refused(built, tmp_path_factory):
    tmp, _ = built
    cfg = _cfg_without_maps(tmp)
    cfg["regions"][0]["data_sha256"] = "0" * 64
    with pytest.raises(ValueError, match="SHA-256"):
        _package(tmp, cfg, tmp_path_factory.mktemp("out"))


def test_cli_writes_manifest_and_config_copy(built, tmp_path_factory):
    tmp, _ = built
    cfg_path = tmp_path_factory.mktemp("cfg") / "config.json"
    cfg_path.write_text(json.dumps(_cfg_without_maps(tmp)))
    weights = cfg_path.parent / "weights.bin"
    weights.write_bytes(b"not a real model")
    out = tmp_path_factory.mktemp("out")
    merged = cfg_path.parent / "config_maps.json"
    cmd = [sys.executable, str(ROOT / "scripts" / "package_external_maps.py"), "--config", str(cfg_path),
           "--data-dir", str(tmp / "data"), "--map-id", "f1_synth", "--model-id", "synthetic",
           "--model-weights", str(weights), "--context-radius-px", "8",
           "--tune-run", str(tmp / "runs" / "tune"), "--full-run", str(tmp / "runs" / "full"),
           "--out", str(out), "--into-config", str(merged)]
    res = subprocess.run(cmd, capture_output=True, text=True)
    assert res.returncode == 0, res.stderr
    block = json.loads((out / "f1_synth.manifest.json").read_text())
    assert block["f1_synth"]["model_sha256"] == engine.file_sha256(weights)
    cfg2 = json.loads(merged.read_text())
    regions = mr.load_regions(cfg2, tmp / "data")
    maps = mr.load_external_maps(cfg2, regions, out, "tune")
    assert mr.freeze(regions, cfg2, maps)["selected"]["F1"]["map_id"] == "f1_synth"
    again = subprocess.run(cmd, capture_output=True, text=True)
    assert again.returncode == 2 and "already exists" in again.stderr
