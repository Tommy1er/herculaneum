"""Executable pin of the CLI GO-lock bypass (T32 — finding of 18/12 on #53).

The GO lock (#97 -> #99) is only reached through ``scripts/go_lock.py
evaluate``. The two historical scoring CLIs call the scoring functions
directly:

- ``scripts/run_multiregion.py evaluate`` -> ``multiregion.evaluate`` (l. 88);
- ``scripts/run_experiment.py evaluate``  -> ``engine.evaluate`` (l. 82);

with only the refuse-overwrite guard (``engine._write_once``) between them
and a second scoring of a reserved test under another output path, a scoring
after the config, freeze, code or data changed, or a scoring without the
Director's distinct GO.

This file does NOT fix that: it pins the hole in CI with a strict xfail. As
long as the CLIs score without a GO record, the tests below fail (counted as
expected failure, the suite stays green). The day any gating lands on these
CLIs they succeed and XPASS — which fails the suite on purpose, so the
removal of this marker travels in the same PR as the fix.

The lock itself is fully tested in ``tests/test_go_lock.py``; this file only
covers the route into the real execution path (mandate of 18/12, 11:48 UTC).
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


@pytest.mark.xfail(reason="CLI bypass (see #53, 18/12): evaluate is not gated by the GO lock yet",
                   strict=True)
def test_multiregion_cli_evaluate_refuses_to_score_without_a_go_record(tmp_path):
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
    (tmp_path / "config.json").write_text(json.dumps(cfg), encoding="utf-8")
    script = ROOT / "scripts" / "run_multiregion.py"
    r = run_cli(script, "freeze", "--config", str(tmp_path / "config.json"),
                "--data-dir", str(tmp_path), "--out", str(tmp_path / "frozen.json"))
    assert r.returncode == 0, r.stderr
    r = run_cli(script, "evaluate", "--frozen", str(tmp_path / "frozen.json"),
                "--data-dir", str(tmp_path), "--out", str(tmp_path / "scores.json"))
    assert r.returncode != 0, "evaluate scored without a GO record"
    assert not (tmp_path / "scores.json").exists()


@pytest.mark.xfail(reason="CLI bypass (see #53, 18/12): evaluate is not gated by the GO lock yet",
                   strict=True)
def test_single_window_cli_evaluate_refuses_to_score_without_a_go_record(tmp_path):
    data = make_window(tmp_path / "w.npz", seed=5)
    cfg = {"experiment": "T32-CLI-ROUTE-1W", "split": SPLIT, "threshold_percentiles": 49, "grid": GRID}
    (tmp_path / "config.json").write_text(json.dumps(cfg), encoding="utf-8")
    script = ROOT / "scripts" / "run_experiment.py"
    r = run_cli(script, "freeze", "--config", str(tmp_path / "config.json"),
                "--data", str(data), "--out", str(tmp_path / "frozen.json"))
    assert r.returncode == 0, r.stderr
    r = run_cli(script, "evaluate", "--data", str(data),
                "--frozen", str(tmp_path / "frozen.json"), "--out", str(tmp_path / "scores.json"))
    assert r.returncode != 0, "evaluate scored without a GO record"
    assert not (tmp_path / "scores.json").exists()
