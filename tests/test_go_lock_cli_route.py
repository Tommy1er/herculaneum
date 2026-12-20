"""Route guard of the GO lock on the historical scoring CLIs (T32, #53 sprint 20-27/12).

#104 pinned the bypass with strict xfails. #102 then bound the scoring path to the lock for
freezes whose config says ``"go_lock": "required"``, and the 19/12 decision
(``docs/decisions.md``) keeps that opt-in: every confirmatory freeze carries the key,
exploratory and historical evaluations may stay unbound. The xfails described the old state
as current, so they are replaced by assertions on the current behaviour:

- a bound freeze is refused by ``scripts/run_multiregion.py evaluate`` before any score is written;
- the single-window engine refuses to freeze or score a bound config at all;
- an unbound (exploratory) freeze still scores through both CLIs, by design;
- stripping the key from a frozen file is not refused (limit), but it changes the freeze
  identity recorded in the scores, so such a score cannot be attributed to the GO'd freeze.

Limit: this is a guard against using the wrong route, not a security boundary against
modified code or files.
"""
from __future__ import annotations

import json
import subprocess
import sys
from pathlib import Path

import numpy as np
import pytest

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))

from herculaneum import engine  # noqa: E402
from herculaneum import multiregion as mr  # noqa: E402

GRID = [{"method": "B1", "layers": [[2, 6], [0, 8]], "params": {"polarity": [1, -1]}}]
SPLIT = {"tile": 32, "test_fraction": 0.25, "axis": 1, "gap": 12}


def make_window(path: Path, seed: int = 0) -> Path:
    rng = np.random.default_rng(seed)
    h, w = 96, 256
    ink = np.zeros((h, w), bool)
    for y in range(8, h - 8, 16):
        ink[y:y + 4, 4:w - 4] = True
    ink &= rng.random((h, w)) > 0.3
    base = 150 + rng.normal(0, 8, (8, h, w))
    base[2:6] -= 25 * ink
    np.savez(path, volume=np.clip(base, 0, 255).astype(np.uint8), ink=ink,
             supervision=np.ones((h, w), bool))
    return path


def run_cli(script: Path, *args: str, cwd=None):
    return subprocess.run([sys.executable, str(script), *map(str, args)],
                          capture_output=True, text=True, cwd=cwd)


def _multiregion_setup(tmp_path, bound: bool) -> Path:
    specs = [
        {"region_id": "A1", "papyrus_id": "PA", "seed": 1},
        {"region_id": "A2", "papyrus_id": "PA", "seed": 2},
        {"region_id": "B1", "papyrus_id": "PB", "seed": 3},
    ]
    regions = []
    for spec in specs:
        spec = dict(spec)
        seed = spec.pop("seed")
        p = make_window(tmp_path / f"{spec['region_id']}.npz", seed=seed)
        regions.append({"data_file": p.name, "data_sha256": engine.file_sha256(p), **spec})
    cfg = {"experiment": "T32-CLI-ROUTE", "min_papyri": 2, "selection": {"weighting": "pooled"},
           "threshold_percentiles": 49, "split": SPLIT, "regions": regions, "grid": GRID}
    if bound:
        cfg["go_lock"] = "required"
    (tmp_path / "config.json").write_text(json.dumps(cfg), encoding="utf-8")
    script = ROOT / "scripts" / "run_multiregion.py"
    r = run_cli(script, "freeze", "--config", str(tmp_path / "config.json"),
                "--data-dir", str(tmp_path), "--out", str(tmp_path / "frozen.json"))
    assert r.returncode == 0, r.stderr
    return tmp_path / "frozen.json"


def _mr_evaluate(tmp_path, frozen: Path, out: str = "scores.json"):
    return run_cli(ROOT / "scripts" / "run_multiregion.py", "evaluate", "--frozen", str(frozen),
                   "--data-dir", str(tmp_path), "--out", str(tmp_path / out))


def test_multiregion_cli_evaluate_refuses_a_bound_freeze(tmp_path):
    frozen = _multiregion_setup(tmp_path, bound=True)
    r = _mr_evaluate(tmp_path, frozen)
    assert r.returncode != 0, "evaluate scored a bound freeze outside go_lock.run_once"
    assert "go_lock" in r.stderr
    assert not (tmp_path / "scores.json").exists()
    # A second try under another output name is refused the same way.
    r = _mr_evaluate(tmp_path, frozen, out="scores_bis.json")
    assert r.returncode != 0
    assert not (tmp_path / "scores_bis.json").exists()


def test_multiregion_cli_still_scores_an_unbound_exploratory_freeze(tmp_path):
    frozen = _multiregion_setup(tmp_path, bound=False)
    r = _mr_evaluate(tmp_path, frozen)
    assert r.returncode == 0, r.stderr
    scores = json.loads((tmp_path / "scores.json").read_text(encoding="utf-8"))
    assert "go_lock" not in scores


def test_stripping_the_key_from_a_frozen_file_changes_the_recorded_identity(tmp_path):
    """Limit, pinned: a hand-edited freeze is not refused, but its score names another freeze."""
    frozen_path = _multiregion_setup(tmp_path, bound=True)
    frozen = json.loads(frozen_path.read_text(encoding="utf-8"))
    bound_digest = mr.frozen_digest(frozen)
    del frozen["config"]["go_lock"]
    edited = tmp_path / "frozen_edited.json"
    edited.write_text(json.dumps(frozen), encoding="utf-8")
    r = _mr_evaluate(tmp_path, edited)
    assert r.returncode == 0, r.stderr
    scores = json.loads((tmp_path / "scores.json").read_text(encoding="utf-8"))
    assert scores["frozen_sha256"] != bound_digest
    assert "go_lock" not in scores


def _single_window_setup(tmp_path, bound: bool):
    data = make_window(tmp_path / "w.npz", seed=5)
    cfg = {"experiment": "T32-CLI-ROUTE-1W", "split": SPLIT, "threshold_percentiles": 49, "grid": GRID}
    if bound:
        cfg["go_lock"] = "required"
    (tmp_path / "config.json").write_text(json.dumps(cfg), encoding="utf-8")
    script = ROOT / "scripts" / "run_experiment.py"
    r = run_cli(script, "freeze", "--config", str(tmp_path / "config.json"),
                "--data", str(data), "--out", str(tmp_path / "frozen.json"))
    return script, data, r


def test_single_window_cli_refuses_to_freeze_a_bound_config(tmp_path):
    _, _, r = _single_window_setup(tmp_path, bound=True)
    assert r.returncode != 0, "the single-window engine froze a bound config"
    assert "go_lock" in r.stderr
    assert not (tmp_path / "frozen.json").exists()


def test_single_window_cli_still_scores_an_unbound_exploratory_freeze(tmp_path):
    script, data, r = _single_window_setup(tmp_path, bound=False)
    assert r.returncode == 0, r.stderr
    r = run_cli(script, "evaluate", "--data", str(data),
                "--frozen", str(tmp_path / "frozen.json"), "--out", str(tmp_path / "scores.json"))
    assert r.returncode == 0, r.stderr
    assert (tmp_path / "scores.json").exists()


def test_single_window_cli_refuses_to_score_a_freeze_marked_bound(tmp_path):
    """Config change after the freeze: marking a frozen file as bound closes the legacy route."""
    script, data, r = _single_window_setup(tmp_path, bound=False)
    assert r.returncode == 0, r.stderr
    frozen = json.loads((tmp_path / "frozen.json").read_text(encoding="utf-8"))
    frozen["config"]["go_lock"] = "required"
    (tmp_path / "frozen.json").write_text(json.dumps(frozen), encoding="utf-8")
    r = run_cli(script, "evaluate", "--data", str(data),
                "--frozen", str(tmp_path / "frozen.json"), "--out", str(tmp_path / "scores.json"))
    assert r.returncode != 0, "the single-window engine scored a freeze marked bound"
    assert not (tmp_path / "scores.json").exists()
