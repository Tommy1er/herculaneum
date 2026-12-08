"""Run an experiment with the engine (src/herculaneum/engine.py), in two separate steps.

    python scripts/run_experiment.py freeze   --config CONFIG.json --data WINDOW.npz --out results/frozen.json
    python scripts/run_experiment.py evaluate --data WINDOW.npz --frozen results/frozen.json --out results/scores.json

Commit the frozen file BEFORE running `evaluate`, so the order is visible in git.
`evaluate` refuses to overwrite an existing score file.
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
    f = sub.add_parser("freeze")
    f.add_argument("--config", type=Path, required=True)
    f.add_argument("--data", type=Path, required=True)
    f.add_argument("--sha256", help="expected SHA-256 of the data file (from the T17 manifest)")
    f.add_argument("--out", type=Path, required=True)
    e = sub.add_parser("evaluate")
    e.add_argument("--data", type=Path, required=True)
    e.add_argument("--frozen", type=Path, required=True)
    e.add_argument("--out", type=Path, required=True)
    args = p.parse_args(argv)

    if args.cmd == "freeze":
        config = json.loads(args.config.read_text(encoding="utf-8"))
        data = engine.load_npz(args.data, args.sha256)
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
