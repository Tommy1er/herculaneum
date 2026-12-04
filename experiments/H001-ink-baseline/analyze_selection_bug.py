"""Quantify the impact of the selection bug reported by Codex on PR #7 (herculaneum).

Bug (run_h001.py, freeze()): the incumbent-best comparison was
    f_new > best_stored["tune_f05"] + 1e-12
where best_stored["tune_f05"] = round(f_best, 6) while f_new is full precision.

A wrong replacement requires: r_inc <= f_new < f_inc  (r_inc = round(f_inc, 6))
=> f_inc - f_new < f_inc - r_inc <= 5e-7  (half of the 1e-6 rounding granularity)
=> round(f_new, 6) and r_inc are EQUAL or ADJACENT at the 6th decimal.

Therefore: if no pair of candidates within a method family has rounded values
equal or within 1e-6 of each other, no wrong swap could ever have fired in that
family, and the retained configuration is the true full-precision maximum.
If such a "risky pair" exists, we check whether any of its members could have
entered the incumbent chain (they can only matter if one of them was the
incumbent best when the other arrived, or beat the incumbent later).

Run: python3 analyze_selection_bug.py [path/to/frozen.json]
(defaults to results/frozen.json next to this script)
"""
import itertools
import json
import sys
from pathlib import Path

GRANULARITY = 1e-6  # 6-decimal rounding granularity


def main(path: str) -> int:
    d = json.load(open(path))
    cands = d["all_candidates_in_order"]
    selected = d["selected"]

    for m in sorted({c["method"] for c in cands}):
        fam = [c for c in cands if c["method"] == m]
        vals = [c["tune_f05"] for c in fam]
        mx = max(vals)
        argmaxes = [c["order"] for c in fam if c["tune_f05"] == mx]

        pairs = list(itertools.combinations(fam, 2))
        risky = [(a["order"], b["order"], abs(a["tune_f05"] - b["tune_f05"]))
                 for a, b in pairs if abs(a["tune_f05"] - b["tune_f05"]) <= GRANULARITY + 1e-15]
        clean = [abs(a["tune_f05"] - b["tune_f05"]) for a, b in pairs
                 if abs(a["tune_f05"] - b["tune_f05"]) > GRANULARITY + 1e-15]

        # incumbent chain replay on rounded values (valid because every
        # non-risky comparison has an unambiguous full-precision ordering)
        incumbent, chain = None, []
        for c in fam:
            r = c["tune_f05"]
            if incumbent is None or r > incumbent["tune_f05"] + 1e-12:
                gap = None if incumbent is None else r - incumbent["tune_f05"]
                chain.append((c["order"], r, gap))
                incumbent = c

        sel_order = selected[m]["order"]
        sel_rounded = selected[m]["tune_f05"]
        print(f"--- {m} ({len(fam)} candidates) ---")
        print(f"argmax(rounded) = {argmaxes} (value {mx}); selected order = {sel_order} "
              f"(rounded {sel_rounded}) -> {'MATCH' if argmaxes == [sel_order] else 'MISMATCH'}")
        print(f"risky pairs (rounded gap <= 1e-6): {risky if risky else 'none'}")
        print(f"min clean gap: {min(clean):.2e}")
        print("incumbent chain (order, rounded f05, margin vs previous):")
        for o, r, g in chain:
            print(f"  order {o:>2}  {r:.6f}  margin {'n/a' if g is None else f'{g:.2e}'}")
        sel_in_chain = chain[-1][0] == sel_order
        print(f"final incumbent = order {chain[-1][0]} -> {'MATCHES' if sel_in_chain else 'DIFFERS FROM'} selected")
        # a risky pair can only matter if one of its members ever sat in the
        # incumbent chain or beat the incumbent on arrival:
        dangerous = [(a, b) for a, b, _ in risky
                     if any(o in (a, b) for o, _, _ in chain)]
        print(f"risky pairs touching the incumbent chain: {dangerous if dangerous else 'none'}")
        print()
    return 0


if __name__ == "__main__":
    default = Path(__file__).resolve().parent / "results" / "frozen.json"
    sys.exit(main(sys.argv[1] if len(sys.argv) > 1 else str(default)))
