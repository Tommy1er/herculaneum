"""Tests for the real-data experiment engine (src/herculaneum/engine.py)."""

from __future__ import annotations

import json
import subprocess
import sys
from pathlib import Path

import numpy as np
import pytest

from herculaneum import engine

ROOT = Path(__file__).resolve().parents[1]

CONFIG = {
    "experiment": "TEST",
    "split": {"tile": 32, "test_fraction": 0.25, "axis": 1, "gap": 16},
    "threshold_percentiles": 49,
    "grid": [
        {"method": "B1", "layers": [[2, 6], [0, 8]], "params": {"polarity": [1, -1]}},
        {"method": "C1", "layers": [[2, 6]], "params": {"sigma": [2.0], "polarity": [1, -1]}},
        {"method": "glm_background", "layers": [[2, 6]], "params": {"sigma_background": [3.0], "ink_scale": [0.05]}},
        {"method": "glm_texture", "layers": [[2, 6]], "params": {"sigma": [1.0], "scale": [0.05]}},
        {"method": "glm_combination", "layers": [[2, 6]],
         "params": {"sigma_background": [3.0], "ink_scale": [0.05], "sigma": [1.0], "scale": [0.05]}},
    ],
}


def make_window(path: Path, seed: int = 0, test_ink_flip: bool = False) -> Path:
    """Small synthetic window: darker ink strokes on noisy papyrus, 8 layers."""
    rng = np.random.default_rng(seed)
    h, w = 96, 256
    ink = np.zeros((h, w), bool)
    for y in range(8, h - 8, 16):
        ink[y:y + 4, 4:w - 4] = True
    ink &= rng.random((h, w)) > 0.3
    base = 150 + rng.normal(0, 8, (8, h, w))
    base[2:6] -= 25 * ink
    volume = np.clip(base, 0, 255).astype(np.uint8)
    sup = np.ones((h, w), bool)
    if test_ink_flip:  # change only labels in the right quarter (test band)
        ink = ink.copy()
        ink[:, 3 * w // 4:] = ~ink[:, 3 * w // 4:]
    np.savez(path, volume=volume, ink=ink, supervision=sup)
    return path


@pytest.fixture
def window(tmp_path):
    return engine.load_npz(make_window(tmp_path / "w.npz"))


def test_expand_grid_order_and_unknown_method():
    c = engine.expand_grid(CONFIG["grid"])
    assert [x["order"] for x in c] == list(range(len(c)))
    assert c[0] == {"order": 0, "method": "B1", "layers": [2, 6], "params": {"polarity": 1}}
    assert len(c) == 4 + 2 + 1 + 1 + 1
    with pytest.raises(ValueError, match="unknown method"):
        engine.expand_grid([{"method": "nope", "layers": [[0, 1]]}])


def test_context_radius():
    assert engine.context_radius({"method": "B1", "params": {}}) == 0
    assert engine.context_radius({"method": "C1", "params": {"sigma": 4.0}}) == 12
    assert engine.context_radius({"method": "glm_combination",
                                  "params": {"sigma_background": 6.0, "sigma": 2.0}}) == 24
    assert engine.context_radius({"method": "glm_norm_contrast",
                                  "params": {"sigma_background": 8.0, "sigma_noise": 2.0}}) == 32


def test_freeze_selects_dark_ink_and_evaluate_beats_trivial(window, tmp_path):
    frozen = engine.freeze(window, CONFIG)
    assert set(frozen["selected"]) == {"B1", "C1", "glm_background", "glm_texture", "glm_combination"}
    assert frozen["selected"]["B1"]["params"]["polarity"] == -1  # ink is darker
    assert len(frozen["all_candidates_in_order"]) == 9
    res = engine.evaluate(window, frozen, tmp_path / "scores.json")
    s = res["scores"]
    for k, v in s.items():
        assert v["tp"] + v["fp"] + v["fn"] + v["tn"] == res["test_pixels"], k
    assert s["B1"]["f05"] > s["all_ink"]["f05"]
    assert s["glm_background"]["ap"] > res["test_prevalence"]
    assert json.loads((tmp_path / "scores.json").read_text())["scores"]["B1"]["tp"] == s["B1"]["tp"]


def test_freeze_never_sees_test_labels(tmp_path):
    a = engine.load_npz(make_window(tmp_path / "a.npz"))
    b = engine.load_npz(make_window(tmp_path / "b.npz", test_ink_flip=True))
    assert not np.array_equal(a.ink, b.ink)
    fa, fb = engine.freeze(a, CONFIG), engine.freeze(b, CONFIG)
    for f in (fa, fb):
        f.pop("data_sha256"), f.pop("data_file")
    assert fa == fb


def test_tuning_labels_erase_everything_outside_tuning(window):
    labels, mask = engine.tuning_labels(window, CONFIG["split"])
    assert not labels[~mask].any()
    assert not mask[:, 3 * window.shape[1] // 4:].any()


def test_gap_smaller_than_context_radius_is_refused(window):
    cfg = {**CONFIG, "split": {**CONFIG["split"], "gap": 4}}
    with pytest.raises(ValueError, match="context radius"):
        engine.freeze(window, cfg)


def test_no_tuning_ink_is_refused(tmp_path):
    p = make_window(tmp_path / "w.npz")
    d = dict(np.load(p))
    d["ink"] = np.zeros_like(d["ink"])
    np.savez(p, **d)
    with pytest.raises(ValueError, match="no annotated ink"):
        engine.freeze(engine.load_npz(p), CONFIG)


def test_evaluate_runs_once_and_checks_data(window, tmp_path):
    frozen = engine.freeze(window, CONFIG)
    out = tmp_path / "scores.json"
    engine.evaluate(window, frozen, out)
    with pytest.raises(FileExistsError):
        engine.evaluate(window, frozen, out)
    other = engine.load_npz(make_window(tmp_path / "o.npz", seed=1))
    with pytest.raises(ValueError, match="SHA-256"):
        engine.evaluate(other, frozen, tmp_path / "other.json")


def test_load_npz_checks_sha_and_layout(tmp_path):
    p = make_window(tmp_path / "w.npz")
    with pytest.raises(ValueError, match="SHA-256"):
        engine.load_npz(p, "0" * 64)
    np.savez(tmp_path / "bad.npz", volume=np.zeros((2, 4, 4), np.float32),
             ink=np.zeros((4, 4), bool), supervision=np.ones((4, 4), bool))
    with pytest.raises(ValueError, match="uint8"):
        engine.load_npz(tmp_path / "bad.npz")
    np.savez(tmp_path / "bad2.npz", volume=np.zeros((2, 4, 4), np.uint8),
             ink=np.full((4, 4), 255, np.uint8), supervision=np.ones((4, 4), bool))
    with pytest.raises(ValueError, match="0/1"):
        engine.load_npz(tmp_path / "bad2.npz")


def test_glm_methods_match_the_integrated_baselines(window):
    from herculaneum import baselines
    img = engine.layer_mean01(window.volume, (2, 6))
    bg, tx = baselines.background_subtraction(3.0, 0.05), baselines.texture_energy(1.0, 0.05)
    nc = baselines.normalized_contrast(3.0, 1.0)
    cases = [
        ("glm_background", {"sigma_background": 3.0, "ink_scale": 0.05}, bg),
        ("glm_texture", {"sigma": 1.0, "scale": 0.05}, tx),
        ("glm_combination", {"sigma_background": 3.0, "ink_scale": 0.05, "sigma": 1.0, "scale": 0.05},
         baselines.mean_combination(bg, tx)),
        ("glm_norm_contrast", {"sigma_background": 3.0, "sigma_noise": 1.0}, nc),
    ]
    for method, params, fn in cases:
        c = {"method": method, "layers": [2, 6], "params": params}
        np.testing.assert_array_equal(engine.score_map(window.volume, c), fn(img), err_msg=method)


def test_glm_norm_contrast_polarity_plus_one_runs_on_inverted_image(window):
    from herculaneum import baselines
    img = engine.layer_mean01(window.volume, (2, 6))
    c = {"method": "glm_norm_contrast",
         "layers": [2, 6], "params": {"sigma_background": 3.0, "sigma_noise": 1.0, "polarity": 1}}
    np.testing.assert_array_equal(
        engine.score_map(window.volume, c),
        baselines.normalized_contrast(3.0, 1.0)(1.0 - img),
    )


def test_freeze_can_select_the_normalized_contrast_variant(window, tmp_path):
    """End-to-end: a grid containing glm_norm_contrast freezes and evaluates
    like any other method (no protocol change, tuning pixels only)."""
    config = {
        "experiment": "g1-smoke",
        "split": CONFIG["split"],
        "threshold_percentiles": 99,
        "grid": [
            {"method": "glm_norm_contrast", "layers": [[2, 6]],
             "params": {"sigma_background": [4.0], "sigma_noise": [2.0], "polarity": [-1, 1]}},
        ],
    }
    frozen = engine.freeze(window, config)
    assert set(frozen["selected"]) == {"glm_norm_contrast"}
    out = tmp_path / "g1-scores.json"
    result = engine.evaluate(window, frozen, out)
    assert result["scores"]["glm_norm_contrast"]["tp"] >= 0
    assert out.exists()


def test_frozen_and_scores_record_whether_the_tree_was_dirty(window, tmp_path):
    frozen = engine.freeze(window, CONFIG)
    assert frozen["code_dirty_at_freeze"] in (True, False, None)
    res = engine.evaluate(window, frozen)
    assert res["code_dirty_at_evaluation"] in (True, False, None)


def test_cli_freeze_then_evaluate(tmp_path):
    data = make_window(tmp_path / "w.npz")
    cfg = tmp_path / "cfg.json"
    cfg.write_text(json.dumps(CONFIG))
    script = ROOT / "scripts" / "run_experiment.py"
    run = lambda *a: subprocess.run([sys.executable, str(script), *a], capture_output=True, text=True)
    r = run("freeze", "--config", str(cfg), "--data", str(data), "--out", str(tmp_path / "frozen.json"))
    assert r.returncode == 0, r.stderr
    r = run("evaluate", "--data", str(data), "--frozen", str(tmp_path / "frozen.json"),
            "--out", str(tmp_path / "scores.json"))
    assert r.returncode == 0, r.stderr
    assert "all_ink" in r.stdout


def test_template_config_is_valid():
    cfg = json.loads((ROOT / "experiments" / "templates" / "real-window.config.json").read_text())
    cands = engine.expand_grid(cfg["grid"])
    assert cfg["split"]["gap"] >= max(engine.context_radius(c) for c in cands)


def test_glm_background_polarity(window):
    img = engine.layer_mean01(window.volume, (2, 6))
    dark = {"method": "glm_background", "layers": [2, 6], "params": {"sigma_background": 3.0, "ink_scale": 0.05}}
    bright = {**dark, "params": {**dark["params"], "polarity": 1}}
    from herculaneum import baselines
    # default (-1) is the native GLM behaviour; +1 is the same method on the inverted image
    np.testing.assert_array_equal(engine.score_map(window.volume, dark),
                                  baselines.background_subtraction(3.0, 0.05)(img))
    np.testing.assert_allclose(engine.score_map(window.volume, bright),
                               baselines.background_subtraction(3.0, 0.05)(1.0 - img))
    with pytest.raises(ValueError, match="polarity"):
        engine.score_map(window.volume, {**dark, "params": {**dark["params"], "polarity": 0}})


def test_freeze_picks_bright_polarity_when_ink_is_brighter(tmp_path):
    p = make_window(tmp_path / "w.npz")
    d = dict(np.load(p))
    d["volume"] = (255 - d["volume"]).astype(np.uint8)  # ink now brighter than papyrus
    np.savez(p, **d)
    cfg = {**CONFIG, "grid": [{"method": "glm_background", "layers": [[2, 6]],
                               "params": {"sigma_background": [3.0], "ink_scale": [0.05], "polarity": [-1, 1]}}]}
    frozen = engine.freeze(engine.load_npz(p), cfg)
    assert frozen["selected"]["glm_background"]["params"]["polarity"] == 1


def test_engine_ap_is_tie_aware(window, tmp_path):
    from herculaneum.metrics import average_precision_tied
    frozen = engine.freeze(window, CONFIG)
    res = engine.evaluate(window, frozen)
    _, test = engine._split(window.shape, CONFIG["split"])
    m = engine.tiles_mask(window.shape, test) & window.supervision
    c = frozen["selected"]["B1"]
    s = engine.score_map(window.volume, c)
    assert res["scores"]["B1"]["ap"] == average_precision_tied(window.ink[m], s[m])
