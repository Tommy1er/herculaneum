"""Reproducible holdout window selection, blockwise acquisition, and anti-leakage utilities (T17).

This module provides:
- deterministic geometric + supervision window selection (never reads ink labels);
- deterministic `.npz` serialization (fixed ZIP metadata so the file SHA-256 is
  bit-for-bit reproducible across runs and machines, compatible with ``engine.load_npz``);
- blockwise zarr acquisition with grid/domain checks and RAM/time accounting;
- tuning-only artifact helpers (tuning-only `.npz` and alignment overlay) that
  strictly erase everything outside the tuning tiles so test ink labels are
  never inspected, counted, or rendered before freeze.
"""

from __future__ import annotations

import datetime as dt
import hashlib
import io
import os
import sys
import time
import zipfile
from importlib import metadata
from pathlib import Path
from typing import Any

try:
    import resource
except ImportError:  # Windows
    resource = None  # type: ignore[assignment]

import numpy as np

from .engine import file_sha256
from .tiles import Tile, spatial_split, tiles_mask

DEFAULT_SEGMENT_URL = (
    "https://huggingface.co/buckets/scrollprize/datasets/resolve/"
    "ink/phercparis4/w00_20231016151002"
)
DEFAULT_SEGMENT_ID = "w00_20231016151002"
H001_WINDOW_YXYX = (3584, 5632, 24192, 27264)

LICENSE_AND_ATTRIBUTION = (
    "CC BY-NC 4.0 (https://creativecommons.org/licenses/by-nc/4.0/), per "
    "https://scrollprize.org/data. PHerc. Paris 4 (Scroll 1) is part of the "
    "EduceLab-Scrolls dataset, copyright EduceLab/University of Kentucky, used "
    "under the permission granted to Vesuvius Challenge. Cite: Parsons, S., "
    "Parker, C. S., Chapman, C., Hayashida, M., & Seales, W. B. (2023). "
    "EduceLab-Scrolls: Verifiable Recovery of Text from Herculaneum Papyri using "
    "X-ray CT. arXiv:2304.02084. Derived preview files (alignment_tune*.png) "
    "carry the same terms and are not covered by the repository MIT license."
)

FIXED_ZIP_DATE = (2026, 1, 1, 0, 0, 0)


def array_sha256(array: np.ndarray) -> str:
    """SHA-256 hex digest of a C-contiguous view of ``array``."""
    return hashlib.sha256(np.ascontiguousarray(array).tobytes()).hexdigest()


def peak_rss_mb() -> float | None:
    """Return peak resident set size in MiB on POSIX, or None on Windows."""
    if resource is None:
        return None
    raw = resource.getrusage(resource.RUSAGE_SELF).ru_maxrss
    if sys.platform == "darwin":
        return raw / (1024.0 * 1024.0)
    return raw / 1024.0


def boxes_clear(
    box_a: tuple[int, int, int, int],
    box_b: tuple[int, int, int, int],
    clearance: int,
) -> bool:
    """Return True if two (y0, y1, x0, x1) boxes are separated by at least ``clearance`` px.

    Separation is measured as Chebyshev clearance between bounding boxes: at least
    one axis must have a non-overlapping gap >= ``clearance``.
    """
    if clearance < 0:
        raise ValueError("clearance must be >= 0")
    ay0, ay1, ax0, ax1 = box_a
    by0, by1, bx0, bx1 = box_b
    return (
        ay1 <= by0 - clearance
        or ay0 >= by1 + clearance
        or ax1 <= bx0 - clearance
        or ax0 >= bx1 + clearance
    )


def select_disjoint_window(
    coarse_supervision: np.ndarray,
    *,
    full_shape_hw: tuple[int, int],
    scale: int,
    window_hw: tuple[int, int],
    step: int,
    excluded_boxes_yxyx: list[tuple[int, int, int, int]],
    clearance_px: int,
    positive_value: int = 255,
) -> tuple[int, int]:
    """Select the first 100%-supervised window in row-major order disjoint from excluded boxes.

    Operates strictly on the supervision mask; ink labels are never passed or read.
    Returns ``(y0, x0)`` in full-resolution coordinates.
    """
    if coarse_supervision.ndim != 2:
        raise ValueError(f"coarse_supervision must be 2D, got {coarse_supervision.shape}")
    full_h, full_w = full_shape_hw
    wh, ww = window_hw
    if wh % scale != 0 or ww % scale != 0 or step % scale != 0:
        raise ValueError("window_hw and step must be multiples of scale")
    sh, sw = wh // scale, ww // scale
    target_sum = sh * sw

    binary = (coarse_supervision == positive_value).astype(np.int32)
    integral = np.pad(binary, ((1, 0), (1, 0))).cumsum(axis=0).cumsum(axis=1)

    for y0 in range(0, full_h - wh + 1, step):
        y1 = y0 + wh
        sy0, sy1 = y0 // scale, y1 // scale
        if sy1 > coarse_supervision.shape[0]:
            continue
        for x0 in range(0, full_w - ww + 1, step):
            x1 = x0 + ww
            sx0, sx1 = x0 // scale, x1 // scale
            if sx1 > coarse_supervision.shape[1]:
                continue
            cand = (y0, y1, x0, x1)
            if not all(boxes_clear(cand, ex, clearance_px) for ex in excluded_boxes_yxyx):
                continue
            total = int(
                integral[sy1, sx1]
                - integral[sy0, sx1]
                - integral[sy1, sx0]
                + integral[sy0, sx0]
            )
            if total == target_sum:
                return y0, x0

    raise ValueError(
        f"no 100%-supervised window of size {window_hw} found with clearance >= {clearance_px} px"
    )


def write_deterministic_npz(
    path: Path | str,
    *,
    volume: np.ndarray,
    ink: np.ndarray,
    supervision: np.ndarray,
    compress: bool = True,
) -> str:
    """Write a bit-for-bit deterministic ``.npz`` archive and return its file SHA-256.

    ``np.savez_compressed`` embeds the current wall-clock timestamp in ZIP headers,
    causing different file SHA-256 digests on identical data. Fixing ``ZipInfo.date_time``
    and entry order makes the archive hash reproducible across runs and machines,
    while remaining 100% readable by ``np.load`` and ``herculaneum.engine.load_npz``.
    """
    path = Path(path)
    path.parent.mkdir(parents=True, exist_ok=True)
    compression = zipfile.ZIP_DEFLATED if compress else zipfile.ZIP_STORED
    arrays = [
        ("volume.npy", np.ascontiguousarray(volume)),
        ("ink.npy", np.ascontiguousarray(ink)),
        ("supervision.npy", np.ascontiguousarray(supervision)),
    ]
    with zipfile.ZipFile(path, mode="w", compression=compression, compresslevel=6) as zf:
        for member_name, arr in arrays:
            buf = io.BytesIO()
            np.lib.format.write_array(buf, arr, allow_pickle=False)
            info = zipfile.ZipInfo(filename=member_name, date_time=FIXED_ZIP_DATE)
            info.create_system = 3  # Unix/Linux, fixed across platforms (Codex P2)
            info.compress_type = compression
            info.external_attr = 0o644 << 16
            zf.writestr(info, buf.getvalue())
    return file_sha256(path)


from collections.abc import MutableMapping


class StrictHTTPZarrStore(MutableMapping):
    """Fail-closed read-only HTTP Zarr store with automatic retries.

    ``zarr`` 2.x with ``fsspec`` defaults to ``on_error="omit"`` during batched
    chunk reads, silently replacing transient HTTP 429/5xx/timeout errors with
    ``fill_value = 0``. This store uses ``requests.Session`` with retries and
    raises ``KeyError`` ONLY on genuine HTTP 404 (unwritten chunk); any other
    HTTP status or transport error raises ``RuntimeError``.
    """

    def __init__(
        self,
        base_url: str,
        *,
        timeout: float = 30.0,
        max_retries: int = 5,
        max_workers: int = 8,
    ) -> None:
        import requests
        from requests.adapters import HTTPAdapter
        from urllib3.util.retry import Retry

        self.base_url = base_url.rstrip("/")
        self.timeout = timeout
        self.max_workers = max_workers
        self._session = requests.Session()
        retry = Retry(
            total=max_retries,
            connect=max_retries,
            read=max_retries,
            status=max_retries,
            backoff_factor=0.5,
            status_forcelist=(429, 500, 502, 503, 504),
            allowed_methods=frozenset({"GET", "HEAD"}),
        )
        adapter = HTTPAdapter(max_retries=retry, pool_connections=max_workers * 2, pool_maxsize=max_workers * 2)
        self._session.mount("https://", adapter)
        self._session.mount("http://", adapter)

    def __getitem__(self, key: str) -> bytes:
        url = f"{self.base_url}/{key.lstrip('/')}"
        resp = self._session.get(url, timeout=self.timeout)
        if resp.status_code == 404:
            raise KeyError(key)
        if resp.status_code != 200:
            raise RuntimeError(f"HTTP {resp.status_code} fetching Zarr key {key!r} from {url}")
        return resp.content

    def getitems(self, keys, *, contexts=None) -> dict[str, bytes]:
        """Fetch multiple Zarr keys concurrently while failing closed on non-404 errors."""
        from concurrent.futures import ThreadPoolExecutor

        def _fetch_one(k: str) -> tuple[str, bytes | None]:
            try:
                return k, self[k]
            except KeyError:
                return k, None

        out: dict[str, bytes] = {}
        with ThreadPoolExecutor(max_workers=self.max_workers) as pool:
            for k, val in pool.map(_fetch_one, keys):
                if val is not None:
                    out[k] = val
        return out

    def __setitem__(self, key: str, value: bytes) -> None:
        raise PermissionError("StrictHTTPZarrStore is read-only")

    def __delitem__(self, key: str) -> None:
        raise PermissionError("StrictHTTPZarrStore is read-only")

    def __contains__(self, key: object) -> bool:
        if not isinstance(key, str):
            return False
        url = f"{self.base_url}/{key.lstrip('/')}"
        resp = self._session.head(url, timeout=self.timeout, allow_redirects=True)
        if resp.status_code == 404:
            return False
        if resp.status_code != 200:
            raise RuntimeError(f"HTTP {resp.status_code} checking Zarr key {key!r} at {url}")
        return True

    def __iter__(self):
        return iter(())

    def __len__(self) -> int:
        return 0


def open_strict_http_zarr(url: str, *, timeout: float = 30.0, max_retries: int = 5) -> Any:
    """Open a remote Zarr array over HTTP with fail-closed chunk error handling."""
    import zarr

    return zarr.open_array(StrictHTTPZarrStore(url, timeout=timeout, max_retries=max_retries), mode="r")


def ct_zero_block_diagnostic(
    volume: np.ndarray,
    split: dict[str, Any],
) -> dict[str, Any]:
    """Count all-zero tile blocks across all Z layers using CT volume ONLY.

    Never reads ink labels; safe to run before freeze to detect silent chunk
    corruption or empty CT regions.
    """
    from .tiles import grid_tiles

    shape = volume.shape[1:]
    tile_px = int(split["tile"])
    tune, test = spatial_split(
        shape,
        tile_px,
        test_fraction=split["test_fraction"],
        axis=split["axis"],
        gap=split["gap"],
    )
    all_tiles = grid_tiles(shape, tile_px)
    tune_set, test_set = set(tune), set(test)
    gap_tiles = [t for t in all_tiles if t not in tune_set and t not in test_set]

    def _zero_rects(tiles: list[Tile]) -> list[list[int]]:
        return [
            [int(t.y0), int(t.y1), int(t.x0), int(t.x1)]
            for t in tiles
            if int(volume[:, t.y0:t.y1, t.x0:t.x1].max()) == 0
        ]

    tz, gz, ez = _zero_rects(tune), _zero_rects(gap_tiles), _zero_rects(test)
    return {
        "tile_px": tile_px,
        "tune_all_zero_blocks": len(tz),
        "gap_all_zero_blocks": len(gz),
        "test_all_zero_blocks": len(ez),
        "total_all_zero_blocks": len(tz) + len(gz) + len(ez),
        "all_zero_rects_local_yxyx": {"tune": tz, "gap": gz, "test": ez},
        "ink_labels_accessed": False,
    }


def validate_label_plane(stack: np.ndarray, name: str) -> tuple[np.ndarray, str]:
    """Validate a 3D label stack (Z, H, W) and extract its 2D boolean plane.

    Checks only binary value domain ``{0, 255}`` and layer occupancy; never logs
    or summarizes pixel counts.
    """
    if stack.ndim != 3:
        raise ValueError(f"{name}: expected 3D array (Z, H, W), got {stack.shape}")
    values = np.unique(stack)
    if not set(values.tolist()) <= {0, 255}:
        raise ValueError(f"{name}: unexpected values {values[:10]} (expected subset of {{0, 255}})")
    nonempty = [int(z) for z in np.flatnonzero(stack.reshape(stack.shape[0], -1).any(axis=1))]
    if len(nonempty) == 1:
        z = nonempty[0]
        return (
            stack[z] == 255,
            f"stored on layer {z} only (all {stack.shape[0] - 1} other layers are 0)",
        )
    if len(nonempty) == 0:
        return np.zeros(stack.shape[1:], dtype=bool), "all layers are 0"
    if all(np.array_equal(stack[0], layer) for layer in stack[1:]):
        return stack[0] == 255, "identical across all layers; layer 0 used"
    raise ValueError(f"{name}: labels on several different layers {nonempty[:10]}; inspect before use")


def fetch_window_blockwise(
    *,
    volume_array: Any,
    ink_array: Any,
    supervision_array: Any,
    y0: int,
    x0: int,
    height: int,
    width: int,
    block_rows: int = 256,
) -> tuple[np.ndarray, np.ndarray, np.ndarray, dict[str, Any]]:
    """Fetch a (Z, height, width) window in row blocks and validate grid/label integrity.

    Returns ``(volume, ink_bool, supervision_bool, diagnostics)``.
    Does not compute or return any whole-window or test-region ink counts.
    """
    if block_rows <= 0:
        raise ValueError("block_rows must be positive")
    shapes = {
        "volume": tuple(volume_array.shape),
        "ink": tuple(ink_array.shape),
        "supervision": tuple(supervision_array.shape),
    }
    if len(set(shapes.values())) != 1:
        raise ValueError(f"volume and labels do not share a grid: {shapes}")

    z_dim, full_h, full_w = shapes["volume"]
    y1, x1 = y0 + height, x0 + width
    if y0 < 0 or x0 < 0 or y1 > full_h or x1 > full_w:
        raise ValueError(f"window y=[{y0},{y1}), x=[{x0},{x1}) outside segment ({full_h} x {full_w})")

    chunks = {
        "volume": tuple(getattr(volume_array, "chunks", (z_dim, height, width))),
        "ink": tuple(getattr(ink_array, "chunks", (z_dim, height, width))),
        "supervision": tuple(getattr(supervision_array, "chunks", (z_dim, height, width))),
    }
    chunk_h, chunk_w = chunks["volume"][1], chunks["volume"][2]
    grid_aligned = (
        y0 % chunk_h == 0
        and x0 % chunk_w == 0
        and height % chunk_h == 0
        and width % chunk_w == 0
    )

    t0 = time.perf_counter()
    volume = np.empty((z_dim, height, width), dtype=np.uint8)
    ink_stack = np.empty((z_dim, height, width), dtype=np.uint8)
    sup_stack = np.empty((z_dim, height, width), dtype=np.uint8)

    n_blocks = 0
    for dy in range(0, height, block_rows):
        bh = min(block_rows, height - dy)
        ys = slice(y0 + dy, y0 + dy + bh)
        xs = slice(x0, x1)
        vol_blk = np.asarray(volume_array[:, ys, xs])
        if vol_blk.dtype != np.uint8:
            raise ValueError(f"volume block dtype expected uint8, got {vol_blk.dtype}")
        volume[:, dy:dy + bh, :] = vol_blk
        for name, source, destination in (
            ("ink", ink_array, ink_stack),
            ("supervision", supervision_array, sup_stack),
        ):
            block = np.asarray(source[:, ys, xs])
            if block.dtype != np.uint8 and not np.isin(block, (0, 255)).all():
                raise ValueError(f"{name}: expected binary source values 0 or 255")
            destination[:, dy:dy + bh, :] = block
        n_blocks += 1

    ink_bool, ink_note = validate_label_plane(ink_stack, "ink")
    sup_bool, sup_note = validate_label_plane(sup_stack, "supervision")
    elapsed = time.perf_counter() - t0
    rss_mb = peak_rss_mb()

    diagnostics = {
        "source_array_shape_zyx": list(shapes["volume"]),
        "source_chunks_zyx": list(chunks["volume"]),
        "chunks_match_across_arrays": len(set(chunks.values())) == 1,
        "chunk_grid_aligned": grid_aligned,
        "ink_layers": ink_note,
        "supervision_layers": sup_note,
        "block_rows": block_rows,
        "blocks_fetched": n_blocks,
        "fetch_elapsed_seconds": round(elapsed, 2),
        "peak_rss_mb": round(rss_mb, 1) if rss_mb is not None else None,
    }
    return volume, ink_bool, sup_bool, diagnostics


def tune_only_ink(ink: np.ndarray, tune_tiles: list[Tile]) -> np.ndarray:
    """Return a copy of ``ink`` with every pixel outside ``tune_tiles`` set to False."""
    mask = tiles_mask(ink.shape, tune_tiles)
    return np.asarray(ink, dtype=bool) & mask


def render_tune_alignment(
    volume: np.ndarray,
    ink: np.ndarray,
    supervision: np.ndarray,
    split: dict[str, Any],
    *,
    overview_path: Path | str,
    zoom_path: Path | str,
    z_slice: tuple[int, int] = (30, 35),
    zoom_size: int = 512,
) -> dict[str, Any]:
    """Render visual alignment overlays restricted STRICTLY to the tuning tiles.

    Test tiles and gap pixels are never included in the output images and their
    ink labels are erased before any rendering occurs.
    """
    from PIL import Image

    shape = ink.shape
    tune_tiles, _ = spatial_split(
        shape,
        split["tile"],
        test_fraction=split["test_fraction"],
        axis=split["axis"],
        gap=split["gap"],
    )
    if not tune_tiles:
        raise ValueError("no tuning tiles available for alignment rendering")

    # Erase everything outside tuning tiles BEFORE touching ink.
    tmask = tiles_mask(shape, tune_tiles)
    safe_ink = tune_only_ink(ink, tune_tiles) & supervision

    y_lo = min(t.y0 for t in tune_tiles)
    y_hi = max(t.y1 for t in tune_tiles)
    x_lo = min(t.x0 for t in tune_tiles)
    x_hi = max(t.x1 for t in tune_tiles)

    z0, z1 = z_slice
    gray = volume[z0:z1, y_lo:y_hi, x_lo:x_hi].mean(axis=0)
    # Robust contrast stretch on tuning pixels only (1st..99th percentile).
    lo, hi = np.percentile(gray, [1, 99])
    if hi > lo:
        norm = np.clip((gray - lo) / (hi - lo), 0.0, 1.0)
    else:
        norm = np.zeros_like(gray, dtype=np.float64)
    base = (norm * 255.0).round().astype(np.uint8)

    ink_crop = safe_ink[y_lo:y_hi, x_lo:x_hi]
    valid_crop = tmask[y_lo:y_hi, x_lo:x_hi]

    rgb = np.stack([base, base, base], axis=-1)
    # Highlight annotated ink in tuning zone with semi-transparent red tint.
    rgb[ink_crop, 0] = np.clip(rgb[ink_crop, 0].astype(np.int16) * 0.5 + 127, 0, 255).astype(np.uint8)
    rgb[ink_crop, 1] = (rgb[ink_crop, 1].astype(np.int16) * 0.5).astype(np.uint8)
    rgb[ink_crop, 2] = (rgb[ink_crop, 2].astype(np.int16) * 0.5).astype(np.uint8)
    rgb[~valid_crop] = 0

    overview_path = Path(overview_path)
    zoom_path = Path(zoom_path)
    overview_path.parent.mkdir(parents=True, exist_ok=True)
    zoom_path.parent.mkdir(parents=True, exist_ok=True)

    # Downsample overview by 2x if large so the PNG stays compact in Git.
    img = Image.fromarray(rgb, mode="RGB")
    if img.width > 1200 or img.height > 1200:
        img_small = img.resize((img.width // 2, img.height // 2), resample=Image.Resampling.BILINEAR)
    else:
        img_small = img
    img_small.save(overview_path, format="PNG", optimize=True)

    # Deterministic center zoom inside the tuning bounding box.
    th, tw = rgb.shape[:2]
    zh = min(zoom_size, th)
    zw = min(zoom_size, tw)
    zy0 = (th - zh) // 2
    zx0 = (tw - zw) // 2
    zoom_rgb = rgb[zy0:zy0 + zh, zx0:zx0 + zw]
    Image.fromarray(zoom_rgb, mode="RGB").save(zoom_path, format="PNG", optimize=True)

    return {
        "tune_bbox_local_yxyx": [int(y_lo), int(y_hi), int(x_lo), int(x_hi)],
        "zoom_bbox_local_yxyx": [
            int(y_lo + zy0),
            int(y_lo + zy0 + zh),
            int(x_lo + zx0),
            int(x_lo + zx0 + zw),
        ],
        "layers_displayed": [int(z0), int(z1)],
        "overview_file": overview_path.name,
        "zoom_file": zoom_path.name,
        "test_labels_accessed": False,
    }


def _installed_versions(pkgs: tuple[str, ...]) -> dict[str, str]:
    out: dict[str, str] = {}
    for pkg in pkgs:
        try:
            out[pkg] = metadata.version(pkg)
        except metadata.PackageNotFoundError:
            pass
    return out


def zero_volume_chunks(
    volume: np.ndarray,
    chunk_h: int = 128,
    chunk_w: int = 128,
    offset_y: int = 0,
    offset_x: int = 0,
) -> list[tuple[int, int]]:
    """Return (by, bx) indices of CT blocks that are entirely zero.

    Volume-only check (never touches labels), so the result is safe to record
    in the manifest before freeze. A fully zero block means the CT data for
    that tile is missing or silently zero-filled (e.g. the zarr 2.x FSStore
    timeout defect, see upstream/zarr-silent-zeros/).

    The grid is anchored to the SOURCE chunk grid: pass
    ``offset_y = (-(y0 % chunk_h)) % chunk_h`` (and the x equivalent) so that
    blocks line up with the source chunks of the window ``[y0, y0 + H)``. The
    leading partial segment (tail of a source chunk that started before the
    window) and the trailing partial segment are clamped to the window; a
    fully zero PARTIAL block is reported as well (fail-closed diagnostic,
    never a rejection). With aligned, multiple-of-chunk windows this is
    exactly the plain 128-px grid. (by, bx) index the emitted grid.
    """
    if volume.ndim != 3:
        raise ValueError(f"volume must be 3D (Z, H, W), got {volume.shape}")
    if chunk_h <= 0 or chunk_w <= 0:
        raise ValueError("chunk sizes must be positive")
    if not 0 <= offset_y < chunk_h or not 0 <= offset_x < chunk_w:
        raise ValueError("offsets must satisfy 0 <= offset < chunk size")
    height, width = volume.shape[1], volume.shape[2]

    def _edges(total: int, chunk: int, offset: int) -> list[tuple[int, int]]:
        edges: list[tuple[int, int]] = []
        start = offset - chunk  # leading partial segment (tail of previous chunk)
        while start < total:
            lo = max(start, 0)
            hi = min(start + chunk, total)
            if hi > lo:
                edges.append((lo, hi))
            start += chunk
        return edges

    zero_chunks: list[tuple[int, int]] = []
    y_edges = _edges(height, chunk_h, offset_y)
    x_edges = _edges(width, chunk_w, offset_x)
    for by, (y_lo, y_hi) in enumerate(y_edges):
        for bx, (x_lo, x_hi) in enumerate(x_edges):
            if not volume[:, y_lo:y_hi, x_lo:x_hi].any():
                zero_chunks.append((by, bx))
    return zero_chunks

def build_manifest(
    *,
    fragment_id: str,
    surface_id: str,
    segment_url: str,
    y0: int,
    x0: int,
    volume: np.ndarray,
    ink: np.ndarray,
    supervision: np.ndarray,
    split: dict[str, Any],
    selection_rule: str,
    excluded_rois_yxyx: list[dict[str, Any]],
    diagnostics: dict[str, Any],
    npz_path: Path | str,
    npz_file_sha256: str,
    alignment_info: dict[str, Any] | None = None,
    tune_only_npz_sha256: str | None = None,
) -> dict[str, Any]:
    """Assemble the T17 provenance manifest WITHOUT inspecting test ink labels.

    Records supervision coverage for tune and test, and ink count for the tuning
    band ONLY. Test ink count is explicitly recorded as ``null`` until post-freeze
    evaluation.
    """
    shape = ink.shape
    tune_tiles, test_tiles = spatial_split(
        shape,
        split["tile"],
        test_fraction=split["test_fraction"],
        axis=split["axis"],
        gap=split["gap"],
    )
    if not tune_tiles or not test_tiles:
        raise ValueError(f"split yields {len(tune_tiles)} tune and {len(test_tiles)} test tiles")

    tune_eval = tiles_mask(shape, tune_tiles) & supervision
    test_eval = tiles_mask(shape, test_tiles) & supervision
    # Strictly zero outside tuning before counting ink.
    tune_ink_px = int((tune_only_ink(ink, tune_tiles) & supervision).sum())
    tune_sup_px = int(tune_eval.sum())
    test_sup_px = int(test_eval.sum())
    total_sup_px = int(supervision.sum())

    npz_path = Path(npz_path)
    npz_size_mb = round(npz_path.stat().st_size / (1024 * 1024), 2) if npz_path.exists() else None
    # Detection grid follows the SOURCE chunk grid (clamped to 128 px) so that
    # a silently zero-filled source chunk is flagged even when the window is
    # not aligned to it (counter-review of 2e6fd86, limit 1).
    src_chunks = diagnostics.get("source_chunks_zyx") or []
    src_h = int(src_chunks[1]) if len(src_chunks) == 3 and int(src_chunks[1]) > 0 else 128
    src_w = int(src_chunks[2]) if len(src_chunks) == 3 and int(src_chunks[2]) > 0 else 128
    det_h, det_w = min(src_h, 128), min(src_w, 128)
    offset_y = (-(int(y0) % det_h)) % det_h
    offset_x = (-(int(x0) % det_w)) % det_w
    zero_chunks = zero_volume_chunks(
        volume, chunk_h=det_h, chunk_w=det_w, offset_y=offset_y, offset_x=offset_x
    )

    return {
        "status": "holdout acquired; test labels NOT inspected; split and methods not yet frozen",
        "volume_integrity": {
            "chunk_hw": [det_h, det_w],
            "grid_offsets_yx": [offset_y, offset_x],
            "source_grid_aligned": bool(diagnostics.get("chunk_grid_aligned")),
            "zero_chunk_count": len(zero_chunks),
            "zero_chunks_byx": [list(c) for c in zero_chunks],
            "note": "fully zero CT blocks on a grid of min(source chunk, 128) px anchored to source-chunk boundaries (volume-only check, no label access); indicator of silent zero-fill (see upstream/zarr-silent-zeros/); edge blocks may be partial (clamped) and are flagged only when fully zero; with source_grid_aligned false, block indices do not correspond one-to-one to source chunks",
        },        "fragment_id": fragment_id,
        "surface_id": surface_id,
        "source_volume_uri": f"{segment_url}/{surface_id}.zarr/0",
        "source_mask_uri": f"{segment_url}/{surface_id}_inklabels.zarr/0",
        "source_validity_mask_uri": f"{segment_url}/{surface_id}_supervision_mask.zarr/0",
        "source_index": "https://scrollprize.org/tutorial5",
        "license_and_attribution": LICENSE_AND_ATTRIBUTION,
        "access_date_utc": dt.datetime.now(dt.timezone.utc).isoformat(timespec="seconds"),
        "source_array_shape_zyx": diagnostics["source_array_shape_zyx"],
        "source_chunks_zyx": diagnostics["source_chunks_zyx"],
        "grid_verification": {
            "chunks_match_across_arrays": diagnostics["chunks_match_across_arrays"],
            "chunk_grid_aligned": diagnostics["chunk_grid_aligned"],
            "volume_dtype": str(volume.dtype),
        },
        "selected_roi_zyx": {
            "z": [0, int(volume.shape[0])],
            "y": [int(y0), int(y0 + volume.shape[1])],
            "x": [int(x0), int(x0 + volume.shape[2])],
        },
        "excluded_rois": excluded_rois_yxyx,
        "roi_selection_rule": selection_rule,
        "image_shape_zyx": [int(d) for d in volume.shape],
        "axes_orientation": "z = layer index of the flattened surface volume (65 layers), y/x = surface pixels",
        "intensity_preprocessing": "none (raw uint8)",
        "mask_semantics": {
            "ink": "255 = ink annotated; 0 = no ink (meaningful only where supervision = 255)",
            "supervision": "255 = pixel annotated and usable for scoring; 0 = excluded",
            "ink_layers": diagnostics["ink_layers"],
            "supervision_layers": diagnostics["supervision_layers"],
            "provenance": "annotations come from the reading work on this scroll; no separate validation mask is provided",
        },
        "label_registration_transform": "none: labels and volume share the same zarr grid and chunking",
        "registration_evidence": alignment_info,
        "ct_zero_block_diagnostic": ct_zero_block_diagnostic(volume, split),
        "split_preview": {
            **split,
            "tune_tile_count": len(tune_tiles),
            "test_tile_count": len(test_tiles),
            "tune_supervised_px": tune_sup_px,
            "test_supervised_px": test_sup_px,
            "tune_ink_px": tune_ink_px,
            "tune_ink_prevalence": round(tune_ink_px / tune_sup_px, 6) if tune_sup_px else None,
            "test_ink_px": None,
            "test_ink_note": "NOT inspected before freeze (protocol T05 / issue #16); populated only by run_experiment.py evaluate",
        },
        "counts": {
            "pixels": int(ink.size),
            "supervised": total_sup_px,
            "supervision_coverage": round(total_sup_px / ink.size, 6),
            "ink_in_supervised": None,
            "ink_in_supervised_note": "omitted before freeze to prevent deriving test ink count from (total - tune)",
        },
        "npz_file_sha256": npz_file_sha256,
        "tune_only_npz_sha256": tune_only_npz_sha256,
        "checksums_sha256": {
            "volume": array_sha256(volume),
            "ink": array_sha256(ink),
            "supervision": array_sha256(supervision),
        },
        "resource_usage": {
            "block_rows": diagnostics["block_rows"],
            "blocks_fetched": diagnostics["blocks_fetched"],
            "fetch_elapsed_seconds": diagnostics["fetch_elapsed_seconds"],
            "peak_rss_mb": diagnostics["peak_rss_mb"],
            "npz_size_mb": npz_size_mb,
            "cpu_count": os.cpu_count(),
        },
        "dependency_versions": _installed_versions(("numpy", "scipy", "zarr", "fsspec", "pillow")),
        "output_file": str(npz_path),
    }
