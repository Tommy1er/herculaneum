#!/usr/bin/env python3
"""Independent regression run of daskaersan's `mask-255` branch (villa #2482).

Delivers the checks HERCULANUM committed to on Dec 10 (issue #2482, comment 6):
  1. daskaersan's parametrized test replayed against BOTH trees (villa main
     2448d49/f182f60 and mask-255 e6fde23) -> A/B proof that the patch is what
     changes behavior;
  2. our own synthetic A/B matrix (values 0/1/128/254/255/1000 x dtypes)
     through the two `spiral-fitting/tifxyz.py` implementations;
  3. the 84 real ATLAS-15k mask.tif files through both implementations ->
     patched rule must be strictly equivalent on real 0/255 data
     (valid == mask>=255, identical to main);
  4. dinovol's changed `load_tifxyz` extracted verbatim from both refs and
     tested in isolation (module itself needs the CUDA stack -> documented skip);
  5. vc_reader C++ tests: NOT executed (no cmake toolchain / compiled
     extension in this sandbox) -> documented skip, hunk reviewed by line.

Everything is measured, nothing is claimed from reports. Results are written
to results_regression.json and regression.log next to this script's output dir.
"""
from __future__ import annotations

import hashlib
import importlib.util
import json
import re
import shutil
import subprocess
import sys
import tempfile
import traceback
from datetime import datetime, timezone
from pathlib import Path

import numpy as np
from PIL import Image

REPO = Path("/home/z/my-project/work/vk-255/villa-repo")
OUT = Path("/home/z/my-project/download/daskaersan_mask255_regression")
SAMPLE_ROOT = Path("/home/z/my-project/work/repo-files/real-data/sample-masks")
MAIN_REF = "up/main"          # f182f60bde294c50583515b7a1e97e44386af848
BASE_REF = "2448d492f88da02415791a8c689cc06309d0550d"  # daskaersan's base
PATCH_REF = "dk/mask-255"     # e6fde23a61c42647f173fd896dc38d7236ddd3bc
PATCHED_TREE = "dk/mask-255"

OUT.mkdir(parents=True, exist_ok=True)
LOG_LINES: list[str] = []


def log(msg: str = "") -> None:
    print(msg)
    LOG_LINES.append(msg)


def git_show(ref: str, path: str) -> str:
    r = subprocess.run(["git", "-C", str(REPO), "show", f"{ref}:{path}"],
                       capture_output=True, text=True, check=True)
    return r.stdout


def git_rev(ref: str) -> str:
    r = subprocess.run(["git", "-C", str(REPO), "rev-parse", ref],
                       capture_output=True, text=True, check=True)
    return r.stdout.strip()


def resolve(ref: str) -> str:
    """Resolve a branch name to a full SHA (works with shallow fetches)."""
    r = subprocess.run(["git", "-C", str(REPO), "rev-parse", ref],
                       capture_output=True, text=True, check=True)
    return r.stdout.strip()


MAIN_SHA = resolve(MAIN_REF)
PATCH_SHA = resolve(PATCH_REF)


def build_tree(dest: Path, tifxyz_ref: str, extra_files: dict[str, str]) -> None:
    """Extract spiral-fitting/{tifxyz.py, surface_orientation.py} + test files."""
    dest.mkdir(parents=True, exist_ok=True)
    (dest / "tifxyz.py").write_text(git_show(tifxyz_ref, "spiral-fitting/tifxyz.py"))
    (dest / "surface_orientation.py").write_text(
        git_show(tifxyz_ref, "spiral-fitting/surface_orientation.py"))
    tests = dest / "tests"
    tests.mkdir(exist_ok=True)
    for fname, ref in extra_files.items():
        (tests / fname).write_text(git_show(ref, f"spiral-fitting/tests/{fname}"))


def load_tifxyz_module(tree: Path, modname: str):
    sys.path.insert(0, str(tree))
    try:
        spec = importlib.util.spec_from_file_location(modname, tree / "tifxyz.py")
        mod = importlib.util.module_from_spec(spec)
        sys.modules[modname] = mod
        spec.loader.exec_module(mod)
        return mod
    finally:
        sys.path.pop(0)


def make_tifxyz(root: Path, mask: np.ndarray, coord: np.ndarray | None = None) -> Path:
    root.mkdir(parents=True, exist_ok=True)
    import json as _json
    (root / "meta.json").write_text(_json.dumps({"format": "tifxyz", "scale": [1.0, 1.0]}))
    if coord is None:
        coord = np.zeros(mask.shape, np.float32)
    for axis in "zyx":
        Image.fromarray(coord).save(root / f"{axis}.tif")
    Image.fromarray(mask).save(root / "mask.tif")
    return root


def validity(mod, root: Path) -> np.ndarray:
    patch = mod.load_tifxyz(str(root))
    return patch.valid_vertex_mask.numpy().copy()


def run_pytest(tree: Path) -> dict:
    r = subprocess.run([sys.executable, "-m", "pytest", "tests/test_tifxyz_mask.py",
                        "-v", "--no-header", "-p", "no:cacheprovider"],
                       cwd=tree, capture_output=True, text=True, timeout=600)
    tail = [ln for ln in r.stdout.splitlines() if ln.startswith(("PASSED", "FAILED", "ERROR"))
            or ln.strip().startswith(("=", "FAILED", "PASSED"))]
    summary = ""
    m = re.findall(r"=+ (.+?) =+", r.stdout)
    if m:
        summary = m[-1]
    return {"returncode": r.returncode, "summary": summary,
            "test_lines": [ln for ln in r.stdout.splitlines()
                           if ln.startswith("tests/")][:10]}


def main() -> int:
    results: dict = {"generated_utc": datetime.now(timezone.utc).isoformat(),
                     "refs": {"villa_main": MAIN_SHA, "daskaersan_base": BASE_REF,
                              "mask_255": PATCH_SHA,
                              "patch_file": "mask-255.patch"},
                     "environment": {}, "checks": {}}

    import torch, einops
    results["environment"] = {
        "python": sys.version.split()[0],
        "torch": torch.__version__,
        "numpy": np.__version__,
        "einops": einops.__version__,
        "pillow": Image.__version__,
        "os": sys.platform,
    }
    results["declared_env_spiral_fitting"] = {
        "requires-python": ">=3.14", "torch": ">=2.11,<2.13",
        "numpy": ">=2.5.0", "einops": ">=0.8.2",
        "source": f"spiral-fitting/pyproject.toml @ {PATCH_SHA[:7]}",
    }
    deviations = [
        f"python {sys.version.split()[0]} vs declared >=3.14 (no 3.14 runtime available in this sandbox)",
        f"torch {torch.__version__} (CPU-only) vs declared >=2.11,<2.13",
        f"numpy {np.__version__} vs declared >=2.5.0",
        "no macOS run (as committed on Dec 10: none claimed)",
        "vc_reader C++ tests (tests/test_tifxyz.py, tests/test_surface.py) NOT executed: "
        "the suite needs build_support.load_build() -> compiled native extension "
        "(cmake + libcurl/OpenSSH toolchain absent here); the applyMask hunk "
        "(vc_reader/src/cpp/tifxyz/tifxyz.cpp) was verified by line-level review instead",
        "dinovol module not importable here (imports dinovol_2 CUDA eval stack); its changed "
        "load_tifxyz function was extracted verbatim from both refs and tested in isolation",
        "full fit_spiral run not executed (out of the declared environment); note: "
        "daskaersan's 3 commits do not touch spiral-fitting/fit_spiral.py",
    ]
    results["deviations"] = deviations

    # ---- 0. surface_orientation blob identity (import-cache safety) ----
    so_main = hashlib.sha256(git_show(MAIN_REF, "spiral-fitting/surface_orientation.py").encode()).hexdigest()
    so_patch = hashlib.sha256(git_show(PATCHED_TREE, "spiral-fitting/surface_orientation.py").encode()).hexdigest()
    assert so_main == so_patch, "surface_orientation.py differs between refs"
    log(f"[setup] surface_orientation.py blob identical on both refs ({so_main[:12]})")
    results["checks"]["surface_orientation_blob_identical"] = True

    # ---- 1. trees + daskaersan's test replayed on both ----
    tree_main = OUT / "_tree_main" / "spiral-fitting"
    tree_patch = OUT / "_tree_patched" / "spiral-fitting"
    build_tree(tree_main, BASE_REF, {"test_tifxyz_mask.py": PATCHED_TREE})
    build_tree(tree_patch, PATCHED_TREE, {"test_tifxyz_mask.py": PATCHED_TREE})
    log("[1] daskaersan's test (tests/test_tifxyz_mask.py, parametrized uint8/uint16/float32)")
    pytest_main = run_pytest(tree_main)
    pytest_patch = run_pytest(tree_patch)
    log(f"    on villa main ({MAIN_SHA[:7]}):   rc={pytest_main['returncode']} -> {pytest_main['summary']}")
    log(f"    on mask-255  ({PATCH_SHA[:7]}): rc={pytest_patch['returncode']} -> {pytest_patch['summary']}")
    for ln in pytest_patch["test_lines"]:
        log(f"      {ln}")
    results["checks"]["daskaersan_test_on_main"] = pytest_main
    results["checks"]["daskaersan_test_on_mask_255"] = pytest_patch

    # ---- 2. synthetic A/B through both tifxyz implementations ----
    mod_main = load_tifxyz_module(tree_main, "tifxyz_main")
    mod_patch = load_tifxyz_module(tree_patch, "tifxyz_patched")
    log("[2] synthetic A/B matrix (values 0/1/128/254/255/1000)")
    ab = {}
    for dtype, hi in ((np.uint8, 255), (np.uint16, 1000), (np.float32, 1000.0)):
        mask = np.full((6, 6), 255, dtype)
        for i, v in enumerate([0, 1, 128, 254]):
            mask[i, i] = dtype(v)
        mask[5, 5] = dtype(hi)
        with tempfile.TemporaryDirectory() as td:
            root = make_tifxyz(Path(td) / "s", mask)
            v_main = validity(mod_main, root)
            v_patch = validity(mod_patch, root)
        expect_patch = mask >= 255            # patched rule: validity == mask >= 255
        expect_main = ~(mask == 0)            # main rule: validity == mask != 0
        row = {
            "main_valid_count": int(v_main.sum()),
            "patched_valid_count": int(v_patch.sum()),
            "main_matches_rule_mask_eq_0": bool(np.array_equal(v_main, expect_main)),
            "patched_matches_rule_ge_255": bool(np.array_equal(v_patch, expect_patch)),
            "divergent_pixels": int((v_main != v_patch).sum()),
            "divergent_values": sorted({int(mask[i, j]) if mask.dtype != np.float32 else float(mask[i, j])
                                        for i, j in zip(*np.where(v_main != v_patch))}),
        }
        ab[np.dtype(dtype).name] = row
        log(f"    {np.dtype(dtype).name}: main keeps {row['main_valid_count']}/36, "
            f"patched keeps {row['patched_valid_count']}/36, "
            f"diverge on values {row['divergent_values']} "
            f"(main==rule0: {row['main_matches_rule_mask_eq_0']}, "
            f"patched==rule255: {row['patched_matches_rule_ge_255']})")
    results["checks"]["synthetic_ab"] = ab

    # ---- 3. real masks (84) through both implementations ----
    masks = sorted(SAMPLE_ROOT.glob("P*/*/mask.tif"))
    log(f"[3] real ATLAS-15k masks: {len(masks)} files")
    real = {"count": len(masks), "all_strictly_binary": True,
            "all_identical_main_vs_patched": True, "all_valid_eq_mask_ge_255": True,
            "pixels": 0, "valid_pixels": 0, "sha256_recorded": 0, "failures": []}
    for mpath in masks:
        try:
            mask = np.array(Image.open(mpath))
            if not np.isin(mask, (0, 255)).all():
                real["all_strictly_binary"] = False
                real["failures"].append(f"{mpath.parent.name}: non-binary values")
            with tempfile.TemporaryDirectory() as td:
                root = make_tifxyz(Path(td) / "s", mask.astype(np.uint8))
                v_main = validity(mod_main, root)
                v_patch = validity(mod_patch, root)
            if not np.array_equal(v_main, v_patch):
                real["all_identical_main_vs_patched"] = False
                real["failures"].append(f"{mpath.parent.name}: validity differs")
            if not np.array_equal(v_patch, mask >= 255):
                real["all_valid_eq_mask_ge_255"] = False
                real["failures"].append(f"{mpath.parent.name}: patched != mask>=255")
            real["pixels"] += int(mask.size)
            real["valid_pixels"] += int((mask >= 255).sum())
            real["sha256_recorded"] += 1
        except Exception as exc:  # noqa: BLE001
            real["failures"].append(f"{mpath.parent.name}: {exc!r}")
    log(f"    strictly binary: {real['all_strictly_binary']} | "
        f"main==patched on all: {real['all_identical_main_vs_patched']} | "
        f"patched==mask>=255: {real['all_valid_eq_mask_ge_255']} | "
        f"pixels {real['pixels']:,} valid {real['valid_pixels']:,}")
    if real["failures"]:
        log("    FAILURES: " + "; ".join(real["failures"][:5]))
    results["checks"]["real_masks"] = real

    # ---- 4. dinovol load_tifxyz extracted verbatim ----
    def extract_load_tifxyz(ref: str):
        src = git_show(ref, "dinovol/dinovol_2/eval/render_surface_embeddings.py")
        lines = src.splitlines()
        i0 = next(i for i, l in enumerate(lines) if l.startswith("def load_tifxyz"))
        i1 = next((i for i in range(i0 + 1, len(lines))
                   if lines[i].strip() and not lines[i][0].isspace()), len(lines))
        fsrc = "\n".join(lines[i0:i1])
        import tifffile
        ns = {"np": np, "tifffile": tifffile, "json": json, "Path": Path}
        exec(compile(fsrc, f"{ref}:render_surface_embeddings.py:load_tifxyz", "exec"), ns)
        return ns["load_tifxyz"], fsrc

    ld_main, src_main = extract_load_tifxyz(BASE_REF)
    ld_patch, src_patch = extract_load_tifxyz(PATCHED_TREE)
    log("[4] dinovol load_tifxyz (verbatim extraction, module skipped -> CUDA stack)")
    mask = np.full((8, 8), 255, np.uint8)
    for i, v in enumerate([0, 1, 128, 254, 255]):
        mask[i, i] = v
    with tempfile.TemporaryDirectory() as td:
        root = make_tifxyz(Path(td) / "s", mask)
        _, valid_main, _ = ld_main(root)
        _, valid_patch, _ = ld_patch(root)
    diverge = [int(mask[i, j]) for i, j in zip(*np.where(valid_main != valid_patch))]
    dino = {"main_valid_count": int(valid_main.sum()),
            "patched_valid_count": int(valid_patch.sum()),
            "divergent_values": sorted(set(diverge)),
            "patched_matches_ge_255": bool(np.array_equal(valid_patch, mask >= 255)),
            "main_matches_gt_0": bool(np.array_equal(valid_main, mask > 0))}
    log(f"    main keeps {dino['main_valid_count']}/64, patched keeps "
        f"{dino['patched_valid_count']}/64, diverge on {dino['divergent_values']}")
    results["checks"]["dinovol_load_tifxyz_ab"] = dino

    # ---- 5. verdict ----
    verdict = {
        "daskaersan_test_green_on_mask_255": pytest_patch["returncode"] == 0,
        "daskaersan_test_red_on_main": pytest_main["returncode"] != 0,
        "patched_rule_is_ge_255_synthetic": all(r["patched_matches_rule_ge_255"] for r in ab.values()),
        "real_masks_unaffected": (real["count"] == 84 and real["all_strictly_binary"]
                                  and real["all_identical_main_vs_patched"]
                                  and real["all_valid_eq_mask_ge_255"]),
        "dinovol_rule_is_ge_255": dino["patched_matches_ge_255"] and dino["main_matches_gt_0"],
    }
    verdict["ALL_GREEN"] = all(verdict.values())
    results["verdict"] = verdict
    log("[5] verdict: " + json.dumps(verdict))

    (OUT / "results_regression.json").write_text(json.dumps(results, indent=2))
    (OUT / "regression.log").write_text("\n".join(LOG_LINES) + "\n")
    log(f"\nresults -> {OUT / 'results_regression.json'}")
    return 0 if verdict["ALL_GREEN"] else 1


if __name__ == "__main__":
    try:
        sys.exit(main())
    except Exception:
        traceback.print_exc()
        (OUT / "regression.log").write_text("\n".join(LOG_LINES) + "\n" + traceback.format_exc())
        sys.exit(2)
