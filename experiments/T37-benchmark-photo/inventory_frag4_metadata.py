#!/usr/bin/env python3
"""T37 — Strictly metadata-only inventory of Frag4 (PHercParis1Fr39.volpkg) on dl.ash2txt.org.

Safeguards (zero image pixel bytes fetched over HTTP):
  - image_pixel_bytes_fetched = 0, ink_labels_read = False.
  - PNG  : Range bytes=0-32 (8-byte signature + 25-byte IHDR chunk only; never IDAT).
  - PSD  : Range bytes=0-25 (26-byte fixed file header only).
  - TIFF : Range bytes=0-7 (8-byte header -> ifd_offset), then Range at exact IFD
           entry table [ifd_offset .. ifd_offset+2+12*n_entries-1] (never image strips).
  - JPEG : Walk segment markers by exact Range (2-byte marker + 2-byte length), stopping
           at SOF0/1/2 and refusing to cross SOS (0xFF 0xDA) scan data.

Usage:
  /tmp/f1_venv/bin/python experiments/T37-benchmark-photo/inventory_frag4_metadata.py \
      --out-json experiments/T37-benchmark-photo/results/frag4_metadata_inventory.json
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
from urllib.parse import quote, unquote

ROOT_URL = "https://dl.ash2txt.org/"
FRAG4_BASE = "https://dl.ash2txt.org/fragments/Frag4/PHercParis1Fr39.volpkg/"


def http_range(url: str, start: int, end: int, timeout: int = 20) -> tuple[bytes, dict]:
    """Fetch exact inclusive byte range [start, end] via HTTP Range."""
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
    # 8-byte PNG signature + 4-byte length + 4-byte 'IHDR' + 13-byte IHDR + 4-byte CRC = 33 bytes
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
    # Fixed 26-byte PSD header (bytes 0..25)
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
    # Step 1: exact 8-byte TIFF header (bytes 0..7)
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
    # Step 2: exact 2-byte IFD entry count at [ifd_off, ifd_off+1]
    cnt_bytes, _ = http_range(url, ifd_off, ifd_off + 1)
    n_entries = struct.unpack(endian + "H", cnt_bytes)[0]
    # Step 3: exact IFD table [ifd_off+2 .. ifd_off+2+12*n_entries-1] (metadata directory only)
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


def probe_jpeg_sof(url: str) -> dict:
    # Walk JPEG segment headers (4 bytes each) by exact Range, never reading SOS scan payload
    soi, info0 = http_range(url, 0, 1)
    if soi != b"\xff\xd8":
        raise ValueError(f"Invalid JPEG SOI at {url}")
    ranges = ["0-1"]
    total = 2
    pos = 2
    for _ in range(64):
        hdr, info = http_range(url, pos, pos + 3)
        ranges.append(f"{pos}-{pos + 3}")
        total += len(hdr)
        if len(hdr) < 4 or hdr[0] != 0xFF:
            raise ValueError(f"Unexpected JPEG marker at offset {pos} for {url}")
        marker = hdr[1]
        seg_len = struct.unpack(">H", hdr[2:4])[0]
        if marker == 0xDA:  # SOS — refuse to read compressed scan data
            raise ValueError(f"Reached JPEG SOS without finding SOF at {url}")
        if marker in (0xC0, 0xC1, 0xC2):
            sof_payload, info_sof = http_range(url, pos + 4, pos + 9)
            ranges.append(f"{pos + 4}-{pos + 9}")
            total += len(sof_payload)
            prec, h, w, comps = struct.unpack(">BHHB", sof_payload)
            return {
                "url": url,
                "ranges_fetched": ranges,
                "total_bytes_fetched": total,
                "image_pixel_bytes_fetched": 0,
                "http": info_sof,
                "header": {"format": "JPEG", "precision": prec, "height": h, "width": w, "components": comps},
            }
        pos += 2 + seg_len
    raise ValueError(f"Exceeded segment limit walking JPEG markers at {url}")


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

    # 1. Directory listings (metadata-only)
    dirs_to_list = {
        "root": FRAG4_BASE,
        "working": FRAG4_BASE + "working/",
        "working_reference": FRAG4_BASE + "working/reference/",
        "working_54keV_exposed_surface": FRAG4_BASE + "working/54keV_exposed_surface/",
        "working_54keV_extras": FRAG4_BASE + "working/54keV_exposed_surface/extras/",
        "working_54keV_surface_volume": FRAG4_BASE + "working/54keV_exposed_surface/PHercParis1Fr39_54keV_surface_volume/",
        "volumes": FRAG4_BASE + "volumes/",
        "volumes_standardized": FRAG4_BASE + "volumes_standardized/",
        "volumes_zarr": FRAG4_BASE + "volumes_zarr/",
        "paths": FRAG4_BASE + "paths/",
        "renders": FRAG4_BASE + "renders/",
        "transforms": FRAG4_BASE + "transforms/",
    }
    listings = {}
    for k, url in dirs_to_list.items():
        items = list_dir(url)
        if k == "working_54keV_surface_volume":
            tifs = [it for it in items if it["name"].endswith(".tif")]
            others = [it for it in items if not it["name"].endswith(".tif")]
            listings[k] = {
                "url": url,
                "n_tif_slices": len(tifs),
                "first_tif": tifs[0] if tifs else None,
                "last_tif": tifs[-1] if tifs else None,
                "other_files": others,
            }
        else:
            listings[k] = {"url": url, "items": items}

    # 2. Small text/JSON metadata files (including dl.ash2txt.org/LICENSE.txt)
    text_urls = {
        "dl_root_license_txt": ROOT_URL + "LICENSE.txt",
        "volpkg_config_json": FRAG4_BASE + "config.json",
        "vol_54keV_meta_json": FRAG4_BASE + "volumes/20230215185642/meta.json",
        "vol_88keV_meta_json": FRAG4_BASE + "volumes/20230222173037/meta.json",
        "surface_volume_meta_json": FRAG4_BASE + "working/54keV_exposed_surface/PHercParis1Fr39_54keV_surface_volume/meta.json",
        "extras_surface_volume_json": FRAG4_BASE + "working/54keV_exposed_surface/extras/PHercParis1Fr39_54keV_surface_volume.json",
        "extras_grid2x1_txt": FRAG4_BASE + "working/54keV_exposed_surface/extras/PHercParis1Fr39_54keV_surface_volume_grid2x1.txt",
        "extras_grid2x1_r0c0_json": FRAG4_BASE + "working/54keV_exposed_surface/extras/PHercParis1Fr39_54keV_surface_volume_grid2x1_row0_col0.json",
        "extras_grid2x1_r1c0_json": FRAG4_BASE + "working/54keV_exposed_surface/extras/PHercParis1Fr39_54keV_surface_volume_grid2x1_row1_col0.json",
        "zarr_54keV_zattrs": FRAG4_BASE + "volumes_zarr/54keV_3.24um_.zarr/.zattrs",
        "zarr_54keV_level0_zarray": FRAG4_BASE + "volumes_zarr/54keV_3.24um_.zarr/0/.zarray",
    }
    metadata_files = {}
    for k, url in text_urls.items():
        raw, info = http_get_text(url, max_bytes=65536)
        txt = raw.decode("utf-8", "replace")
        entry = {"url": url, "sha256": hashlib.sha256(raw).hexdigest(), "http": info}
        if url.endswith((".json", ".zattrs", ".zarray")):
            entry["json"] = json.loads(txt)
        else:
            entry["text"] = txt
        metadata_files[k] = entry

    # 3. Exact metadata-bounded binary header probes (ZERO image pixel bytes fetched!)
    ir_raw_href = quote("PHerc Paris 1 Cornici 2-FRR 39-01392-1000nmS40-FStop 8-Lens=.tif")
    header_probes = {
        "raw_ir_1000nm_tif": probe_tiff_ifd(FRAG4_BASE + "working/reference/" + ir_raw_href),
        "ref_photo_imgA_jpg": probe_jpeg_sof(FRAG4_BASE + "working/reference/PHercParis1-Fg39_ImgA.jpg"),
        "ref_photo_imgB_jpg": probe_jpeg_sof(FRAG4_BASE + "working/reference/PHercParis1-Fg39_ImgB.jpg"),
        "aligned_ir_png": probe_png_ihdr(FRAG4_BASE + "working/54keV_exposed_surface/extras/PHercParis1Fr39_54keV_ir.png"),
        "alignment_psd": probe_psd_header(FRAG4_BASE + "working/54keV_exposed_surface/extras/PHercParis1Fr39_54keV_alignment.psd"),
        "inklabels_png": probe_png_ihdr(FRAG4_BASE + "working/54keV_exposed_surface/PHercParis1Fr39_54keV_inklabels.png"),
        "mask_png": probe_png_ihdr(FRAG4_BASE + "working/54keV_exposed_surface/PHercParis1Fr39_54keV_mask.png"),
        "surface_png": probe_png_ihdr(FRAG4_BASE + "working/54keV_exposed_surface/extras/PHercParis1Fr39_54keV.png"),
        "surface_volume_slice00_tif": probe_tiff_ifd(
            FRAG4_BASE + "working/54keV_exposed_surface/PHercParis1Fr39_54keV_surface_volume/00.tif"
        ),
    }

    total_pixel_bytes = sum(v["image_pixel_bytes_fetched"] for v in header_probes.values())
    if total_pixel_bytes != 0:
        raise ValueError(f"Expected 0 image pixel bytes fetched, got {total_pixel_bytes}")

    result = {
        "schema_version": "t37-frag4-metadata-inventory-v2",
        "timestamp_utc": datetime.now(timezone.utc).isoformat(),
        "scope": "metadata_only_zero_pixel_bytes_fetched",
        "image_pixel_bytes_fetched": 0,
        "ink_labels_read": False,
        "git_commit": commit,
        "git_dirty": dirty,
        "script_path": str(Path(__file__).as_posix()),
        "script_sha256": sha256_file(Path(__file__)),
        "command": " ".join(sys.argv),
        "target_fragment": "Frag4 (PHercParis1Fr39)",
        "base_url": FRAG4_BASE,
        "directory_listings": listings,
        "metadata_files": metadata_files,
        "binary_header_probes_exact_metadata_ranges": header_probes,
    }

    args.out_json.parent.mkdir(parents=True, exist_ok=True)
    args.out_json.write_text(json.dumps(result, indent=2) + "\n")
    print(f"Wrote {args.out_json} (image_pixel_bytes_fetched=0)")
    for k, v in header_probes.items():
        print(f"  {k:28s}: total_bytes={v['total_bytes_fetched']:4d} ranges={v['ranges_fetched']} header={v['header']}")


if __name__ == "__main__":
    main()
