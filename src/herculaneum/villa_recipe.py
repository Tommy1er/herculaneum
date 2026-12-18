"""Villa's optimized_inference recipe in numpy, model aside (T35).

ScrollPrize/villa ``ink-detection/optimized_inference`` at a546cf25 turns a
surface volume into an ink map in four steps that do not depend on the
model: tiling, per-tile preprocessing, overlap-add with a Hann window
weighted by pixel validity, and the reduce that writes uint8. This module
reproduces those steps so that a recipe can be checked against Villa
without torch and without data. The model is a callable passed in.

Pinned source (villa a546cf25691a1349053e6cca87c2fa86c13c1dac):

- ``inference.py``: ``_grid_1d``, ``hann2d``, ``SlidingWindowDataset.__getitem__``,
  ``predict_fn`` (sigmoid, bilinear upsample, accumulation);
- ``processing.py``: ``reduce_partitions`` (divide, clip, uint8).

``local_prob_map`` is the variant used in PR #92 (Hann floored at 1e-6,
no validity, float64 accumulation, no uint8 step), kept here so that the
two can be compared on the same input. See docs/T35-recette-Villa.md.

Two Villa steps are not reproduced: CPU/GPU autocast (the model runs in
bf16/fp16 there; here it runs as the callable decides) and torch.compile.
The harness measures the CPU autocast effect; torch.compile is not run.
"""
from __future__ import annotations

import hashlib
from collections.abc import Callable

import numpy as np

VILLA_COMMIT = "a546cf25691a1349053e6cca87c2fa86c13c1dac"
TILE = 64
STRIDE = 16
MAX_CLIP = 200
COUNT_FLOOR = 1e-6

# images (n, C, TILE, TILE) float32 in [0, 1] -> logits (n, h, w), h, w <= TILE
Logits = Callable[[np.ndarray], np.ndarray]


def grid_1d(length: int, tile: int = TILE, stride: int = STRIDE) -> list[int]:
    """Tile starts covering [0, length); the last tile touches the border (``_grid_1d``)."""
    xs = list(range(0, max(1, length - tile + 1), stride))
    end = max(0, length - tile)
    if not xs or xs[-1] != end:
        xs.append(end)
    return xs


def tile_boxes(height: int, width: int, tile: int = TILE, stride: int = STRIDE) -> list[tuple[int, int]]:
    """(y1, x1) of every tile, in Villa's order (rows outer, columns inner)."""
    return [(y, x) for y in grid_1d(height, tile, stride) for x in grid_1d(width, tile, stride)]


def hann2d(h: int = TILE, w: int = TILE) -> np.ndarray:
    """Hann window normalised to sum 1 (``hann2d``). Its first and last rows and columns are 0."""
    k = np.outer(np.hanning(h).astype(np.float32), np.hanning(w).astype(np.float32))
    s = k.sum()
    return k / (s if s > 0 else 1.0)


def hann2d_floored(size: int = TILE) -> np.ndarray:
    """Window of the PR #92 variant: unnormalised Hann floored at 1e-6."""
    w1 = np.hanning(size).astype(np.float32)
    return np.maximum(np.outer(w1, w1), 1e-6)


def read_roi(volume_hwc: np.ndarray, y1: int, x1: int, tile: int = TILE) -> np.ndarray:
    """(tile, tile, C) window, zero-padded outside the volume (``LayersSource.read_roi``)."""
    H, W, C = volume_hwc.shape
    out = np.zeros((tile, tile, C), dtype=volume_hwc.dtype)
    yy1, yy2 = max(0, y1), min(H, y1 + tile)
    xx1, xx2 = max(0, x1), min(W, x1 + tile)
    if yy2 > yy1 and xx2 > xx1:
        out[yy1 - y1:yy2 - y1, xx1 - x1:xx2 - x1] = volume_hwc[yy1:yy2, xx1:xx2]
    return out


def preprocess_tile(roi: np.ndarray, reverse: bool = False,
                    max_clip: int = MAX_CLIP) -> tuple[np.ndarray, np.ndarray]:
    """(C, h, w) float32 image and (h, w) uint8 validity for one tile.

    Validity is "at least one non-zero layer", read on the raw tile before
    clipping. The tile is clipped to [0, max_clip] then divided by max_clip.
    Villa resizes with cv2 only when the tile is not already ``size``
    square; with tile = size = 64 it never does, so no resize here.
    """
    tile = roi[:, :, ::-1] if reverse else roi
    valid = np.any(tile != 0, axis=-1).astype(np.uint8)
    tile = np.clip(tile, 0, max_clip)
    image = tile.astype(np.float32) / max_clip
    return np.ascontiguousarray(image.transpose(2, 0, 1)), valid


def sigmoid(x: np.ndarray) -> np.ndarray:
    x = np.asarray(x, dtype=np.float32)
    return (1.0 / (1.0 + np.exp(-x, dtype=np.float32))).astype(np.float32)


def _source_index(out_size: int, in_size: int) -> tuple[np.ndarray, np.ndarray, np.ndarray]:
    """PyTorch's bilinear source indices with align_corners=False, in float32."""
    scale = np.float32(in_size) / np.float32(out_size)
    src = (np.arange(out_size, dtype=np.float32) + np.float32(0.5)) * scale - np.float32(0.5)
    src = np.maximum(src, np.float32(0.0))
    i0 = np.floor(src).astype(np.int64)
    i0 = np.minimum(i0, in_size - 1)
    i1 = np.minimum(i0 + 1, in_size - 1)
    lam1 = (src - i0.astype(np.float32)).astype(np.float32)
    return i0, i1, lam1


def upsample_bilinear(y: np.ndarray, size: int = TILE) -> np.ndarray:
    """(n, h, w) -> (n, size, size) like ``F.interpolate(..., 'bilinear', align_corners=False)``."""
    y = np.asarray(y, dtype=np.float32)
    _, h, w = y.shape
    r0, r1, lr = _source_index(size, h)
    c0, c1, lc = _source_index(size, w)
    lr0 = (np.float32(1.0) - lr)[:, None]
    lc0 = (np.float32(1.0) - lc)[None, :]
    lr1 = lr[:, None]
    lc1 = lc[None, :]
    top = lc0 * y[:, r0][:, :, c0] + lc1 * y[:, r0][:, :, c1]
    bot = lc0 * y[:, r1][:, :, c0] + lc1 * y[:, r1][:, :, c1]
    return (lr0 * top + lr1 * bot).astype(np.float32)


def villa_accumulate(volume_hwc: np.ndarray, logits_fn: Logits, *, tile: int = TILE,
                     stride: int = STRIDE, reverse: bool = False, batch_size: int = 64,
                     max_clip: int = MAX_CLIP) -> tuple[np.ndarray, np.ndarray]:
    """``mask_pred`` and ``mask_count`` (float32) as ``predict_fn`` leaves them."""
    if volume_hwc.ndim != 3:
        raise ValueError(f"expected (H, W, C), got {volume_hwc.shape}")
    H, W, _ = volume_hwc.shape
    boxes = tile_boxes(H, W, tile, stride)
    weight = hann2d(tile, tile).astype(np.float32)
    pred = np.zeros((H, W), dtype=np.float32)
    count = np.zeros((H, W), dtype=np.float32)
    for b in range(0, len(boxes), batch_size):
        chunk = boxes[b:b + batch_size]
        prepped = [preprocess_tile(read_roi(volume_hwc, y, x, tile), reverse, max_clip) for y, x in chunk]
        valids = np.stack([v for _, v in prepped]).astype(np.float32)
        if not valids.any():
            continue  # Villa skips the forward pass of an all-empty batch
        images = np.stack([im for im, _ in prepped])
        probs = upsample_bilinear(sigmoid(logits_fn(images)), tile)
        weighted = probs * weight
        for (y, x), yw, v in zip(chunk, weighted, valids):
            pred[y:y + tile, x:x + tile] += yw * v
            count[y:y + tile, x:x + tile] += weight * v
    return pred, count


def villa_reduce(pred: np.ndarray, count: np.ndarray) -> np.ndarray:
    """uint8 map from one partition (``reduce_partitions``): divide, clip, truncate."""
    result = pred / np.clip(count, COUNT_FLOOR, None)
    result = np.clip(result, 0, 1)
    return (result * 255).astype(np.uint8)


def villa_map(volume_zhw: np.ndarray, logits_fn: Logits, **kwargs) -> np.ndarray:
    """Villa's uint8 ink map for a (Z, H, W) volume already cut to the model's layers."""
    vol = np.ascontiguousarray(np.moveaxis(volume_zhw, 0, -1))
    return villa_reduce(*villa_accumulate(vol, logits_fn, **kwargs))


def local_prob_map(volume_zhw: np.ndarray, logits_fn: Logits, *, tile: int = TILE,
                   stride: int = STRIDE, batch_size: int = 64,
                   max_clip: int = MAX_CLIP) -> np.ndarray:
    """PR #92 recipe (``run_m3_recipe``, clip200, Hann): float32 map, no validity, no uint8."""
    slab = np.clip(volume_zhw.astype(np.float32), 0.0, float(max_clip)) / float(max_clip)
    _, H, W = slab.shape
    starts_y = sorted(set(range(0, H - tile + 1, stride)) | {H - tile})
    starts_x = sorted(set(range(0, W - tile + 1, stride)) | {W - tile})
    coords = [(y, x) for y in starts_y for x in starts_x]
    win = hann2d_floored(tile)
    prob_acc = np.zeros((H, W), dtype=np.float64)
    weight_acc = np.zeros((H, W), dtype=np.float64)
    for b in range(0, len(coords), batch_size):
        chunk = coords[b:b + batch_size]
        images = np.stack([slab[:, y:y + tile, x:x + tile] for y, x in chunk])
        probs = upsample_bilinear(sigmoid(logits_fn(images)), tile)
        for (y, x), p in zip(chunk, probs):
            prob_acc[y:y + tile, x:x + tile] += p * win
            weight_acc[y:y + tile, x:x + tile] += win
    return (prob_acc / weight_acc).astype(np.float32)


def map_digest(m: np.ndarray) -> str:
    """SHA-256 of a map's bytes (C order, its own dtype)."""
    return hashlib.sha256(np.ascontiguousarray(m).tobytes()).hexdigest()


def synthetic_volume(depth: int = 26, height: int = 120, width: int = 150,
                     seed: int = 20261217) -> np.ndarray:
    """Deterministic (Z, H, W) uint8 test volume for the recipe.

    Values span 0..255 so clipping at 200 matters; a band of columns and a
    corner block are zero on every layer (invalid pixels); a few pixels are
    zero on some layers only (still valid).
    """
    rng = np.random.default_rng(seed)
    z = np.arange(depth, dtype=np.float64)[:, None, None]
    y = np.arange(height, dtype=np.float64)[None, :, None]
    x = np.arange(width, dtype=np.float64)[None, None, :]
    base = 128 + 90 * np.sin(x / 9.0 + z / 5.0) * np.cos(y / 13.0)
    vol = np.clip(base + rng.normal(0, 25, size=(depth, height, width)), 0, 255).astype(np.uint8)
    vol[:, :, 70:78] = 0          # invalid band crossing several tiles
    vol[:, :20, :24] = 0          # invalid corner block
    vol[:5, 50:60, 100:110] = 0   # partly empty, still valid
    return vol


def pooled_logits(images: np.ndarray, out: int = 4) -> np.ndarray:
    """Model-free stand-in: mean over layers, average pool to (out, out), affine to logits."""
    n, _, h, w = images.shape
    m = images.mean(axis=1, dtype=np.float32)
    pooled = m.reshape(n, out, h // out, out, w // out).mean(axis=(2, 4), dtype=np.float32)
    return (pooled * np.float32(6.0) - np.float32(3.0)).astype(np.float32)
