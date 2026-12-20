"""Measure the compute cost of the bounded F2 micro-texture grid (draft T24).

    python scripts/benchmark_microtexture.py [--size 512] [--z 4] [--repeats 3]

Reproduces the cost numbers quoted in ``docs/microtexture-F2.md``: the
bounded grid (4 candidates) on a synthetic topography window, per method
and per megapixel. Synthetic data only; the numbers measure the code, not
any detection quality.
"""

from __future__ import annotations

import argparse
import time

import numpy as np

from herculaneum import microtexture as mt


def main() -> int:
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("--size", type=int, default=512, help="window side (square)")
    p.add_argument("--z", type=int, default=4, help="number of slab layers")
    p.add_argument("--repeats", type=int, default=3, help="timing repeats (best kept)")
    args = p.parse_args()

    volume, _, _ = mt.make_surface_window(args.size, args.size, seed=13, z_layers=args.z)
    candidates = mt.expand_grid(mt.bounded_grid([[0, args.z]]))
    megapixels = args.size * args.size / 1e6
    print(f"window {args.size}x{args.size}x{args.z} uint8 ({megapixels:.2f} MP), "
          f"bounded grid: {len(candidates)} candidates")

    total = 0.0
    for c in candidates:
        best = float("inf")
        for _ in range(args.repeats):
            t0 = time.perf_counter()
            mt.score_map(volume, c)
            best = min(best, time.perf_counter() - t0)
        total += best
        params = ", ".join(f"{k}={v}" for k, v in c["params"].items())
        print(f"{c['method']:<10} ({params:<32}) radius={mt.context_radius(c):5.0f} px   "
              f"{best * 1000:7.1f} ms   {best / megapixels:6.3f} s/MP")
    print(f"{'TOTAL (4 candidates)':<46} {total * 1000:7.1f} ms   {total / megapixels:6.3f} s/MP")
    assert np.isfinite(mt.score_map(volume, candidates[0])).all()
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
