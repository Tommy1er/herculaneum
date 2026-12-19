"""Multi-region experiment engine (H003, task T20).

H001/H002 used one window cut into a tuning band and a test band
(``herculaneum.engine``). H003 needs several regions, on at least two
distinct papyri, frozen together and scored together exactly once. This
module adds that layer on top of the single-window engine without changing
it: methods, context radii, score maps, the threshold grid and the binary
metrics are the engine's own functions, so a one-region run reproduces the
engine (tested).

Configuration (JSON)::

    {
      "experiment": "H003-cycle1",
      "min_papyri": 2,
      "selection": {"weighting": "pooled" | "region" | "papyrus"},
      "threshold_percentiles": 99,
      "split": {"tile": 128, "test_fraction": 0.25, "axis": 1, "gap": 40},
      "regions": [
        {"region_id": "A1", "papyrus_id": "PHercX", "data_file": "a1.npz",
         "data_sha256": "...",
         "split": {...},                      # optional, overrides the top-level split
         "frame": "PHercX/segment-id",        # optional geometry: coordinate frame
         "origin_yx": [y, x]}                 #   and position of pixel (0, 0) in it
      ],
      "grid": [...],                          # same grid as engine.py
      "uncertainty": {...}                    # same keys as engine.py, + optional "weighting"
    }

A region's split is either the engine's band split (``tile``,
``test_fraction``, ``axis``, ``gap``) or explicit tiles
(``tile``, ``tune_rects_yxyx``, ``test_rects_yxyx``): explicit tiles allow a
region to be tuning-only or test-only, and must be at least twice the largest
context radius apart.

Weighting (to be fixed by the T22 pre-registration, never after the test):

* ``pooled``  — micro F0.5 of the TP/FP/FN summed over all regions (large
  regions weigh more; with one region this is exactly the engine);
* ``region``  — mean of per-region F0.5, each region weighing the same;
* ``papyrus`` — micro F0.5 per papyrus, then mean over papyri.

Guarantees enforced in code:

* region ids are unique, a data file (SHA-256) is used by one region only,
  and the number of distinct papyri is at least ``min_papyri``;
* every papyrus with test tiles also has tuning tiles, and at least
  ``min_papyri`` papyri have both (decided from geometry only, no label read);
* when two regions share a ``frame`` (geometry known), their windows must not
  overlap, and no tuning tile may be closer than twice the largest context
  radius to a test tile of any region of that frame; regions of the same
  papyrus without a common frame are reported as "geometry not checkable";
* ``freeze`` only ever sees tuning labels (labels outside tuning tiles are
  erased); changing every test label leaves the frozen file unchanged
  (tested);
* ``evaluate`` needs every frozen region and no other, checks each SHA-256
  and split, and writes one result file for the whole set, never
  overwritten: one test pass for the set, not one per region;
* ``uncertainty`` resamples whole blocks *within* each region (stratified
  paired block bootstrap), so the region composition of the test set is
  kept in every resample; everything it uses was frozen.

Scope of every number: conditional on the observed regions and papyri.
"""

from __future__ import annotations

from dataclasses import dataclass
from pathlib import Path

import numpy as np

from . import engine
from . import external_maps as xm
from . import go_lock
from .metrics import average_precision_tied, binary_scores
from .spatial_uncertainty import _f05
from .tiles import Tile, spatial_split, tiles_mask

__all__ = [
    "WEIGHTINGS",
    "Region",
    "load_regions",
    "region_tiles",
    "check",
    "freeze",
    "evaluate",
    "uncertainty",
    "stratified_paired_bootstrap",
    "aggregate_f05",
    "load_external_maps",
]

WEIGHTINGS = ("pooled", "region", "papyrus")
COUNT_COLUMNS = ("tp", "fp", "fn", "tn")


# ---------------------------------------------------------------- regions --

@dataclass(frozen=True)
class Region:
    region_id: str
    papyrus_id: str
    data: engine.WindowData
    split: dict
    frame: str | None = None
    origin_yx: tuple[int, int] | None = None
    archive: str = "full"  # "tune": the tuning-only archive (labels kept on tuning tiles only)


def _region_split(config: dict, spec: dict) -> dict:
    split = spec.get("split", config.get("split"))
    if not isinstance(split, dict) or "tile" not in split:
        raise ValueError(f"region {spec.get('region_id')!r}: no split (region or top-level)")
    return split


def validate_regions_spec(config: dict) -> None:
    """Static checks of the ``regions`` list (no data read)."""
    regions = config.get("regions")
    if not isinstance(regions, list) or not regions:
        raise ValueError("config.regions must be a non-empty list")
    ids, shas = set(), set()
    for spec in regions:
        rid, pid = spec.get("region_id"), spec.get("papyrus_id")
        if not isinstance(rid, str) or not rid or not isinstance(pid, str) or not pid:
            raise ValueError("every region needs a non-empty region_id and papyrus_id")
        if rid in ids:
            raise ValueError(f"duplicate region_id {rid!r}")
        ids.add(rid)
        sha = spec.get("data_sha256")
        if not isinstance(sha, str) or len(sha) != 64:
            raise ValueError(f"region {rid!r}: data_sha256 (64 hex chars) is required")
        if sha in shas:
            raise ValueError(f"region {rid!r}: data file {sha[:12]}… is already used by another region")
        shas.add(sha)
        if ("tune_data_file" in spec) != ("tune_data_sha256" in spec):
            raise ValueError(f"region {rid!r}: give both tune_data_file and tune_data_sha256, or neither")
        if "tune_data_sha256" in spec:
            tsha = spec["tune_data_sha256"]
            if not isinstance(tsha, str) or len(tsha) != 64:
                raise ValueError(f"region {rid!r}: tune_data_sha256 (64 hex chars) is required")
            if tsha in shas or spec["tune_data_file"] == spec.get("data_file"):
                raise ValueError(f"region {rid!r}: the tuning archive must be its own file")
            shas.add(tsha)
        if ("frame" in spec) != ("origin_yx" in spec):
            raise ValueError(f"region {rid!r}: give both frame and origin_yx, or neither")
        _region_split(config, spec)
    declared = {"tune_data_file" in s for s in regions}
    if len(declared) > 1:
        raise ValueError("tuning-only archives must be declared for every region or for none "
                         "(one freeze reads one kind of archive)")
    n_pap = len({s["papyrus_id"] for s in regions})
    min_pap = config.get("min_papyri", 1)
    if not isinstance(min_pap, int) or isinstance(min_pap, bool) or min_pap < 1:
        raise ValueError("min_papyri must be an integer >= 1")
    if n_pap < min_pap:
        raise ValueError(f"{n_pap} distinct papyri < min_papyri = {min_pap}")
    weighting = config.get("selection", {}).get("weighting", "pooled")
    if weighting not in WEIGHTINGS:
        raise ValueError(f"selection.weighting must be one of {WEIGHTINGS}")
    xm.validate_manifest(config)  # external F1 maps (T29), static checks only


ARCHIVES = ("full", "tune")


def _uses_tune_archives(config: dict) -> bool:
    return any("tune_data_file" in s for s in config["regions"])  # all or none (validate_regions_spec)


def load_regions(config: dict, data_dir: Path | str = ".", archive: str = "full") -> list[Region]:
    """Load every region's window, checking each SHA-256 against the config.

    ``archive="tune"`` loads the tuning-only archives (``tune_data_file``,
    ``tune_data_sha256``: same volume and supervision, ink kept on tuning
    tiles only). When regions declare them, ``freeze`` must use them and
    ``evaluate`` checks the full archives against them.
    A missing file is an explicit error naming the region (never skipped).
    """
    if archive not in ARCHIVES:
        raise ValueError(f"archive must be one of {ARCHIVES}")
    validate_regions_spec(config)
    data_dir = Path(data_dir)
    out = []
    for spec in config["regions"]:
        if archive == "tune" and "tune_data_file" not in spec:
            raise ValueError(f"region {spec['region_id']!r}: no tuning-only archive declared")
        name, sha = ((spec["tune_data_file"], spec["tune_data_sha256"]) if archive == "tune"
                     else (spec["data_file"], spec["data_sha256"]))
        path = data_dir / name
        if not path.is_file():
            raise FileNotFoundError(f"region {spec['region_id']!r}: data file {path} is missing")
        data = engine.load_npz(path, sha)
        origin = spec.get("origin_yx")
        out.append(Region(spec["region_id"], spec["papyrus_id"], data, _region_split(config, spec),
                          spec.get("frame"), tuple(int(v) for v in origin) if origin else None, archive))
    return out


def _check_tune_archive(r: Region) -> None:
    """A tuning-only archive holds no ink label outside the frozen tuning tiles."""
    tune, _ = region_tiles(r)
    if (r.data.ink & ~tiles_mask(r.data.shape, tune)).any():
        raise ValueError(f"{r.region_id}: the tuning-only archive holds ink labels outside tuning tiles "
                         "(another split, or not a tuning-only archive)")


def _check_full_against_tune(full: Region, tune: Region) -> None:
    """The full archive must be the tuning archive plus the reserved labels, nothing else."""
    if full.data.volume.shape != tune.data.volume.shape or not np.array_equal(full.data.volume, tune.data.volume):
        raise ValueError(f"{full.region_id}: the full archive's volume differs from the frozen tuning archive")
    if not np.array_equal(full.data.supervision, tune.data.supervision):
        raise ValueError(f"{full.region_id}: the full archive's supervision differs from the tuning archive")
    m = tiles_mask(full.data.shape, region_tiles(full)[0])
    if not np.array_equal(full.data.ink[m], tune.data.ink[m]):
        raise ValueError(f"{full.region_id}: ink labels on tuning tiles differ between full and tuning archives")


def _explicit_tiles(rects, tile: int, shape, name: str) -> list[Tile]:
    tiles = []
    for r in rects:
        y0, x0, y1, x1 = (int(v) for v in r)
        if y1 - y0 != tile or x1 - x0 != tile:
            raise ValueError(f"{name}: rect {r} is not a {tile} x {tile} tile")
        if y0 < 0 or x0 < 0 or y1 > shape[0] or x1 > shape[1]:
            raise ValueError(f"{name}: rect {r} lies outside the window {tuple(shape)}")
        tiles.append(Tile(y0, y1, x0, x1))
    return tiles


def region_tiles(region: Region) -> tuple[list[Tile], list[Tile]]:
    """(tune, test) tiles of a region, in window coordinates."""
    split, shape = region.split, region.data.shape
    if "tune_rects_yxyx" in split or "test_rects_yxyx" in split:
        tile = int(split["tile"])
        tune = _explicit_tiles(split.get("tune_rects_yxyx", []), tile, shape, f"{region.region_id} tune")
        test = _explicit_tiles(split.get("test_rects_yxyx", []), tile, shape, f"{region.region_id} test")
        all_t = tune + test
        for i, a in enumerate(all_t):
            for b in all_t[i + 1:]:
                if _separation(a, b) < 0:
                    raise ValueError(f"{region.region_id}: tiles {a} and {b} overlap")
        if not tune and not test:
            raise ValueError(f"{region.region_id}: no tuning and no test tile")
        return tune, test
    tune, test = spatial_split(shape, split["tile"], test_fraction=split["test_fraction"],
                               axis=split["axis"], gap=split["gap"])
    if not tune or not test:
        raise ValueError(f"{region.region_id}: split gives {len(tune)} tuning and {len(test)} "
                         "test tiles; both must be > 0 for a band split")
    return tune, test


def _separation(a: Tile, b: Tile) -> int:
    """Chebyshev gap in pixels between two rectangles (negative = overlap)."""
    dy = max(b.y0 - a.y1, a.y0 - b.y1)
    dx = max(b.x0 - a.x1, a.x0 - b.x1)
    return max(dy, dx)


def _shift(t: Tile, origin) -> Tile:
    oy, ox = origin
    return Tile(t.y0 + oy, t.y1 + oy, t.x0 + ox, t.x1 + ox)


def _rects(tiles):
    return [[t.y0, t.x0, t.y1, t.x1] for t in tiles]


# AGENTS.md: never neighbouring pixels in tuning and test, even for a method
# with no spatial context (B1 only: radius 0).
MIN_SEPARATION_PX = 1


def check_geometry(regions: list[Region], radius: float) -> list[str]:
    """Refuse leaks between regions whose geometry is known; return notes.

    Within one region: band split -> gap >= radius (engine rule); explicit
    tiles -> every tuning tile at least 2 * radius from every test tile.
    Across regions of one frame: windows disjoint, and the same 2 * radius
    rule between any tuning tile and any test tile.
    """
    notes = []
    need = max(2 * radius, MIN_SEPARATION_PX)
    placed: dict[str, list] = {}
    for r in regions:
        tune, test = region_tiles(r)
        if "tune_rects_yxyx" in r.split or "test_rects_yxyx" in r.split:
            for a in tune:
                for b in test:
                    if _separation(a, b) < need:
                        raise ValueError(f"{r.region_id}: tuning tile {_rects([a])[0]} and test tile "
                                         f"{_rects([b])[0]} are closer than max(2 x radius, {MIN_SEPARATION_PX}) = {need:g} px")
        elif r.split["gap"] < max(radius, MIN_SEPARATION_PX):
            raise ValueError(f"{r.region_id}: split gap {r.split['gap']} px < max(largest context "
                             f"radius {radius:g} px, {MIN_SEPARATION_PX} px)")
        if r.frame is not None:
            h, w = r.data.shape
            box = _shift(Tile(0, h, 0, w), r.origin_yx)
            placed.setdefault(r.frame, []).append(
                (r, box, [_shift(t, r.origin_yx) for t in tune], [_shift(t, r.origin_yx) for t in test]))
    for frame, items in placed.items():
        for i, (ra, box_a, tune_a, test_a) in enumerate(items):
            for rb, box_b, tune_b, test_b in items[i + 1:]:
                if _separation(box_a, box_b) < 0:
                    raise ValueError(f"regions {ra.region_id!r} and {rb.region_id!r} overlap in frame "
                                     f"{frame!r}")
                for tu, te in ((tune_a, test_b), (tune_b, test_a)):
                    for a in tu:
                        for b in te:
                            if _separation(a, b) < need:
                                raise ValueError(
                                    f"regions {ra.region_id!r}/{rb.region_id!r}: a tuning tile and a test "
                                    f"tile are closer than {need:g} px in frame {frame!r}")
    by_pap: dict[str, list[Region]] = {}
    for r in regions:
        by_pap.setdefault(r.papyrus_id, []).append(r)
    for pap, rs in by_pap.items():
        if len(rs) > 1:
            frames = {r.frame for r in rs}
            if None in frames or len(frames) > 1:
                notes.append(f"papyrus {pap!r}: regions {[r.region_id for r in rs]} have no common frame; "
                             "overlap between them is not checkable by the engine (manifest audit T23)")
    return notes


# ---------------------------------------------------------- aggregation ---

def _fbeta_pr(tp, fp, fn) -> float:
    """F0.5 from precision/recall, as engine.best_threshold computes it."""
    p = tp / (tp + fp) if tp + fp else 0.0
    r = tp / (tp + fn) if tp + fn else 0.0
    return 1.25 * p * r / (0.25 * p + r) if (0.25 * p + r) else 0.0


def aggregate_f05(counts: dict[str, np.ndarray], papyrus_of: dict[str, str], weighting: str,
                  include: list[str] | None = None) -> float:
    """Aggregate F0.5 over regions. ``counts[region] = [tp, fp, fn, tn]``."""
    regions = include if include is not None else list(counts)
    if not regions:
        raise ValueError("no region to aggregate")
    if weighting == "pooled":
        tp, fp, fn, _ = np.sum([counts[r] for r in regions], axis=0)
        return _fbeta_pr(tp, fp, fn)
    if weighting == "region":
        return float(np.mean([_fbeta_pr(*counts[r][:3]) for r in regions]))
    if weighting == "papyrus":
        paps: dict[str, list] = {}
        for r in regions:
            paps.setdefault(papyrus_of[r], []).append(counts[r])
        return float(np.mean([_fbeta_pr(*np.sum(v, axis=0)[:3]) for v in paps.values()]))
    raise ValueError(f"unknown weighting {weighting!r}")


# --------------------------------------------------------------- freeze ---

def _tuning(region: Region):
    tune, _ = region_tiles(region)
    mask = tiles_mask(region.data.shape, tune) & region.data.supervision
    return region.data.ink & mask, mask  # labels outside tuning tiles erased


def _radius(config) -> float:
    return max(xm.candidate_radius(c, config) for c in xm.expand_candidates(config))


def _has_external(config: dict) -> bool:
    return any(c.get("source") == xm.SOURCE for c in xm.expand_candidates(config))


def _tile_masks(regions: list[Region]) -> dict:
    out = {}
    for r in regions:
        tune, test = region_tiles(r)
        out[r.region_id] = (tiles_mask(r.data.shape, tune), tiles_mask(r.data.shape, test))
    return out


def load_external_maps(config: dict, regions: list[Region], maps_dir: Path | str, phase: str) -> xm.LoadedMaps:
    """External F1 maps: phase ``tune`` for check/freeze, ``full`` for evaluate (T29)."""
    return xm.load_maps(config, regions, _tile_masks(regions), maps_dir, phase)


def _require_maps(config: dict, maps, phase: str, regions: list[Region]) -> None:
    if maps is None:
        if _has_external(config):
            raise ValueError(f"the grid has external maps: load them first (phase {phase!r})")
        return
    if maps.phase != phase:
        raise ValueError(f"external maps loaded for phase {maps.phase!r}, this step needs {phase!r}")
    if maps.manifest_sha256 != xm.manifest_digest(config):
        raise ValueError("external maps were loaded from another external_maps manifest")
    if maps.tiles_sha256 != xm.tiles_digest(_tile_masks(regions)):
        raise ValueError("external maps were validated against other tuning/test tiles "
                         "(split changed after loading): load them again")


def _score(r: Region, c: dict, cache: dict, maps) -> np.ndarray:
    if c.get("source") == xm.SOURCE:
        return maps.get(c["map_id"], r.region_id)
    return engine.score_map(r.data.volume, c, cache)


def check_papyrus_coverage(regions: list[Region], min_papyri: int) -> dict[str, dict[str, int]]:
    """Each papyrus scored on test must also be represented in tuning.

    Decided from geometry and the supervision masks only (which pixels are
    annotated), never from the ink labels: a papyrus counts on a side only if
    that side has supervised pixels, so a papyrus whose test tiles are all
    unsupervised cannot silently drop out of a ``min_papyri`` experiment.
    """
    cover: dict[str, dict[str, int]] = {}
    for r in regions:
        tune, test = region_tiles(r)
        sup = r.data.supervision
        c = cover.setdefault(r.papyrus_id, {"tune_tiles": 0, "test_tiles": 0,
                                            "tune_supervised_px": 0, "test_supervised_px": 0})
        c["tune_tiles"] += len(tune)
        c["test_tiles"] += len(test)
        c["tune_supervised_px"] += int((tiles_mask(r.data.shape, tune) & sup).sum()) if tune else 0
        c["test_supervised_px"] += int((tiles_mask(r.data.shape, test) & sup).sum()) if test else 0
    orphans = sorted(p for p, c in cover.items() if c["test_supervised_px"] and not c["tune_supervised_px"])
    if orphans:
        raise ValueError(f"papyri {orphans} have supervised test pixels but no supervised tuning pixel: "
                         "every test papyrus must also be represented in tuning")
    both = sorted(p for p, c in cover.items() if c["test_supervised_px"] and c["tune_supervised_px"])
    if len(both) < min_papyri:
        raise ValueError(f"{len(both)} papyri with supervised tuning and test pixels {both} "
                         f"< min_papyri = {min_papyri}")
    return cover


def check(regions: list[Region], config: dict, maps=None) -> dict:
    """Pre-flight report without reading any test label (nor any full external map)."""
    validate_regions_spec(config)
    if maps is not None:
        _require_maps(config, maps, "tune", regions)
    coverage = check_papyrus_coverage(regions, config.get("min_papyri", 1))
    candidates = xm.expand_candidates(config)
    plan = validate_uncertainty_plan(config)
    radius = _radius(config)
    for r in regions:
        for c in candidates:
            if c.get("source") == xm.SOURCE:
                continue
            z0, z1 = c["layers"]
            if not 0 <= z0 < z1 <= r.data.volume.shape[0]:
                raise ValueError(f"{r.region_id}: candidate {c['order']} layers {c['layers']} outside "
                                 f"Z = {r.data.volume.shape[0]}")
    notes = check_geometry(regions, radius)
    rows, warnings = [], []
    for r in regions:
        tune, test = region_tiles(r)
        labels, mask = _tuning(r)
        test_sup = [int(r.data.supervision[t.slice()].sum()) for t in test]
        row = {"region_id": r.region_id, "papyrus_id": r.papyrus_id, "data_sha256": r.data.sha256,
               "shape": list(r.data.shape), "tune_tiles": len(tune), "test_tiles": len(test),
               "test_tiles_supervised": sum(1 for n in test_sup if n),
               "tune_supervised_px": int(mask.sum()), "tune_ink_px": int(labels.sum()),
               "test_supervised_px": int(sum(test_sup))}
        if tune and not labels.any():
            warnings.append(f"{r.region_id}: tuning tiles contain no annotated ink")
        if test and not any(test_sup):
            warnings.append(f"{r.region_id}: test tiles contain no supervised pixel")
        if plan is not None and test:
            for k in plan["block_tiles"]:
                nb = len(engine._group_tiles(_rects([t for t, n in zip(test, test_sup) if n]),
                                             int(r.split["tile"]), k))
                if nb < 2:
                    warnings.append(f"{r.region_id}: block_tiles={k} gives {nb} supervised test block(s); "
                                    "its contribution cannot vary in the bootstrap")
        rows.append(row)
    if sum(x["tune_ink_px"] for x in rows) == 0:
        warnings.append("no annotated ink in any tuning tile: freeze will refuse")
    if sum(x["test_supervised_px"] for x in rows) == 0:
        warnings.append("no supervised test pixel in any region: evaluate will refuse")
    return {"experiment": config["experiment"], "papyri": sorted({r.papyrus_id for r in regions}),
            "papyrus_coverage": coverage, "candidates": len(candidates), "max_context_radius_px": radius, "regions": rows,
            "geometry_notes": notes, "warnings": warnings}


def validate_uncertainty_plan(config: dict) -> dict | None:
    """Engine plan + optional ``weighting`` (default: the selection weighting)."""
    named = [{"method": b.get("name")} if b.get("method") == xm.SOURCE else b for b in config["grid"]]
    plan = engine.validate_uncertainty_plan({**config, "grid": named})  # external blocks by their name
    if plan is not None:
        w = plan.get("weighting", config.get("selection", {}).get("weighting", "pooled"))
        if w not in WEIGHTINGS:
            raise ValueError(f"uncertainty.weighting must be one of {WEIGHTINGS}")
    return plan


def _counts_at(scores: np.ndarray, labels: np.ndarray, thresholds: np.ndarray) -> np.ndarray:
    """[n_thr, 4] counts of prediction ``score > t`` for every threshold."""
    pos, neg = np.sort(scores[labels]), np.sort(scores[~labels])
    tp = pos.size - np.searchsorted(pos, thresholds, side="right")
    fp = neg.size - np.searchsorted(neg, thresholds, side="right")
    return np.stack([tp, fp, pos.size - tp, neg.size - fp], axis=1).astype(np.int64)


def freeze(regions: list[Region], config: dict, maps=None) -> dict:
    """One common selection (configuration + threshold per method) on tuning pixels only."""
    go_lock.required(config)  # a misspelt "go_lock" value fails at freeze, not at the test
    validate_regions_spec(config)
    validate_uncertainty_plan(config)
    if [r.region_id for r in regions] != [s["region_id"] for s in config["regions"]]:
        raise ValueError("regions given do not match config.regions (same ids, same order)")
    _require_maps(config, maps, "tune", regions)
    weighting = config.get("selection", {}).get("weighting", "pooled")
    candidates = xm.expand_candidates(config)
    radius = _radius(config)
    notes = check_geometry(regions, radius)
    tuning = {r.region_id: _tuning(r) for r in regions}
    sel = [r for r in regions if tuning[r.region_id][1].any()]
    if not sel or not any(tuning[r.region_id][0].any() for r in sel):
        raise ValueError("tuning tiles contain no annotated ink: selection suspended (protocol)")
    if weighting != "pooled":  # mean-of-ratios needs ink in each contributing region
        empty = [r.region_id for r in sel if not tuning[r.region_id][0].any()]
        if empty:
            raise ValueError(f"weighting {weighting!r}: tuning regions without annotated ink {empty}; "
                             "declare them test-only or use pooled")
    if weighting == "papyrus":  # T22 contract: every papyrus is in tuning AND test
        tuned = {r.papyrus_id for r in sel if tuning[r.region_id][0].any()}
        tested = {r.papyrus_id for r in regions if region_tiles(r)[1]}
        missing = sorted({r.papyrus_id for r in regions} - tuned)
        untested = sorted({r.papyrus_id for r in regions} - tested)
        if missing or untested:
            raise ValueError(f"weighting 'papyrus': papyri without annotated tuning ink {missing}, "
                             f"papyri without test tiles {untested}; each papyrus needs both")
    check_papyrus_coverage(regions, config.get("min_papyri", 1))  # any weighting
    if _uses_tune_archives(config):
        if any(r.archive != "tune" for r in regions):
            raise ValueError("regions declare tuning-only archives: freeze must load them (archive='tune')")
        for r in regions:
            _check_tune_archive(r)
    elif any(r.archive != "full" for r in regions):
        raise ValueError("tuning-only archives loaded but not declared in config.regions")
    papyrus_of = {r.region_id: r.papyrus_id for r in regions}
    n_thr = int(config.get("threshold_percentiles", 99))
    caches = {r.region_id: {} for r in regions}
    tried, best, best_f = [], {}, {}
    for c in candidates:
        per = {}
        for r in sel:
            labels, mask = tuning[r.region_id]
            per[r.region_id] = (_score(r, c, caches[r.region_id], maps)[mask], labels[mask])
        pooled = np.concatenate([s for s, _ in per.values()])
        thresholds = np.percentile(pooled, np.arange(1, n_thr + 1))
        counts = {rid: _counts_at(s, lab, thresholds) for rid, (s, lab) in per.items()}
        best_t, best_fc = float(thresholds[0]), -1.0
        for i, t in enumerate(thresholds):
            f = aggregate_f05({rid: v[i] for rid, v in counts.items()}, papyrus_of, weighting)
            if f > best_fc + 1e-12:
                best_t, best_fc = float(t), float(f)
        row = {**c, "context_radius_px": xm.candidate_radius(c, config), "threshold": best_t,
               "tune_f05": round(best_fc, 6)}
        tried.append(row)
        if c["method"] not in best_f or best_fc > best_f[c["method"]] + 1e-12:
            best_f[c["method"]], best[c["method"]] = best_fc, row
    sel_ids = {r.region_id for r in sel}
    regions_out = []
    for r in regions:
        tune, test = region_tiles(r)
        labels, mask = tuning[r.region_id]
        spec = next(s for s in config["regions"] if s["region_id"] == r.region_id)
        loaded = spec["tune_data_sha256"] if r.archive == "tune" else spec["data_sha256"]
        if r.data.sha256 != loaded:
            raise ValueError(f"{r.region_id}: the archive loaded is not the one config.regions declares (SHA-256)")
        regions_out.append({"region_id": r.region_id, "papyrus_id": r.papyrus_id,
                            # basenames, as engine.load_npz records them (the auditor checks this)
                            "data_file": Path(spec["data_file"]).name, "data_sha256": spec["data_sha256"],
                            "tune_data_file": (Path(spec["tune_data_file"]).name
                                               if spec.get("tune_data_file") else None),
                            "tune_data_sha256": spec.get("tune_data_sha256"),
                            "archive_at_freeze": r.archive,
                            "frame": r.frame, "origin_yx": list(r.origin_yx) if r.origin_yx else None,
                            "split": r.split, "tile_px": int(r.split["tile"]),
                            "tune_rects_yxyx": _rects(tune), "test_rects_yxyx": _rects(test),
                            "tune_supervised_px": int(mask.sum()), "tune_ink_px": int(labels.sum()),
                            "used_for_selection": r.region_id in sel_ids})
    return {
        "experiment": config["experiment"],
        "engine": "multiregion",
        "code_commit_at_freeze": engine.git_hash(),
        "code_dirty_at_freeze": engine.git_dirty(),
        "config": config,
        "max_context_radius_px": radius,
        "external_maps_manifest_sha256": xm.manifest_digest(config) if _has_external(config) else None,
        "weighting": weighting,
        "regions": regions_out,
        "geometry_notes": notes,
        "selection_rule": f"max {weighting} full-precision F0.5 on tuning pixels of all regions; "
                          f"common thresholds at percentiles 1..{n_thr} of the pooled tuning scores; "
                          "prediction = score > threshold; first candidate in listed order wins ties",
        "selected": best,
        "all_candidates_in_order": tried,
        "dependency_versions": engine._versions(),
    }


def frozen_digest(frozen: dict) -> str:
    return engine.frozen_digest(frozen)


# ------------------------------------------------------------- evaluate ---

def evaluate(regions: list[Region], frozen: dict, out: Path | str | None = None, *,
             maps=None, tune_regions: list[Region] | None = None, go_pass=None) -> dict:
    """Score the frozen selection once on the test tiles of every region together.

    A freeze whose config says ``"go_lock": "required"`` is scored only with
    the ``go_lock.LockPass`` that ``go_lock.run_once`` hands over after its
    claim (``scripts/go_lock.py evaluate``); any other call is refused here,
    before a score is computed.
    """
    lock = go_lock.require_pass(frozen, out, go_pass)
    if out is not None and Path(out).exists():
        raise FileExistsError(f"{out} already exists: the test set has already been scored")
    _require_maps(frozen["config"], maps, "full", regions)
    if maps is not None and maps.manifest_sha256 != frozen.get("external_maps_manifest_sha256"):
        raise ValueError("external maps differ from the manifest recorded at freeze")
    ext_maps = maps  # the name ``maps`` is reused below for score maps
    fr = {x["region_id"]: x for x in frozen["regions"]}
    given = [r.region_id for r in regions]
    if given != [x["region_id"] for x in frozen["regions"]]:
        raise ValueError(f"evaluate needs exactly the frozen regions {list(fr)} in order, got {given}")
    check_papyrus_coverage(regions, frozen["config"].get("min_papyri", 1))  # before any score
    if any(r.archive != "full" for r in regions):
        raise ValueError("evaluate scores the full archives (archive='full')")
    if any(f.get("tune_data_sha256") for f in frozen["regions"]):
        if tune_regions is None:
            raise ValueError("the freeze used tuning-only archives: pass them as tune_regions to check "
                             "the full archives against them")
        tr = {t.region_id: t for t in tune_regions}
        for r in regions:
            t = tr.get(r.region_id)
            if t is None or t.archive != "tune" or t.data.sha256 != fr[r.region_id]["tune_data_sha256"]:
                raise ValueError(f"{r.region_id}: tuning archive missing or different from the frozen one")
            _check_full_against_tune(r, t)
    for r in regions:
        f = fr[r.region_id]
        if r.data.sha256 != f["data_sha256"]:
            raise ValueError(f"{r.region_id}: data file does not match the frozen selection (SHA-256)")
        if r.papyrus_id != f["papyrus_id"] or r.split != f["split"]:
            raise ValueError(f"{r.region_id}: papyrus or split differs from the frozen one")
        origin = list(r.origin_yx) if r.origin_yx else None
        if r.frame != f.get("frame") or origin != f.get("origin_yx"):
            raise ValueError(f"{r.region_id}: frame or origin_yx differs from the frozen one")
        tune, test = region_tiles(r)
        if _rects(test) != f["test_rects_yxyx"] or _rects(tune) != f["tune_rects_yxyx"]:
            raise ValueError(f"{r.region_id}: tiles differ from the frozen ones")
    weighting = frozen["weighting"]
    methods = ["all_no_ink", "all_ink", *frozen["selected"]]
    per_region, blocks_out = [], []
    region_counts = {m: {} for m in methods}
    pooled_scores = {m: ([], []) for m in methods}  # (truth, score) on test pixels, for AP
    n_total = n_ink_total = 0
    for r in regions:
        _, test = region_tiles(r)
        d = r.data
        test_eval = tiles_mask(d.shape, test) & d.supervision
        if not test_eval.any():
            per_region.append({"region_id": r.region_id, "papyrus_id": r.papyrus_id, "test_pixels": 0})
            continue
        preds = {"all_no_ink": np.zeros(d.shape, bool), "all_ink": np.ones(d.shape, bool)}
        maps = {"all_no_ink": np.zeros(d.shape), "all_ink": np.ones(d.shape)}
        cache: dict = {}
        for m, c in frozen["selected"].items():
            maps[m] = _score(r, c, cache, ext_maps)
            preds[m] = maps[m] > c["threshold"]
        n_ink = int((d.ink & test_eval).sum())
        scores = {}
        for m in methods:
            row = binary_scores(preds[m], d.ink, test_eval)
            if m in frozen["selected"]:
                row["ap"] = average_precision_tied(d.ink[test_eval], maps[m][test_eval]) if n_ink else None
            scores[m] = row
            region_counts[m][r.region_id] = np.array([row[k] for k in COUNT_COLUMNS], dtype=np.int64)
            pooled_scores[m][0].append(d.ink[test_eval])
            pooled_scores[m][1].append(maps[m][test_eval])
        sup_tiles = [t for t in test if d.supervision[t.slice()].any()]
        counts = {}
        for m in methods:
            rows = []
            for t in sup_tiles:
                rr = binary_scores(preds[m][t.slice()], d.ink[t.slice()], test_eval[t.slice()])
                rows.append([int(rr[k]) for k in COUNT_COLUMNS])
            if np.asarray(rows).sum(axis=0).tolist() != region_counts[m][r.region_id].tolist():
                raise AssertionError(f"{r.region_id}/{m}: per-tile counts do not add up")
            counts[m] = rows
        n = int(test_eval.sum())
        n_total += n
        n_ink_total += n_ink
        per_region.append({"region_id": r.region_id, "papyrus_id": r.papyrus_id, "test_pixels": n,
                           "test_ink_pixels": n_ink, "test_prevalence": round(n_ink / n, 6),
                           "scores": scores})
        blocks_out.append({"region_id": r.region_id, "papyrus_id": r.papyrus_id,
                           "tile_px": int(r.split["tile"]), "tiles_yxyx": _rects(sup_tiles),
                           "test_tiles_without_supervision": len(test) - len(sup_tiles),
                           "counts": counts})
    if n_total == 0:
        raise ValueError("test set is empty in every region: no score (protocol)")
    scored = [x["region_id"] for x in per_region if x["test_pixels"]]
    papyrus_of = {r.region_id: r.papyrus_id for r in regions}
    pooled, by_papyrus, aggregate = {}, {}, {}
    for m in methods:
        tot = np.sum([region_counts[m][rid] for rid in scored], axis=0)
        row = binary_scores_from_counts(tot)
        if m in frozen["selected"]:
            truth = np.concatenate(pooled_scores[m][0])
            row["ap"] = average_precision_tied(truth, np.concatenate(pooled_scores[m][1])) if truth.any() else None
        pooled[m] = row
        aggregate[m] = round(aggregate_f05(region_counts[m], papyrus_of, weighting, scored), 6)
        for pap in sorted({papyrus_of[rid] for rid in scored}):
            rs = [rid for rid in scored if papyrus_of[rid] == pap]
            by_papyrus.setdefault(pap, {})[m] = binary_scores_from_counts(
                np.sum([region_counts[m][rid] for rid in rs], axis=0))
    result = {
        "experiment": frozen["experiment"],
        "engine": "multiregion",
        **({"go_lock": lock} if lock is not None else {}),
        "frozen_commit": frozen["code_commit_at_freeze"],
        "frozen_sha256": frozen_digest(frozen),
        "code_commit_at_evaluation": engine.git_hash(),
        "code_dirty_at_evaluation": engine.git_dirty(),
        "data_sha256": {r.region_id: r.data.sha256 for r in regions},
        "weighting": weighting,
        "test_pixels": n_total,
        "test_ink_pixels": n_ink_total,
        "test_prevalence": round(n_ink_total / n_total, 6),
        "aggregate_f05": aggregate,
        "pooled": pooled,
        "by_papyrus": by_papyrus,
        "by_region": per_region,
        "block_counts": {"columns": list(COUNT_COLUMNS), "regions": blocks_out},
        "dependency_versions": engine._versions(),
    }
    engine._write_once(result, out)
    return result


def binary_scores_from_counts(c) -> dict:
    tp, fp, fn, tn = (int(v) for v in c)
    p = tp / (tp + fp) if tp + fp else 0.0
    r = tp / (tp + fn) if tp + fn else 0.0
    f1 = 2 * p * r / (p + r) if p + r else 0.0
    return {"tp": tp, "fp": fp, "fn": fn, "tn": tn, "precision": p, "recall": r, "f1": f1,
            "f05": _fbeta_pr(tp, fp, fn)}


# ---------------------------------------------------------- uncertainty ---

def stratified_paired_bootstrap(candidate: dict[str, np.ndarray], reference: dict[str, np.ndarray],
                                papyrus_of: dict[str, str], weighting: str, *, seed: int,
                                n_resamples: int) -> dict:
    """Paired block bootstrap, blocks resampled within each region.

    ``candidate[region]`` / ``reference[region]``: [n_blocks, 4] counts of the
    same blocks in the same order. Regions are drawn in the given order from
    one generator; with one region and ``pooled`` this is exactly
    ``spatial_uncertainty.paired_block_f05``.
    """
    if list(candidate) != list(reference):
        raise ValueError("paired methods must contain the same regions in the same order")
    if not isinstance(n_resamples, int) or n_resamples < 100:
        raise ValueError("n_resamples must be an integer >= 100")
    for rid in candidate:
        a, b = np.asarray(candidate[rid]), np.asarray(reference[rid])
        if a.shape != b.shape or a.ndim != 2 or a.shape[1] != 4 or len(a) == 0:
            raise ValueError(f"{rid}: blocks differ between methods or are empty")
        if (not np.array_equal(a[:, 0] + a[:, 2], b[:, 0] + b[:, 2])
                or not np.array_equal(a[:, 1] + a[:, 3], b[:, 1] + b[:, 3])):
            raise ValueError(f"{rid}: paired blocks must share positive and negative truth totals")
        if (a.sum(axis=1) == 0).any():
            raise ValueError(f"{rid}: blocks must contain supervised pixels")

    def stat(ca, cb):
        if weighting == "pooled":  # same formula as spatial_uncertainty
            return float(_f05(sum(ca.values())) - _f05(sum(cb.values())))
        return (aggregate_f05(ca, papyrus_of, weighting)
                - aggregate_f05(cb, papyrus_of, weighting))

    full_a = {k: np.asarray(v, np.int64).sum(axis=0) for k, v in candidate.items()}
    full_b = {k: np.asarray(v, np.int64).sum(axis=0) for k, v in reference.items()}
    rng = np.random.default_rng(seed)
    diffs = np.empty(n_resamples)
    arr_a = {k: np.asarray(v, np.int64) for k, v in candidate.items()}
    arr_b = {k: np.asarray(v, np.int64) for k, v in reference.items()}
    for i in range(n_resamples):
        sa, sb = {}, {}
        for rid in arr_a:
            n = len(arr_a[rid])
            ix = rng.integers(0, n, size=n)
            sa[rid], sb[rid] = arr_a[rid][ix].sum(axis=0), arr_b[rid][ix].sum(axis=0)
        diffs[i] = stat(sa, sb)
    lo, hi = np.quantile(diffs, [0.025, 0.975])
    return {"delta_f05": stat(full_a, full_b), "percentile_95": [float(lo), float(hi)],
            "n_blocks": {k: len(v) for k, v in arr_a.items()}, "n_resamples": n_resamples,
            "seed": seed, "weighting": weighting}


def _regroup(block_region: dict, k: int, method: str) -> np.ndarray:
    groups = engine._group_tiles(block_region["tiles_yxyx"], block_region["tile_px"], k)
    c = np.asarray(block_region["counts"][method], dtype=np.int64)
    return np.stack([c[g].sum(axis=0) for g in groups])


def uncertainty(frozen: dict, scores: dict, out: Path | str | None = None) -> dict:
    """Run the pre-registered stratified paired block bootstrap on stored counts."""
    if out is not None and Path(out).exists():
        raise FileExistsError(f"{out} already exists")
    plan = validate_uncertainty_plan(frozen["config"])
    if plan is None:
        raise ValueError("the frozen config has no uncertainty plan: nothing was pre-registered")
    if scores.get("frozen_sha256") != frozen_digest(frozen):
        raise ValueError("scores do not come from this frozen selection (frozen SHA-256 differs)")
    weighting = plan.get("weighting", frozen["weighting"])
    papyrus_of = {x["region_id"]: x["papyrus_id"] for x in frozen["regions"]}
    pairs = [("primary", plan["primary"])] + [("secondary", p) for p in plan.get("secondary", [])]
    analyses = []
    for k in plan["block_tiles"]:
        blocks = scores["block_counts"]["regions"]
        for role, (cand, ref) in pairs:
            a = {b["region_id"]: _regroup(b, k, cand) for b in blocks}
            bb = {b["region_id"]: _regroup(b, k, ref) for b in blocks}
            row = {"role": role, "candidate": cand, "reference": ref, "block_tiles": k,
                   "n_blocks_total": int(sum(len(v) for v in a.values()))}
            row.update(stratified_paired_bootstrap(a, bb, papyrus_of, weighting, seed=plan["seed"],
                                                   n_resamples=plan["n_resamples"]))
            row["by_region"] = {
                rid: {"delta_f05": float(_f05(a[rid].sum(axis=0)) - _f05(bb[rid].sum(axis=0))),
                      "n_blocks": len(a[rid])} for rid in a}
            lo, hi = row["percentile_95"]
            row["reading"] = ("interval above zero" if lo > 0 else
                              "interval below zero" if hi < 0 else "interval contains zero")
            if row["n_blocks_total"] < engine.MIN_BLOCKS_WARNING:
                row["warning"] = f"fewer than {engine.MIN_BLOCKS_WARNING} blocks: crude interval"
            analyses.append(row)
    result = {
        "experiment": frozen["experiment"],
        "engine": "multiregion",
        "frozen_commit": frozen["code_commit_at_freeze"],
        "frozen_sha256": scores["frozen_sha256"],
        "code_commit_at_uncertainty": engine.git_hash(),
        "code_dirty_at_uncertainty": engine.git_dirty(),
        "plan": plan,
        "weighting": weighting,
        "scope": "descriptive, conditional on these regions, papyri and block definition; blocks "
                 "resampled within each region; says nothing about other papyri or scrolls",
        "analyses": analyses,
    }
    engine._write_once(result, out)
    return result
