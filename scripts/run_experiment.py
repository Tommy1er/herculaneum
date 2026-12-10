"""Run an experiment with the engine (src/herculaneum/engine.py).

    python scripts/run_experiment.py check       --config CONFIG.json --data WINDOW.npz --sha256 SHA
    python scripts/run_experiment.py freeze      --config CONFIG.json --data WINDOW.npz --sha256 SHA --out results/frozen.json
    python scripts/run_experiment.py evaluate    --data WINDOW.npz --frozen results/frozen.json --out results/scores.json
    python scripts/run_experiment.py uncertainty --frozen results/frozen.json --scores results/scores.json --out results/uncertainty.json

`check` reads no test label. Commit the frozen file BEFORE running `evaluate`,
so the order is visible in git. `evaluate` and `uncertainty` refuse to
overwrite an existing file; `uncertainty` only runs what the frozen config
pre-registered.
"""

from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))
from herculaneum import engine  # noqa: E402


def main(argv=None) -> int:
    p = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    sub = p.add_subparsers(dest="cmd", required=True)
    c = sub.add_parser("check")
    c.add_argument("--config", type=Path, required=True)
    c.add_argument("--data", type=Path, required=True)
    c.add_argument("--sha256", help="expected SHA-256 of the data file (from the T17 manifest)")
    f = sub.add_parser("freeze")
    f.add_argument("--config", type=Path, required=True)
    f.add_argument("--data", type=Path, required=True)
    f.add_argument("--sha256", help="expected SHA-256 of the data file (from the T17 manifest)")
    f.add_argument("--out", type=Path, required=True)
    e = sub.add_parser("evaluate")
    e.add_argument("--data", type=Path, required=True)
    e.add_argument("--frozen", type=Path, required=True)
    e.add_argument("--out", type=Path, required=True)
    u = sub.add_parser("uncertainty")
    u.add_argument("--frozen", type=Path, required=True)
    u.add_argument("--scores", type=Path, required=True)
    u.add_argument("--out", type=Path, required=True)
    args = p.parse_args(argv)

    if args.cmd == "check":
        config = json.loads(args.config.read_text(encoding="utf-8"))
        report = engine.check_window(engine.load_npz(args.data, args.sha256), config)
        print(json.dumps(report, indent=2))
        return 0

    if args.cmd == "uncertainty":
        frozen = json.loads(args.frozen.read_text(encoding="utf-8"))
        scores = json.loads(args.scores.read_text(encoding="utf-8"))
        result = engine.uncertainty(frozen, scores, args.out)
        for a in result["analyses"]:
            name = f"{a['role']:<9} {a['candidate']} - {a['reference']} (k={a['block_tiles']}, {a['n_blocks']} blocks)"
            if "skipped" in a:
                print(f"{name}: skipped, {a['skipped']}")
            else:
                lo, hi = a["percentile_95"]
                print(f"{name}: dF0.5 = {a['delta_f05']:+.4f}  95% [{lo:+.4f}, {hi:+.4f}]  {a['reading']}")
        return 0

    if args.cmd == "freeze":
        config = json.loads(args.config.read_text(encoding="utf-8"))
        data = engine.load_npz(args.data, args.sha256)
        for w in engine.check_window(data, config)["warnings"]:
            print(f"warning: {w}")
        frozen = engine.freeze(data, config)
        args.out.parent.mkdir(parents=True, exist_ok=True)
        args.out.write_text(json.dumps(frozen, indent=2), encoding="utf-8")
        for m, c in frozen["selected"].items():
            print(f"{m:<16} layers={c['layers']} params={c['params']} "
                  f"threshold={c['threshold']:.6g} tune F0.5={c['tune_f05']:.4f}")
        print(f"frozen selection written to {args.out}; commit it before `evaluate`.")
        return 0

    frozen = json.loads(args.frozen.read_text(encoding="utf-8"))
    data = engine.load_npz(args.data, frozen["data_sha256"])
    result = engine.evaluate(data, frozen, args.out)
    print(f"test pixels {result['test_pixels']}, prevalence {result['test_prevalence']:.4f}")
    print(f"{'method':<16}{'tp':>9}{'fp':>9}{'fn':>9}{'P':>8}{'R':>8}{'F1':>8}{'F0.5':>8}{'AP':>8}")
    for k, v in result["scores"].items():
        ap = f"{v['ap']:.4f}" if v.get("ap") is not None else "-"
        print(f"{k:<16}{v['tp']:>9}{v['fp']:>9}{v['fn']:>9}{v['precision']:>8.4f}"
              f"{v['recall']:>8.4f}{v['f1']:>8.4f}{v['f05']:>8.4f}{ap:>8}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
