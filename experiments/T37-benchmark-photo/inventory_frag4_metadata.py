#!/usr/bin/env python3
"""T37 — Strictly metadata-only inventory of Frag4 (PHercParis1Fr39.volpkg) on dl.ash2txt.org.

Safeguards:
  - image_pixels_read = False, ink_labels_read = False.
  - Only fetches HTML directory listings, small JSON/TXT metadata files (< 64 KiB),
    HTTP HEAD headers, and minimal binary file headers via HTTP Range (<= 4096 bytes)
    to parse PNG IHDR / PSD header / TIFF IFD dimensions without reading any pixel data.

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


def http_get_bytes(url: str, max_bytes: int | None = None, timeout: int = 20) -> tuple[bytes, dict]:
    headers = {"User-Agent": "herculaneum-t37-metadata-inventory/1.0"}
    if max_bytes is not None:
        headers["Range"] = f"bytes=0-{max_bytes - 1}"
    req = urllib.request.Request(url, headers=headers)
    with urllib.request.urlopen(req, timeout=timeout) as resp:
        data = resp.read(max_bytes) if max_bytes is not None else resp.read()
        info = {
            "status": resp.status,
            "content_length": resp.headers.get("Content-Length"),
            "content_range": resp.headers.get("Content-Range"),
            "last_modified": resp.headers.get("Last-Modified"),
            "etag": resp.headers.get("ETag"),
            "content_type": resp.headers.get("Content-Type"),
            "bytes_fetched": len(data),
        }
        return data, info


def list_dir(url: str) -> list[dict]:
    raw, _ = http_get_bytes(url, max_bytes=None)
    html = raw.decode("utf-8", "replace")
    rows = re.findall(
        r'<tr><td class="link"><a href="([^"]+)"[^>]*>([^<]+)</a></td>'
        r'<td class="size">([^<]*)</td><td class="date">([^<]*)</td></tr>',
        html,
    )
    out = []
    for href, label, size, date in rows:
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


def parse_png_ihdr(data: bytes) -> dict:
    if len(data) < 29 or data[:8] != b"\x89PNG\r\n\x1a\n" or data[12:16] != b"IHDR":
        return {"error": "Not a valid PNG IHDR"}
    w, h, bit_depth, color_type, comp, flt, interlace = struct.unpack(">IIBBBBB", data[16:29])
    color_names = {0: "grayscale", 2: "rgb", 3: "indexed", 4: "gray+alpha", 6: "rgba"}
    return {
        "format": "PNG",
        "width": w,
        "height": h,
        "bit_depth": bit_depth,
        "color_type": color_names.get(color_type, str(color_type)),
        "interlace": interlace,
    }


def parse_psd_header(data: bytes) -> dict:
    if len(data) < 26 or data[:4] != b"8BPS":
        return {"error": "Not a valid PSD header"}
    version, channels, h, w, depth, color_mode = struct.unpack(">H6xHIIHH", data[4:26])
    modes = {0: "Bitmap", 1: "Grayscale", 2: "Indexed", 3: "RGB", 4: "CMYK"}
    return {
        "format": "PSD",
        "version": version,
        "channels": channels,
        "height": h,
        "width": w,
        "bit_depth": depth,
        "color_mode": modes.get(color_mode, str(color_mode)),
    }


def parse_tiff_header(data: bytes) -> dict:
    if len(data) < 16 or data[:2] not in (b"II", b"MM"):
        return {"error": "Not a valid TIFF header"}
    endian = "<" if data[:2] == b"II" else ">"
    magic = struct.unpack(endian + "H", data[2:4])[0]
    if magic != 42:
        return {"format": "TIFF", "magic": magic, "note": "BigTIFF or non-classic TIFF"}
    ifd_off = struct.unpack(endian + "I", data[4:8])[0]
    if ifd_off + 2 > len(data):
        return {"format": "TIFF", "endian": endian, "ifd_offset": ifd_off, "note": "IFD beyond header probe"}
    n_entries = struct.unpack(endian + "H", data[ifd_off : ifd_off + 2])[0]
    tags = {}
    tag_names = {
        256: "ImageWidth",
        257: "ImageLength",
        258: "BitsPerSample",
        259: "Compression",
        262: "PhotometricInterpretation",
        277: "SamplesPerPixel",
        282: "XResolution",
        283: "YResolution",
        296: "ResolutionUnit",
    }
    for i in range(n_entries):
        off = ifd_off + 2 + 12 * i
        if off + 12 > len(data):
            break
        tag, typ, cnt, val_off = struct.unpack(endian + "HHII", data[off : off + 12])
        if tag in tag_names:
            if typ == 3 and cnt == 1:  # SHORT inline
                val = struct.unpack(endian + "H", data[off + 8 : off + 10])[0]
            elif typ == 4 and cnt == 1:  # LONG inline
                val = val_off
            else:
                val = {"type": typ, "count": cnt, "val_or_off": val_off}
            tags[tag_names[tag]] = val
    return {"format": "TIFF", "endian": endian, "ifd_offset": ifd_off, "tags": tags}


def parse_jpeg_sof(data: bytes) -> dict:
    if len(data) < 4 or data[:2] != b"\xff\xd8":
        return {"error": "Not a valid JPEG header"}
    i = 2
    while i + 9 < len(data):
        if data[i] != 0xFF:
            i += 1
            continue
        marker = data[i + 1]
        if marker in (0xC0, 0xC1, 0xC2):
            length, prec, h, w, comps = struct.unpack(">HBHHB", data[i + 2 : i + 10])
            return {"format": "JPEG", "precision": prec, "height": h, "width": w, "components": comps}
        if marker in (0xD8, 0xD9, 0x01) or (0xD0 <= marker <= 0xD7):
            i += 2
            continue
        if i + 4 > len(data):
            break
        seg_len = struct.unpack(">H", data[i + 2 : i + 4])[0]
        i += 2 + seg_len
    return {"format": "JPEG", "note": "SOF marker beyond header probe"}


def probe_header(url: str, kind: str) -> dict:
    max_b = 64 if kind in ("png", "psd") else 4096
    if kind == "jpeg":
        max_b = 32768  # EXIF APP1 can precede SOF0
    raw, info = http_get_bytes(url, max_bytes=max_b)
    if kind == "png":
        parsed = parse_png_ihdr(raw)
    elif kind == "psd":
        parsed = parse_psd_header(raw)
    elif kind == "tiff":
        parsed = parse_tiff_header(raw)
    elif kind == "jpeg":
        parsed = parse_jpeg_sof(raw)
    else:
        parsed = {}
    return {"url": url, "http": info, "header": parsed}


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
        try:
            raw, info = http_get_bytes(url, max_bytes=65536)
            txt = raw.decode("utf-8", "replace")
            entry = {
                "url": url,
                "sha256": hashlib.sha256(raw).hexdigest(),
                "http": info,
            }
            if url.endswith(".json") or url.endswith(".zattrs") or url.endswith(".zarray"):
                entry["json"] = json.loads(txt)
            else:
                entry["text"] = txt
            metadata_files[k] = entry
        except Exception as e:
            metadata_files[k] = {"url": url, "error": str(e)}

    # 3. Minimal binary header probes via HTTP Range (ZERO pixel reads!)
    ir_raw_href = quote("PHerc Paris 1 Cornici 2-FRR 39-01392-1000nmS40-FStop 8-Lens=.tif")
    header_probes = {
        "raw_ir_1000nm_tif": probe_header(FRAG4_BASE + "working/reference/" + ir_raw_href, "tiff"),
        "ref_photo_imgA_jpg": probe_header(FRAG4_BASE + "working/reference/PHercParis1-Fg39_ImgA.jpg", "jpeg"),
        "ref_photo_imgB_jpg": probe_header(FRAG4_BASE + "working/reference/PHercParis1-Fg39_ImgB.jpg", "jpeg"),
        "aligned_ir_png": probe_header(FRAG4_BASE + "working/54keV_exposed_surface/extras/PHercParis1Fr39_54keV_ir.png", "png"),
        "alignment_psd": probe_header(FRAG4_BASE + "working/54keV_exposed_surface/extras/PHercParis1Fr39_54keV_alignment.psd", "psd"),
        "inklabels_png": probe_header(FRAG4_BASE + "working/54keV_exposed_surface/PHercParis1Fr39_54keV_inklabels.png", "png"),
        "mask_png": probe_header(FRAG4_BASE + "working/54keV_exposed_surface/PHercParis1Fr39_54keV_mask.png", "png"),
        "surface_png": probe_header(FRAG4_BASE + "working/54keV_exposed_surface/extras/PHercParis1Fr39_54keV.png", "png"),
        "surface_volume_slice00_tif": probe_header(
            FRAG4_BASE + "working/54keV_exposed_surface/PHercParis1Fr39_54keV_surface_volume/00.tif", "tiff"
        ),
    }

    result = {
        "schema_version": "t37-frag4-metadata-inventory-v1",
        "timestamp_utc": datetime.now(timezone.utc).isoformat(),
        "scope": "metadata_only_no_pixel_reads",
        "image_pixels_read": False,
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
        "binary_header_probes_range_only": header_probes,
    }

    args.out_json.parent.mkdir(parents=True, exist_ok=True)
    args.out_json.write_text(json.dumps(result, indent=2) + "\n")
    print(f"Wrote {args.out_json}")
    for k, v in header_probes.items():
        print(f"  {k:28s}: bytes_fetched={v['http']['bytes_fetched']:5d}  header={v['header']}")


if __name__ == "__main__":
    main()
