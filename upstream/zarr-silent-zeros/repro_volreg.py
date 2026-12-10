"""Exact reproduction against ScrollPrize/villa's volreg/cores/volumes.py.

Runs with the exact pinned dependencies of
``foundation/volume-registration/pipeline/requirements.txt``:
    uv run --with zarr==2.18.7 --with fsspec==2025.7.0 --with aiohttp==3.12.14 --with numpy \\
        python3 upstream/zarr-silent-zeros/repro_volreg.py \\
        --volumes-py /tmp/villa-volreg-repro/volumes.py \\
        --out upstream/zarr-silent-zeros/results_volreg.json

Demonstrates that on a compressed OME-Zarr v2 (where ``by_z_range(array)`` is False),
a transient HTTP timeout on chunk 0.0.1 bypasses ``read_patch``'s retry loop
completely (1 request, silent all-zero voxels), directly violating the invariant
documented at lines 58-61 of ``volreg/cores/volumes.py``. Restricting
``FSStore(..., exceptions=(KeyError, FileNotFoundError))`` makes ``read_patch``
retry and recover the real voxels on attempt 2, while preserving 404 -> fill_value.
"""

from __future__ import annotations

import argparse
import http.server
import importlib.util
import json
import platform
import socketserver
import sys
import tempfile
import threading
import time
from importlib import metadata
from pathlib import Path

import numpy as np
import zarr


class _ThreadedTCPServer(socketserver.ThreadingMixIn, socketserver.TCPServer):
    allow_reuse_address = True
    daemon_threads = True


def run_repro(volumes_py: Path, timeout_s: float = 0.4, stall_s: float = 1.5) -> dict:
    spec = importlib.util.spec_from_file_location("villa_volreg_volumes", str(volumes_py))
    volumes = importlib.util.module_from_spec(spec)
    assert spec.loader is not None
    spec.loader.exec_module(volumes)

    with tempfile.TemporaryDirectory(prefix="volreg_repro_") as tmp:
        root = Path(tmp)
        zroot = zarr.open_group(str(root / "vol.zarr"), mode="w")
        zroot.attrs["multiscales"] = [
            {
                "datasets": [
                    {
                        "path": "0",
                        "coordinateTransformations": [{"type": "scale", "scale": [1.0, 1.0, 1.0]}],
                    }
                ]
            }
        ]
        # Default Blosc-compressed Zarr v2 dataset -> by_z_range(array) is False
        arr = zroot.create_dataset("0", shape=(4, 16, 16), chunks=(4, 8, 8), dtype="u1", fill_value=0)
        arr[:] = 42

        attempts_seen = {"0.0.1": 0}

        class TransientTimeoutHandler(http.server.SimpleHTTPRequestHandler):
            def __init__(self, *args, **kwargs):
                super().__init__(*args, directory=str(root), **kwargs)

            def do_GET(self):
                if self.path.endswith("/0.0.1"):
                    attempts_seen["0.0.1"] += 1
                    if attempts_seen["0.0.1"] == 1:
                        time.sleep(stall_s)
                try:
                    return super().do_GET()
                except (BrokenPipeError, ConnectionResetError):
                    return None

            def log_message(self, *args):
                pass

        httpd = _ThreadedTCPServer(("127.0.0.1", 0), TransientTimeoutHandler)
        port = httpd.server_address[1]
        threading.Thread(target=httpd.serve_forever, daemon=True).start()
        url = f"http://127.0.0.1:{port}/vol.zarr"

        orig_open = zarr.open
        try:
            # 1. Current villa behavior (default FSStore.exceptions)
            def open_default_timeout(path, mode="r"):
                if isinstance(path, str) and path.startswith("http"):
                    return orig_open(zarr.storage.FSStore(path, mode=mode, timeout=timeout_s), mode=mode)
                return orig_open(path, mode=mode)

            volumes.zarr.open = open_default_timeout
            lvl0 = volumes.open_volume_levels(url)[0][0]
            ranged = bool(volumes.by_z_range(lvl0))
            attempts_seen["0.0.1"] = 0
            patch_before = volumes.read_patch(lvl0, [0, 0, 0], [4, 16, 16], attempts=3)
            before = {
                "requests_to_0_0_1": attempts_seen["0.0.1"],
                "chunk_0_0_0_min_max": [int(patch_before[:, 0:8, 0:8].min()), int(patch_before[:, 0:8, 0:8].max())],
                "chunk_0_0_1_min_max": [int(patch_before[:, 0:8, 8:16].min()), int(patch_before[:, 0:8, 8:16].max())],
                "retried": attempts_seen["0.0.1"] > 1,
                "silent_zero_corruption": bool((patch_before[:, 0:8, 8:16] == 0).all()),
            }

            # 2. With strict FSStore(exceptions=(KeyError, FileNotFoundError))
            def open_strict_timeout(path, mode="r"):
                if isinstance(path, str) and path.startswith("http"):
                    return orig_open(
                        zarr.storage.FSStore(
                            path,
                            mode=mode,
                            exceptions=(KeyError, FileNotFoundError),
                            timeout=timeout_s,
                        ),
                        mode=mode,
                    )
                return orig_open(path, mode=mode)

            volumes.zarr.open = open_strict_timeout
            lvl0_fixed = volumes.open_volume_levels(url)[0][0]
            attempts_seen["0.0.1"] = 0
            patch_after = volumes.read_patch(lvl0_fixed, [0, 0, 0], [4, 16, 16], attempts=3)
            after = {
                "requests_to_0_0_1": attempts_seen["0.0.1"],
                "chunk_0_0_0_min_max": [int(patch_after[:, 0:8, 0:8].min()), int(patch_after[:, 0:8, 0:8].max())],
                "chunk_0_0_1_min_max": [int(patch_after[:, 0:8, 8:16].min()), int(patch_after[:, 0:8, 8:16].max())],
                "retried": attempts_seen["0.0.1"] > 1,
                "recovered_real_voxels": bool((patch_after[:, 0:8, 8:16] == 42).all()),
            }
        finally:
            volumes.zarr.open = orig_open
            httpd.shutdown()
            httpd.server_close()

    return {
        "target_file": "foundation/volume-registration/pipeline/volreg/cores/volumes.py",
        "python_version": platform.python_version(),
        "pinned_deps": {
            "zarr": metadata.version("zarr"),
            "fsspec": metadata.version("fsspec"),
            "aiohttp": metadata.version("aiohttp"),
        },
        "by_z_range_compressed_zarr": ranged,
        "before_fix": before,
        "after_fix": after,
    }


def main(argv=None) -> int:
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("--volumes-py", type=Path, required=True)
    p.add_argument("--out", type=Path, default=None)
    args = p.parse_args(argv)
    res = run_repro(args.volumes_py)
    text = json.dumps(res, indent=2) + "\n"
    if args.out is not None:
        args.out.parent.mkdir(parents=True, exist_ok=True)
        args.out.write_text(text, encoding="utf-8")
    print(text)
    return 0


if __name__ == "__main__":
    sys.exit(main())
