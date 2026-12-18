"""Recompute the declared training provenance of M3 (timesformer_GP_scroll1).

Reads the archived Grand Prize training script and its download script from a
local ScrollPrize/villa checkout (``deprecated/ink-detection``) and reports:

- the segment ids passed to training (default of ``get_train_valid_dataset``)
  and the validation fold(s) (module-level ``fragments``);
- the scroll each id is downloaded from, per ``download.sh``;
- whether the training script loads any pretrained or earlier weights;
- the checkpoint rule (monitored metric, ``save_top_k``, ``max_epochs``);
- SHA-256 of every file read.

Static reading only: nothing is downloaded, executed or imported from villa.

Usage::

    python experiments/H003-cycle2/m3_provenance.py --villa /path/to/villa \
        --out experiments/H003-cycle2/results/m3_training_provenance.json
"""
from __future__ import annotations

import argparse
import ast
import hashlib
import json
import re
import subprocess
from pathlib import Path

INK_DIR = Path("deprecated") / "ink-detection"
TRAIN_SCRIPT = INK_DIR / "train_timesformer_og.py"
DOWNLOAD_SCRIPT = INK_DIR / "download.sh"

_SCROLL_PATH = re.compile(r"full-scrolls/(Scroll\d+)/[^/\s]+/paths/([0-9A-Za-z_]+?)(?:_superseded)?/")
_UPLOAD_PATH = re.compile(r"stephen-parsons-uploads/(recto|verso)/(Scroll\d+)_")
_WEIGHT_LOAD = re.compile(r"load_state_dict|load_from_checkpoint|torch\.load|from_pretrained|resume_from_checkpoint|ckpt_path")


class ProvenanceError(ValueError):
    pass


def _str_list(node: ast.AST, what: str) -> list[str]:
    if not isinstance(node, ast.List) or not all(
        isinstance(e, ast.Constant) and isinstance(e.value, str) for e in node.elts
    ):
        raise ProvenanceError(f"{what} is not a literal list of strings")
    return [e.value for e in node.elts]


def parse_training_script(text: str) -> dict:
    """Return train ids, validation folds and checkpoint rule from the GP script."""
    tree = ast.parse(text)
    train = valid = None
    for node in ast.walk(tree):
        if isinstance(node, ast.FunctionDef) and node.name == "get_train_valid_dataset":
            args = node.args
            names = [a.arg for a in args.args]
            if "fragment_ids" not in names:
                raise ProvenanceError("get_train_valid_dataset has no fragment_ids argument")
            offset = len(names) - len(args.defaults)
            idx = names.index("fragment_ids") - offset
            if idx < 0:
                raise ProvenanceError("fragment_ids has no default")
            train = _str_list(args.defaults[idx], "fragment_ids default")
        if isinstance(node, ast.Assign) and any(
            isinstance(t, ast.Name) and t.id == "fragments" for t in node.targets
        ):
            if valid is not None:
                raise ProvenanceError("fragments is assigned more than once")
            valid = _str_list(node.value, "fragments")
    if train is None:
        raise ProvenanceError("get_train_valid_dataset not found")
    if valid is None:
        raise ProvenanceError("module-level fragments (validation folds) not found")

    rule: dict = {}
    for node in ast.walk(tree):
        if isinstance(node, ast.Call):
            fn = node.func
            name = fn.attr if isinstance(fn, ast.Attribute) else getattr(fn, "id", None)
            for kw in node.keywords:
                if name == "ModelCheckpoint" and kw.arg in ("monitor", "mode") and isinstance(kw.value, ast.Constant):
                    rule[kw.arg] = kw.value.value
                if name == "ModelCheckpoint" and kw.arg == "save_top_k":
                    rule["save_top_k"] = ast.unparse(kw.value)
                if name == "Trainer" and kw.arg == "max_epochs" and isinstance(kw.value, ast.Constant):
                    rule["max_epochs"] = kw.value.value
    loads = sorted({m.group(0) for m in _WEIGHT_LOAD.finditer(text)})
    return {
        "train_ids": train,
        "validation_folds": valid,
        "validation_also_listed_in_train": sorted(set(valid) & set(train)),
        "checkpoint_rule": rule,
        "weight_loading_calls": loads,
    }


def parse_download_script(text: str) -> dict[str, str]:
    """Map each downloaded segment id to its scroll folder (e.g. ``Scroll1``)."""
    out: dict[str, str] = {}

    def put(seg: str, scroll: str) -> None:
        if out.get(seg, scroll) != scroll:
            raise ProvenanceError(f"segment {seg} downloaded from two scrolls: {out[seg]} and {scroll}")
        out[seg] = scroll

    for m in _SCROLL_PATH.finditer(text):
        put(m.group(2), m.group(1))
    for m in _UPLOAD_PATH.finditer(text):
        put(m.group(1), m.group(2))
    return out


def _sha256(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


def provenance(villa: Path) -> dict:
    train_path = villa / TRAIN_SCRIPT
    dl_path = villa / DOWNLOAD_SCRIPT
    parsed = parse_training_script(train_path.read_text(encoding="utf-8"))
    scrolls = parse_download_script(dl_path.read_text(encoding="utf-8"))
    used = parsed["train_ids"] + [v for v in parsed["validation_folds"] if v not in parsed["train_ids"]]
    per_id = {seg: scrolls.get(seg) for seg in used}
    missing = sorted(seg for seg, s in per_id.items() if s is None)
    try:
        commit = subprocess.run(
            ["git", "-C", str(villa), "rev-parse", "HEAD"], capture_output=True, text=True, check=True
        ).stdout.strip()
    except (OSError, subprocess.CalledProcessError):
        commit = None
    return {
        "villa_commit": commit,
        "files": {TRAIN_SCRIPT.as_posix(): _sha256(train_path), DOWNLOAD_SCRIPT.as_posix(): _sha256(dl_path)},
        **parsed,
        "scroll_per_id": per_id,
        "ids_without_download_source": missing,
        "scrolls_used": sorted({s for s in per_id.values() if s is not None}),
    }


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("--villa", type=Path, required=True, help="local ScrollPrize/villa checkout")
    ap.add_argument("--out", type=Path, help="write the JSON report here (default: stdout)")
    a = ap.parse_args(argv)
    report = provenance(a.villa)
    text = json.dumps(report, indent=2, ensure_ascii=False) + "\n"
    if a.out:
        a.out.parent.mkdir(parents=True, exist_ok=True)
        a.out.write_text(text, encoding="utf-8")
    else:
        print(text, end="")
    return 0 if not report["ids_without_download_source"] else 1


if __name__ == "__main__":
    raise SystemExit(main())
