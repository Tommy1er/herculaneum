"""Build a complete synthetic F1 experiment through the engine (fixture for T34/T35).

    python scripts/synthetic_f1_chain.py --out DIR [--seed 0]

Writes, all produced by the engine itself (no hand-made artifact):

    DIR/data/*.npz             three synthetic windows on two papyri
    DIR/runs/{tune,full}/      raw "model" outputs, one <region>.npy per region
    DIR/maps/                  packaged maps + f1_synth.manifest.json
                               (scripts/package_external_maps.py)
    DIR/config.json            grid B1 + external F1, papyrus weighting, plan F1 - B1
    DIR/frozen.json, scores.json, uncertainty.json

Meant as a ready-made input for the independent auditor (T34) once it
handles external candidates, and as a dry run of the T35 packaging step.
The "model" is a noisy function of the ink labels: synthetic only, it says
nothing about any real model.
"""

from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

import numpy as np

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))
sys.path.insert(0, str(Path(__file__).resolve().parent))
from herculaneum import engine, multiregion as mr  # noqa: E402
import package_external_maps as pk  # noqa: E402

REGIONS = [("S1", "PAP_A", 256), ("S2", "PAP_A", 320), ("S3", "PAP_B", 256)]
SPLIT = {"tile": 32, "test_fraction": 0.25, "axis": 1, "gap": 12}
MODEL_SHA256 = "5e" * 32  # stands for the weights file of a real model
RADIUS = 8


def _window(path: Path, seed: int, w: int, h: int = 96) -> np.ndarray:
    rng = np.random.default_rng(seed)
    ink = np.zeros((h, w), bool)
    for y in range(8, h - 8, 16):
        ink[y:y + 4, 4:w - 4] = True
    ink &= rng.random((h, w)) < 0.7
    vol = 150 + rng.normal(0, 10, (8, h, w))
    vol[2:6] -= 6 * ink
    sup = np.ones((h, w), bool)
    sup[:, -32:][:32] = False  # one unsupervised test tile
    np.savez(path, volume=np.clip(vol, 0, 255).astype(np.uint8), ink=ink, supervision=sup)
    return ink


def _model_output(ink: np.ndarray, seed: int) -> np.ndarray:
    rng = np.random.default_rng(1000 + seed)
    logit = 3.0 * (ink.astype(float) - 0.5) + rng.normal(0, 1.0, ink.shape)
    return (1 / (1 + np.exp(-logit))).astype(np.float32)


def build(out: Path, seed: int = 0) -> dict:
    out = Path(out)
    for d in ("data", "runs/tune", "runs/full", "maps"):
        (out / d).mkdir(parents=True, exist_ok=True)
    specs = []
    for i, (rid, pid, w) in enumerate(REGIONS):
        p = out / "data" / f"{rid}.npz"
        ink = _window(p, seed + i, w)
        run = _model_output(ink, seed + i)  # deterministic: the tuning and full runs agree
        np.save(out / "runs" / "tune" / f"{rid}.npy", run)
        np.save(out / "runs" / "full" / f"{rid}.npy", run)
        specs.append({"region_id": rid, "papyrus_id": pid, "data_file": p.name,
                      "data_sha256": engine.file_sha256(p)})
    config = {"experiment": "SYNTH-F1-CHAIN", "min_papyri": 2, "selection": {"weighting": "papyrus"},
              "threshold_percentiles": 99, "split": SPLIT, "regions": specs,
              "grid": [{"method": "B1", "layers": [[2, 6]], "params": {"polarity": [1, -1]}},
                       {"method": "external", "name": "F1", "maps": ["f1_synth"]}],
              "uncertainty": {"seed": 11, "n_resamples": 200, "block_tiles": [1, 2],
                              "primary": ["F1", "B1"], "secondary": [["F1", "all_ink"]]}}
    res = pk.package(config, out / "data", out / "runs" / "tune", out / "runs" / "full", out / "maps",
                     map_id="f1_synth", model_id="synthetic/noisy-labels", model_sha256=MODEL_SHA256,
                     context_radius_px=RADIUS)
    (out / "maps" / "f1_synth.manifest.json").write_text(json.dumps(res["external_maps"], indent=2) + "\n",
                                                         encoding="utf-8")
    config["external_maps"] = res["external_maps"]
    (out / "config.json").write_text(json.dumps(config, indent=2) + "\n", encoding="utf-8")
    regions = mr.load_regions(config, out / "data")
    frozen = mr.freeze(regions, config, mr.load_external_maps(config, regions, out / "maps", "tune"))
    (out / "frozen.json").write_text(json.dumps(frozen, indent=2) + "\n", encoding="utf-8")
    full = mr.load_external_maps(frozen["config"], regions, out / "maps", "full")
    scores = mr.evaluate(regions, frozen, out / "scores.json", maps=full)
    unc = mr.uncertainty(frozen, scores, out / "uncertainty.json")
    return {"config": config, "frozen": frozen, "scores": scores, "uncertainty": unc}


def main(argv=None) -> int:
    p = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    p.add_argument("--out", type=Path, required=True)
    p.add_argument("--seed", type=int, default=0)
    args = p.parse_args(argv)
    if args.out.exists() and any(args.out.iterdir()):
        p.error(f"{args.out} is not empty")
    r = build(args.out, args.seed)
    agg = r["scores"]["aggregate_f05"]
    prim = r["uncertainty"]["analyses"][0]
    print(f"aggregate F0.5: " + ", ".join(f"{m} {v:.4f}" for m, v in agg.items()))
    print(f"primary {prim['candidate']} - {prim['reference']}: {prim['delta_f05']:+.4f} "
          f"95% [{prim['percentile_95'][0]:+.4f}, {prim['percentile_95'][1]:+.4f}]")
    print(f"frozen SHA-256 {r['scores']['frozen_sha256']}; artifacts in {args.out}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
