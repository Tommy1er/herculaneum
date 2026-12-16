"""External probability maps for the multi-region engine (F1, task T29).

An F1 model (a trained ink detector, inventoried in T25) is run outside this
repository and delivers, for every region, a 2D map of ink probabilities
aligned pixel for pixel on the region's window. This module lets such maps
enter the T20 engine as candidates next to B1/G1, with the same freeze,
one-pass evaluation and bootstrap, under four extra guards:

* **fingerprints**: the model (``model_sha256``) and every map file
  (``tune_sha256``, ``full_sha256``) are declared in the config before the
  freeze; each file is checked on load;
* **alignment**: each map declares the SHA-256 of the region window it was
  computed on (``region_data_sha256``) and must have its (H, W) shape;
* **thresholds on tuning only**: the common threshold of the map is chosen
  by the engine's own rule on tuning pixels of all regions;
* **archive separation**: a map is delivered twice. The *tuning* file holds
  values on tuning tiles only (NaN everywhere else, checked): it is the only
  one opened by ``check`` and ``freeze``. The *full* file, whose SHA-256 is
  committed at freeze time, is opened only by ``evaluate``, which refuses it
  unless it equals the tuning file on every tuning tile (within
  ``tune_full_atol``). With the context radius declared for the model and the
  band gap at least that large, equal values prove that the tuning
  predictions did not use the test band.

Config (added to the T20 config)::

    "external_maps": {
      "f1_modelA": {
        "model_id": "...", "model_sha256": "<64 hex>",
        "context_radius_px": 64,          # receptive-field radius of the model
        "tune_full_atol": 0.0,            # optional, at most 1e-3
        "regions": {
          "P4-R1": {"region_data_sha256": "<64 hex>",
                    "tune_file": "f1A_P4-R1_tune.npy", "tune_sha256": "<64 hex>",
                    "full_file": "f1A_P4-R1_full.npy", "full_sha256": "<64 hex>"},
          ...
        }
      }
    },
    "grid": [
      {"method": "B1", "layers": [[30, 35]], "params": {"polarity": [1, -1]}},
      {"method": "external", "name": "F1", "maps": ["f1_modelA"]}
    ]

Map files are ``.npy`` (no pickle), float32 or float64, shape (H, W), values
in [0, 1] (NaN only outside tuning tiles in the tuning file). Whether the
model was trained on these papyri is NOT checked here: that is the
contamination matrix of T25 and the pre-registration of T32.
"""

from __future__ import annotations

import hashlib
import json
import math
from dataclasses import dataclass, field
from pathlib import Path

import numpy as np

from . import engine

__all__ = ["SOURCE", "LoadedMaps", "validate_manifest", "expand_candidates", "candidate_radius",
           "manifest_digest", "load_maps"]

SOURCE = "external"
RESERVED_NAMES = {"all_ink", "all_no_ink"}
MAX_ATOL = 1e-3
PHASES = ("tune", "full")


def _hex64(x) -> bool:
    return isinstance(x, str) and len(x) == 64 and all(ch in "0123456789abcdef" for ch in x)


def _is_external(block: dict) -> bool:
    return block.get("method") == SOURCE


def validate_manifest(config: dict) -> None:
    """Static checks of ``external_maps`` and of the external grid blocks (no file read)."""
    ext = config.get("external_maps", {})
    blocks = [b for b in config.get("grid", []) if _is_external(b)]
    if not isinstance(ext, dict):
        raise ValueError("external_maps must be an object {map_id: spec}")
    if blocks and not ext:
        raise ValueError("grid has an external block but config.external_maps is empty")
    region_specs = {s["region_id"]: s for s in config.get("regions", [])}
    for mid, spec in ext.items():
        if not isinstance(spec, dict):
            raise ValueError(f"external map {mid!r}: spec must be an object")
        if not isinstance(spec.get("model_id"), str) or not spec["model_id"]:
            raise ValueError(f"external map {mid!r}: model_id is required")
        if not _hex64(spec.get("model_sha256")):
            raise ValueError(f"external map {mid!r}: model_sha256 (64 lowercase hex) is required")
        r = spec.get("context_radius_px")
        if isinstance(r, bool) or not isinstance(r, (int, float)) or not math.isfinite(r) or r < 0:
            raise ValueError(f"external map {mid!r}: context_radius_px must be a number >= 0")
        atol = spec.get("tune_full_atol", 0.0)
        if isinstance(atol, bool) or not isinstance(atol, (int, float)) or not 0 <= atol <= MAX_ATOL:
            raise ValueError(f"external map {mid!r}: tune_full_atol must be in [0, {MAX_ATOL}]")
        regs = spec.get("regions")
        if not isinstance(regs, dict):
            raise ValueError(f"external map {mid!r}: regions must be an object {{region_id: files}}")
        missing = sorted(set(region_specs) - set(regs))
        unknown = sorted(set(regs) - set(region_specs))
        if missing or unknown:
            raise ValueError(f"external map {mid!r}: regions without a map {missing}, unknown regions {unknown}")
        for rid, f in regs.items():
            for k in ("tune_file", "full_file"):
                if not isinstance(f.get(k), str) or not f[k].endswith(".npy"):
                    raise ValueError(f"external map {mid!r}, region {rid!r}: {k} must be a .npy file name")
            if f["tune_file"] == f["full_file"]:
                raise ValueError(f"external map {mid!r}, region {rid!r}: tuning and full maps must be two files")
            for k in ("tune_sha256", "full_sha256", "region_data_sha256"):
                if not _hex64(f.get(k)):
                    raise ValueError(f"external map {mid!r}, region {rid!r}: {k} (64 lowercase hex) is required")
            if f["region_data_sha256"] != region_specs[rid].get("data_sha256"):
                raise ValueError(f"external map {mid!r}, region {rid!r}: computed on another window "
                                 "(region_data_sha256 differs from the region's data_sha256)")
    names = set()
    for b in blocks:
        name = b.get("name")
        if not isinstance(name, str) or not name or name in engine.METHODS or name in RESERVED_NAMES \
                or name == SOURCE:
            raise ValueError(f"external grid block needs a new method name, got {name!r}")
        if name in names:
            raise ValueError(f"external method name {name!r} used twice")
        names.add(name)
        maps = b.get("maps")
        if not isinstance(maps, list) or not maps or len(set(maps)) != len(maps):
            raise ValueError(f"external method {name!r}: maps must be a non-empty list without repeats")
        for mid in maps:
            if mid not in ext:
                raise ValueError(f"external method {name!r}: map {mid!r} is not declared in external_maps")
    engine_methods = {b.get("method") for b in config.get("grid", []) if not _is_external(b)}
    clash = names & engine_methods
    if clash:
        raise ValueError(f"external method names {sorted(clash)} clash with engine methods of the grid")


def expand_candidates(config: dict) -> list[dict]:
    """Ordered candidates of the whole grid (engine blocks and external blocks, listed order)."""
    out: list[dict] = []
    for block in config["grid"]:
        if _is_external(block):
            for mid in block["maps"]:
                out.append({"order": len(out), "method": block["name"], "source": SOURCE,
                            "map_id": mid, "layers": None, "params": {"map_id": mid}})
        else:
            for c in engine.expand_grid([block]):
                out.append({**c, "order": len(out)})
    return out


def candidate_radius(c: dict, config: dict) -> float:
    if c.get("source") == SOURCE:
        return float(config["external_maps"][c["map_id"]]["context_radius_px"])
    return engine.context_radius(c)


def manifest_digest(config: dict) -> str:
    blob = json.dumps(config.get("external_maps", {}), sort_keys=True, separators=(",", ":"))
    return hashlib.sha256(blob.encode()).hexdigest()


@dataclass(frozen=True)
class LoadedMaps:
    phase: str  # "tune" (check/freeze) or "full" (evaluate)
    manifest_sha256: str
    arrays: dict = field(default_factory=dict)  # (map_id, region_id) -> float64 (H, W)
    tiles_sha256: str = ""  # tile masks the maps were validated against (see tiles_digest)

    def get(self, map_id: str, region_id: str) -> np.ndarray:
        return self.arrays[(map_id, region_id)]


def tiles_digest(tile_masks: dict) -> str:
    """SHA-256 of every region's tuning and test tile masks, in region order."""
    h = hashlib.sha256()
    for rid, (tune, test) in tile_masks.items():
        h.update(rid.encode() + b"\0" + repr(tune.shape).encode())
        h.update(np.packbits(tune).tobytes() + np.packbits(test).tobytes())
    return h.hexdigest()


def _read(path: Path, sha: str, shape, what: str) -> np.ndarray:
    if not path.is_file():
        raise FileNotFoundError(f"{what}: {path.name} not found in {path.parent}")
    got = engine.file_sha256(path)
    if got != sha:
        raise ValueError(f"{what}: SHA-256 {got} differs from the declared {sha}")
    a = np.load(path, allow_pickle=False)
    if a.dtype not in (np.float32, np.float64) or a.ndim != 2:
        raise ValueError(f"{what}: expected a float32/float64 2D map, got {a.dtype} {a.shape}")
    if tuple(a.shape) != tuple(shape):
        raise ValueError(f"{what}: shape {a.shape} differs from the region window {tuple(shape)}")
    return a.astype(np.float64)


def _probabilities(a: np.ndarray, where: np.ndarray, what: str) -> None:
    v = a[where]
    if not np.isfinite(v).all():
        raise ValueError(f"{what}: non-finite values where a probability is required")
    if v.size and (v.min() < 0.0 or v.max() > 1.0):
        raise ValueError(f"{what}: values outside [0, 1]")


def load_maps(config: dict, regions, tile_masks: dict, maps_dir: Path | str, phase: str) -> LoadedMaps:
    """Load every declared map for ``phase``.

    ``tile_masks[region_id] = (tune_mask, test_mask)`` (bool, window shape).
    Phase ``tune`` opens tuning files only. Phase ``full`` opens both and
    returns the full maps after checking that they equal the tuning maps on
    tuning tiles.
    """
    if phase not in PHASES:
        raise ValueError(f"phase must be one of {PHASES}")
    validate_manifest(config)
    ext = config.get("external_maps", {})
    maps_dir = Path(maps_dir)
    specs = {s["region_id"]: s for s in config["regions"]}
    windows = {}
    for r in regions:
        # A tuning-only archive (T23, #70) holds the same window as the full
        # archive, so the map is bound to the full archive's declared SHA-256,
        # once the tuning archive loaded is the one the config declares.
        if getattr(r, "archive", "full") == "full":
            windows[r.region_id] = r.data.sha256
        elif phase == "full":
            raise ValueError(f"region {r.region_id!r}: full maps go with the full archives")
        elif r.data.sha256 != specs[r.region_id].get("tune_data_sha256"):
            raise ValueError(f"region {r.region_id!r}: tuning archive loaded is not the one declared")
        else:
            windows[r.region_id] = specs[r.region_id]["data_sha256"]
    arrays = {}
    for mid, spec in ext.items():
        atol = float(spec.get("tune_full_atol", 0.0))
        for r in regions:
            f = spec["regions"][r.region_id]
            tune_m, test_m = tile_masks[r.region_id]
            what = f"map {mid!r} region {r.region_id!r}"
            if f["region_data_sha256"] != windows[r.region_id]:
                raise ValueError(f"{what}: computed on another window than the region loaded (SHA-256)")
            tune = _read(maps_dir / f["tune_file"], f["tune_sha256"], r.data.shape, f"{what} (tuning file)")
            if not np.isnan(tune[~tune_m]).all():
                raise ValueError(f"{what}: the tuning file holds values outside tuning tiles "
                                 "(it must be NaN there, so that freeze never sees test predictions)")
            _probabilities(tune, tune_m, f"{what} (tuning file)")
            if phase == "tune":
                arrays[(mid, r.region_id)] = tune
                continue
            full = _read(maps_dir / f["full_file"], f["full_sha256"], r.data.shape, f"{what} (full file)")
            _probabilities(full, tune_m | test_m, f"{what} (full file)")
            if tune_m.any() and np.abs(full[tune_m] - tune[tune_m]).max() > atol:
                raise ValueError(f"{what}: the full map differs from the frozen tuning map on tuning tiles "
                                 f"(max |diff| > {atol}); the model was rerun or saw the test band")
            arrays[(mid, r.region_id)] = full
    return LoadedMaps(phase, manifest_digest(config), arrays, tiles_digest(tile_masks))
