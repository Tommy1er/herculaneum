#!/usr/bin/env python3
"""T37 - read the photo alignment recorded inside Frag4's alignment.psd, without image data.

The Photoshop file stores the infrared photo as a smart object with a Puppet Warp smart
filter. Its layer records hold the pins and the full warp mesh. This script walks the PSD
structure with exact HTTP ranges and reads headers, XMP and layer records only. It never
requests channel data, thumbnails (resources 1033/1036) or the cached filter pixels (FEid).

The pins and mesh are EduceLab data, whose licence forbids redistribution. The JSON
therefore holds aggregate numbers and SHA-256 digests only; --private-npz writes the pins
and mesh to a path that must be outside this repository.

Usage:
  python experiments/T37-benchmark-photo/frag4_alignment_provenance.py \
      --out-json experiments/T37-benchmark-photo/results/frag4_alignment_provenance.json
"""
from __future__ import annotations

import argparse
import hashlib
import json
import re
import struct
import subprocess
import sys
from datetime import datetime, timezone
from pathlib import Path

import numpy as np

sys.path.insert(0, str(Path(__file__).resolve().parent))
from inventory_frag4_metadata import FRAG4_BASE, http_range, sha256_file  # noqa: E402

REPO = Path(__file__).resolve().parents[2]
SURFACE = FRAG4_BASE + "working/54keV_exposed_surface/"
EXTRAS = SURFACE + "extras/PHercParis1Fr39_54keV"
NOMINAL_UM_PER_PX = 3.24
RAW_IR_SIZE = (3072, 2056)
MAX_RECORD = 2_000_000


class PsdError(ValueError):
    """The file does not have the structure this reader understands."""


class HttpReader:
    """Exact-range reader that logs every byte range it requests."""

    def __init__(self, url: str):
        self.url, self.ranges, self.last_modified = url, [], None

    def __call__(self, start: int, length: int) -> bytes:
        data, info = http_range(self.url, start, start + length - 1)
        if len(data) != length:
            raise PsdError(f"short read at {start}: {len(data)} of {length} bytes")
        self.ranges.append((start, length))
        self.last_modified = info["last_modified"]
        return data


class Descriptor:
    """Photoshop action descriptor, as stored in SoLd blocks."""

    def __init__(self, data: bytes, pos: int = 0):
        self.data, self.pos = data, pos

    def raw(self, n: int) -> bytes:
        out = self.data[self.pos:self.pos + n]
        if len(out) != n:
            raise PsdError("truncated descriptor")
        self.pos += n
        return out

    def num(self, fmt: str):
        return struct.unpack(">" + fmt, self.raw(struct.calcsize(">" + fmt)))[0]

    def text(self) -> str:
        return self.raw(2 * self.num("I")).decode("utf-16-be").rstrip("\0")

    def key(self) -> str:
        return self.raw(self.num("I") or 4).decode("latin1")

    def obj(self) -> dict:
        self.text()
        out = {"_class": self.key()}
        for _ in range(self.num("I")):
            k = self.key()
            out[k] = self.value()
        return out

    def reference(self) -> list:
        out = []
        for _ in range(self.num("I")):
            kind = self.raw(4).decode("latin1")
            if kind in ("Idnt", "indx"):
                out.append((kind, self.num("I")))
                continue
            self.text()
            cls = self.key()
            if kind == "Clss":
                out.append((kind, cls))
            elif kind == "Enmr":
                out.append((kind, cls, self.key(), self.key()))
            elif kind == "prop":
                out.append((kind, cls, self.key()))
            elif kind == "name":
                out.append((kind, cls, self.text()))
            elif kind == "rele":
                out.append((kind, cls, self.num("I")))
            else:
                raise PsdError(f"unknown reference type {kind!r}")
        return out

    def value(self):
        t = self.raw(4).decode("latin1")
        if t in ("Objc", "GlbO"):
            return self.obj()
        if t == "VlLs":
            return [self.value() for _ in range(self.num("I"))]
        if t == "obj ":
            return self.reference()
        if t == "doub":
            return self.num("d")
        if t == "UntF":
            return (self.raw(4).decode("latin1"), self.num("d"))
        if t == "TEXT":
            return self.text()
        if t == "enum":
            return f"{self.key()}.{self.key()}"
        if t == "long":
            return self.num("i")
        if t == "comp":
            return self.num("q")
        if t == "bool":
            return bool(self.num("B"))
        if t in ("tdta", "alis"):
            return self.raw(self.num("I"))
        raise PsdError(f"unknown descriptor type {t!r} at {self.pos - 4}")


def read_psd(read, base: int = 0) -> dict:
    """Header, XMP and layer records of the PSD/PSB starting at `base`; no channel data."""
    sig, version, height, width, depth, mode = struct.unpack(">4sH8xIIHH", read(base, 26))
    if sig != b"8BPS" or version not in (1, 2):
        raise PsdError(f"not a PSD/PSB at {base}")
    big = version == 2
    n, fmt = (8, ">Q") if big else (4, ">I")
    pos = base + 26
    pos += 4 + struct.unpack(">I", read(pos, 4))[0]
    size = struct.unpack(">I", read(pos, 4))[0]
    pos, end, xmp = pos + 4, pos + 4 + size, ""
    while pos + 12 <= end:
        head = read(pos, 7)
        if head[:4] not in (b"8BIM", b"MeSa"):
            raise PsdError(f"bad image resource at {pos}")
        data = pos + 7 + head[6] + (head[6] + 1) % 2
        length = struct.unpack(">I", read(data, 4))[0]
        if struct.unpack(">H", head[4:6])[0] == 1060:
            xmp = read(data + 4, length).decode("utf-8", "replace")
        pos = data + 4 + length + length % 2
    pos = end
    mask_end = pos + n + struct.unpack(fmt, read(pos, n))[0]
    layer_len = struct.unpack(fmt, read(pos + n, n))[0]
    layer_end = pos + 2 * n + layer_len + layer_len % 2
    layers, pos = [], pos + 2 * n
    count = abs(struct.unpack(">h", read(pos, 2))[0]) if layer_len else 0
    pos += 2
    for _ in range(count):
        top, left, bottom, right, channels = struct.unpack(">iiiiH", read(pos, 18))
        pos += 18 + channels * (2 + n)
        extra_len = struct.unpack(">I", read(pos + 12, 4))[0]
        if extra_len > MAX_RECORD:
            raise PsdError(f"layer record of {extra_len} bytes at {pos}")
        extra = read(pos + 16, extra_len)
        pos += 16 + extra_len
        q = 4 + struct.unpack(">I", extra[:4])[0]
        q += 4 + struct.unpack(">I", extra[q:q + 4])[0]
        name = extra[q + 1:q + 1 + extra[q]].decode("latin1")
        q += (extra[q] + 4) // 4 * 4
        blocks = {}
        while q + 12 <= len(extra):
            length = struct.unpack(">I", extra[q + 8:q + 12])[0]
            blocks[extra[q + 4:q + 8].decode("latin1")] = extra[q + 12:q + 12 + length]
            q += 12 + length
        layers.append({"name": name, "left": left, "top": top, "right": right,
                       "bottom": bottom, "blocks": blocks})
    return {"width": width, "height": height, "depth": depth, "xmp": xmp, "layers": layers,
            "layer_end": layer_end, "mask_end": mask_end}


def find_embedded_psb(read, psd: dict) -> tuple[int, str]:
    """Offset and file name of the smart object source stored in the lnk2 block."""
    pos = psd["layer_end"]
    pos += 4 + struct.unpack(">I", read(pos, 4))[0]
    while pos + 12 <= psd["mask_end"]:
        sig, key, length = struct.unpack(">4s4sI", read(pos, 12))
        if sig not in (b"8BIM", b"8B64"):
            raise PsdError(f"bad global block at {pos}")
        if key == b"lnk2" and length:
            # length(8) 'liFD' version(4) pascal uuid, unicode name, type, creator, size(8), descriptor
            q = pos + 12
            uuid_len = read(q + 16, 1)[0]
            q += 17 + uuid_len
            chars = struct.unpack(">I", read(q, 4))[0]
            name = read(q + 4, 2 * chars).decode("utf-16-be").rstrip("\0")
            q += 4 + 2 * chars + 8 + 8
            has_open_descriptor = read(q, 1)[0]
            q += 1
            if has_open_descriptor:
                blob = read(q, 4 + 129)
                d = Descriptor(blob, 4)
                d.obj()
                q += d.pos
            return q, name
        pos += 12 + length + -length % 4
    raise PsdError("no embedded smart object")


def xmp_summary(xmp: str) -> dict:
    def one(tag):
        m = re.search(rf"<{tag}>([^<]*)</{tag}>", xmp)
        return m.group(1) if m else None

    def utc(s):
        return datetime.fromisoformat(s).astimezone(timezone.utc).isoformat() if s else None

    events = re.findall(r"<stEvt:action>(\w+)</stEvt:action>(.*?)</rdf:li>", xmp, re.S)
    history = []
    for action, body in events:
        when = re.search(r"<stEvt:when>([^<]*)", body)
        params = re.search(r"<stEvt:parameters>([^<]*)", body)
        history.append({"action": action, "when_utc": utc(when.group(1)) if when else None,
                        "parameters": params.group(1) if params else None})
    return {"creator_tool": one("xmp:CreatorTool"), "created_utc": utc(one("xmp:CreateDate")),
            "modified_utc": utc(one("xmp:ModifyDate")), "history": history}


def puppet_warp(sold: bytes) -> dict:
    """Smart object placement and its single Puppet Warp, as arrays of (x, y) in canvas pixels."""
    if sold[:4] != b"soLD":
        raise PsdError("not a SoLd block")
    desc = Descriptor(sold, 12).obj()
    filters = desc["filterFX"]["filterFXList"]
    if len(filters) != 1 or filters[0]["Nm  "] != "Puppet Warp" or not filters[0]["enab"]:
        raise PsdError("expected exactly one enabled Puppet Warp")
    shapes = filters[0]["Fltr"]["puppetShapeList"]
    if len(shapes) != 1:
        raise PsdError(f"expected one puppet shape, got {len(shapes)}")
    s = shapes[0]

    def f4(b):
        return np.frombuffer(b, "<f4").reshape(-1, 2).astype(float)

    return {
        "size": (desc["Sz  "]["Wdth"], desc["Sz  "]["Hght"]),
        "placement_corners": np.array(desc["Trnf"], float).reshape(-1, 2),
        "source": f4(s["originalVertexArray"]), "target": f4(s["deformedVertexArray"]),
        "triangles": np.frombuffer(s["indexArray"], "<u4").reshape(-1, 3).astype(int),
        "pin_source": np.array(s["PinP"], float).reshape(-1, 2),
        "pin_target": np.array(s["posFinalPins"], float).reshape(-1, 2),
        "pin_offset": np.array(s["pinOffsets"], float).reshape(-1, 2),
        "pin_vertex": np.array(s["pinVertexIndices"], int),
    }


def _stats(px: np.ndarray) -> dict:
    p = {"median": np.median(px), "p95": np.percentile(px, 95), "max": px.max()}
    return {k: {"px": round(float(v), 2), "um_nominal": round(float(v) * NOMINAL_UM_PER_PX, 1)} for k, v in p.items()}


def similarity_residual(src: np.ndarray, dst: np.ndarray) -> tuple[np.ndarray, float, float]:
    a = (src - src.mean(0)) @ [1, 1j]
    b = (dst - dst.mean(0)) @ [1, 1j]
    c = np.vdot(a, b) / np.vdot(a, a)
    return np.abs(b - c * a), float(abs(c)), float(np.degrees(np.angle(c)))


def affine_residual(src: np.ndarray, dst: np.ndarray) -> np.ndarray:
    design = np.c_[src, np.ones(len(src))]
    return np.linalg.norm(dst - design @ np.linalg.lstsq(design, dst, rcond=None)[0], axis=1)


def _areas(p: np.ndarray, tri: np.ndarray) -> np.ndarray:
    u, v = p[tri[:, 1]] - p[tri[:, 0]], p[tri[:, 2]] - p[tri[:, 0]]
    return (u[:, 0] * v[:, 1] - u[:, 1] * v[:, 0]) / 2


def warp_summary(w: dict, layer: dict) -> dict:
    """Aggregate numbers, plus the two checks that the decoded mesh is the applied one."""
    src, dst = w["source"], w["target"]
    sim, scale, angle = similarity_residual(src, dst)
    ratio = _areas(dst, w["triangles"]) / _areas(src, w["triangles"])
    bounds = np.array([layer["left"], layer["top"], layer["right"], layer["bottom"]], float)
    mesh_box = np.r_[dst.min(0), dst.max(0)]
    return {
        "smart_object_size_wh": [int(v) for v in w["size"]],
        "placement_is_identity": bool(np.array_equal(
            w["placement_corners"], [[0, 0], [w["size"][0], 0], list(w["size"]), [0, w["size"][1]]])),
        "n_pins": len(w["pin_vertex"]), "n_vertices": len(src), "n_triangles": len(w["triangles"]),
        "checks": {
            "layer_box_vs_mesh_box_max_px": round(float(np.abs(bounds - mesh_box).max()), 3),
            "pin_target_vs_mesh_max_px": round(float(np.abs(
                w["pin_target"] + w["pin_offset"] - dst[w["pin_vertex"]]).max()), 3),
            "folded_triangles": int((ratio <= 0).sum()),
        },
        "displacement": _stats(np.linalg.norm(dst - src, axis=1)),
        "best_similarity": {"scale": round(scale, 5), "rotation_deg": round(angle, 3), "residual": _stats(sim)},
        "best_affine_residual": _stats(affine_residual(src, dst)),
        "local_area_ratio": {k: round(float(v), 3) for k, v in zip(
            ("min", "p5", "median", "p95", "max"), np.percentile(ratio, [0, 5, 50, 95, 100]))},
    }


def png_time(read) -> str | None:
    """tIME of a PNG, walking chunk headers and stopping before IDAT."""
    pos = 8
    while True:
        length, kind = struct.unpack(">I4s", read(pos, 8))
        if kind == b"tIME":
            return datetime(*struct.unpack(">HBBBBB", read(pos + 8, 7)), tzinfo=timezone.utc).isoformat()
        if kind in (b"IDAT", b"IEND"):
            return None
        pos += 12 + length


def ppm_header(read) -> list[str]:
    """Text header of a volume-cartographer .ppm, stopping exactly at its '<>' terminator."""
    head = read(0, 48)
    if b"<>" in head:
        raise PsdError("PPM header shorter than expected")
    while not head.endswith(b"<>\n"):
        if len(head) >= 256:
            raise PsdError("PPM header terminator not found")
        head += read(len(head), 1)
    return head.decode("ascii").split("\n")[:-2]


def min_upsampling_if_filled(raw: tuple[int, int], embedded: tuple[int, int]) -> float:
    """Lower bound on a similarity's scale, for any rotation and crop, if photo content fills
    the embedded rectangle: that rectangle's diagonal cannot exceed the scaled raw diagonal."""
    return float(np.hypot(*embedded) / np.hypot(*raw))


def git_state() -> dict:
    def git(*a):
        return subprocess.check_output(["git", "-C", str(REPO), *a], text=True).strip()
    return {"git_commit": git("rev-parse", "HEAD"), "git_dirty": bool(git("status", "--porcelain"))}


def outside_repo(path: Path) -> Path:
    path = path.resolve()
    if path.is_relative_to(REPO):
        raise ValueError(f"{path} is inside the public repository; the pins may not be redistributed")
    return path


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--out-json", type=Path, required=True)
    ap.add_argument("--private-npz", type=Path, help="write pins and mesh here, outside the repository")
    args = ap.parse_args()
    private = outside_repo(args.private_npz) if args.private_npz else None
    state = git_state()

    read = HttpReader(EXTRAS + "_alignment.psd")
    psd = read_psd(read)
    photo = next(la for la in psd["layers"] if la["name"] == "photo")
    sold = photo["blocks"]["SoLd"]
    warp = puppet_warp(sold)
    offset, name = find_embedded_psb(read, psd)
    inner = read_psd(read, offset)
    psd_read = sum(n for _, n in read.ranges)

    files = {}
    for key, url in {"ct_texture_tif": EXTRAS + ".tif", "ppm": EXTRAS + ".ppm",
                     "surface_volume_ppm": EXTRAS + "_surface_volume.ppm"}.items():
        r = HttpReader(url)
        header = ppm_header(r) if url.endswith(".ppm") else None
        if header is None:
            r(0, 8)
        files[key] = {"last_modified": r.last_modified, **({"header": header} if header else {})}
    for key, url in {"inklabels_png": SURFACE + "PHercParis1Fr39_54keV_inklabels.png",
                     "aligned_ir_png": EXTRAS + "_ir.png"}.items():
        r = HttpReader(url)
        files[key] = {"png_time_utc": png_time(r), "last_modified": r.last_modified}

    w, h = inner["width"], inner["height"]
    result = {
        "schema_version": "t37-frag4-alignment-provenance-v1",
        "timestamp_utc": datetime.now(timezone.utc).isoformat(),
        **state,
        "script_sha256": sha256_file(Path(__file__)),
        "scope": "headers, XMP and layer records only; no channel data, thumbnail, filter cache or label pixel requested",
        "psd_bytes_requested": psd_read,
        "psd": {"size_wh": [psd["width"], psd["height"]], "last_modified": read.last_modified,
                "xmp": xmp_summary(psd["xmp"]),
                "layers": [{k: la[k] for k in ("name", "left", "top", "right", "bottom")} for la in psd["layers"]],
                "sold_sha256": hashlib.sha256(sold).hexdigest()},
        "embedded_photo": {
            "name": name, "size_wh": [w, h], "xmp": xmp_summary(inner["xmp"]),
            "raw_to_embedded": "not recorded",
            "min_upsampling_if_similarity_and_filled": round(min_upsampling_if_filled(RAW_IR_SIZE, (w, h)), 3),
        },
        "warp_embedded_to_aligned": warp_summary(warp, photo),
        "files": files,
    }
    args.out_json.parent.mkdir(parents=True, exist_ok=True)
    args.out_json.write_text(json.dumps(result, indent=2) + "\n")
    if private:
        np.savez(private, **{k: np.asarray(v) for k, v in warp.items()})
    print(json.dumps(result["warp_embedded_to_aligned"], indent=2))


if __name__ == "__main__":
    main()
