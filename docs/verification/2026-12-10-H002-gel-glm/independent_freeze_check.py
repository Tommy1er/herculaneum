"""Independent re-implementation of the H002 freeze (Claude acting for GLM).

Does NOT import herculaneum's metrics, tiles, baselines or rank code for the
computation: split, score maps, percentile thresholds and F0.5 are rewritten
from the protocol text. The engine is only called to produce the reference
output that this script compares against.

Usage:
  python -I independent_freeze_check.py REPO FROZEN_JSON OUT_JSON
      checks that need no data + full recomputation on a synthetic window.
  python -I independent_freeze_check.py REPO FROZEN_JSON OUT_JSON DATA_NPZ
      same checks, then recomputes the 76 rows on the REAL window DATA_NPZ
      and compares them with FROZEN_JSON. Pass the *_tune_only.npz archive:
      it has no label outside the tuning zone, so no test label is ever read.
"""
import json, sys, time
from pathlib import Path
import numpy as np
from scipy.ndimage import gaussian_filter

repo, frozen_path, out_path = map(Path, sys.argv[1:4])
frozen = json.load(open(frozen_path))
cfg = frozen["config"]
report = {}

# ---- 1. split geometry at the real H002 shape, independent code ----------
def my_split(H, W, tile, frac, gap):
    b = int(round(W * (1 - frac)))
    tune, test = [], []
    for y in range(0, H - tile + 1, tile):
        for x in range(0, W - tile + 1, tile):
            if x + tile <= b - gap: tune.append([y, x, y + tile, x + tile])
            elif x >= b + gap: test.append([y, x, y + tile, x + tile])
    return tune, test
sp = cfg["split"]
tune_r, test_r = my_split(2048, 3072, sp["tile"], sp["test_fraction"], sp["gap"])
report["split_tune_equal"] = tune_r == frozen["split"]["tune_rects_yxyx"]
report["split_test_equal"] = test_r == frozen["split"]["test_rects_yxyx"]
report["n_tune_tiles"], report["n_test_tiles"] = len(tune_r), len(test_r)
report["min_x_distance_tune_test_px"] = min(t[1] for t in test_r) - max(t[3] for t in tune_r)

# ---- 2. grid expansion, independent ----------------------------------------
import itertools
cands = []
for blk in cfg["grid"]:
    names = list(blk.get("params", {}))
    for L in blk["layers"]:
        for combo in itertools.product(*[blk["params"][n] for n in names]):
            cands.append((blk["method"], tuple(L), dict(zip(names, combo))))
rows = frozen["all_candidates_in_order"]
report["n_candidates"] = len(cands)
report["grid_order_equal"] = all(
    (r["method"], tuple(r["layers"]), r["params"]) == c for r, c in zip(rows, cands)) and len(rows) == len(cands)

# ---- 3. internal consistency of the frozen rows (no data needed) ----------
# ink_scale / scale only rescale before clipping at 1. When two candidates
# differ only by that scale and have the same tuning F0.5, their thresholds
# must map to the same raw residual / std cut: t1 * s1 == t2 * s2.
pairs, bad = 0, []
key = lambda r: (r["method"], tuple(r["layers"]),
                 tuple(sorted((k, v) for k, v in r["params"].items() if k not in ("ink_scale", "scale"))))
groups = {}
for r in rows:
    if r["method"] in ("glm_background", "glm_texture"):
        groups.setdefault(key(r), []).append(r)
for g in groups.values():
    for a, b in itertools.combinations(g, 2):
        if a["tune_f05"] == b["tune_f05"]:
            s = "ink_scale" if a["method"] == "glm_background" else "scale"
            pairs += 1
            ra, rb = a["threshold"] * a["params"][s], b["threshold"] * b["params"][s]
            if abs(ra - rb) > 1e-9 * max(1, abs(ra)): bad.append((a["order"], b["order"], ra, rb))
report["scale_pairs_same_f05"] = pairs
report["scale_pairs_threshold_mismatch"] = bad
# selection rule re-applied
sel = {}
for r in rows:
    m = r["method"]
    if m not in sel or r["tune_f05"] > sel[m]["tune_f05"]: sel[m] = r
report["selected_equal"] = {m: sel[m]["order"] == frozen["selected"][m]["order"] for m in sel}
# frozen.json keeps F0.5 rounded to 6 decimals, so a rival within 1e-6 of the
# winner could hide a full-precision tie; list any such rival per method
report["selection_near_ties"] = [
    (r["method"], r["order"]) for r in rows
    if r["order"] != frozen["selected"][r["method"]]["order"]
    and abs(r["tune_f05"] - frozen["selected"][r["method"]]["tune_f05"]) <= 1e-6]
def select_full(items):
    """engine.freeze rule: full precision, first candidate in order wins ties within 1e-12"""
    best = {}
    for order, m, f in items:
        if m not in best or f > best[m][1] + 1e-12: best[m] = (order, f)
    return {m: v[0] for m, v in best.items()}

# ---- 4. full recomputation on a synthetic window: independent vs engine ---
def layer01(vol, L):
    return vol[L[0]:L[1]].astype(np.float64).mean(axis=0) / 255.0
def score(method, img, p):
    if method == "B1": return p["polarity"] * img
    if method == "C1": return p["polarity"] * (img - gaussian_filter(img, p["sigma"], truncate=3.0))
    def bg(x, sb, s):  # GLM: ink denser than background
        return np.clip((gaussian_filter(x, sb, mode="reflect") - x) / s, 0, 1)
    def tex(x, sg, s):
        m = gaussian_filter(x, sg, mode="reflect"); m2 = gaussian_filter(x * x, sg, mode="reflect")
        return np.clip(np.sqrt(np.clip(m2 - m * m, 0, None)) / s, 0, 1)
    if method == "glm_background":
        x = img if p["polarity"] == -1 else 1 - img
        return bg(x, p["sigma_background"], p["ink_scale"])
    if method == "glm_texture": return tex(img, p["sigma"], p["scale"])
    if method == "glm_combination":
        x = img if p["polarity"] == -1 else 1 - img
        return (bg(x, p["sigma_background"], p["ink_scale"]) + tex(img, p["sigma"], p["scale"])) / 2
    if method == "rank":
        r = (p["size"] - 1) // 2; H, W = img.shape
        pad = np.pad(img, r, mode="reflect"); acc = np.zeros_like(img)
        for dy in range(p["size"]):
            for dx in range(p["size"]):
                if dy == r and dx == r: continue
                nb = pad[dy:dy + H, dx:dx + W]
                acc += (nb < img) + 0.5 * (nb == img)
        mr = acc / (p["size"] ** 2 - 1)
        return mr if p["polarity"] == 1 else 1 - mr
    raise ValueError(method)
def best_f05(s, y):
    order = np.argsort(-s, kind="stable"); s_sorted = s[order]; y_sorted = y[order]
    ctp = np.concatenate([[0], np.cumsum(y_sorted)]); P = y.sum()
    best = (-1.0, None)
    for t in np.percentile(s, np.arange(1, 100)):
        k = np.searchsorted(-s_sorted, -t, side="left")  # number of scores > t
        tp = ctp[k]; fp = k - tp
        prec = tp / k if k else 0.0; rec = tp / P
        f = 1.25 * prec * rec / (0.25 * prec + rec) if (0.25 * prec + rec) else 0.0
        if f > best[0] + 1e-12: best = (f, float(t))
    return best

# ---- 4b. real window (optional): recompute the 76 rows on real data -------
if len(sys.argv) > 4:
    import hashlib
    data_path = Path(sys.argv[4])
    h = hashlib.sha256()
    with open(data_path, "rb") as fh:
        for blk in iter(lambda: fh.read(1 << 20), b""): h.update(blk)
    report["data_file"] = data_path.name
    report["data_sha256"] = h.hexdigest()
    report["frozen_data_sha256"] = frozen.get("data_sha256")
    with np.load(data_path) as d:
        vol = d["volume"]; ink = d["ink"] != 0; sup = d["supervision"] != 0
    report["data_shape"] = list(vol.shape)
    H, W = ink.shape
    tr, te = my_split(H, W, cfg["split"]["tile"], cfg["split"]["test_fraction"], cfg["split"]["gap"])
    tmask = np.zeros((H, W), bool)
    for y0, x0, y1, x1 in tr: tmask[y0:y1, x0:x1] = True
    emask = tmask & sup
    yv = ink[emask]
    report["real_tune_px"], report["real_tune_ink_px"] = int(emask.sum()), int(yv.sum())
    report["real_ink_px_outside_tune"] = int((ink & ~tmask).sum())  # 0 on the tune-only archive
    t0 = time.time(); cache = {}; diffs = []
    for (m, L, p), r in zip(cands, rows):
        if L not in cache: cache[L] = layer01(vol, L)
        f, t = best_f05(score(m, cache[L], p)[emask], yv)
        diffs.append({"order": r["order"], "method": m, "mine_f05": round(f, 6), "mine_f05_full": f,
                      "frozen_f05": r["tune_f05"],
                      "df05": abs(round(f, 6) - r["tune_f05"]), "dthr": abs(t - r["threshold"])})
        print(f"[{len(diffs)}/{len(rows)}] {m} {L} dF05={diffs[-1]['df05']:.2g} "
              f"t={time.time() - t0:.0f}s", file=sys.stderr, flush=True)
    report["real_independent_seconds"] = round(time.time() - t0, 1)
    report["real_rows_compared"] = len(diffs)
    report["real_max_abs_df05"] = max(d["df05"] for d in diffs)
    report["real_max_abs_dthreshold"] = max(d["dthr"] for d in diffs)
    report["real_worst_rows"] = sorted(diffs, key=lambda d: -d["df05"])[:5]
    sel_mine = select_full([(d["order"], d["method"], d["mine_f05_full"]) for d in diffs])
    report["real_selected_equal"] = {m: sel_mine[m] == frozen["selected"][m]["order"] for m in sel_mine}
    # save the independent result now, so it survives if the engine step is killed
    report["real_engine_rows_equal_frozen"] = "not run yet"
    json.dump(report, open(out_path, "w"), indent=2, default=str)
    print(f"independent part done in {report['real_independent_seconds']} s, "
          f"max dF05={report['real_max_abs_df05']}, written to {out_path}", file=sys.stderr, flush=True)
    del cache, vol, ink, sup  # free memory before the engine loads the archive again
    # engine on the same archive must reproduce the committed frozen.json
    sys.path.insert(0, str(repo / "src"))
    from herculaneum import engine
    ref = engine.freeze(engine.load_npz(data_path), cfg)
    report["real_engine_rows_equal_frozen"] = [
        (a["threshold"], a["tune_f05"]) for a in ref["all_candidates_in_order"]] == [
        (b["threshold"], b["tune_f05"]) for b in rows]
    report["real_engine_selected_equal"] = {
        m: ref["selected"][m]["order"] == frozen["selected"][m]["order"] for m in frozen["selected"]}
    report["numpy"], report["scipy"] = np.__version__, __import__("scipy").__version__
    json.dump(report, open(out_path, "w"), indent=2, default=str)
    print(json.dumps(report, indent=2, default=str))
    sys.exit(0)

rng = np.random.default_rng(424242)
Z, H, W = 65, 1024, 1536
base = rng.normal(120, 18, size=(H, W))
fib = gaussian_filter(rng.normal(0, 1, size=(H, W)), (1.0, 6.0)) * 60
ink = gaussian_filter(rng.random((H, W)), 6) > 0.515
vol = np.empty((Z, H, W), np.uint8)
for z in range(Z):
    depth = np.exp(-((z - 32) / 9.0) ** 2)
    v = base + fib + 9 * depth * ink + rng.normal(0, 10, size=(H, W))
    vol[z] = np.clip(v, 0, 255).astype(np.uint8)
sup = np.ones((H, W), bool); sup[:, :64] = False
tsplit = cfg["split"]
tr, te = my_split(H, W, tsplit["tile"], tsplit["test_fraction"], tsplit["gap"])
tmask = np.zeros((H, W), bool)
for y0, x0, y1, x1 in tr: tmask[y0:y1, x0:x1] = True
emask = tmask & sup
y = ink[emask]
t0 = time.time(); mine = []
cache = {}
for m, L, p in cands:
    if L not in cache: cache[L] = layer01(vol, L)
    f, t = best_f05(score(m, cache[L], p)[emask], y)
    mine.append((f, t))
report["independent_seconds"] = round(time.time() - t0, 1)

sys.path.insert(0, str(repo / "src"))
from herculaneum import engine
tmpd = Path(out_path).parent / "synth_window.npz"
np.savez(tmpd, volume=vol, ink=ink.astype(np.uint8), supervision=sup.astype(np.uint8))
t0 = time.time()
ref = engine.freeze(engine.load_npz(tmpd), cfg)
report["engine_seconds"] = round(time.time() - t0, 1)
diffs = []
for (f, t), r in zip(mine, ref["all_candidates_in_order"]):
    diffs.append({"order": r["order"], "method": r["method"],
                  "df05": abs(round(f, 6) - r["tune_f05"]), "dthr": abs(t - r["threshold"])})
report["synthetic_max_abs_df05"] = max(d["df05"] for d in diffs)
report["synthetic_max_abs_dthreshold"] = max(d["dthr"] for d in diffs)
report["synthetic_rows_compared"] = len(diffs)
report["synthetic_worst_rows"] = sorted(diffs, key=lambda d: -d["df05"])[:3]
sel_syn = select_full([(r["order"], r["method"], f) for (f, t), r in zip(mine, ref["all_candidates_in_order"])])
report["synthetic_selected_equal"] = {m: sel_syn[m] == ref["selected"][m]["order"] for m in sel_syn}
# leakage: flip every non-tuning label, engine must give same selection
ink2 = ink.copy(); ink2[~tmask] = ~ink2[~tmask]
np.savez(tmpd, volume=vol, ink=ink2.astype(np.uint8), supervision=sup.astype(np.uint8))
ref2 = engine.freeze(engine.load_npz(tmpd), cfg)
report["flip_test_labels_same_rows"] = [
    (a["threshold"], a["tune_f05"]) for a in ref["all_candidates_in_order"]] == [
    (b["threshold"], b["tune_f05"]) for b in ref2["all_candidates_in_order"]]
tmpd.unlink()
report["numpy"], report["scipy"] = np.__version__, __import__("scipy").__version__
json.dump(report, open(out_path, "w"), indent=2, default=str)
print(json.dumps(report, indent=2, default=str))
