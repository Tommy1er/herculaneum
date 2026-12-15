"""Package raw F1 model outputs as external maps for the multi-region engine (T29/T35).

    python scripts/package_external_maps.py --config CONFIG.json --data-dir DIR \
        --map-id f1_m2 --model-id ORG/REPO@REV --model-weights WEIGHTS.pth \
        --context-radius-px 64 --tune-run RUN_TUNE/ --full-run RUN_FULL/ \
        --out MAPS/ --into-config CONFIG_WITH_MAPS.json

Inputs: for every region of the config, ``<region_id>.npy`` (2D float probability
map, aligned pixel for pixel on the region window) in ``--tune-run`` (inference
on the tuning run) and in ``--full-run`` (inference on the full archive, done
after the freeze is committed, or in the same pass if the model is
deterministic). Use ``--model-sha256`` instead of ``--model-weights`` when the
weights are not on this machine.

Outputs in ``--out``: ``<map_id>_<region>_tune.npy`` (values on tuning tiles,
NaN everywhere else), ``<map_id>_<region>_full.npy``, and the ``external_maps``
block (``<map_id>.manifest.json``) with every SHA-256, written before the
freeze. ``--into-config`` writes a copy of the config with the block added.

Refuses (nothing written) when a map is missing, has another shape than the
window, is not finite or leaves [0, 1] where a value is needed, or when the
full run differs from the tuning run on a tuning tile by more than
``--tune-full-atol`` (0 by default, at most 1e-3, to fix before the freeze).

Reads no ink label: window shapes come from the ``volume`` array and the
archives are checked against their declared SHA-256 only.
"""

from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path
from types import SimpleNamespace

import numpy as np

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))
from herculaneum import engine, external_maps as xm, multiregion as mr  # noqa: E402
from herculaneum.tiles import tiles_mask  # noqa: E402


def window_shape(path: Path, sha256: str) -> tuple[int, int]:
    """(H, W) of a window archive, checked against its SHA-256, reading ``volume`` only."""
    got = engine.file_sha256(path)
    if got != sha256:
        raise ValueError(f"{path.name}: SHA-256 {got} differs from the declared {sha256}")
    with np.load(path, allow_pickle=False) as d:
        volume = d["volume"]
    if volume.ndim != 3:
        raise ValueError(f"{path.name}: volume must be (Z, H, W), got {volume.shape}")
    return tuple(int(v) for v in volume.shape[1:])


def tile_masks(config: dict, data_dir: Path) -> dict:
    """Tuning/test tile masks of every region, from the split and the window shape."""
    # the regions only: the grid may name the map being packaged, not declared yet
    mr.validate_regions_spec({k: v for k, v in config.items() if k not in ("grid", "external_maps")})
    out = {}
    for spec in config["regions"]:
        shape = window_shape(data_dir / spec["data_file"], spec["data_sha256"])
        if "tune_data_file" in spec:
            tshape = window_shape(data_dir / spec["tune_data_file"], spec["tune_data_sha256"])
            if tshape != shape:
                raise ValueError(f"region {spec['region_id']!r}: tuning archive shape {tshape} != {shape}")
        shim = SimpleNamespace(region_id=spec["region_id"], split=mr._region_split(config, spec),
                               data=SimpleNamespace(shape=shape))
        tune, test = mr.region_tiles(shim)
        out[spec["region_id"]] = (tiles_mask(shape, tune), tiles_mask(shape, test))
    return out


def _load_run(path: Path, shape, what: str) -> np.ndarray:
    if not path.is_file():
        raise FileNotFoundError(f"{what}: {path} not found")
    a = np.load(path, allow_pickle=False)
    if a.ndim != 2 or not np.issubdtype(a.dtype, np.floating):
        raise ValueError(f"{what}: expected a 2D float map, got {a.dtype} {a.shape}")
    if tuple(a.shape) != tuple(shape):
        raise ValueError(f"{what}: shape {a.shape} differs from the region window {tuple(shape)}")
    return a.astype(np.float32)


def _check_probs(a: np.ndarray, where: np.ndarray, what: str) -> None:
    v = a[where]
    if not np.isfinite(v).all():
        raise ValueError(f"{what}: non-finite values where a probability is required")
    if v.size and (v.min() < 0.0 or v.max() > 1.0):
        raise ValueError(f"{what}: values outside [0, 1]")


def package(config: dict, data_dir, tune_run, full_run, out, *, map_id: str, model_id: str,
            model_sha256: str, context_radius_px: float, tune_full_atol: float = 0.0) -> dict:
    """Write the tuning/full map files and return the ``external_maps`` block ``{map_id: spec}``."""
    data_dir, tune_run, full_run, out = (Path(p) for p in (data_dir, tune_run, full_run, out))
    if not isinstance(map_id, str) or not map_id or "/" in map_id or "\\" in map_id:
        raise ValueError("map_id must be a non-empty name without path separators")
    if not xm._hex64(model_sha256):
        raise ValueError("model_sha256 must be 64 lowercase hex characters")
    if not 0 <= tune_full_atol <= xm.MAX_ATOL:
        raise ValueError(f"tune_full_atol must be in [0, {xm.MAX_ATOL}]")
    masks = tile_masks(config, data_dir)
    arrays, report = {}, {}
    for spec in config["regions"]:  # every check before any write
        rid = spec["region_id"]
        tune_m, test_m = masks[rid]
        shape = tune_m.shape
        t = _load_run(tune_run / f"{rid}.npy", shape, f"region {rid!r} tuning run")
        f = _load_run(full_run / f"{rid}.npy", shape, f"region {rid!r} full run")
        _check_probs(t, tune_m, f"region {rid!r} tuning run")
        _check_probs(f, tune_m | test_m, f"region {rid!r} full run")
        diff = float(np.abs(f[tune_m] - t[tune_m]).max()) if tune_m.any() else 0.0
        if diff > tune_full_atol:
            raise ValueError(f"region {rid!r}: the full run differs from the tuning run on tuning tiles "
                             f"(max |diff| = {diff:.3g} > {tune_full_atol}); the model is not deterministic "
                             "or saw other inputs: declare tune_full_atol before the freeze, never after")
        arrays[rid] = (np.where(tune_m, t, np.float32(np.nan)).astype(np.float32), f)
        report[rid] = diff
    out.mkdir(parents=True, exist_ok=True)
    regions = {}
    for spec in config["regions"]:
        rid = spec["region_id"]
        files = {"region_data_sha256": spec["data_sha256"]}
        for which, a in zip(("tune", "full"), arrays[rid]):
            name = f"{map_id}_{rid}_{which}.npy"
            np.save(out / name, a, allow_pickle=False)
            files[f"{which}_file"] = name
            files[f"{which}_sha256"] = engine.file_sha256(out / name)
        regions[rid] = files
    block = {map_id: {"model_id": model_id, "model_sha256": model_sha256,
                      "context_radius_px": context_radius_px, "tune_full_atol": tune_full_atol,
                      "regions": regions}}
    xm.validate_manifest({**config, "external_maps": {**config.get("external_maps", {}), **block}})
    return {"external_maps": block, "max_tune_full_diff": report}


def main(argv=None) -> int:
    p = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    p.add_argument("--config", type=Path, required=True)
    p.add_argument("--data-dir", type=Path, required=True)
    p.add_argument("--map-id", required=True)
    p.add_argument("--model-id", required=True, help="model reference, e.g. ORG/REPO@REVISION:file")
    w = p.add_mutually_exclusive_group(required=True)
    w.add_argument("--model-weights", type=Path, help="weights file, hashed here")
    w.add_argument("--model-sha256", help="SHA-256 of the weights file, if it is not on this machine")
    p.add_argument("--context-radius-px", type=float, required=True, help="receptive field radius of the model")
    p.add_argument("--tune-full-atol", type=float, default=0.0)
    p.add_argument("--tune-run", type=Path, required=True)
    p.add_argument("--full-run", type=Path, required=True)
    p.add_argument("--out", type=Path, required=True)
    p.add_argument("--into-config", type=Path, help="write a copy of the config with the block added")
    args = p.parse_args(argv)
    config = json.loads(args.config.read_text(encoding="utf-8"))
    if args.map_id in config.get("external_maps", {}):
        p.error(f"map {args.map_id!r} is already declared in the config")
    if args.into_config is not None and args.into_config.exists():
        p.error(f"{args.into_config} already exists")
    model_sha = engine.file_sha256(args.model_weights) if args.model_weights else args.model_sha256
    res = package(config, args.data_dir, args.tune_run, args.full_run, args.out, map_id=args.map_id,
                  model_id=args.model_id, model_sha256=model_sha, context_radius_px=args.context_radius_px,
                  tune_full_atol=args.tune_full_atol)
    manifest = args.out / f"{args.map_id}.manifest.json"
    manifest.write_text(json.dumps(res["external_maps"], indent=2) + "\n", encoding="utf-8")
    if args.into_config is not None:
        merged = {**config, "external_maps": {**config.get("external_maps", {}), **res["external_maps"]}}
        args.into_config.write_text(json.dumps(merged, indent=2) + "\n", encoding="utf-8")
    for rid, d in res["max_tune_full_diff"].items():
        print(f"{rid}: max |full - tune| on tuning tiles = {d:.3g}")
    print(f"wrote {len(res['max_tune_full_diff']) * 2} map files and {manifest}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
