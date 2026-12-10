"""CI tests for the independent H002 statistical audit (AURA), v3.

Engine-based: clean output must pass; mutation tests must fail. Covers the
residual review points: raw per-tile count domain (float/bool rejected before
int64 conversion) and comparison of the frozen config/plan to the INDEPENDENT
versioned H002 config (catches coordinated tampering of frozen+uncertainty).
"""
from __future__ import annotations
import copy
import importlib.util
import json
from pathlib import Path

import numpy as np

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
    json.dump(cfg, open(tmp_path / "config.json", "w"))  # independent versioned reference
    json.dump({"npz_file_sha256": sha,
               "split_preview": {"test_tile_count": len(scores["block_counts"]["tiles_yxyx"]),
                                 "test_supervised_px": scores["test_pixels"]}},
              open(tmp_path / "manifest.json", "w"))
    return {"frozen": str(tmp_path / "frozen.json"), "scores": str(tmp_path / "scores.json"),
            "unc": str(tmp_path / "unc.json"), "manifest": str(tmp_path / "manifest.json"),
            "config": str(tmp_path / "config.json")}


def _run(p, extra=None):
    args = ["--frozen", p["frozen"], "--scores", p["scores"], "--uncertainty", p["unc"],
            "--manifest", p["manifest"], "--config", p["config"]]
    if extra:
        args += extra
    return audit.main(args)


def _mutate(p, key, fn):
    obj = json.load(open(p[key]))
    fn(obj)
    out = str(Path(p[key]).with_name("mut_" + Path(p[key]).name))
    json.dump(obj, open(out, "w"))
    q = dict(p); q[key] = out
    return q


def test_audit_passes_on_engine_output(tmp_path):
    assert _run(_artifacts(tmp_path)) == 0


def test_audit_fails_on_tampered_count(tmp_path):
    p = _artifacts(tmp_path)
    q = _mutate(p, "scores", lambda o: o["scores"]["B1"].__setitem__("tp", o["scores"]["B1"]["tp"] + 1))
    assert _run(q) == 1


def test_audit_fails_on_deleted_analysis(tmp_path):
    assert _run(_mutate(_artifacts(tmp_path), "unc", lambda o: o["analyses"].pop())) == 1


def test_audit_fails_on_modified_plan(tmp_path):
    assert _run(_mutate(_artifacts(tmp_path), "unc", lambda o: o["plan"].__setitem__("n_resamples", 999))) == 1


def test_audit_fails_on_negative_count(tmp_path):
    assert _run(_mutate(_artifacts(tmp_path), "scores", lambda o: o["scores"]["B1"].__setitem__("fp", -5))) == 1


def test_audit_fails_on_duplicate_analysis(tmp_path):
    assert _run(_mutate(_artifacts(tmp_path), "unc", lambda o: o["analyses"].append(copy.deepcopy(o["analyses"][0])))) == 1


def test_audit_fails_on_fractional_tile_count(tmp_path):
    p = _artifacts(tmp_path)
    q = _mutate(p, "scores", lambda o: o["block_counts"]["counts"]["B1"][0].__setitem__(0, 1.5))
    assert _run(q) == 1


def test_audit_fails_on_bool_tile_count(tmp_path):
    p = _artifacts(tmp_path)
    q = _mutate(p, "scores", lambda o: o["block_counts"]["counts"]["B1"][0].__setitem__(1, True))
    assert _run(q) == 1


def test_audit_fails_on_coordinated_plan_modification(tmp_path):
    # Modify frozen config AND uncertainty plan consistently; the independent
    # versioned config reference must still catch it.
    p = _artifacts(tmp_path)
    q = _mutate(p, "frozen", lambda o: o["config"]["uncertainty"].__setitem__("n_resamples", 999))
    q = _mutate(q, "unc", lambda o: o["plan"].__setitem__("n_resamples", 999))
    assert _run(q) == 1
