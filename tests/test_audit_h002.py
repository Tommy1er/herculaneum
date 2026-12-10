"""CI test for the independent H002 statistical audit (AURA).

Generates a small synthetic frozen/scores/uncertainty with the real engine,
then runs scripts/audit_h002.py and asserts it passes; a tampered count must
make it fail. The audit re-implements the bootstrap independently (numpy only).
"""
from __future__ import annotations
import importlib.util
import json
import sys
from pathlib import Path

import numpy as np
import pytest

from herculaneum import engine

ROOT = Path(__file__).resolve().parents[1]
spec = importlib.util.spec_from_file_location("audit_h002", ROOT / "scripts" / "audit_h002.py")
audit = importlib.util.module_from_spec(spec)
spec.loader.exec_module(audit)


def _artifacts(tmp_path):
    rng = np.random.default_rng(7)
    Z, H, W = 45, 256, 2048
    ink = np.zeros((H, W), bool)
    for y in range(20, H - 20, 40):
        ink[y:y + 4, 10:W - 10] = True
    base = 148.0 + rng.normal(0, 8, (Z, H, W))
    base[30:35] -= 40.0 * ink
    base[24:41] -= 25.0 * ink
    vol = np.clip(base, 0, 255).astype(np.uint8)
    sup = np.ones((H, W), bool)
    p = tmp_path / "s.npz"
    np.savez(p, volume=vol, ink=ink.astype(np.uint8), supervision=sup.astype(np.uint8))
    import hashlib
    sha = hashlib.sha256(p.read_bytes()).hexdigest()
    data = engine.load_npz(p, expected_sha256=sha)
    cfg = {
        "experiment": "audit-test",
        "split": {"tile": 128, "test_fraction": 0.25, "axis": 1, "gap": 40},
        "threshold_percentiles": 99,
        "uncertainty": {"seed": 20261210, "n_resamples": 200, "block_tiles": [1, 2],
                        "primary": ["glm_combination", "B1"],
                        "secondary": [["rank", "B1"], ["rank", "glm_combination"]]},
        "grid": [
            {"method": "B1", "layers": [[30, 35], [24, 41]], "params": {"polarity": [1, -1]}},
            {"method": "glm_combination", "layers": [[30, 35], [24, 41]],
             "params": {"sigma_background": [6.0], "ink_scale": [0.02, 0.12], "sigma": [2.0],
                        "scale": [0.02, 0.10], "polarity": [-1, 1]}},
            {"method": "rank", "layers": [[30, 35], [24, 41]], "params": {"size": [9, 15], "polarity": [1, -1]}},
        ],
    }
    frozen = engine.freeze(data, cfg)
    scores = engine.evaluate(data, frozen, tmp_path / "scores.json")
    unc = engine.uncertainty(frozen, scores, tmp_path / "unc.json")
    json.dump(frozen, open(tmp_path / "frozen.json", "w"))
    json.dump({"npz_file_sha256": sha}, open(tmp_path / "manifest.json", "w"))
    return [str(tmp_path / n) for n in ("frozen.json", "scores.json", "unc.json", "manifest.json")]


def _run(paths):
    return audit.main(["--frozen", paths[0], "--scores", paths[1],
                       "--uncertainty", paths[2], "--manifest", paths[3]])


def test_audit_passes_on_engine_output(tmp_path):
    assert _run(_artifacts(tmp_path)) == 0


def test_audit_fails_on_tampered_count(tmp_path):
    paths = _artifacts(tmp_path)
    sc = json.load(open(paths[1]))
    sc["scores"]["B1"]["tp"] += 1  # break counts sum + pairing
    json.dump(sc, open(paths[1], "w"))
    assert _run(paths) == 1
