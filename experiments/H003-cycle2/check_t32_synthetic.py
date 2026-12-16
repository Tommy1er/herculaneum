"""T32 synthetic rehearsal. Run with PYTHONPATH=src and the T29 adapter."""
import argparse
import json
import tempfile
from pathlib import Path

import numpy as np
from herculaneum import engine, multiregion as mr


def predict(ct):
    # Synthetic pointwise predictor. It never receives ink or supervision.
    return 1.0 - ct[2:6].mean(axis=0) / 255.0


def verify(auditor, root, *, complete):
    ok, report = auditor.run_audit(
        root / "frozen.json", root / "scores.json" if complete else None, root,
        root / "uncertainty.json" if complete else None, maps_dir=root,
        mode="certificate" if complete else "freeze",
    )
    if not ok or (complete and not report["certificate"]):
        raise RuntimeError(f"Synthetic audit failed: {report['failed']}")
    print(report["mode"], report["version"], report["n_checks"], "checks passed")


def run(root, auditor=None):
    rng = np.random.default_rng(20261216)
    files = {}
    cfg = {
        "experiment": "T32-synthetic", "min_papyri": 2,
        "selection": {"weighting": "papyrus"}, "threshold_percentiles": 99,
        "split": {"axis": 1, "tile": 32, "test_fraction": 0.25, "gap": 32},
        "regions": [],
        "grid": [{"method": "B1", "layers": [[2, 6], [1, 7]],
                  "params": {"polarity": [1, -1]}},
                 {"method": "external", "name": "F1", "maps": ["toy"]}],
        "external_maps": {"toy": {"model_id": "synthetic-only",
            "model_sha256": "ab" * 32, "context_radius_px": 0,
            "tune_full_atol": 0.0, "regions": files}},
        "uncertainty": {"primary": ["F1", "B1"], "secondary": [["F1", "all_ink"]],
            "weighting": "papyrus", "block_tiles": [1, 2],
            "seed": 20261216, "n_resamples": 10000},
    }
    for rid in ("A1", "A2", "B1", "B2"):
        ct = rng.integers(0, 256, (8, 128, 384), dtype=np.uint8)
        ink = ct[3] < 65
        p = root / (rid + ".npz")
        np.savez(p, volume=ct, ink=ink, supervision=np.ones_like(ink))
        cfg["regions"].append(dict(region_id=rid, papyrus_id=rid[0],
            data_file=p.name, data_sha256=engine.file_sha256(p)))

    base = dict(cfg, grid=cfg["grid"][:1], external_maps={})
    full = mr.load_regions(base, root)
    masks = mr._tile_masks(full)
    hidden = []
    for spec, r in zip(cfg["regions"], full):
        rid = r.region_id
        tune, test = masks[rid]
        x = r.data.volume
        probs = predict(x)
        for noise in (0, rng.integers(0, 256, x[:, test].shape, dtype=x.dtype)):
            changed = x.copy()
            changed[:, test] = noise
            np.testing.assert_array_equal(predict(changed)[tune], probs[tune])
        q = root / (rid + "_tune.npz")
        np.savez(q, volume=x, ink=r.data.ink & tune, supervision=r.data.supervision)
        spec.update(tune_data_file=q.name, tune_data_sha256=engine.file_sha256(q))
        files[rid] = {"region_data_sha256": spec["data_sha256"]}
        for phase, arr in (("tune", np.where(tune, probs, np.nan)), ("full", probs)):
            p = root / f"{rid}_{phase}.npy"
            np.save(p, arr)
            files[rid][phase + "_file"] = p.name
            files[rid][phase + "_sha256"] = engine.file_sha256(p)
        hidden.extend([root / spec["data_file"], p])

    vault = root / "vault"
    vault.mkdir()
    for path in hidden:
        path.rename(vault / path.name)
    tr = mr.load_regions(cfg, root, "tune")
    tm = mr.load_external_maps(cfg, tr, root, "tune")
    frozen = mr.freeze(tr, cfg, tm)
    if auditor is not None:
        (root / "frozen.json").write_text(json.dumps(frozen), encoding="utf-8")
        verify(auditor, root, complete=False)
    assert len(frozen["all_candidates_in_order"]) == 5
    assert all(r["archive_at_freeze"] == "tune" for r in frozen["regions"])
    for path in hidden:
        (vault / path.name).rename(path)
    regions = mr.load_regions(cfg, root)
    fm = mr.load_external_maps(cfg, regions, root, "full")
    scores = mr.evaluate(regions, frozen, root / "scores.json", maps=fm, tune_regions=tr)
    out = mr.uncertainty(frozen, scores, root / "uncertainty.json")
    if auditor is not None:
        verify(auditor, root, complete=True)
    assert len(out["analyses"]) == 4
    print("OK: 4 regions, 5 candidates, 4 intervals, synthetic data only")


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("--audit", action="store_true",
                        help="Run with PYTHONPATH=src:scripts and the T34 auditor")
    auditor = None
    if parser.parse_args().audit:
        import audit_multiregion as auditor
    with tempfile.TemporaryDirectory() as tmp:
        run(Path(tmp), auditor)
