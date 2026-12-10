"""Self-contained reproduction of silent zero-fill corruption in Zarr 2.x + fsspec over HTTP.

Demonstrates on a local loopback HTTP server (no external network required):
1. With default ``zarr.open_array(http_url, mode="r")`` (``zarr`` 2.x ``FSStore``),
   ``FSStore.exceptions`` defaults to ``(KeyError, PermissionError, OSError)``.
   On Python 3.11+, ``asyncio.TimeoutError`` is ``TimeoutError``, a subclass of
   ``OSError``. A timed-out chunk is silently dropped and filled with 0 without
   raising any exception or warning.
2. With ``FSStore(http_url, mode="r", exceptions=(KeyError, FileNotFoundError))``,
   the exact same timeout raises ``TimeoutError`` (fail-closed), while genuine
   HTTP 404 (``FileNotFoundError``) still maps to ``fill_value``.

Usage:
    python upstream/zarr-silent-zeros/repro.py --out upstream/zarr-silent-zeros/results.json
"""

from __future__ import annotations

import argparse
import http.server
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


def run_repro(timeout_s: float = 0.4, stall_s: float = 1.5) -> dict:
    with tempfile.TemporaryDirectory(prefix="zarr_silent_repro_") as tmp:
        root = Path(tmp)
        arr_dir = root / "sample.zarr"
        z = zarr.open_array(
            str(arr_dir),
            mode="w",
            shape=(4, 16, 16),
            chunks=(4, 8, 8),
            dtype="u1",
            fill_value=0,
        )
        z[:] = 42

        class Handler(http.server.SimpleHTTPRequestHandler):
            def __init__(self, *args, **kwargs):
                super().__init__(*args, directory=str(root), **kwargs)

            def do_GET(self):
                if self.path.endswith("/0.0.1"):
                    time.sleep(stall_s)
                try:
                    return super().do_GET()
                except (BrokenPipeError, ConnectionResetError):
                    return None

            def log_message(self, *args):
                pass

        httpd = _ThreadedTCPServer(("127.0.0.1", 0), Handler)
        port = httpd.server_address[1]
        thread = threading.Thread(target=httpd.serve_forever, daemon=True)
        thread.start()

        url = f"http://127.0.0.1:{port}/sample.zarr"
        try:
            # 1. Default zarr.open_array over HTTP (default FSStore.exceptions)
            default_store = zarr.storage.FSStore(url, mode="r", timeout=timeout_s)
            default_exceptions = [c.__name__ for c in default_store.exceptions]
            default_arr = zarr.open_array(default_store, mode="r")
            default_error = None
            try:
                data = np.asarray(default_arr[:])
                c_ok = data[:, 0:8, 0:8]
                c_stalled = data[:, 0:8, 8:16]
                default_result = {
                    "raised": False,
                    "chunk_0_0_0_min_max": [int(c_ok.min()), int(c_ok.max())],
                    "chunk_0_0_1_stalled_min_max": [int(c_stalled.min()), int(c_stalled.max())],
                    "chunk_0_0_1_zero_fraction": float((c_stalled == 0).mean()),
                }
            except Exception as exc:  # pragma: no cover - expected NOT to raise on zarr 2.x
                default_error = f"{type(exc).__name__}: {exc}"
                default_result = {"raised": True, "error": default_error}

            # 2. Strict FSStore: only KeyError / FileNotFoundError (HTTP 404) treated as missing
            strict_store = zarr.storage.FSStore(
                url,
                mode="r",
                exceptions=(KeyError, FileNotFoundError),
                timeout=timeout_s,
            )
            strict_arr = zarr.open_array(strict_store, mode="r")
            try:
                _ = np.asarray(strict_arr[:])
                strict_result = {"raised": False}
            except Exception as exc:
                strict_result = {"raised": True, "error_type": type(exc).__name__}
        finally:
            httpd.shutdown()
            httpd.server_close()

    return {
        "python_version": platform.python_version(),
        "zarr_version": metadata.version("zarr"),
        "fsspec_version": metadata.version("fsspec"),
        "aiohttp_version": metadata.version("aiohttp"),
        "default_fsstore_exceptions": default_exceptions,
        "timeout_is_subclass_of_oserror": issubclass(TimeoutError, OSError),
        "default_http_zarr_read": default_result,
        "strict_fsstore_read": strict_result,
    }


def main(argv=None) -> int:
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("--out", type=Path, default=None)
    args = p.parse_args(argv)
    res = run_repro()
    text = json.dumps(res, indent=2) + "\n"
    if args.out is not None:
        args.out.parent.mkdir(parents=True, exist_ok=True)
        args.out.write_text(text, encoding="utf-8")
    print(text)
    return 0


if __name__ == "__main__":
    sys.exit(main())
