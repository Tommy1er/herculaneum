"""Run a multi-region experiment (src/herculaneum/multiregion.py, T20).

    python scripts/run_multiregion.py check       --config CONFIG.json --data-dir DIR
    python scripts/run_multiregion.py freeze      --config CONFIG.json --data-dir DIR --out results/frozen.json
    python scripts/run_multiregion.py evaluate    --frozen results/frozen.json --data-dir DIR --out results/scores.json
    python scripts/run_multiregion.py uncertainty --frozen results/frozen.json --scores results/scores.json --out results/uncertainty.json

With external F1 maps in the grid (T29), add ``--maps-dir DIR``: `check` and
`freeze` open only the tuning map files, `evaluate` the full map files.

Every region's ``data_file`` is read from ``--data-dir`` and its SHA-256 is
checked against the config. `check` reads no test label. When regions declare tuning-only archives
(``tune_data_file``), `check` and `freeze` load them and `evaluate` loads the
full archives and checks them against the tuning ones. Commit the frozen
file BEFORE `evaluate`; `evaluate` scores all regions in one pass and refuses
to overwrite its output; `uncertainty` only runs what was frozen.

A freeze whose config says ``"go_lock": "required"`` is refused by `evaluate`
here: it is scored only by ``scripts/go_lock.py evaluate`` (docs/T32-verrou-GO.md).
"""

from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))
from herculaneum import multiregion as mr  # noqa: E402


def main(argv=None) -> int:
    p = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    sub = p.add_subparsers(dest="cmd", required=True)
    for name in ("check", "freeze"):
        s = sub.add_parser(name)
        s.add_argument("--config", type=Path, required=True)
        s.add_argument("--data-dir", type=Path, required=True)
        s.add_argument("--maps-dir", type=Path, default=None, help="external F1 maps (tuning files)")
        if name == "freeze":
            s.add_argument("--out", type=Path, required=True)
    e = sub.add_parser("evaluate")
    e.add_argument("--frozen", type=Path, required=True)
    e.add_argument("--data-dir", type=Path, required=True)
    e.add_argument("--out", type=Path, required=True)
    e.add_argument("--maps-dir", type=Path, default=None, help="external F1 maps (full files)")
    u = sub.add_parser("uncertainty")
    u.add_argument("--frozen", type=Path, required=True)
    u.add_argument("--scores", type=Path, required=True)
    u.add_argument("--out", type=Path, required=True)
    args = p.parse_args(argv)

    if args.cmd in ("check", "freeze"):
        config = json.loads(args.config.read_text(encoding="utf-8"))
        archive = "tune" if mr._uses_tune_archives(config) else "full"
        regions = mr.load_regions(config, args.data_dir, archive)
        maps = mr.load_external_maps(config, regions, args.maps_dir, "tune") if args.maps_dir else None
        report = mr.check(regions, config, maps)
        if args.cmd == "check":
            print(json.dumps(report, indent=2))
            return 0
        for w in report["warnings"] + report["geometry_notes"]:
            print(f"warning: {w}")
        if args.out.exists():
            raise SystemExit(f"{args.out} already exists: one freeze per experiment")
        frozen = mr.freeze(regions, config, maps)
        args.out.parent.mkdir(parents=True, exist_ok=True)
        args.out.write_text(json.dumps(frozen, indent=2), encoding="utf-8")
        for m, c in frozen["selected"].items():
            print(f"{m:<18} layers={c['layers']} params={c['params']} "
                  f"threshold={c['threshold']:.6g} tune F0.5 ({frozen['weighting']})={c['tune_f05']:.4f}")
        print(f"frozen selection written to {args.out}; commit it before `evaluate`.")
        return 0

    frozen = json.loads(args.frozen.read_text(encoding="utf-8"))
    if args.cmd == "uncertainty":
        scores = json.loads(args.scores.read_text(encoding="utf-8"))
        result = mr.uncertainty(frozen, scores, args.out)
        for a in result["analyses"]:
            lo, hi = a["percentile_95"]
            print(f"{a['role']:<9} {a['candidate']} - {a['reference']} (k={a['block_tiles']}, "
                  f"{a['n_blocks_total']} blocks): dF0.5 = {a['delta_f05']:+.4f}  95% [{lo:+.4f}, {hi:+.4f}]  "
                  f"{a['reading']}")
        return 0

    config = frozen["config"]
    regions = mr.load_regions(config, args.data_dir)
    maps = mr.load_external_maps(config, regions, args.maps_dir, "full") if args.maps_dir else None
    tune_regions = mr.load_regions(config, args.data_dir, "tune") if mr._uses_tune_archives(config) else None
    result = mr.evaluate(regions, frozen, args.out, maps=maps, tune_regions=tune_regions)
    print(f"test pixels {result['test_pixels']}, prevalence {result['test_prevalence']:.4f}, "
          f"weighting {result['weighting']}")
    print(f"{'method':<18}{'pooled F0.5':>12}{'aggregate':>11}")
    for m, row in result["pooled"].items():
        print(f"{m:<18}{row['f05']:>12.4f}{result['aggregate_f05'][m]:>11.4f}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
