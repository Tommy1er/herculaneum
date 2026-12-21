#!/usr/bin/env python3
"""T37 — Strictly metadata-only inventory of Frag5 (PHerc1667Cr1Fr3.volpkg) and
Frag6 (PHerc51Cr4Fr8.volpkg) on dl.ash2txt.org.

Safeguards (zero image pixel bytes fetched over HTTP):
  - image_pixel_bytes_fetched = 0, ink_labels_read = False.
  - PNG  : Range bytes=0-32 (signature + IHDR only; never IDAT).
  - PSD  : Range bytes=0-25 (26-byte fixed file header only).
  - TIFF : Range bytes=0-7 (8-byte header -> ifd_offset), then Range at exact IFD
           entry table [ifd_offset .. ifd_offset+2+12*n_entries-1] (never image strips).

Usage:
  /tmp/f1_venv/bin/python experiments/T37-benchmark-photo/inventory_frag5_frag6_metadata.py \
      --out-json experiments/T37-benchmark-photo/results/frag5_frag6_metadata_inventory.json
"""
from __future__ import annotations

import argparse
import hashlib
import json
import re
import struct
import subprocess
import sys
import urllib.request
from datetime import datetime, timezone
from pathlib import Path
from urllib.parse import unquote

ROOT_URL = "https://dl.ash2txt.org/"
FRAG5_BASE = "https://dl.ash2txt.org/fragments/Frag5/PHerc1667Cr1Fr3.volpkg/"
FRAG6_BASE = "https://dl.ash2txt.org/fragments/Frag6/PHerc51Cr4Fr8.volpkg/"


def http_range(url: str, start: int, end: int, timeout: int = 20) -> tuple[bytes, dict]:
    headers = {
        "User-Agent": "herculaneum-t37-metadata-inventory/2.0",
        "Range": f"bytes={start}-{end}",
    }
    req = urllib.request.Request(url, headers=headers)
    with urllib.request.urlopen(req, timeout=timeout) as resp:
        if resp.status != 206:
            raise ValueError(f"Expected HTTP 206 Partial Content for {url}, got {resp.status}")
        expected = end - start + 1
        data = resp.read(expected)
        info = {
            "status": resp.status,
            "content_range": resp.headers.get("Content-Range"),
            "last_modified": resp.headers.get("Last-Modified"),
            "etag": resp.headers.get("ETag"),
            "bytes_fetched": len(data),
        }
        return data, info


def http_get_text(url: str, max_bytes: int = 65536, timeout: int = 20) -> tuple[bytes, dict]:
    headers = {"User-Agent": "herculaneum-t37-metadata-inventory/2.0"}
    req = urllib.request.Request(url, headers=headers)
    with urllib.request.urlopen(req, timeout=timeout) as resp:
        data = resp.read(max_bytes)
        info = {
            "status": resp.status,
            "content_length": resp.headers.get("Content-Length"),
            "last_modified": resp.headers.get("Last-Modified"),
            "etag": resp.headers.get("ETag"),
            "bytes_fetched": len(data),
        }
        return data, info


def list_dir(url: str) -> list[dict]:
    raw, _ = http_get_text(url, max_bytes=2 * 1024 * 1024)
    html = raw.decode("utf-8", "replace")
    rows = re.findall(
        r'<tr><td class="link"><a href="([^"]+)"[^>]*>([^<]+)</a></td>'
        r'<td class="size">([^<]*)</td><td class="date">([^<]*)</td></tr>',
        html,
    )
    out = []
    for href, _label, size, date in rows:
        if href == "../":
            continue
        out.append(
            {
                "href": href,
                "name": unquote(href),
                "is_dir": href.endswith("/"),
                "size_str": size.strip(),
                "date_str": date.strip(),
            }
        )
    return out


def probe_png_ihdr(url: str) -> dict:
    data, info = http_range(url, 0, 32)
    if len(data) < 29 or data[:8] != b"\x89PNG\r\n\x1a\n" or data[12:16] != b"IHDR":
        raise ValueError(f"Invalid PNG IHDR at {url}")
    w, h, bit_depth, color_type, _comp, _flt, interlace = struct.unpack(">IIBBBBB", data[16:29])
    color_names = {0: "grayscale", 2: "rgb", 3: "indexed", 4: "gray+alpha", 6: "rgba"}
    return {
        "url": url,
        "ranges_fetched": ["0-32"],
        "total_bytes_fetched": len(data),
        "image_pixel_bytes_fetched": 0,
        "http": info,
        "header": {
            "format": "PNG",
            "width": w,
            "height": h,
            "bit_depth": bit_depth,
            "color_type": color_names.get(color_type, str(color_type)),
            "interlace": interlace,
        },
    }


def probe_psd_header(url: str) -> dict:
    data, info = http_range(url, 0, 25)
    if len(data) < 26 or data[:4] != b"8BPS":
        raise ValueError(f"Invalid PSD header at {url}")
    version, channels, h, w, depth, color_mode = struct.unpack(">H6xHIIHH", data[4:26])
    modes = {0: "Bitmap", 1: "Grayscale", 2: "Indexed", 3: "RGB", 4: "CMYK"}
    return {
        "url": url,
        "ranges_fetched": ["0-25"],
        "total_bytes_fetched": len(data),
        "image_pixel_bytes_fetched": 0,
        "http": info,
        "header": {
            "format": "PSD",
            "version": version,
            "channels": channels,
            "height": h,
            "width": w,
            "bit_depth": depth,
            "color_mode": modes.get(color_mode, str(color_mode)),
        },
    }


def probe_tiff_ifd(url: str) -> dict:
    hdr, info0 = http_range(url, 0, 7)
    if len(hdr) < 8 or hdr[:2] not in (b"II", b"MM"):
        raise ValueError(f"Invalid TIFF header at {url}")
    endian = "<" if hdr[:2] == b"II" else ">"
    magic = struct.unpack(endian + "H", hdr[2:4])[0]
    if magic != 42:
        return {
            "url": url,
            "ranges_fetched": ["0-7"],
            "total_bytes_fetched": len(hdr),
            "image_pixel_bytes_fetched": 0,
            "http": info0,
            "header": {"format": "TIFF", "magic": magic, "note": "BigTIFF or non-classic TIFF"},
        }
    ifd_off = struct.unpack(endian + "I", hdr[4:8])[0]
    cnt_bytes, _ = http_range(url, ifd_off, ifd_off + 1)
    n_entries = struct.unpack(endian + "H", cnt_bytes)[0]
    tbl_start = ifd_off + 2
    tbl_end = tbl_start + 12 * n_entries - 1
    tbl, info_tbl = http_range(url, tbl_start, tbl_end)
    tag_names = {
        256: "ImageWidth",
        257: "ImageLength",
        258: "BitsPerSample",
        259: "Compression",
        262: "PhotometricInterpretation",
        277: "SamplesPerPixel",
        296: "ResolutionUnit",
    }
    tags = {}
    for i in range(n_entries):
        off = 12 * i
        tag, typ, cnt, val_off = struct.unpack(endian + "HHII", tbl[off : off + 12])
        if tag in tag_names:
            if typ == 3 and cnt == 1:
                val = struct.unpack(endian + "H", tbl[off + 8 : off + 10])[0]
            elif typ == 4 and cnt == 1:
                val = val_off
            else:
                val = {"type": typ, "count": cnt, "val_or_off": val_off}
            tags[tag_names[tag]] = val
    return {
        "url": url,
        "ranges_fetched": ["0-7", f"{ifd_off}-{ifd_off + 1}", f"{tbl_start}-{tbl_end}"],
        "total_bytes_fetched": len(hdr) + len(cnt_bytes) + len(tbl),
        "image_pixel_bytes_fetched": 0,
        "http": info_tbl,
        "header": {"format": "TIFF", "endian": endian, "ifd_offset": ifd_off, "n_entries": n_entries, "tags": tags},
    }


def fetch_json_or_text(url: str) -> dict:
    try:
        raw, info = http_get_text(url, max_bytes=65536)
        txt = raw.decode("utf-8", "replace")
        entry = {"url": url, "sha256": hashlib.sha256(raw).hexdigest(), "http": info}
        if url.endswith((".json", ".zattrs", ".zarray")):
            entry["json"] = json.loads(txt)
        else:
            entry["text"] = txt
        return entry
    except Exception as e:
        return {"url": url, "error": str(e)}


def summarize_surface_volume(url: str) -> dict:
    items = list_dir(url)
    tifs = [it for it in items if it["name"].endswith(".tif")]
    others = [it for it in items if not it["name"].endswith(".tif")]
    return {
        "url": url,
        "n_tif_slices": len(tifs),
        "first_tif": tifs[0] if tifs else None,
        "last_tif": tifs[-1] if tifs else None,
        "other_files": others,
    }


def inspect_fragment(name: str, base: str, work_dir: str, vol_ids: list[str], zarr_dirs: list[str]) -> dict:
    sp_url = f"{base}working/{work_dir}/surface_processing/"
    sv_url = f"{sp_url}surface_volume/"
    listings = {
        "root": {"url": base, "items": list_dir(base)},
        "working": {"url": base + "working/", "items": list_dir(base + "working/")},
        "working_primary": {"url": f"{base}working/{work_dir}/", "items": list_dir(f"{base}working/{work_dir}/")},
        "surface_processing": {"url": sp_url, "items": list_dir(sp_url)},
        "surface_volume": summarize_surface_volume(sv_url),
        "transforms": {"url": base + "transforms/", "items": list_dir(base + "transforms/")},
        "paths": {"url": base + "paths/", "items": list_dir(base + "paths/")},
        "volumes": {"url": base + "volumes/", "items": list_dir(base + "volumes/")},
        "volumes_zarr": {"url": base + "volumes_zarr/", "items": list_dir(base + "volumes_zarr/")},
    }

    metadata_files = {
        "config_json": fetch_json_or_text(base + "config.json"),
        "surface_volume_meta_json": fetch_json_or_text(sv_url + "meta.json"),
    }
    for vid in vol_ids:
        metadata_files[f"volume_{vid}_meta_json"] = fetch_json_or_text(f"{base}volumes/{vid}/meta.json")
    for zd in zarr_dirs:
        metadata_files[f"zarr_{zd}_level0_zarray"] = fetch_json_or_text(f"{base}volumes_zarr/{zd}/0/.zarray")
    for tr in listings["transforms"]["items"]:
        if tr["name"].endswith(".json"):
            metadata_files[f"transform_{tr['name']}"] = fetch_json_or_text(f"{base}transforms/{tr['href']}")

    # Exact metadata-bounded binary probes (0 image pixel bytes!)
    probes = {
        "aligned_ir_png": probe_png_ihdr(sp_url + "ir.png"),
        "inklabels_psd": probe_psd_header(sp_url + "inklabels.psd"),
        "inklabels_png": probe_png_ihdr(sp_url + "inklabels.png"),
        "mask_png": probe_png_ihdr(sp_url + "mask.png"),
        "result_tif": probe_tiff_ifd(sp_url + "result.tif"),
        "surface_volume_slice00_tif": probe_tiff_ifd(sv_url + "00.tif"),
    }

    return {
        "fragment_name": name,
        "base_url": base,
        "primary_surface_processing_url": sp_url,
        "directory_listings": listings,
        "metadata_files": metadata_files,
        "binary_header_probes_exact_metadata_ranges": probes,
    }


def sha256_file(path: Path) -> str:
    h = hashlib.sha256()
    with path.open("rb") as f:
        for chunk in iter(lambda: f.read(1 << 20), b""):
            h.update(chunk)
    return h.hexdigest()


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--out-json", type=Path, required=True)
    args = ap.parse_args()

    commit = subprocess.check_output(["git", "rev-parse", "HEAD"], text=True).strip()
    dirty = bool(subprocess.check_output(["git", "status", "--porcelain"], text=True).strip())

    frag5 = inspect_fragment(
        "Frag5 (PHerc1667Cr1Fr3)",
        FRAG5_BASE,
        "PHerc1667Cr01Fr03_70keV_3.24um",
        vol_ids=["20231121133215", "20231130111236"],
        zarr_dirs=["70keV_3.24um_.zarr", "70keV_7.91um_.zarr"],
    )
    frag6 = inspect_fragment(
        "Frag6 (PHerc51Cr4Fr8)",
        FRAG6_BASE,
        "PHerc0051Cr04Fr08_53keV_3.24um",
        vol_ids=["20231121152933", "20231130112027", "20231201112849", "20231201120546"],
        zarr_dirs=["53keV_3.24um_.zarr", "53keV_7.91um_.zarr", "70keV_3.24um_.zarr", "88keV_3.24um_.zarr"],
    )

    total_pixel_bytes = sum(
        p["image_pixel_bytes_fetched"]
        for frag in (frag5, frag6)
        for p in frag["binary_header_probes_exact_metadata_ranges"].values()
    )
    if total_pixel_bytes != 0:
        raise ValueError(f"Expected 0 image pixel bytes fetched, got {total_pixel_bytes}")

    result = {
        "schema_version": "t37-frag5-frag6-metadata-inventory-v1",
        "timestamp_utc": datetime.now(timezone.utc).isoformat(),
        "scope": "metadata_only_zero_pixel_bytes_fetched",
        "image_pixel_bytes_fetched": 0,
        "ink_labels_read": False,
        "git_commit": commit,
        "git_dirty": dirty,
        "script_path": str(Path(__file__).as_posix()),
        "script_sha256": sha256_file(Path(__file__)),
        "command": " ".join(sys.argv),
        "root_license_url": ROOT_URL + "LICENSE.txt",
        "root_license_sha256": fetch_json_or_text(ROOT_URL + "LICENSE.txt")["sha256"],
        "fragments": {
            "Frag5": frag5,
            "Frag6": frag6,
        },
    }

    args.out_json.parent.mkdir(parents=True, exist_ok=True)
    args.out_json.write_text(json.dumps(result, indent=2) + "\n")
    print(f"Wrote {args.out_json} (image_pixel_bytes_fetched=0)")
    for fname, fdata in result["fragments"].items():
        sv = fdata["directory_listings"]["surface_volume"]
        print(f"=== {fname}: n_tif_slices={sv['n_tif_slices']} ===")
        for k, v in fdata["binary_header_probes_exact_metadata_ranges"].items():
            print(f"  {k:28s}: bytes={v['total_bytes_fetched']:4d} header={v['header']}")


if __name__ == "__main__":
    main()
