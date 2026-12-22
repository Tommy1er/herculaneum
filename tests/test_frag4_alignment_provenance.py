"""Tests for experiments/T37-benchmark-photo/frag4_alignment_provenance.py on a synthetic PSD."""
from __future__ import annotations

import importlib.util
import struct
from pathlib import Path

import numpy as np
import pytest

ROOT = Path(__file__).resolve().parents[1]
_spec = importlib.util.spec_from_file_location(
    "frag4_alignment_provenance", ROOT / "experiments" / "T37-benchmark-photo" / "frag4_alignment_provenance.py")
fp = importlib.util.module_from_spec(_spec)
_spec.loader.exec_module(fp)

SRC = np.array([[0, 0], [100, 0], [100, 200], [0, 200], [50, 100]], float)
TRI = np.array([[0, 1, 4], [1, 2, 4], [2, 3, 4], [3, 0, 4]])
FORBIDDEN = b"PIXELPIXELPIXEL!"


def _u(s):
    return struct.pack(">I", len(s)) + s.encode("utf-16-be")


def _k(s):
    return struct.pack(">I", 0 if len(s) == 4 else len(s)) + s.encode()


def _val(v):
    if isinstance(v, bool):
        return b"bool" + struct.pack(">B", v)
    if isinstance(v, int):
        return b"long" + struct.pack(">i", v)
    if isinstance(v, float):
        return b"doub" + struct.pack(">d", v)
    if isinstance(v, str):
        return b"TEXT" + _u(v)
    if isinstance(v, bytes):
        return b"tdta" + struct.pack(">I", len(v)) + v
    if isinstance(v, dict):
        return b"Objc" + _obj(v)
    if isinstance(v, tuple):  # an enumerated reference, as Photoshop writes for the target layer
        return b"obj " + struct.pack(">I", 1) + b"Enmr" + _u("") + _k("Lyr ") + _k("Ordn") + _k("Trgt")
    return b"VlLs" + struct.pack(">I", len(v)) + b"".join(_val(x) for x in v)


def _obj(d):
    return _u("") + _k("null") + struct.pack(">I", len(d)) + b"".join(_k(k) + _val(v) for k, v in d.items())


def make_sold(dst, pin_shift=0.0, n_filters=1):
    vert = [4, 0]
    offset = np.array([[1.5, -2.0], [0.5, 0.25]])
    pins = dst[vert] - offset + pin_shift
    shape = {"originalVertexArray": SRC.astype("<f4").tobytes(), "deformedVertexArray": dst.astype("<f4").tobytes(),
             "indexArray": TRI.astype("<u4").tobytes(), "PinP": (SRC[vert] - offset).ravel().tolist(),
             "posFinalPins": pins.ravel().tolist(), "pinOffsets": offset.ravel().tolist(), "pinVertexIndices": vert}
    fx = {"Nm  ": "Puppet Warp", "enab": True, "Fltr": {"null": (1,), "puppetShapeList": [shape]}}
    desc = {"Trnf": [0., 0., 100., 0., 100., 200., 0., 200.], "Sz  ": {"Wdth": 100., "Hght": 200.},
            "filterFX": {"filterFXList": [fx] * n_filters}}
    return b"soLD" + struct.pack(">II", 4, 16) + _obj(desc)


def make_psd(version, width, height, layers, xmp="<xmp:CreatorTool>T</xmp:CreatorTool>", tail=b""):
    q = ">Q" if version == 2 else ">I"
    thumb = b"8BIM" + struct.pack(">HBBI", 1036, 0, 0, len(FORBIDDEN)) + FORBIDDEN
    x = xmp.encode()
    res = thumb + b"8BIM" + struct.pack(">HBBI", 1060, 0, 0, len(x)) + x + b"\0" * (len(x) % 2)
    recs, data = b"", b""
    for name, box, blocks in layers:
        extra = struct.pack(">II", 0, 0) + bytes([len(name)]) + name.encode()
        extra += b"\0" * (-(len(name) + 1) % 4)
        for key, body in blocks.items():
            extra += b"8BIM" + key.encode() + struct.pack(">I", len(body)) + body
        recs += struct.pack(">iiiiH", *box, 1) + struct.pack(">h", 0) + struct.pack(q, len(FORBIDDEN))
        recs += b"8BIMnorm" + bytes(4) + struct.pack(">I", len(extra)) + extra
        data += FORBIDDEN
    info = struct.pack(">h", len(layers)) + recs + data
    info += b"\0" * (len(info) % 2)
    mask = struct.pack(q, len(info)) + info + struct.pack(">I", 0) + tail
    head = struct.pack(">4sH6xHIIHH", b"8BPS", version, 1, height, width, 8, 1) + struct.pack(">I", 0)
    return head + struct.pack(">I", len(res)) + res + struct.pack(q, len(mask)) + mask


def make_file(dst):
    inner = make_psd(2, 100, 200, [("photo", (0, 0, 200, 100), {})])
    uuid = b"u" * 36
    link = bytes(8) + b"liFD" + struct.pack(">I", 7) + b"$" + uuid + _u("photo.psb") + b"8BPB8BIM" + bytes(8)
    link += b"\x01" + struct.pack(">I", 16) + _obj({"compInfo": {"compID": -1, "originalCompID": -1}}) + inner
    tail = b"8BIMPatt" + struct.pack(">I", 0) + b"8BIMlnk2" + struct.pack(">I", len(link)) + link
    tail += b"\0" * (-len(link) % 4)
    lo, hi = np.floor(dst.min(0)).astype(int), np.ceil(dst.max(0)).astype(int)
    box = (lo[1], lo[0], hi[1], hi[0])
    return make_psd(1, 120, 210, [("texture", (0, 0, 210, 120), {}), ("photo", box, {"SoLd": make_sold(dst)})], tail=tail)


class Mem:
    def __init__(self, data):
        self.data, self.ranges = data, []

    def __call__(self, start, length):
        self.ranges.append((start, length))
        out = self.data[start:start + length]
        assert len(out) == length
        return out


def test_reads_warp_and_embedded_photo_without_touching_pixels():
    dst = SRC + [5, -3]
    read = Mem(make_file(dst))
    psd = fp.read_psd(read)
    assert (psd["width"], psd["height"]) == (120, 210)
    assert [la["name"] for la in psd["layers"]] == ["texture", "photo"]
    assert fp.xmp_summary(psd["xmp"])["creator_tool"] == "T"
    offset, name = fp.find_embedded_psb(read, psd)
    inner = fp.read_psd(read, offset)
    assert name == "photo.psb" and (inner["width"], inner["height"]) == (100, 200)
    out = fp.warp_summary(fp.puppet_warp(psd["layers"][1]["blocks"]["SoLd"]), psd["layers"][1])
    assert out["placement_is_identity"] and out["n_pins"] == 2 and out["n_vertices"] == 5
    assert out["checks"] == {"layer_box_vs_mesh_box_max_px": 0.0, "pin_target_vs_mesh_max_px": 0.0, "folded_triangles": 0}
    # No requested range may overlap a thumbnail or channel payload.
    at = read.data.find(FORBIDDEN)
    n_payloads = 0
    while at >= 0:
        assert all(s + n <= at or s >= at + len(FORBIDDEN) for s, n in read.ranges)
        n_payloads += 1
        at = read.data.find(FORBIDDEN, at + 1)
    assert n_payloads == 5  # two thumbnails, two outer layers, one inner layer


def test_translation_has_no_similarity_residual():
    layer = {"left": 5, "top": -3, "right": 105, "bottom": 197}
    out = fp.warp_summary(fp.puppet_warp(make_sold(SRC + [5, -3])), layer)
    assert out["displacement"]["median"]["px"] == pytest.approx(5.83)
    assert out["best_similarity"]["residual"]["max"]["px"] == 0
    assert out["local_area_ratio"]["min"] == out["local_area_ratio"]["max"] == 1


def test_local_warp_survives_the_best_similarity_and_affine():
    dst = SRC.copy()
    dst[4] += [0, 20]
    layer = {"left": 0, "top": 0, "right": 100, "bottom": 200}
    out = fp.warp_summary(fp.puppet_warp(make_sold(dst)), layer)
    assert out["best_similarity"]["residual"]["max"]["px"] == pytest.approx(16)
    assert out["best_affine_residual"]["max"]["px"] == pytest.approx(16)


def test_checks_expose_a_wrong_mesh():
    layer = {"left": 0, "top": 0, "right": 100, "bottom": 230}
    out = fp.warp_summary(fp.puppet_warp(make_sold(SRC, pin_shift=7.0)), layer)
    assert out["checks"]["layer_box_vs_mesh_box_max_px"] == 30
    assert out["checks"]["pin_target_vs_mesh_max_px"] == 7
    folded = SRC.copy()
    folded[4] = [50, 300]
    assert fp.warp_summary(fp.puppet_warp(make_sold(folded)), layer)["checks"]["folded_triangles"] > 0


def test_refuses_unknown_structures():
    with pytest.raises(fp.PsdError, match="exactly one"):
        fp.puppet_warp(make_sold(SRC, n_filters=2))
    with pytest.raises(fp.PsdError, match="SoLd"):
        fp.puppet_warp(b"nope" + bytes(20))
    with pytest.raises(fp.PsdError, match="not a PSD"):
        fp.read_psd(Mem(bytes(64)))


def test_xmp_times_are_converted_to_utc():
    xmp = ("<xmp:CreateDate>2023-02-26T13:02:09-05:00</xmp:CreateDate><rdf:li><stEvt:action>saved</stEvt:action>"
           "<stEvt:when>2023-02-28T19:37:43-05:00</stEvt:when></rdf:li>")
    out = fp.xmp_summary(xmp)
    assert out["created_utc"] == "2023-02-26T18:02:09+00:00"
    assert out["history"] == [{"action": "saved", "when_utc": "2023-03-01T00:37:43+00:00", "parameters": None}]


def test_private_output_is_refused_inside_the_repository(tmp_path):
    with pytest.raises(ValueError, match="public repository"):
        fp.outside_repo(ROOT / "experiments" / "pins.npz")
    assert fp.outside_repo(tmp_path / "pins.npz")


def test_ppm_header_stops_at_its_terminator():
    header = b"width: 6064\nheight: 9791\ndim: 6\nordered: true\ntype: double\nversion: 1\n<>\n"
    read = Mem(header + FORBIDDEN * 20)
    assert fp.ppm_header(read)[-1] == "version: 1"
    assert max(s + n for s, n in read.ranges) == len(header)
    with pytest.raises(fp.PsdError, match="terminator"):
        fp.ppm_header(Mem(b"x" * 400))


def test_upsampling_bound_holds_for_a_rotated_crop():
    # A crop rotated by the angle between the two diagonals is longer than the raw long side.
    raw, scale = (3072, 2056), 3.0
    crop = (scale * np.hypot(*raw) * 0.999, 1.0)
    assert crop[0] / raw[0] > scale
    assert fp.min_upsampling_if_filled(raw, crop) <= scale
