"""Where the 1e-6 floor of Villa reduce_partitions changes the uint8 map (T35, sprint 20-27/12).

Usage: python experiments/T35-hann-plancher/starved_pixels.py > experiments/T35-hann-plancher/results/starved_pixels.json
Synthetic only: Hann count map of Villa grid (tile 64, stride 16, all pixels valid), random p in [0, 1).
Compares the current reduce (pred / clip(count, 1e-6)) with a conditional divide (where count > 0).
"""
import sys, json, numpy as np
from pathlib import Path
sys.path.insert(0, str(Path(__file__).resolve().parents[2] / "src"))
from herculaneum import villa_recipe as vr
out = {}
for (H, W) in [(64, 64), (120, 120), (256, 256), (1024, 1024), (2000, 3000), (3000, 5000)]:
    win = vr.hann2d(vr.TILE, vr.TILE).astype(np.float32)
    count = np.zeros((H, W), np.float32)
    for y, x in vr.tile_boxes(H, W):
        count[y:y+vr.TILE, x:x+vr.TILE] += win
    starved = (count > 0) & (count < vr.COUNT_FLOOR)
    ys, xs = np.nonzero(starved)
    d = np.minimum.reduce([ys, xs, H-1-ys, W-1-xs]) if len(ys) else np.array([0])
    corner = np.minimum(np.maximum(ys, xs), np.maximum(ys, W-1-xs))
    corner = np.minimum(corner, np.minimum(np.maximum(H-1-ys, xs), np.maximum(H-1-ys, W-1-xs)))
    rng = np.random.default_rng(0)
    p = rng.random((H, W), dtype=np.float32)
    pred = p * count
    cur = vr.villa_reduce(pred, count)
    res = np.zeros_like(pred); np.divide(pred, count, out=res, where=count > 0)
    new = (np.clip(res, 0, 1) * 255).astype(np.uint8)
    diff = cur != new
    out[f"{H}x{W}"] = {"pixels": H*W, "zero_weight": int((count == 0).sum()), "starved": int(starved.sum()),
        "max_dist_to_border": int(d.max()), "max_chebyshev_to_corner": int(corner.max()) if len(ys) else None,
        "changed_uint8_random_p": int(diff.sum()), "changed_outside_starved": int((diff & ~starved).sum()),
        "max_abs_change": int(np.abs(cur.astype(int)-new.astype(int)).max())}
print(json.dumps(out, indent=1))
