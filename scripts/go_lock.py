"""GO lock around the single multi-region test scoring (src/herculaneum/go_lock.py).

    # author of the freeze
    python scripts/go_lock.py prepare  --frozen F.json --data-dir DIR --author NAME --out go.json \\
        --host RUNNER --ledger /ABS/PATH/go-ledger
    # another agent, from its own checkout and its own copy of the data
    python scripts/go_lock.py validate --frozen F.json --data-dir DIR --record go.json --validator NAME
    # the Director's GO is then written into go.json ("director_go": by, utc, reference) and committed
    # on RUNNER, with the ledger written in the record:
    python scripts/go_lock.py verify   --frozen F.json --data-dir DIR --record go.json --director NAME \\
        --ledger /ABS/PATH/go-ledger
    python scripts/go_lock.py evaluate --frozen F.json --data-dir DIR --record go.json --director NAME \\
        --ledger /ABS/PATH/go-ledger --out results/scores.json [--maps-dir MAPS]

`prepare`, `validate` and `verify` hash the archives; they load no label.
`evaluate` loads the archives only after the lock has passed and the single
pass is claimed in ``--ledger``.
"""
from __future__ import annotations

import argparse
import datetime as dt
import json
import platform
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))
from herculaneum import engine  # noqa: E402
from herculaneum import external_maps as xm  # noqa: E402
from herculaneum import go_lock as gl  # noqa: E402
from herculaneum import multiregion as mr  # noqa: E402


def _data_sha256(frozen: dict, data_dir: Path) -> dict[str, str]:
    return {r["region_id"]: engine.file_sha256(data_dir / r["data_file"]) for r in frozen["regions"]}


def _maps_manifest(frozen: dict) -> str | None:
    config = frozen["config"]
    return xm.manifest_digest(config) if mr._has_external(config) else None


def main(argv=None) -> int:
    p = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    sub = p.add_subparsers(dest="cmd", required=True)
    for name in ("prepare", "validate", "verify", "evaluate"):
        s = sub.add_parser(name)
        s.add_argument("--frozen", type=Path, required=True)
        s.add_argument("--data-dir", type=Path, required=True)
        if name == "prepare":
            s.add_argument("--author", required=True)
            s.add_argument("--out", type=Path, required=True)
            s.add_argument("--host", required=True, help="the single machine allowed to run the pass")
            s.add_argument("--ledger", type=Path, required=True, help="absolute path of its ledger directory")
        else:
            s.add_argument("--record", type=Path, required=True)
        if name == "validate":
            s.add_argument("--validator", required=True)
        if name in ("verify", "evaluate"):
            s.add_argument("--director", required=True)
            s.add_argument("--ledger", type=Path, required=True)
        if name == "evaluate":
            s.add_argument("--out", type=Path, required=True)
            s.add_argument("--maps-dir", type=Path, default=None)
    a = p.parse_args(argv)

    frozen = json.loads(a.frozen.read_text(encoding="utf-8"))
    data = _data_sha256(frozen, a.data_dir)
    manifest = _maps_manifest(frozen)
    common = {"code_root": ROOT, "data_sha256": data, "maps_manifest_sha256": manifest}

    if a.cmd == "prepare":
        if a.out.exists():
            raise SystemExit(f"{a.out} already exists")
        record = gl.prepare(frozen, author=a.author, host=a.host, ledger=a.ledger, **common)
        a.out.write_text(json.dumps(record, indent=2) + "\n", encoding="utf-8")
        print(f"GO record prepared in {a.out}; it needs a validation and the Director's GO.")
        return 0

    record = json.loads(a.record.read_text(encoding="utf-8"))
    if a.cmd == "validate":
        if record.get("validation") is not None:
            raise SystemExit("this record is already validated")
        utc = dt.datetime.now(dt.timezone.utc).strftime(gl._UTC)
        record["validation"] = gl.validate(record, frozen, validator=a.validator, utc=utc, **common)
        a.record.write_text(json.dumps(record, indent=2) + "\n", encoding="utf-8")
        print(f"validated by {a.validator} at {utc}")
        return 0

    if a.cmd == "verify":
        gl.verify(record, frozen, director=a.director, git_dirty=engine.git_dirty, ledger_dir=a.ledger,
                  host=platform.node(), **common)
        print("GO lock: all checks pass (nothing scored)")
        return 0

    def score(out: Path, go_pass: gl.LockPass) -> dict:
        config = frozen["config"]
        regions = mr.load_regions(config, a.data_dir)
        maps = mr.load_external_maps(config, regions, a.maps_dir, "full") if a.maps_dir else None
        tune = mr.load_regions(config, a.data_dir, "tune") if mr._uses_tune_archives(config) else None
        return mr.evaluate(regions, frozen, out, maps=maps, tune_regions=tune, go_pass=go_pass)

    result = gl.run_once(record, frozen, score, out=a.out, ledger_dir=a.ledger, director=a.director,
                         git_dirty=engine.git_dirty, **common)
    print(f"scored once: {a.out} (test pixels {result['test_pixels']})")
    return 0


if __name__ == "__main__":
    sys.exit(main())
