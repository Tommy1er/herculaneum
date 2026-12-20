"""T35: run Villa's pinned optimized_inference code on synthetic data and compare.

This harness needs torch and a checkout of ScrollPrize/villa at the pinned
commit; it is not part of CI. It imports Villa's own ``inference.py`` and
``processing.py`` (``create_inference_dataloader``, ``predict_fn``,
``reduce_partitions``), replaces only their storage layer (``vc_reader``)
by an in-memory/zarr-v2 stub, and runs them with small deterministic
models on ``herculaneum.villa_recipe.synthetic_volume()``. No data is
downloaded, no ink label is read.

It writes:

- ``tests/data/villa_recipe_a546cf2.json``: Villa's uint8 map for the
  pooling model (zlib + base64, 120 x 150 synthetic pixels, no scroll data)
  with digests and sums of ``mask_pred`` and ``mask_count`` (the CI golden);
- ``results/T35-villa-recipe-parity.json``: every comparison below.

Comparisons:

1. Villa code vs ``villa_recipe`` with the same torch model (exactness);
2. Villa code vs ``villa_recipe`` with the numpy stand-in used in CI;
3. CPU autocast (bf16) effect: same linear model, Villa vs fp32;
4. same, on a TimeSformer with Villa's configuration and seeded random
   weights (architecture only, not the real weights);
5. Villa vs the PR #92 local recipe (Hann floored, no validity, no uint8).

Usage::

    python experiments/T35-benchmark-F1/villa_recipe_parity.py \\
        --villa /path/to/villa  [--write] [--weights timesformer_GP_scroll1.safetensors]

With ``--weights`` (Antigravity's VM) step 4 uses the real M3 weights,
still on the synthetic volume, and ``--write`` writes
``results/T35-villa-recipe-parity-m3.json`` instead of the golden.
"""
from __future__ import annotations

import argparse
import base64
import hashlib
import json
import os
import subprocess
import sys
import tempfile
import types
import zlib
from pathlib import Path

import numpy as np

REPO = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(REPO / "src"))

from herculaneum import villa_recipe as vr  # noqa: E402

GOLDEN = REPO / "tests" / "data" / "villa_recipe_a546cf2.json"
M3_WEIGHTS_SHA256 = "490a98f9491e1180274ed3a0c0a9c611d73a0109c0e0c0fbba1097562a972488"
RESULTS = Path(__file__).resolve().parent / "results" / "T35-villa-recipe-parity.json"


def install_vc_reader_stub() -> None:
    """Minimal ``vc_reader`` so Villa's modules import; storage goes to zarr v2 on disk."""
    import zarr

    class ZarrGroup:  # isinstance target only
        pass

    class ZarrWriter:
        @staticmethod
        def create(path, shape, chunks, dtype, compressor=None, overwrite=True, skip_empty=True):
            return zarr.open(path, mode="w", shape=shape, chunks=chunks, dtype=dtype,
                             compressor=None, zarr_format=2)

    def open_zarr(path, threads=1):
        return zarr.open(path, mode="r")

    def unavailable(*_a, **_k):
        raise RuntimeError("not available in the harness stub")

    reader = types.ModuleType("vc_reader.reader")
    reader.ZarrGroup = ZarrGroup
    reader.ZarrWriter = ZarrWriter
    reader.open_zarr = open_zarr
    reader.open_node = unavailable
    reader.ObjectStore = type("ObjectStore", (), {})
    pkg = types.ModuleType("vc_reader")
    pkg.reader = reader
    pkg.images = types.ModuleType("vc_reader.images")
    sys.modules["vc_reader"] = pkg
    sys.modules["vc_reader.reader"] = reader
    sys.modules["vc_reader.images"] = pkg.images


def load_villa(villa: Path):
    head = subprocess.run(["git", "-C", str(villa), "rev-parse", "HEAD"], check=True,
                          capture_output=True, text=True).stdout.strip()
    if head != vr.VILLA_COMMIT:
        raise SystemExit(f"villa checkout is at {head}, expected {vr.VILLA_COMMIT}")
    install_vc_reader_stub()
    sys.path.insert(0, str(villa / "ink-detection" / "optimized_inference"))
    import inference  # noqa: E402
    import processing  # noqa: E402
    return head, inference, processing


def make_models(torch):
    nn = torch.nn
    F = torch.nn.functional

    class Pool(nn.Module):
        """Autocast-insensitive: mean over layers, 16x16 average pool, affine."""
        def forward(self, x):  # (B,1,C,H,W) -> (B,1,4,4)
            m = x[:, 0].mean(dim=1, keepdim=True)
            return F.avg_pool2d(m, 16) * 6.0 - 3.0

        def get_output_scale_factor(self):
            return 16

    class Linear(nn.Module):
        """One linear layer: runs in bf16 under CPU autocast."""
        def __init__(self):
            super().__init__()
            g = torch.Generator().manual_seed(7)
            self.fc = nn.Linear(64 * 64, 16)
            with torch.no_grad():
                self.fc.weight.copy_(torch.randn(16, 64 * 64, generator=g) * 0.02)
                self.fc.bias.copy_(torch.randn(16, generator=g) * 0.1)

        def forward(self, x):
            m = x[:, 0].mean(dim=1).flatten(1)
            return self.fc(m).view(-1, 1, 4, 4)

        def get_output_scale_factor(self):
            return 16

    class TSF(nn.Module):
        """Villa's TimeSformer configuration (eval); seeded random weights unless loaded."""
        def __init__(self, frames, weights=None):
            super().__init__()
            from timesformer_pytorch import TimeSformer
            torch.manual_seed(11)
            self.backbone = TimeSformer(dim=512, image_size=64, patch_size=16, num_frames=frames,
                                        num_classes=16, channels=1, depth=8, heads=6, dim_head=64,
                                        attn_dropout=0.1, ff_dropout=0.1)
            if weights is not None:
                from safetensors.torch import load_file
                sd = load_file(str(weights))
                sd = {k[len("backbone."):] if k.startswith("backbone.") else k: v for k, v in sd.items()}
                self.backbone.load_state_dict(sd, strict=True)

        def forward(self, x):
            x = torch.permute(x, (0, 2, 1, 3, 4))
            return self.backbone(x).view(-1, 1, 4, 4)

        def get_output_scale_factor(self):
            return 16

    return Pool, Linear, TSF


def run_villa(inference, processing, model, vol_zhw, outdir, torch):
    """Villa's own dataloader, predict_fn and reduce on one partition."""
    cfg = inference.CFG
    cfg.workers = 0
    cfg.batch_size = 16
    cfg.num_parts, cfg.part_id = 1, 0
    cfg.zarr_output_dir = outdir
    cfg.in_chans = vol_zhw.shape[0]
    processing.PARTITION_CACHE_DIR = os.path.join(outdir, "cache")
    layers = np.ascontiguousarray(np.moveaxis(vol_zhw, 0, -1))
    source, mask, _, reverse = inference.preprocess_layers(layers, None, False)
    loader, shape, _ = inference.create_inference_dataloader(source, mask, reverse)
    out = inference.predict_fn(loader, model.eval(), torch.device("cpu"), shape)
    import zarr
    pred = np.asarray(zarr.open(out["mask_pred"], mode="r")[:])
    count = np.asarray(zarr.open(out["mask_count"], mode="r")[:])
    tiles, _ = processing.reduce_partitions(outdir, 1, shape, tile_size=1024)
    u8 = np.vstack([np.hstack(list(row)) for row in _rows(tiles, shape, 1024)])
    return pred, count, u8


def _rows(tiles, shape, ts):
    H, W = shape
    per_row = (W + ts - 1) // ts
    it = iter(tiles)
    for _ in range((H + ts - 1) // ts):
        yield [next(it) for _ in range(per_row)]


def torch_logits(model, torch):
    """numpy logits_fn backed by the same torch model, fp32, no autocast."""
    def fn(images):
        with torch.inference_mode():
            x = torch.from_numpy(images)[:, None]  # (n,1,C,H,W) as Villa feeds it
            return model(x)[:, 0].float().numpy()
    return fn


def diff_stats(a, b):
    d = np.abs(a.astype(np.float64) - b.astype(np.float64))
    return {"max_abs": float(d.max()), "mean_abs": float(d.mean()),
            "n_different": int((d > 0).sum()), "n_pixels": int(d.size)}


def regions(vol_zhw, count):
    H, W = count.shape
    border = np.zeros((H, W), bool)
    border[0], border[-1], border[:, 0], border[:, -1] = True, True, True, True
    invalid = ~np.any(vol_zhw != 0, axis=0)
    starved = (count > 0) & (count < vr.COUNT_FLOOR) & ~border
    interior = ~border & ~invalid & ~starved & (count >= vr.COUNT_FLOOR)
    return {"border": border, "invalid": invalid & ~border, "starved": starved, "interior": interior}


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--villa", type=Path, required=True)
    ap.add_argument("--write", action="store_true", help="write the golden npz and the JSON")
    ap.add_argument("--skip-timesformer", action="store_true")
    ap.add_argument("--weights", type=Path,
                    help="real M3 safetensors (timesformer_GP_scroll1); synthetic volume only")
    args = ap.parse_args()

    import torch
    torch.set_num_threads(max(1, os.cpu_count() or 1))
    head, inference, processing = load_villa(args.villa)
    Pool, Linear, TSF = make_models(torch)

    vol = vr.synthetic_volume()
    report = {
        "villa_commit": head,
        "torch": torch.__version__,
        "volume": {"shape_zhw": list(vol.shape), "seed": 20261217, "sha256": vr.map_digest(vol)},
        "grid": {"rows": vr.grid_1d(vol.shape[1]), "cols": vr.grid_1d(vol.shape[2])},
        "count_floor": vr.COUNT_FLOOR,
    }
    tmp = tempfile.mkdtemp(prefix="villa_parity_")

    # 1-2. Pooling model: exactness and CI stand-in
    pool = Pool()
    pred, count, u8 = run_villa(inference, processing, pool, vol, os.path.join(tmp, "pool"), torch)
    np_pred, np_count = vr.villa_accumulate(np.moveaxis(vol, 0, -1).copy(), torch_logits(pool, torch),
                                            batch_size=16)
    np_u8 = vr.villa_reduce(np_pred, np_count)
    ci_pred, ci_count = vr.villa_accumulate(np.moveaxis(vol, 0, -1).copy(), vr.pooled_logits)
    ci_u8 = vr.villa_reduce(ci_pred, ci_count)
    reg = regions(vol, count)
    report["pool_model"] = {
        "villa_uint8_sha256": vr.map_digest(u8),
        "same_torch_model": {"pred": diff_stats(pred, np_pred), "count": diff_stats(count, np_count),
                             "uint8": diff_stats(u8, np_u8)},
        "numpy_stand_in": {"pred": diff_stats(pred, ci_pred), "count": diff_stats(count, ci_count),
                           "uint8": diff_stats(u8, ci_u8)},
        "regions_px": {k: int(v.sum()) for k, v in reg.items()},
        "count_zero_px": int((count == 0).sum()),
        "uint8_zero_on_border": bool((u8[reg["border"]] == 0).all()),
        "uint8_zero_on_invalid": bool((u8[reg["invalid"]] == 0).all()),
    }

    # 5. PR #92 local recipe on the same model
    local = vr.local_prob_map(vol, torch_logits(pool, torch), batch_size=16)
    villa_prob = np.clip(pred / np.clip(count, vr.COUNT_FLOOR, None), 0, 1)
    local_u8 = (np.clip(local, 0, 1) * 255).astype(np.uint8)
    report["local_vs_villa"] = {
        "prob_by_region": {k: diff_stats(villa_prob[m], local[m]) for k, m in reg.items() if m.any()},
        "uint8_if_local_were_truncated": diff_stats(u8, local_u8),
        "uint8_truncation_alone": diff_stats(u8, np.round(villa_prob * 255)),
    }

    # 3. CPU autocast on a linear layer
    lin = Linear()
    lpred, lcount, lu8 = run_villa(inference, processing, lin, vol, os.path.join(tmp, "lin"), torch)
    fp_pred, fp_count = vr.villa_accumulate(np.moveaxis(vol, 0, -1).copy(), torch_logits(lin, torch),
                                            batch_size=16)
    report["autocast_linear"] = {
        "prob": diff_stats(lpred / np.clip(lcount, vr.COUNT_FLOOR, None),
                           fp_pred / np.clip(fp_count, vr.COUNT_FLOOR, None)),
        "uint8": diff_stats(lu8, vr.villa_reduce(fp_pred, fp_count)),
    }

    # 4. Same on Villa's TimeSformer configuration, random or real weights
    if not args.skip_timesformer:
        key = "autocast_timesformer_random_weights"
        note = "seeded random weights: measures bf16 autocast on the architecture, not on M3"
        if args.weights is not None:
            sha = hashlib.sha256(args.weights.read_bytes()).hexdigest()
            if sha != M3_WEIGHTS_SHA256:
                raise SystemExit(f"weights sha256 {sha} is not M3's {M3_WEIGHTS_SHA256}")
            key, note = "autocast_timesformer_m3_weights", "real M3 weights on the synthetic volume"
        tsf = TSF(vol.shape[0], args.weights)
        tpred, tcount, tu8 = run_villa(inference, processing, tsf, vol, os.path.join(tmp, "tsf"), torch)
        f_pred, f_count = vr.villa_accumulate(np.moveaxis(vol, 0, -1).copy(), torch_logits(tsf, torch),
                                              batch_size=16)
        interior = reg["interior"]
        p_ac = (tpred / np.clip(tcount, vr.COUNT_FLOOR, None))[interior]
        p_fp = (f_pred / np.clip(f_count, vr.COUNT_FLOOR, None))[interior]
        report[key] = {
            "prob_interior": diff_stats(p_ac, p_fp),
            "uint8": diff_stats(tu8, vr.villa_reduce(f_pred, f_count)),
            "note": note,
        }

    harness = Path(__file__).read_bytes()
    report["harness_sha256"] = hashlib.sha256(harness).hexdigest()
    print(json.dumps(report, indent=2))
    if args.write and args.weights is None:
        GOLDEN.parent.mkdir(parents=True, exist_ok=True)
        golden = {
            "villa_commit": head,
            "volume_sha256": vr.map_digest(vol),
            "shape": list(u8.shape),
            "uint8_zlib_b64": base64.b64encode(zlib.compress(u8.tobytes(), 9)).decode("ascii"),
            "uint8_sha256": vr.map_digest(u8),
            "pred_sha256": vr.map_digest(pred),
            "count_sha256": vr.map_digest(count),
            "pred_sum": float(pred.astype(np.float64).sum()),
            "count_sum": float(count.astype(np.float64).sum()),
            "count_zero_px": int((count == 0).sum()),
        }
        GOLDEN.write_text(json.dumps(golden, indent=1) + "\n", encoding="utf-8")
        RESULTS.write_text(json.dumps(report, indent=2) + "\n", encoding="utf-8")
    elif args.write:
        out = RESULTS.with_name("T35-villa-recipe-parity-m3.json")
        out.write_text(json.dumps(report, indent=2) + "\n", encoding="utf-8")


if __name__ == "__main__":
    main()
