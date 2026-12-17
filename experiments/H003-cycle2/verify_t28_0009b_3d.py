#!/usr/bin/env python3
"""T28 — Separation 3D exacte des deux fenetres SAME-FRAME PHerc0009B (Homere).

Complete #89 (qui n'a calcule la separation 3D que pour 0841 ; 0009B n'avait
que le gap 2D 1536 px). Meme methode que check_3d_separation_0841 : telecharge
le maillage tifxyz (x/y/z.tif) de la surface 0009B, extrait les points 3D des
deux ROI (marge 64 px), cKDTree -> distance euclidienne min. Deux fenetres
same-frame peuvent etre proches en 3D si la surface se replie : le gap 2D ne
suffit pas. A executer sur la VM (acces donnees), aucune etiquette d'encre lue.

Usage : python verify_t28_0009b_3d.py --out results/t28_0009b_3d.json
"""
from __future__ import annotations
import argparse, json, urllib.request
from pathlib import Path
import numpy as np
import tifffile
from scipy.spatial import cKDTree

BUCKET_BASE = "https://huggingface.co/buckets/scrollprize/datasets/resolve"
PREFIX = "ink/0009b/auto_grown_20250919055754487_inp_hr_2um"
STEM = "auto_grown_20250919055754487_inp_hr_2um"
# Fenetres same-frame (cf #89 WINDOWS), gap 2D x = 11520 - 9984 = 1536 px
R1 = {"y0": 18816, "x0": 6912, "h": 2048, "w": 3072}
R2 = {"y0": 18944, "x0": 11520, "h": 2048, "w": 3072}
MARGIN = 64

def dl(url, dst):
    dst.parent.mkdir(parents=True, exist_ok=True)
    if not dst.exists():
        req = urllib.request.Request(url, headers={"User-Agent": "Homere-t28"})
        with urllib.request.urlopen(req, timeout=120) as r:
            dst.write_bytes(r.read())
    return dst

def extract(win, xs, ys, zs, ry, rx, cache, tag):
    y0, x0, h, w = win["y0"], win["x0"], win["h"], win["w"]
    Hg, Wg = xs.shape
    gy0 = max(0, int(np.floor((y0 - MARGIN) * ry))); gy1 = min(Hg, int(np.ceil((y0 + h + MARGIN) * ry)))
    gx0 = max(0, int(np.floor((x0 - MARGIN) * rx))); gx1 = min(Wg, int(np.ceil((x0 + w + MARGIN) * rx)))
    px, py, pz = xs[gy0:gy1, gx0:gx1], ys[gy0:gy1, gx0:gx1], zs[gy0:gy1, gx0:gx1]
    valid = np.isfinite(px) & np.isfinite(py) & np.isfinite(pz) & ((px != -1) | (py != -1) | (pz != -1)) & ((px > 0) | (py > 0) | (pz > 0))
    return np.stack([px[valid], py[valid], pz[valid]], axis=-1).astype(np.float64)

def main(argv=None):
    ap = argparse.ArgumentParser(); ap.add_argument("--out", default=None); ap.add_argument("--cache", default="/tmp/t28_0009b_3d")
    a = ap.parse_args(argv); cache = Path(a.cache); base = f"{BUCKET_BASE}/{PREFIX}"
    meta = json.loads(urllib.request.urlopen(f"{base}/meta.json", timeout=30).read())
    xs = tifffile.imread(dl(f"{base}/x.tif", cache / "x.tif"))
    ys = tifffile.imread(dl(f"{base}/y.tif", cache / "y.tif"))
    zs = tifffile.imread(dl(f"{base}/z.tif", cache / "z.tif"))
    zarr0 = json.loads(urllib.request.urlopen(f"{base}/{STEM}.zarr/0/.zarray", timeout=30).read())
    H0, W0 = zarr0["shape"][1], zarr0["shape"][2]; Hg, Wg = xs.shape
    ry, rx = Hg / float(H0), Wg / float(W0)
    p1 = extract(R1, xs, ys, zs, ry, rx, cache, "r1"); p2 = extract(R2, xs, ys, zs, ry, rx, cache, "r2")
    dists, _ = cKDTree(p2).query(p1, k=1)
    min_d, p01, med = float(dists.min()), float(np.quantile(dists, 0.01)), float(np.median(dists))
    # pas physique 0009B ~2.401 um (cf #90) ; unites 3D du maillage
    res = {"task": "T28-0009b-3d-separation", "papyrus_id": "PHerc0009B", "same_frame": True,
           "gap_2d_px": R2["x0"] - (R1["x0"] + R1["w"]), "margin_px": MARGIN,
           "n_points_r1": int(len(p1)), "n_points_r2": int(len(p2)),
           "min_euclidean_dist_3d_units": round(min_d, 2), "p01_euclidean_dist_3d_units": round(p01, 2),
           "median_euclidean_dist_3d_units": round(med, 2),
           "approx_min_dist_um_at_2p401": round(min_d * 2.401, 1),
           "physically_disjoint_gt_100_units": bool(min_d > 100)}
    if a.out: Path(a.out).parent.mkdir(parents=True, exist_ok=True); Path(a.out).write_text(json.dumps(res, indent=2))
    print(json.dumps(res, indent=2))
    return 0 if res["physically_disjoint_gt_100_units"] else 1

if __name__ == "__main__":
    raise SystemExit(main())
