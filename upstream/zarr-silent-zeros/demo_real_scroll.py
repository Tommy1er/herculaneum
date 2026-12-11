"""Before/after demonstration on real PHerc. Paris 4 CT data for ScrollPrize/villa#2938.

Runs ``open_volume_levels`` and ``read_patch`` from:
- BEFORE: unpatched ``ScrollPrize/villa@62b2fde3dd2e3f73c70c51be7a9d943bd8565173``
- AFTER:  patched ``Tommy1er/villa@fea5f99`` (branch ``herculaneum/volreg-fail-closed``)

with the exact pinned dependencies of ``foundation/volume-registration/pipeline/requirements.txt``:
    zarr==2.18.7, fsspec==2025.7.0, aiohttp==3.12.14

Data: real Blosc-Zstd compressed OME-Zarr v2 from PHerc. Paris 4 (Scroll 1,
EduceLab-Scrolls, CC BY-NC 4.0):
    https://huggingface.co/buckets/scrollprize/datasets/resolve/ink/phercparis4/w00_20231016151002/w00_20231016151002.zarr
Window: z=[0, 65), y=[12928, 13312), x=[15360, 15872) (65 x 384 x 512, 12 real chunks),
centered on real chunk ``0/0.102.121`` (y=[13056, 13184), x=[15488, 15616)). Our own
acquisition script (not volreg) hit the same zarr 2.x behaviour on real chunks; the
failure in this demo is injected.

A transparent loopback HTTP proxy forwards real bytes from HuggingFace (caching
fetched chunks in memory after the first remote GET) and injects a single transient
timeout on attempt 1 of chunk ``0/0.102.121``. No ink labels are accessed (CT only).

Usage:
    uv run --with "zarr==2.18.7" --with "fsspec==2025.7.0" --with "aiohttp==3.12.14" \\
           --with "numpy>=1.26" --with "requests>=2.31" --with "pillow>=10" \\
      python3 upstream/zarr-silent-zeros/demo_real_scroll.py \\
      --before-volumes-py /tmp/vol_before.py \\
      --after-volumes-py /tmp/vol_after.py \\
      --out-json upstream/zarr-silent-zeros/results_real_scroll.json \\
      --out-png upstream/zarr-silent-zeros/before_after_real_scroll.png
"""

from __future__ import annotations

import argparse
import hashlib
import http.server
import importlib.util
import json
import platform
import socketserver
import sys
import threading
import time
from importlib import metadata
from pathlib import Path

import numpy as np
import requests
import zarr

REMOTE_ZARR_URL = (
    "https://huggingface.co/buckets/scrollprize/datasets/resolve/"
    "ink/phercparis4/w00_20231016151002/w00_20231016151002.zarr"
)
# 3x4 chunks of (65, 128, 128) centered on fiber-rich chunk 0.102.121 (local y=[128,256), x=[128,256))
BOX_LO = (0, 12928, 15360)
BOX_HI = (65, 13312, 15872)
TARGET_CHUNK_SUFFIX = "/0/0.102.121"
TARGET_CHUNK_NAME = "0.102.121"
LOCAL_CHUNK_Y = slice(128, 256)
LOCAL_CHUNK_X = slice(128, 256)


class _ThreadedServer(socketserver.ThreadingMixIn, socketserver.TCPServer):
    allow_reuse_address = True
    daemon_threads = True


def _sha256(arr: np.ndarray) -> str:
    return hashlib.sha256(np.ascontiguousarray(arr).tobytes()).hexdigest()


def _load_module(name: str, path: Path):
    spec = importlib.util.spec_from_file_location(name, str(path))
    assert spec is not None and spec.loader is not None
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


def _start_real_proxy(remote_base: str):
    """Transparent loopback proxy forwarding real remote OME-Zarr bytes from HuggingFace."""
    session = requests.Session()
    cache: dict[str, tuple[int, bytes]] = {}
    lock = threading.Lock()
    state = {"inject_timeout": False, "stall_s": 1.5, "counts": {}}

    class ProxyHandler(http.server.BaseHTTPRequestHandler):
        def do_GET(self):
            rel = self.path.lstrip("/")
            with lock:
                state["counts"][self.path] = state["counts"].get(self.path, 0) + 1
                n = state["counts"][self.path]
                should_stall = state["inject_timeout"] and self.path.endswith(TARGET_CHUNK_SUFFIX) and n == 1
                stall_s = state["stall_s"]

            if should_stall:
                time.sleep(stall_s)

            with lock:
                cached = cache.get(rel)
            if cached is None:
                resp = session.get(f"{remote_base.rstrip('/')}/{rel}", timeout=60)
                cached = (resp.status_code, resp.content)
                with lock:
                    cache[rel] = cached

            code, body = cached
            try:
                self.send_response(code)
                self.send_header("Content-Length", str(len(body)))
                self.end_headers()
                self.wfile.write(body)
            except (BrokenPipeError, ConnectionResetError):
                pass

        def log_message(self, *args):
            pass

    httpd = _ThreadedServer(("127.0.0.1", 0), ProxyHandler)
    port = httpd.server_address[1]
    threading.Thread(target=httpd.serve_forever, daemon=True).start()
    return httpd, f"http://127.0.0.1:{port}", state


def _render_before_after_png(
    before_slice: np.ndarray,
    after_slice: np.ndarray,
    *,
    before_reqs: int,
    after_reqs: int,
    out_png: Path,
) -> None:
    from PIL import Image, ImageDraw

    # Contrast-stretch using the clean AFTER slice (1st..99th percentile) so both panels share identical scale
    lo, hi = np.percentile(after_slice, [1, 99])

    def _to_rgb(slc: np.ndarray, box_color: tuple[int, int, int]) -> np.ndarray:
        norm = np.clip((slc.astype(np.float64) - lo) / max(hi - lo, 1.0), 0.0, 1.0)
        g = (norm * 255.0).round().astype(np.uint8)
        rgb = np.stack([g, g, g], axis=-1)
        y0, y1, x0, x1 = 128, 256, 128, 256
        rgb[y0:y0 + 2, x0:x1] = box_color
        rgb[y1 - 2:y1, x0:x1] = box_color
        rgb[y0:y1, x0:x0 + 2] = box_color
        rgb[y0:y1, x1 - 2:x1] = box_color
        return rgb

    left = _to_rgb(before_slice, (235, 64, 52))
    right = _to_rgb(after_slice, (46, 204, 113))

    h, w = left.shape[:2]
    pad = 16
    header = 44
    footer = 28
    canvas = Image.new("RGB", (w * 2 + pad * 3, h + header + footer + pad), (24, 24, 28))
    canvas.paste(Image.fromarray(left, mode="RGB"), (pad, header))
    canvas.paste(Image.fromarray(right, mode="RGB"), (w + pad * 2, header))

    draw = ImageDraw.Draw(canvas)
    draw.text(
        (pad, 14),
        f"BEFORE (villa@62b2fde3): {before_reqs} req, NO retry -> chunk {TARGET_CHUNK_NAME} silently zeroed",
        fill=(255, 130, 120),
    )
    draw.text(
        (w + pad * 2, 14),
        f"AFTER (fix fea5f99): {after_reqs} reqs, retried -> chunk {TARGET_CHUNK_NAME} bit-identical (diff=0)",
        fill=(130, 240, 170),
    )
    draw.text(
        (pad, h + header + 8),
        f"Real CT slice z=32 of PHerc. Paris 4 (w00_20231016151002.zarr, y={BOX_LO[1]}..{BOX_HI[1]}, x={BOX_LO[2]}..{BOX_HI[2]}) - EduceLab-Scrolls (CC BY-NC 4.0)",
        fill=(200, 200, 210),
    )

    out_png.parent.mkdir(parents=True, exist_ok=True)
    canvas.save(out_png, format="PNG", optimize=True)


def run_demo(
    before_volumes_py: Path,
    after_volumes_py: Path,
    *,
    timeout_s: float = 2.0,
    stall_s: float = 6.0,
    out_json: Path | None = None,
    out_png: Path | None = None,
) -> dict:
    vol_before = _load_module("villa_volumes_before", before_volumes_py)
    vol_after = _load_module("villa_volumes_after", after_volumes_py)

    httpd, proxy_url, state = _start_real_proxy(REMOTE_ZARR_URL)
    state["stall_s"] = stall_s

    orig_zarr_open = zarr.open
    try:
        # 1. Clean reference read (no fault injected)
        state["inject_timeout"] = False
        state["counts"].clear()
        lvl0_ref = vol_after.open_volume_levels(proxy_url, storage_options={"timeout": 10.0})[0][0]
        by_z_range = bool(vol_after.by_z_range(lvl0_ref))
        ref_patch = vol_after.read_patch(lvl0_ref, BOX_LO, BOX_HI, attempts=3)
        ref_chunk = ref_patch[:, LOCAL_CHUNK_Y, LOCAL_CHUNK_X]
        ref_sha = _sha256(ref_patch)

        # 2. BEFORE: unpatched ScrollPrize/villa@62b2fde3 (default FSStore.exceptions)
        def _open_unpatched_with_timeout(path, mode="r"):
            if isinstance(path, str) and path.startswith("http"):
                return orig_zarr_open(zarr.storage.FSStore(path, mode=mode, timeout=timeout_s), mode=mode)
            return orig_zarr_open(path, mode=mode)

        vol_before.zarr.open = _open_unpatched_with_timeout
        state["inject_timeout"] = True
        state["counts"].clear()
        lvl0_before = vol_before.open_volume_levels(proxy_url)[0][0]
        before_patch = vol_before.read_patch(lvl0_before, BOX_LO, BOX_HI, attempts=3)
        before_chunk = before_patch[:, LOCAL_CHUNK_Y, LOCAL_CHUNK_X]
        before_reqs = state["counts"].get(TARGET_CHUNK_SUFFIX, 0)

        # 3. AFTER: patched Tommy1er/villa@fea5f99 (FSStore exceptions=(KeyError, FileNotFoundError))
        vol_after.zarr.open = orig_zarr_open
        state["inject_timeout"] = True
        state["counts"].clear()
        lvl0_after = vol_after.open_volume_levels(proxy_url, storage_options={"timeout": timeout_s})[0][0]
        after_patch = vol_after.read_patch(lvl0_after, BOX_LO, BOX_HI, attempts=3)
        after_chunk = after_patch[:, LOCAL_CHUNK_Y, LOCAL_CHUNK_X]
        after_reqs = state["counts"].get(TARGET_CHUNK_SUFFIX, 0)
    finally:
        vol_before.zarr.open = orig_zarr_open
        vol_after.zarr.open = orig_zarr_open
        httpd.shutdown()
        httpd.server_close()

    if out_png is not None:
        _render_before_after_png(
            before_patch[32],
            after_patch[32],
            before_reqs=before_reqs,
            after_reqs=after_reqs,
            out_png=out_png,
        )

    before_diff = np.abs(before_patch.astype(np.int16) - ref_patch.astype(np.int16))
    after_diff = np.abs(after_patch.astype(np.int16) - ref_patch.astype(np.int16))

    result = {
        "issue": "ScrollPrize/villa#2938",
        "real_scroll_source": REMOTE_ZARR_URL,
        "license_and_attribution": (
            "CC BY-NC 4.0 (EduceLab-Scrolls, PHerc. Paris 4 / Scroll 1; "
            "Parsons et al., 2023, arXiv:2304.02084)"
        ),
        "box_zyx": {"lo": list(BOX_LO), "hi": list(BOX_HI), "shape": list(ref_patch.shape)},
        "target_chunk": TARGET_CHUNK_SUFFIX,
        "by_z_range_compressed_ome_zarr": by_z_range,
        "python_version": platform.python_version(),
        "pinned_deps": {
            "zarr": metadata.version("zarr"),
            "fsspec": metadata.version("fsspec"),
            "aiohttp": metadata.version("aiohttp"),
        },
        "reference_clean_read": {
            "patch_sha256": ref_sha,
            "target_chunk_min_max": [int(ref_chunk.min()), int(ref_chunk.max())],
            "target_chunk_mean": round(float(ref_chunk.mean()), 2),
        },
        "before_unpatched_62b2fde3": {
            "requests_to_target_chunk": before_reqs,
            "retried": before_reqs > 1,
            "target_chunk_min_max": [int(before_chunk.min()), int(before_chunk.max())],
            "target_chunk_zero_fraction": float((before_chunk == 0).mean()),
            "corrupted_voxels_vs_ref": int((before_diff > 0).sum()),
            "max_abs_diff_vs_ref": int(before_diff.max()),
            "patch_sha256": _sha256(before_patch),
        },
        "after_patched_fea5f99": {
            "requests_to_target_chunk": after_reqs,
            "retried": after_reqs > 1,
            "target_chunk_min_max": [int(after_chunk.min()), int(after_chunk.max())],
            "target_chunk_zero_fraction": float((after_chunk == 0).mean()),
            "corrupted_voxels_vs_ref": int((after_diff > 0).sum()),
            "max_abs_diff_vs_ref": int(after_diff.max()),
            "patch_sha256": _sha256(after_patch),
            "bit_identical_to_reference": _sha256(after_patch) == ref_sha,
        },
    }

    if out_json is not None:
        out_json.parent.mkdir(parents=True, exist_ok=True)
        out_json.write_text(json.dumps(result, indent=2) + "\n", encoding="utf-8")
    print(json.dumps(result, indent=2))
    return result


def main(argv=None) -> int:
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("--before-volumes-py", type=Path, required=True)
    p.add_argument("--after-volumes-py", type=Path, required=True)
    p.add_argument("--out-json", type=Path, default=None)
    p.add_argument("--out-png", type=Path, default=None)
    args = p.parse_args(argv)
    run_demo(args.before_volumes_py, args.after_volumes_py, out_json=args.out_json, out_png=args.out_png)
    return 0


if __name__ == "__main__":
    sys.exit(main())
