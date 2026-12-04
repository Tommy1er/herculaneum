"""Independent counter-verification of the H001 selection-bug fix (commit 3a7d0e7).

Re-runnable by any reviewer; needs only numpy (no data file, no scipy).
From the repository root:

    python experiments/H001-ink-baseline/verify_selection_fix.py

22 checks:
  1.  integrity: sha256(frozen.json) == frozen_sha256 recorded in scores.json;
  2.  the 272+80-tile spatial split regenerates exactly from
      herculaneum.tiles.spatial_split (boundary, 32 px gap included);
  3.  frozen.json "selected" entries are identical to the corresponding
      all_candidates entries (orders 5 / 30);
  4.  every P/R/F1/F0.5 in scores.json recomputes exactly from the raw
      confusion counts, and configs match the frozen ones;
  5.  risky pairs (same family, rounded values equal or adjacent at the 6th
      decimal): B1 none, C1 exactly one (orders 11/33, gap 0.0);
  6.  interval-adversarial replay: each candidate's true full-precision F0.5
      is treated as unknown within [r - 5e-7, r + 5e-7) (r = stored rounded
      value) and BOTH the pre-fix (buggy) and post-fix selection algorithms
      are replayed over ALL consistent assignments. Zero impact is proven if
      the only electable candidate is the published one (order 5 for B1,
      order 30 for C1) under every assignment.
"""

import hashlib
import itertools
import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
EXP = Path(__file__).resolve().parent
sys.path.insert(0, str(ROOT / "src"))

from herculaneum.tiles import spatial_split  # noqa: E402

HALF = 5e-7          # max rounding offset of round(x, 6)
EPS = 1e-12          # tie tolerance used by both the old and new code
checks: list[tuple[str, bool, str]] = []


def check(name: str, ok: bool, detail: str = "") -> None:
    checks.append((name, ok, detail))
    print(f"[{'PASS' if ok else 'FAIL'}] {name}" + (f" — {detail}" if detail else ""))


frozen = json.loads((EXP / "results" / "frozen.json").read_text())
scores = json.loads((EXP / "results" / "scores.json").read_text())

# ---- 1. integrity ------------------------------------------------------------
h = hashlib.sha256((EXP / "results" / "frozen.json").read_bytes()).hexdigest()
check("1. frozen.json sha256 == frozen_sha256 in scores.json",
      h == scores["frozen_sha256"], h[:16] + "...")

# ---- 2. split reproduction ---------------------------------------------------
tune, test = spatial_split((2048, 3072), 128, test_fraction=0.25, axis=1, gap=32)
tune_r = [[t.y0, t.x0, t.y1, t.x1] for t in tune]
test_r = [[t.y0, t.x0, t.y1, t.x1] for t in test]
check("2a. tune rects reproduce (272 tiles)",
      tune_r == frozen["split"]["tune_rects_yxyx"] and len(tune_r) == 272)
check("2b. test rects reproduce (80 tiles)",
      test_r == frozen["split"]["test_rects_yxyx"] and len(test_r) == 80)
b = int(round(3072 * 0.75))
sep = min(t.x0 for t in test) - max(t.x1 for t in tune)
check("2c. tune/test separation >= boundary+gap (32 px each side)",
      max(t.x1 for t in tune) <= b - 32 and min(t.x0 for t in test) >= b + 32,
      f"boundary={b}, separation={sep} px")

# ---- 3. selected == candidate entries ---------------------------------------
cands = frozen["all_candidates_in_order"]
by_order = {c["order"]: c for c in cands}
for m, sel in frozen["selected"].items():
    src = by_order[sel["order"]]
    same = all(sel[k] == src[k] for k in ("method", "layers", "sigma", "polarity", "threshold", "tune_f05"))
    check(f"3. {m}: selected (order {sel['order']}) identical to candidate entry", same)

# ---- 4. scores recomputation -------------------------------------------------
def recompute(tp, fp, fn, tn):
    p = tp / (tp + fp) if tp + fp else 0.0
    r = tp / (tp + fn) if tp + fn else 0.0
    f1 = 2 * p * r / (p + r) if p + r else 0.0
    f05 = 1.25 * p * r / (0.25 * p + r) if 0.25 * p + r else 0.0
    return p, r, f1, f05

for name, v in scores["scores"].items():
    p, r, f1, f05 = recompute(v["tp"], v["fp"], v["fn"], v["tn"])
    ok = (abs(p - v["precision"]) < 1e-12 and abs(r - v["recall"]) < 1e-12
          and abs(f1 - v["f1"]) < 1e-12 and abs(f05 - v["f05"]) < 1e-12)
    check(f"4a. {name}: P/R/F1/F0.5 recomputed from confusion counts", ok,
          f"F0.5 {f05:.6f}")
tot = sum(scores["scores"]["B1"][k] for k in ("tp", "fp", "fn", "tn"))
check("4b. B1 confusion totals == test_pixels",
      tot == scores["test_pixels"] == 1310720)
check("4c. test_ink_pixels == tp + fn (B1)",
      scores["test_ink_pixels"] == scores["scores"]["B1"]["tp"] + scores["scores"]["B1"]["fn"] == 232600)
for m in ("B1", "C1"):
    cfg_s = {k: scores["scores"][m]["config"][k] for k in ("layers", "sigma", "polarity", "threshold")}
    cfg_f = {k: frozen["selected"][m][k] for k in ("layers", "sigma", "polarity", "threshold")}
    check(f"4d. {m}: config in scores.json == frozen.json selected", cfg_s == cfg_f)

# ---- 5. risky pairs (independent re-implementation) --------------------------
GRAN = 1e-6
risky_summary = {}
for m in sorted({c["method"] for c in cands}):
    fam = [c for c in cands if c["method"] == m]
    pairs = [(a["order"], b["order"], abs(a["tune_f05"] - b["tune_f05"]))
             for a, b in itertools.combinations(fam, 2)
             if abs(a["tune_f05"] - b["tune_f05"]) <= GRAN + 1e-15]
    risky_summary[m] = pairs
check("5a. B1 has no risky pairs", risky_summary["B1"] == [])
check("5b. C1 has exactly one risky pair: orders (11, 33), rounded gap 0.0",
      risky_summary["C1"] == [(11, 33, 0.0)])

# ---- 6. interval-adversarial replay ------------------------------------------
def replay(family, buggy: bool) -> set[int]:
    """Set of candidate orders that could be elected, over ALL assignments of
    true values x_c in [r_c - 5e-7, r_c + 5e-7).

    Key exact fact: round(x_inc, 6) == r_inc for every consistent assignment
    (r_inc is defined as round(x_inc, 6)), so the buggy comparison
    'x_c > r_inc + EPS' is against a KNOWN rounded value; only x_c is unknown.
    A swap vs incumbent i is: possible iff r_c + 5e-7 > r_i + EPS.
    The fixed algorithm compares x_c > x_i + EPS:
    possible iff r_c + 5e-7 > r_i - 5e-7 + EPS.
    The state is a conservative superset: at each step, keep incumbents against
    which the swap is impossible, and add c if a swap is possible against any
    reachable incumbent. (Mixing assignments across steps only over-approximates.)
    """
    possible: set[int] = {family[0]["order"]}
    for c in family[1:]:
        nxt: set[int] = set()
        swap_possible = False
        for i in possible:
            if buggy:
                can = c["tune_f05"] + HALF > by_order[i]["tune_f05"] + EPS
            else:
                can = c["tune_f05"] + HALF > by_order[i]["tune_f05"] - HALF + EPS
            if can:
                swap_possible = True
            else:
                nxt.add(i)
        if swap_possible:
            nxt.add(c["order"])
        possible = nxt
    return possible

published = {"B1": 5, "C1": 30}
for m in published:
    fam = [c for c in cands if c["method"] == m]  # already in candidate order
    got_buggy = replay(fam, buggy=True)
    got_fixed = replay(fam, buggy=False)
    check(f"6a. {m}: buggy algorithm elects ONLY the published order {published[m]} "
          "under every rounding-consistent assignment", got_buggy == {published[m]},
          f"possible={sorted(got_buggy)}")
    check(f"6b. {m}: fixed algorithm elects ONLY the published order {published[m]}",
          got_fixed == {published[m]}, f"possible={sorted(got_fixed)}")

# certificate numbers (weakest-link margins for the target candidate)
for m, tgt in published.items():
    fam = [c for c in cands if c["method"] == m]
    r_t = by_order[tgt]["tune_f05"]
    others_hi = max(c["tune_f05"] for c in fam if c["order"] != tgt) + HALF
    earlier_hi = max((c["tune_f05"] for c in fam if c["order"] < tgt), default=-9) + HALF
    later_hi = max((c["tune_f05"] for c in fam if c["order"] > tgt), default=-9) + HALF
    ok = (r_t - HALF > others_hi) and (r_t - HALF > earlier_hi) and (later_hi < r_t)
    check(f"6c. {m}: order {tgt} is the strict full-precision max under all assignments "
          "and cannot be displaced once elected", ok,
          f"lo(x*)={r_t - HALF:.7f}, max(other)+5e-7={others_hi:.7f}, max(later)+5e-7={later_hi:.7f}")

# ---- summary -----------------------------------------------------------------
print("\n" + "=" * 70)
fails = [n for n, ok, _ in checks if not ok]
print(f"{len(checks) - len(fails)}/{len(checks)} checks passed" + (f"; FAILURES: {fails}" if fails else " — ALL GREEN"))
sys.exit(1 if fails else 0)
