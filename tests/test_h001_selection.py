"""Regression tests for the H001 candidate selection (Codex finding on PR #7).

The pre-fix freeze() compared the full-precision F0.5 of the current candidate
against the ROUNDED tune_f05 of the incumbent best. When rounding worked
against the incumbent, a later, strictly worse candidate could replace it.
select_best_per_method must compare full-precision values only.
"""

import importlib.util
import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
SCRIPT = ROOT / "experiments" / "H001-ink-baseline" / "run_h001.py"

spec = importlib.util.spec_from_file_location("run_h001", SCRIPT)
run_h001 = importlib.util.module_from_spec(spec)
sys.modules["run_h001"] = run_h001
spec.loader.exec_module(run_h001)


def test_selection_keeps_true_best_despite_rounding():
    # Candidate A: f = 0.25820149 rounds DOWN to 0.258201 (its stored tune_f05).
    # Candidate B: f = 0.25820120 is strictly worse than A but LARGER than the
    # rounded incumbent value 0.258201 (+ 1e-12) — the pre-fix failure mode:
    # the old code swapped A for B. Full-precision comparison must keep A.
    a = {"order": 0, "method": "B1", "threshold": -1.0, "tune_f05": round(0.25820149, 6)}
    b = {"order": 1, "method": "B1", "threshold": -2.0, "tune_f05": round(0.25820120, 6)}
    best = run_h001.select_best_per_method([("B1", a, 0.25820149), ("B1", b, 0.25820120)])
    assert best["B1"] is a


def test_selection_first_wins_exact_ties():
    a = {"order": 0, "method": "C1", "threshold": 1.0, "tune_f05": 0.255471}
    b = {"order": 1, "method": "C1", "threshold": 2.0, "tune_f05": 0.255471}
    best = run_h001.select_best_per_method([("C1", a, 0.2554710), ("C1", b, 0.2554710)])
    assert best["C1"] is a


def test_selection_methods_are_independent():
    a1 = {"order": 0, "method": "B1", "threshold": 1.0, "tune_f05": 0.25}
    b1 = {"order": 1, "method": "B1", "threshold": 2.0, "tune_f05": 0.26}
    a2 = {"order": 2, "method": "C1", "threshold": 3.0, "tune_f05": 0.90}
    b2 = {"order": 3, "method": "C1", "threshold": 4.0, "tune_f05": 0.20}
    best = run_h001.select_best_per_method([("B1", a1, 0.25), ("B1", b1, 0.26),
                                            ("C1", a2, 0.90), ("C1", b2, 0.20)])
    assert best["B1"] is b1 and best["C1"] is a2


def test_replayed_published_selection_is_the_rounded_argmax():
    """Incidence analysis: replaying the selection on the published frozen.json
    (rounded values) still elects orders 5 (B1) and 30 (C1) — the retained
    configurations were not affected by the pre-fix bug."""
    frozen = json.loads((ROOT / "experiments" / "H001-ink-baseline" / "results" / "frozen.json").read_text())
    scored = [(c["method"], c, c["tune_f05"]) for c in frozen["all_candidates_in_order"]]
    best = run_h001.select_best_per_method(scored)
    assert set(best) == set(frozen["selected"])
    for m, c in best.items():
        assert c["order"] == frozen["selected"][m]["order"]
        assert c["tune_f05"] == max(x["tune_f05"] for x in frozen["all_candidates_in_order"]
                                    if x["method"] == m)
