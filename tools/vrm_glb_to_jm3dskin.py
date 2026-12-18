#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
VRM / GLB to JM3DSkin NetEase Skeletal Model Converter (Python 3 + Pillow)
==========================================================================
Converts VRM 0.x, VRM 1.0, or glTF 2.0 (.glb) anime skeletal models into
NetEase 3.10 RenderDragon skeletal assets (`models/skeleton/`, `models/mesh/`,
`models/animation/`, `models/netease_models.json`, and 1024x1024 RGBA atlas
`textures/models/<model_name>.png`).

Features:
- Extracts & packs all material baseColorTextures into a single 1024x1024 RGBA
  atlas with UV remapping (and 2px gutter padding).
- Normalizes model height to 31.0 NetEase units (Y in [0, 31], centered X/Z).
- Computes exact 3x4 `offmtx` (inverse bind matrices) and local bone transforms.
- Optional spatial vertex-clustering decimation (`--max-tris`, default 9000)
  for sustained >60 FPS with multiple HD anime models on screen.
- Generates `<model_name>_arm` subset and 11 humanoid animations:
  idle, walk, run, jump, sneak, swim, attack, wave, dance, sit, salute.

Usage:
    python -X utf8 vrm_glb_to_jm3dskin.py --input model.vrm --out <rp_dir> --name my_anime_skin
"""

from __future__ import annotations

import argparse
import base64
import io
import json
import math
import os
import re
import struct
import sys
import urllib.parse
import uuid
from typing import Dict, List, Optional, Tuple

from PIL import Image, ImageChops, ImageDraw


COMPONENT_TYPES = {
    5120: ("b", 1, True),   # BYTE
    5121: ("B", 1, True),   # UNSIGNED_BYTE
    5122: ("h", 2, True),   # SHORT
    5123: ("H", 2, True),   # UNSIGNED_SHORT
    5125: ("I", 4, False),  # UNSIGNED_INT
    5126: ("f", 4, False),  # FLOAT
}

TYPE_COUNTS = {
    "SCALAR": 1,
    "VEC2": 2,
    "VEC3": 3,
    "VEC4": 4,
    "MAT4": 16,
}


def mat4_identity() -> List[float]:
    return [
        1.0, 0.0, 0.0, 0.0,
        0.0, 1.0, 0.0, 0.0,
        0.0, 0.0, 1.0, 0.0,
        0.0, 0.0, 0.0, 1.0,
    ]


def mat4_mul(a: List[float], b: List[float]) -> List[float]:
    # Column-major 4x4 (glTF convention)
    out = [0.0] * 16
    for col in range(4):
        for row in range(4):
            out[col * 4 + row] = sum(a[k * 4 + row] * b[col * 4 + k] for k in range(4))
    return out


def mat4_from_trs(t: List[float], q: List[float], s: List[float]) -> List[float]:
    x, y, z, w = q
    xx, yy, zz = x * x, y * y, z * z
    xy, xz, yz = x * y, x * z, y * z
    wx, wy, wz = w * x, w * y, w * z
    sx, sy, sz = s
    return [
        (1.0 - 2.0 * (yy + zz)) * sx, (2.0 * (xy + wz)) * sx, (2.0 * (xz - wy)) * sx, 0.0,
        (2.0 * (xy - wz)) * sy, (1.0 - 2.0 * (xx + zz)) * sy, (2.0 * (yz + wx)) * sy, 0.0,
        (2.0 * (xz + wy)) * sz, (2.0 * (yz - wx)) * sz, (1.0 - 2.0 * (xx + yy)) * sz, 0.0,
        t[0], t[1], t[2], 1.0,
    ]


def mat4_invert_rigid_or_affine(m: List[float]) -> List[float]:
    # 4x4 column-major Gauss-Jordan inversion
    a = [[m[c * 4 + r] for c in range(4)] + [1.0 if r == c else 0.0 for c in range(4)] for r in range(4)]
    for i in range(4):
        piv = max(range(i, 4), key=lambda r: abs(a[r][i]))
        a[i], a[piv] = a[piv], a[i]
        div = a[i][i]
        if abs(div) < 1e-12:
            return mat4_identity()
        for j in range(8):
            a[i][j] /= div
        for r in range(4):
            if r != i:
                factor = a[r][i]
                for j in range(8):
                    a[r][j] -= factor * a[i][j]
    out = [0.0] * 16
    for r in range(4):
        for c in range(4):
            out[c * 4 + r] = a[r][c + 4]
    return out


def mat4_to_offmtx(m: List[float]) -> List[List[float]]:
    # Convert column-major 4x4 to row-major 3x4
    return [
        [m[0], m[4], m[8], m[12]],
        [m[1], m[5], m[9], m[13]],
        [m[2], m[6], m[10], m[14]],
    ]


def mat4_transform_point(m: List[float], p: List[float]) -> List[float]:
    return [
        m[0] * p[0] + m[4] * p[1] + m[8] * p[2] + m[12],
        m[1] * p[0] + m[5] * p[1] + m[9] * p[2] + m[13],
        m[2] * p[0] + m[6] * p[1] + m[10] * p[2] + m[14],
    ]


def mat4_transform_dir(m: List[float], d: List[float]) -> List[float]:
    v = [
        m[0] * d[0] + m[4] * d[1] + m[8] * d[2],
        m[1] * d[0] + m[5] * d[1] + m[9] * d[2],
        m[2] * d[0] + m[6] * d[1] + m[10] * d[2],
    ]
    ln = math.sqrt(v[0] * v[0] + v[1] * v[1] + v[2] * v[2])
    if ln > 1e-8:
        return [v[0] / ln, v[1] / ln, v[2] / ln]
    return [0.0, 1.0, 0.0]


def mat4_det3(m: List[float]) -> float:
    """Determinant of upper-left 3x3 of column-major 4x4 matrix."""
    return (
        m[0] * (m[5] * m[10] - m[9] * m[6])
        - m[4] * (m[1] * m[10] - m[9] * m[2])
        + m[8] * (m[1] * m[6] - m[5] * m[2])
    )


def mat4_transform_normal(inv_m: List[float], d: List[float]) -> List[float]:
    """Transform normal direction by inverse-transpose of upper-left 3x3 (given inv_m = M^-1)."""
    v = [
        inv_m[0] * d[0] + inv_m[1] * d[1] + inv_m[2] * d[2],
        inv_m[4] * d[0] + inv_m[5] * d[1] + inv_m[6] * d[2],
        inv_m[8] * d[0] + inv_m[9] * d[1] + inv_m[10] * d[2],
    ]
    ln = math.sqrt(v[0] * v[0] + v[1] * v[1] + v[2] * v[2])
    if ln > 1e-8:
        return [v[0] / ln, v[1] / ln, v[2] / ln]
    return [0.0, 1.0, 0.0]


def mat4_to_quat(m: List[float]) -> List[float]:
    """Extract unit quaternion [x, y, z, w] from upper-left 3x3 of column-major 4x4 (handles scale, det<0, degenerate cols)."""
    c0 = [m[0], m[1], m[2]]
    c1 = [m[4], m[5], m[6]]
    c2 = [m[8], m[9], m[10]]

    def _len3(v):
        return math.sqrt(v[0] * v[0] + v[1] * v[1] + v[2] * v[2])

    def _cross(a, b):
        return [a[1] * b[2] - a[2] * b[1], a[2] * b[0] - a[0] * b[2], a[0] * b[1] - a[1] * b[0]]

    def _dot(a, b):
        return a[0] * b[0] + a[1] * b[1] + a[2] * b[2]

    l0, l1, l2 = _len3(c0), _len3(c1), _len3(c2)
    valid = (l0 > 1e-8) + (l1 > 1e-8) + (l2 > 1e-8)
    if valid < 2:
        return [0.0, 0.0, 0.0, 1.0]
    if l0 > 1e-8:
        c0 = [c0[0] / l0, c0[1] / l0, c0[2] / l0]
    if l1 > 1e-8:
        c1 = [c1[0] / l1, c1[1] / l1, c1[2] / l1]
    if l2 > 1e-8:
        c2 = [c2[0] / l2, c2[1] / l2, c2[2] / l2]
    if l0 <= 1e-8:
        c0 = _cross(c1, c2)
        ln = _len3(c0)
        if ln <= 1e-8:
            return [0.0, 0.0, 0.0, 1.0]
        c0 = [c0[0] / ln, c0[1] / ln, c0[2] / ln]
    elif l1 <= 1e-8:
        c1 = _cross(c2, c0)
        ln = _len3(c1)
        if ln <= 1e-8:
            return [0.0, 0.0, 0.0, 1.0]
        c1 = [c1[0] / ln, c1[1] / ln, c1[2] / ln]
    elif l2 <= 1e-8:
        c2 = _cross(c0, c1)
        ln = _len3(c2)
        if ln <= 1e-8:
            return [0.0, 0.0, 0.0, 1.0]
        c2 = [c2[0] / ln, c2[1] / ln, c2[2] / ln]

    if _dot(c0, _cross(c1, c2)) < 0.0:
        c2 = [-c2[0], -c2[1], -c2[2]]

    m00, m10, m20 = c0
    m01, m11, m21 = c1
    m02, m12, m22 = c2
    tr = m00 + m11 + m22
    if tr > 0:
        s = math.sqrt(tr + 1.0) * 2.0
        w = 0.25 * s
        x = (m21 - m12) / s
        y = (m02 - m20) / s
        z = (m10 - m01) / s
    elif m00 > m11 and m00 > m22:
        s = math.sqrt(1.0 + m00 - m11 - m22) * 2.0
        w = (m21 - m12) / s
        x = 0.25 * s
        y = (m01 + m10) / s
        z = (m02 + m20) / s
    elif m11 > m22:
        s = math.sqrt(1.0 + m11 - m00 - m22) * 2.0
        w = (m02 - m20) / s
        x = (m01 + m10) / s
        y = 0.25 * s
        z = (m12 + m21) / s
    else:
        s = math.sqrt(1.0 + m22 - m00 - m11) * 2.0
        w = (m10 - m01) / s
        x = (m02 + m20) / s
        y = (m12 + m21) / s
        z = 0.25 * s
    ln = math.sqrt(x*x + y*y + z*z + w*w) or 1.0
    return [x/ln, y/ln, z/ln, w/ln]


def quat_conj(q: List[float]) -> List[float]:
    return [-q[0], -q[1], -q[2], q[3]]


def quat_from_two_vectors(v_from: List[float], v_to: List[float]) -> List[float]:
    def norm3(v):
        l = math.sqrt(v[0]*v[0] + v[1]*v[1] + v[2]*v[2])
        return [v[0]/l, v[1]/l, v[2]/l] if l > 1e-8 else [0.0, -1.0, 0.0]
    a = norm3(v_from)
    b = norm3(v_to)
    dot = max(-1.0, min(1.0, a[0]*b[0] + a[1]*b[1] + a[2]*b[2]))
    if dot > 0.9999:
        return [0.0, 0.0, 0.0, 1.0]
    if dot < -0.9999:
        return [0.0, 0.0, 1.0, 0.0]
    cx = a[1]*b[2] - a[2]*b[1]
    cy = a[2]*b[0] - a[0]*b[2]
    cz = a[0]*b[1] - a[1]*b[0]
    w = 1.0 + dot
    ln = math.sqrt(cx*cx + cy*cy + cz*cz + w*w) or 1.0
    return [cx/ln, cy/ln, cz/ln, w/ln]


def quat_from_euler_deg(rx: float, ry: float, rz: float) -> List[float]:
    hx, hy, hz = math.radians(rx) * 0.5, math.radians(ry) * 0.5, math.radians(rz) * 0.5
    cx, sx = math.cos(hx), math.sin(hx)
    cy, sy = math.cos(hy), math.sin(hy)
    cz, sz = math.cos(hz), math.sin(hz)
    # ZYX order -> xyzw
    return [
        sx * cy * cz - cx * sy * sz,
        cx * sy * cz + sx * cy * sz,
        cx * cy * sz - sx * sy * cz,
        cx * cy * cz + sx * sy * sz,
    ]


def quat_mul(q1: List[float], q2: List[float]) -> List[float]:
    x1, y1, z1, w1 = q1
    x2, y2, z2, w2 = q2
    return [
        w1 * x2 + x1 * w2 + y1 * z2 - z1 * y2,
        w1 * y2 - x1 * z2 + y1 * w2 + z1 * x2,
        w1 * z2 + x1 * y2 - y1 * x2 + z1 * w2,
        w1 * w2 - x1 * x2 - y1 * y2 - z1 * z2,
    ]


def _check_no_draco(gltf: dict) -> None:
    req = set(gltf.get("extensionsRequired") or []) | set(gltf.get("extensionsUsed") or [])
    if "KHR_draco_mesh_compression" in req:
        raise ValueError(
            "检测到 KHR_draco_mesh_compression 压缩，纯 Python 无法直接解码；请改用 blender_to_jm3dskin.py 自动解压转换 / "
            "KHR_draco_mesh_compression is not supported directly in pure Python; please convert via blender_to_jm3dskin.py."
        )
    for m in gltf.get("meshes", []):
        for prim in m.get("primitives", []):
            if "KHR_draco_mesh_compression" in (prim.get("extensions") or {}):
                raise ValueError(
                    "检测到 KHR_draco_mesh_compression 压缩，纯 Python 无法直接解码；请改用 blender_to_jm3dskin.py 自动解压转换 / "
                    "KHR_draco_mesh_compression is not supported directly in pure Python; please convert via blender_to_jm3dskin.py."
                )


def _resolve_gltf_uri_bytes(uri: str, base_dir: str) -> bytes:
    if uri.startswith("data:"):
        _, b64 = uri.split(",", 1)
        return base64.b64decode(b64)
    rel = urllib.parse.unquote(uri)
    fpath = os.path.join(base_dir, rel) if base_dir else rel
    with open(fpath, "rb") as f:
        return f.read()


def parse_gltf_or_glb(path: str) -> Tuple[dict, bytes, str]:
    base_dir = os.path.dirname(os.path.abspath(path))
    with open(path, "rb") as f:
        data = f.read()
    ext = os.path.splitext(path)[1].lower()
    if ext == ".gltf" or len(data) < 12 or struct.unpack_from("<I", data, 0)[0] != 0x46546C67:
        gltf = json.loads(data.decode("utf-8"))
        _check_no_draco(gltf)
        bin_chunk = b""
        bufs = gltf.get("buffers", [])
        if bufs and bufs[0].get("uri"):
            bin_chunk = _resolve_gltf_uri_bytes(bufs[0]["uri"], base_dir)
        return gltf, bin_chunk, base_dir

    magic, version, total_len = struct.unpack_from("<III", data, 0)
    if magic != 0x46546C67:
        raise ValueError(f"Not a valid GLB/VRM file (magic={hex(magic)})")
    offset = 12
    gltf = None
    bin_chunk = b""
    while offset < len(data):
        clen, ctype = struct.unpack_from("<II", data, offset)
        offset += 8
        chunk = data[offset:offset + clen]
        offset += clen
        if ctype == 0x4E4F534A:
            gltf = json.loads(chunk.decode("utf-8"))
        elif ctype == 0x004E4942:
            bin_chunk = chunk
    if gltf is None:
        raise ValueError("Missing JSON chunk in GLB/VRM")
    _check_no_draco(gltf)
    return gltf, bin_chunk, base_dir


def parse_glb(path: str) -> Tuple[dict, bytes]:
    gltf, bin_chunk, _ = parse_gltf_or_glb(path)
    return gltf, bin_chunk


def read_accessor(gltf: dict, bin_chunk: bytes, acc_idx: int) -> List[Tuple[float, ...]]:
    acc = gltf["accessors"][acc_idx]
    bv_idx = acc.get("bufferView")
    count = acc["count"]
    ctype = acc["componentType"]
    atype = acc["type"]
    ncomp = TYPE_COUNTS[atype]
    fmt_ch, comp_sz, is_int = COMPONENT_TYPES[ctype]
    normalized = bool(acc.get("normalized", False))

    if bv_idx is None:
        return [tuple([0.0] * ncomp)] * count

    bv = gltf["bufferViews"][bv_idx]
    base_off = bv.get("byteOffset", 0) + acc.get("byteOffset", 0)
    stride = bv.get("byteStride") or (ncomp * comp_sz)
    fmt = "<" + (fmt_ch * ncomp)

    denom = 1.0
    if normalized and is_int:
        denom = {5120: 127.0, 5121: 255.0, 5122: 32767.0, 5123: 65535.0}.get(ctype, 1.0)

    out = []
    for i in range(count):
        vals = struct.unpack_from(fmt, bin_chunk, base_off + i * stride)
        if normalized and is_int:
            vals = tuple(max(-1.0, v / denom) for v in vals)
        out.append(vals)
    return out


def extract_image(gltf: dict, bin_chunk: bytes, img_idx: int, base_dir: str = "") -> Image.Image:
    img_def = gltf["images"][img_idx]
    bv_idx = img_def.get("bufferView")
    if bv_idx is not None:
        bv = gltf["bufferViews"][bv_idx]
        off = bv.get("byteOffset", 0)
        ln = bv["byteLength"]
        raw = bin_chunk[off:off + ln]
        return Image.open(io.BytesIO(raw)).convert("RGBA")
    uri = img_def.get("uri")
    if uri:
        raw = _resolve_gltf_uri_bytes(uri, base_dir)
        return Image.open(io.BytesIO(raw)).convert("RGBA")
    return Image.new("RGBA", (64, 64), (220, 220, 220, 255))


def build_texture_atlas(
    gltf: dict,
    bin_chunk: bytes,
    used_mat_indices: List[int],
    atlas_size: int = 1024,
    vcolor_palettes: Optional[Dict[int, List[Tuple[int, int, int, int]]]] = None,
    base_dir: str = "",
) -> Tuple[Image.Image, Dict[int, Tuple[float, float, float, float]], Dict[int, Dict[Tuple[int, int, int, int], Tuple[float, float]]]]:
    mats = gltf.get("materials", [])
    textures = gltf.get("textures", [])
    mat_tiles: Dict[int, Image.Image] = {}
    vcolor_grid: Dict[int, Tuple[int, int, List[Tuple[int, int, int, int]]]] = {}

    for m_idx in used_mat_indices:
        if vcolor_palettes and m_idx in vcolor_palettes and vcolor_palettes[m_idx]:
            pal = vcolor_palettes[m_idx]
            p_cols = max(1, math.ceil(math.sqrt(len(pal))))
            p_rows = max(1, math.ceil(len(pal) / p_cols))
            sw = 8
            tile = Image.new("RGBA", (p_cols * sw, p_rows * sw), pal[0])
            for si, rgba in enumerate(pal):
                sc = si % p_cols
                sr = si // p_cols
                block = Image.new("RGBA", (sw, sw), rgba)
                tile.paste(block, (sc * sw, sr * sw))
            mat_tiles[m_idx] = tile
            vcolor_grid[m_idx] = (p_cols, p_rows, pal)
            continue
        if m_idx < 0 or m_idx >= len(mats):
            mat_tiles[m_idx] = Image.new("RGBA", (64, 64), (235, 235, 235, 255))
            continue
        mat = mats[m_idx]
        pbr = mat.get("pbrMetallicRoughness", {})
        bct = pbr.get("baseColorTexture")
        bcf = pbr.get("baseColorFactor", [1.0, 1.0, 1.0, 1.0])
        if bct is not None and "index" in bct:
            tex = textures[bct["index"]]
            src_idx = tex.get("source")
            if src_idx is not None:
                tile_img = extract_image(gltf, bin_chunk, src_idx, base_dir=base_dir)
                # Apply baseColorFactor tint if non-white
                if any(abs(c - 1.0) > 1e-3 for c in bcf[:4]):
                    r_ch, g_ch, b_ch, a_ch = tile_img.split()
                    r_ch = r_ch.point(lambda v: int(v * bcf[0]))
                    g_ch = g_ch.point(lambda v: int(v * bcf[1]))
                    b_ch = b_ch.point(lambda v: int(v * bcf[2]))
                    a_ch = a_ch.point(lambda v: int(v * bcf[3]))
                    tile_img = Image.merge("RGBA", (r_ch, g_ch, b_ch, a_ch))
            else:
                rgba = tuple(int(max(0, min(255, c * 255))) for c in bcf[:4])
                tile_img = Image.new("RGBA", (64, 64), rgba)
        else:
            rgba = tuple(int(max(0, min(255, c * 255))) for c in bcf[:4])
            tile_img = Image.new("RGBA", (64, 64), rgba)

        # Composite emissiveTexture / emissiveFactor additively so glowing parts stay vibrant
        em_tex = mat.get("emissiveTexture")
        em_fac = mat.get("emissiveFactor", [0.0, 0.0, 0.0])
        ef = [float(em_fac[k]) if k < len(em_fac) else 0.0 for k in range(3)]
        if em_tex is not None and "index" in em_tex and any(c > 1e-3 for c in ef):
            esrc = textures[em_tex["index"]].get("source")
            if esrc is not None:
                eimg = extract_image(gltf, bin_chunk, esrc, base_dir=base_dir).resize(
                    tile_img.size, getattr(Image, "Resampling", Image).LANCZOS
                )
                er, eg, eb, _ = eimg.split()
                er = er.point(lambda v: int(min(255, v * ef[0])))
                eg = eg.point(lambda v: int(min(255, v * ef[1])))
                eb = eb.point(lambda v: int(min(255, v * ef[2])))
                tr, tg, tb, ta = tile_img.split()
                tile_img = Image.merge("RGBA", (ImageChops.add(tr, er), ImageChops.add(tg, eg), ImageChops.add(tb, eb), ta))
        elif em_tex is None and any(c > 1e-3 for c in ef):
            ec = tuple(int(max(0, min(255, c * 255))) for c in ef) + (0,)
            eimg = Image.new("RGBA", tile_img.size, ec)
            tr, tg, tb, ta = tile_img.split()
            er, eg, eb, _ = eimg.split()
            tile_img = Image.merge("RGBA", (ImageChops.add(tr, er), ImageChops.add(tg, eg), ImageChops.add(tb, eb), ta))

        mat_tiles[m_idx] = tile_img

    n = max(1, len(used_mat_indices))
    cols = math.ceil(math.sqrt(n))
    rows = math.ceil(n / cols)
    cell_w = atlas_size // cols
    cell_h = atlas_size // rows
    pad = 4

    atlas = Image.new("RGBA", (atlas_size, atlas_size), (0, 0, 0, 0))
    uv_rects: Dict[int, Tuple[float, float, float, float]] = {}

    for idx, m_idx in enumerate(used_mat_indices):
        c = idx % cols
        r = idx // cols
        x0 = c * cell_w + pad
        y0 = r * cell_h + pad
        tw = max(4, cell_w - pad * 2)
        th = max(4, cell_h - pad * 2)
        _resamp_cls = getattr(Image, "Resampling", Image)
        resamp = _resamp_cls.NEAREST if m_idx in vcolor_grid else _resamp_cls.LANCZOS
        tile = mat_tiles[m_idx].resize((tw, th), resamp)
        # Edge-clamp 4px border dilation around each packed tile to prevent atlas bleed
        top_edge = tile.crop((0, 0, tw, 1))
        bot_edge = tile.crop((0, th - 1, tw, th))
        for d in range(1, pad + 1):
            atlas.paste(top_edge, (x0, y0 - d))
            atlas.paste(bot_edge, (x0, y0 + th - 1 + d))
        left_edge = tile.crop((0, 0, 1, th))
        right_edge = tile.crop((tw - 1, 0, tw, th))
        for d in range(1, pad + 1):
            atlas.paste(left_edge, (x0 - d, y0))
            atlas.paste(right_edge, (x0 + tw - 1 + d, y0))
        tl = tile.crop((0, 0, 1, 1))
        tr = tile.crop((tw - 1, 0, tw, 1))
        bl = tile.crop((0, th - 1, 1, th))
        br = tile.crop((tw - 1, th - 1, tw, th))
        for dy in range(1, pad + 1):
            for dx in range(1, pad + 1):
                atlas.paste(tl, (x0 - dx, y0 - dy))
                atlas.paste(tr, (x0 + tw - 1 + dx, y0 - dy))
                atlas.paste(bl, (x0 - dx, y0 + th - 1 + dy))
                atlas.paste(br, (x0 + tw - 1 + dx, y0 + th - 1 + dy))
        atlas.paste(tile, (x0, y0))
        # UV rect in [0..1] inset by half-texel to avoid boundary sampling bleed
        uv_rects[m_idx] = (
            (x0 + 0.5) / atlas_size,
            (y0 + 0.5) / atlas_size,
            (tw - 1.0) / atlas_size,
            (th - 1.0) / atlas_size,
        )

    vcolor_uvs: Dict[int, Dict[Tuple[int, int, int, int], Tuple[float, float]]] = {}
    for m_idx, (p_cols, p_rows, pal) in vcolor_grid.items():
        ux, uy, uw, uh = uv_rects[m_idx]
        cmap: Dict[Tuple[int, int, int, int], Tuple[float, float]] = {}
        for si, rgba in enumerate(pal):
            sc = si % p_cols
            sr = si // p_cols
            cmap[rgba] = (
                ux + ((sc + 0.5) / p_cols) * uw,
                uy + ((sr + 0.5) / p_rows) * uh,
            )
        vcolor_uvs[m_idx] = cmap

    return atlas, uv_rects, vcolor_uvs


def _normalize_eco_bone_name(raw: str) -> str:
    s = raw.strip().lower()
    if "|" in s:
        s = s.split("|")[-1]
    if ":" in s:
        s = s.split(":")[-1]
    for pat in (
        r"^mixamorig\d*[:_]?",
        r"^j_bip_[clr]_?",
        r"^bip001[\s_]*",
        r"^valvebiped\.bip01_",
        r"^def[-_]",
        r"^org[-_]",
        r"^cc_base_",
    ):
        s = re.sub(pat, "", s)
    return re.sub(r"[\s._-]+", "", s)


def extract_humanoid_bones(gltf: dict, node_names: Optional[List[str]] = None) -> Dict[str, int]:
    """Map canonical 19 VRM humanoid bone names -> glTF node index (Mixamo/Unity/UE/Biped/Blender/MMD)."""
    mapping: Dict[str, int] = {}
    exts = gltf.get("extensions", {})
    if "VRM" in exts:
        hb = exts["VRM"].get("humanoid", {}).get("humanBones", [])
        for entry in hb:
            bname = entry.get("bone")
            nidx = entry.get("node")
            if bname and nidx is not None:
                mapping[bname] = nidx
    elif "VRMC_vrm" in exts:
        hb = exts["VRMC_vrm"].get("humanoid", {}).get("humanBones", {})
        for bname, entry in hb.items():
            if isinstance(entry, dict) and entry.get("node") is not None:
                mapping[bname] = entry["node"]

    if not mapping and node_names:
        patterns = {
            "hips": ("hips", "pelvis", "rootjoint", "hip", "センター"),
            "spine": ("spine", "torso", "spine01", "上半身"),
            "chest": ("chest", "spine1", "spine2", "upperchest", "spine02", "spine03", "上半身2"),
            "neck": ("neck", "neck01", "首"),
            "head": ("head", "頭"),
            "leftShoulder": ("leftshoulder", "shoulderl", "lshoulder", "claviclel", "lclavicle", "左肩"),
            "leftUpperArm": ("leftarm", "leftupperarm", "upperarml", "lupperarm", "arml", "larm", "左腕"),
            "leftLowerArm": ("leftforearm", "leftlowerarm", "lowerarml", "llowerarm", "forearml", "lforearm", "左ひじ"),
            "leftHand": ("lefthand", "handl", "lhand", "wristl", "lwrist", "左手首"),
            "rightShoulder": ("rightshoulder", "shoulderr", "rshoulder", "clavicler", "rclavicle", "右肩"),
            "rightUpperArm": ("rightarm", "rightupperarm", "upperarmr", "rupperarm", "armr", "rarm", "右腕"),
            "rightLowerArm": ("rightforearm", "rightlowerarm", "lowerarmr", "rlowerarm", "forearmr", "rforearm", "右ひじ"),
            "rightHand": ("righthand", "handr", "rhand", "wristr", "rwrist", "右手首"),
            "leftUpperLeg": ("leftupleg", "leftupperleg", "leftthigh", "thighl", "lthigh", "uplegl", "legl", "lleg", "左足"),
            "leftLowerLeg": ("leftleg", "leftlowerleg", "leftcalf", "leftshin", "calfl", "lcalf", "shinl", "leglowl", "左ひざ"),
            "leftFoot": ("leftfoot", "footl", "lfoot", "anklel", "lankle", "左足首"),
            "rightUpperLeg": ("rightupleg", "rightupperleg", "rightthigh", "thighr", "rthigh", "uplegr", "legr", "rleg", "右足"),
            "rightLowerLeg": ("rightleg", "rightlowerleg", "rightcalf", "rightshin", "calfr", "rcalf", "shinr", "leglowr", "右ひざ"),
            "rightFoot": ("rightfoot", "footr", "rfoot", "ankler", "rankle", "右足首"),
        }
        norm_nodes = [_normalize_eco_bone_name(raw) for raw in node_names]
        for canon, pats in patterns.items():
            for idx, low in enumerate(norm_nodes):
                if any(p == low for p in pats):
                    mapping[canon] = idx
                    break
        for canon, pats in patterns.items():
            if canon in mapping:
                continue
            for idx, low in enumerate(norm_nodes):
                if any(low.endswith(p) for p in pats):
                    mapping[canon] = idx
                    break
    return mapping


def apply_idle_pose_to_vertices(
    vertices: List[dict],
    skel_bones: List[dict],
    idle_anim: Optional[dict],
    anim_time: float = 0.0,
) -> List[dict]:
    """Evaluate idle_anim at anim_time via forward kinematics (M_world_idle @ offmtx) onto vertices."""
    if not idle_anim or not skel_bones:
        return vertices
    tracks: Dict[str, dict] = {}
    for t in idle_anim.get("animation", {}).get("tracks", []):
        kfs = t.get("keyframes")
        if not kfs:
            continue
        if anim_time <= 0.0 or len(kfs) == 1:
            tracks[t["bone"]] = kfs[0]
        else:
            best = min(kfs, key=lambda kf: abs(float(kf.get("time", 0.0)) - anim_time))
            tracks[t["bone"]] = best
    if not tracks:
        return vertices

    world_idle: Dict[str, List[float]] = {}
    skin_mats: Dict[str, List[float]] = {}

    for b in skel_bones:
        bname = b["name"]
        pname = b["parent"]
        kf = tracks.get(bname)
        pos = kf["pos"] if kf else b["initpos"]
        quat = kf["quaternion"] if kf else b["initquaternion"]
        scale = kf.get("scale", b["initscale"]) if kf else b["initscale"]
        lm = mat4_from_trs(pos, quat, scale)
        wm = lm if pname == bname or pname not in world_idle else mat4_mul(world_idle[pname], lm)
        world_idle[bname] = wm

        om = b["offmtx"]
        o4 = [
            om[0][0], om[1][0], om[2][0], 0.0,
            om[0][1], om[1][1], om[2][1], 0.0,
            om[0][2], om[1][2], om[2][2], 0.0,
            om[0][3], om[1][3], om[2][3], 1.0,
        ]
        skin_mats[bname] = mat4_mul(wm, o4)

    posed_verts: List[dict] = []
    for v in vertices:
        weights = v.get("weight", [])
        if not weights:
            posed_verts.append(v)
            continue
        px, py, pz = 0.0, 0.0, 0.0
        nx, ny, nz = 0.0, 0.0, 0.0
        vp = v["pos"]
        vn = v["normal"]
        tot_w = 0.0
        for bname, wval in weights:
            sm = skin_mats.get(bname)
            if sm is None:
                continue
            tp = mat4_transform_point(sm, vp)
            tn = mat4_transform_dir(sm, vn)
            px += tp[0] * wval
            py += tp[1] * wval
            pz += tp[2] * wval
            nx += tn[0] * wval
            ny += tn[1] * wval
            nz += tn[2] * wval
            tot_w += wval
        if tot_w < 1e-5:
            posed_verts.append(v)
        else:
            nv = dict(v)
            nv["pos"] = [px, py, pz]
            nl = math.sqrt(nx * nx + ny * ny + nz * nz) or 1.0
            nv["normal"] = [nx / nl, ny / nl, nz / nl]
            posed_verts.append(nv)
    return posed_verts


def render_portrait_thumbnail(
    vertices: List[dict],
    indices: List[List[int]],
    atlas_img: Image.Image,
    out_path: str,
    size: Tuple[int, int] = (128, 160),
) -> None:
    """Render a crisp 128x160 Z-buffered orthographic front-facing (-Z camera) portrait PNG."""
    w, h = size
    if not vertices or not indices:
        Image.new("RGBA", (w, h), (0, 0, 0, 0)).save(out_path, "PNG")
        return

    xs = [v["pos"][0] for v in vertices]
    ys = [v["pos"][1] for v in vertices]
    min_x, max_x = min(xs), max(xs)
    min_y, max_y = min(ys), max(ys)
    span_x = max(1e-4, max_x - min_x)
    span_y = max(1e-4, max_y - min_y)

    margin = 0.05
    usable_w = w * (1.0 - 2.0 * margin)
    usable_h = h * (1.0 - 2.0 * margin)
    scale = min(usable_w / span_x, usable_h / span_y)
    cx = (min_x + max_x) * 0.5
    cy = (min_y + max_y) * 0.5

    # Camera looks from -Z toward +Z: right = -X, up = +Y
    proj_x = [w * 0.5 - (v["pos"][0] - cx) * scale for v in vertices]
    proj_y = [h * 0.5 - (v["pos"][1] - cy) * scale for v in vertices]
    proj_z = [v["pos"][2] for v in vertices]

    atlas_rgba = atlas_img.convert("RGBA")
    aw, ah = atlas_rgba.size
    apix = atlas_rgba.load()

    out_img = Image.new("RGBA", (w, h), (0, 0, 0, 0))
    opix = out_img.load()
    zbuf = [1e9] * (w * h)

    for i0, i1, i2 in indices:
        x0, y0, z0 = proj_x[i0], proj_y[i0], proj_z[i0]
        x1, y1, z1 = proj_x[i1], proj_y[i1], proj_z[i1]
        x2, y2, z2 = proj_x[i2], proj_y[i2], proj_z[i2]

        area = (x1 - x0) * (y2 - y0) - (y1 - y0) * (x2 - x0)
        if abs(area) < 1e-5:
            continue
        inv_area = 1.0 / area

        bx0 = max(0, int(math.floor(min(x0, x1, x2))))
        bx1 = min(w - 1, int(math.ceil(max(x0, x1, x2))))
        by0 = max(0, int(math.floor(min(y0, y1, y2))))
        by1 = min(h - 1, int(math.ceil(max(y0, y1, y2))))
        if bx0 > bx1 or by0 > by1:
            continue

        u0, v0 = vertices[i0]["uvcoord"]
        u1, v1 = vertices[i1]["uvcoord"]
        u2, v2 = vertices[i2]["uvcoord"]

        # Subtle front-lit shading from normal (-Z)
        nz = -(vertices[i0]["normal"][2] + vertices[i1]["normal"][2] + vertices[i2]["normal"][2]) / 3.0
        shade = 0.76 + 0.24 * max(0.0, nz)

        for py in range(by0, by1 + 1):
            cy_p = py + 0.5
            row_off = py * w
            for px in range(bx0, bx1 + 1):
                cx_p = px + 0.5
                w0 = ((x1 - cx_p) * (y2 - cy_p) - (y1 - cy_p) * (x2 - cx_p)) * inv_area
                w1 = ((x2 - cx_p) * (y0 - cy_p) - (y2 - cy_p) * (x0 - cx_p)) * inv_area
                w2 = 1.0 - w0 - w1
                if w0 < -1e-4 or w1 < -1e-4 or w2 < -1e-4:
                    continue
                z = w0 * z0 + w1 * z1 + w2 * z2
                idx = row_off + px
                if z < zbuf[idx]:
                    u = (w0 * u0 + w1 * u1 + w2 * u2) % 1.0
                    vv = (w0 * v0 + w1 * v1 + w2 * v2) % 1.0
                    tx = min(aw - 1, max(0, int(u * (aw - 1))))
                    ty = min(ah - 1, max(0, int(vv * (ah - 1))))
                    cr, cg, cb, ca = apix[tx, ty]
                    if ca < 24:
                        continue
                    zbuf[idx] = z
                    opix[px, py] = (
                        min(255, int(cr * shade)),
                        min(255, int(cg * shade)),
                        min(255, int(cb * shade)),
                        ca,
                    )

    os.makedirs(os.path.dirname(out_path), exist_ok=True)
    out_img.save(out_path, "PNG")


def decimate_mesh_spatial(
    vertices: List[dict],
    indices: List[List[int]],
    tri_ds: List[bool],
    max_tris: int,
    bbox_size: float,
) -> Tuple[List[dict], List[List[int]], List[bool]]:
    if len(indices) <= max_tris:
        return vertices, indices, tri_ds
    lo, hi = bbox_size * 0.001, bbox_size * 0.08
    best_v, best_i, best_ds = vertices, indices, tri_ds
    for _ in range(10):
        mid = (lo + hi) * 0.5
        inv = 1.0 / max(mid, 1e-6)
        # Shared spatial-cell position snap so UV/material seam edges NEVER tear micro-cracks
        cell_pos: Dict[Tuple[int, int, int], List[float]] = {}
        cluster_map: Dict[Tuple[int, int, int, int], int] = {}
        new_verts: List[dict] = []
        remap = [0] * len(vertices)
        for vi, v in enumerate(vertices):
            p = v["pos"]
            uv = v["uvcoord"]
            ix, iy, iz = int(round(p[0] * inv)), int(round(p[1] * inv)), int(round(p[2] * inv))
            spos = cell_pos.get((ix, iy, iz))
            if spos is None:
                spos = list(p)
                cell_pos[(ix, iy, iz)] = spos
            key = (ix, iy, iz, int(uv[0] * 16) * 32 + int(uv[1] * 16))
            cidx = cluster_map.get(key)
            if cidx is None:
                cidx = len(new_verts)
                cluster_map[key] = cidx
                nv = dict(v)
                nv["pos"] = spos
                new_verts.append(nv)
            remap[vi] = cidx
        new_tris = []
        new_ds = []
        seen_tris: Dict[Tuple[int, int, int], int] = {}
        for ti, t in enumerate(indices):
            a, b, c = remap[t[0]], remap[t[1]], remap[t[2]]
            if a != b and b != c and a != c:
                tk = tuple(sorted((a, b, c)))
                if tk not in seen_tris:
                    seen_tris[tk] = len(new_tris)
                    new_tris.append([a, b, c])
                    new_ds.append(tri_ds[ti])
                elif tri_ds[ti]:
                    new_ds[seen_tris[tk]] = True
        best_v, best_i, best_ds = new_verts, new_tris, new_ds
        if len(new_tris) > max_tris:
            lo = mid
        else:
            hi = mid
    return best_v, best_i, best_ds


def bake_expression_textures(
    atlas_img: Image.Image,
    tex_dir: str,
    model_name: str,
    mats_all: List[dict],
    uv_rects: Dict[int, Tuple[float, float, float, float]],
    all_verts: List[dict],
    head_bone_name: str,
) -> Dict[str, str]:
    """Auto-bake _blink, _smile, and _hurt expression atlas variants for humanoid/VRM skins."""
    aw, ah = atlas_img.size

    def rect_px(mi: int) -> Tuple[int, int, int, int]:
        ux, uy, uw, uh = uv_rects[mi]
        x0 = max(0, int(ux * aw))
        y0 = max(0, int(uy * ah))
        x1 = min(aw - 1, int((ux + uw) * aw))
        y1 = min(ah - 1, int((uy + uh) * ah))
        return (x0, y0, max(x0 + 1, x1), max(y0 + 1, y1))

    eye_rects = []
    face_rects = []
    skin_rgb = (255, 224, 200)
    for mi, mat in enumerate(mats_all):
        if mi not in uv_rects:
            continue
        nm = (mat.get("name") or "").lower()
        if any(k in nm for k in ("eyeiris", "eyewhite", "eyehighlight", "eye_", "_eye")):
            eye_rects.append(rect_px(mi))
        elif "face" in nm and not any(ex in nm for ex in ("brow", "eyeline", "mouth", "lash", "mastuge")):
            face_rects.append(rect_px(mi))
            fx0, fy0, fx1, fy1 = face_rects[-1]
            skin_rgb = atlas_img.getpixel(((fx0 + fx1) // 2, (fy0 + fy1) // 2))[:3]

    # Fallback: use head-weighted vertex UV bounding box if material names are generic
    if not eye_rects and not face_rects and head_bone_name:
        hu = [v["uvcoord"][0] for v in all_verts if any(w[0] == head_bone_name and w[1] > 0.5 for w in v["weight"])]
        hv = [v["uvcoord"][1] for v in all_verts if any(w[0] == head_bone_name and w[1] > 0.5 for w in v["weight"])]
        if hu and hv:
            hx0 = max(0, int(min(hu) * aw))
            hy0 = max(0, int(min(hv) * ah))
            hx1 = min(aw - 1, int(max(hu) * aw))
            hy1 = min(ah - 1, int(max(hv) * ah))
            if hx1 - hx0 > 8 and hy1 - hy0 > 8:
                face_rects.append((hx0, hy0, hx1, hy1))

    # 1. _blink.png: paint skin tone over eye tiles + draw closed-eyelid lash curves
    blink_img = atlas_img.copy()
    bdraw = ImageDraw.Draw(blink_img)
    if eye_rects:
        for x0, y0, x1, y1 in eye_rects:
            bdraw.rectangle([x0, y0, x1, y1], fill=skin_rgb + (255,))
            ym = (y0 + y1) // 2
            w_e = max(4, x1 - x0)
            h_e = max(4, y1 - y0)
            lash_w = max(4, h_e // 8)
            bdraw.arc([x0 + w_e // 10, ym - h_e // 4, x1 - w_e // 10, ym + h_e // 4], start=15, end=165, fill=(40, 28, 28, 255), width=lash_w)
    elif face_rects:
        x0, y0, x1, y1 = face_rects[0]
        fw = x1 - x0
        fh = y1 - y0
        ey = y0 + int(fh * 0.48)
        bdraw.arc([x0 + int(fw * 0.22), ey - int(fh * 0.05), x0 + int(fw * 0.44), ey + int(fh * 0.05)], start=15, end=165, fill=(40, 28, 28, 255), width=max(3, fh // 32))
        bdraw.arc([x0 + int(fw * 0.56), ey - int(fh * 0.05), x0 + int(fw * 0.78), ey + int(fh * 0.05)], start=15, end=165, fill=(40, 28, 28, 255), width=max(3, fh // 32))
    blink_name = f"{model_name}_blink"
    blink_img.save(os.path.join(tex_dir, f"{blink_name}.png"), "PNG")

    # 2. _smile.png: happy ^ ^ curved eyes + rosy cheek blush overlay on face region
    smile_img = atlas_img.copy()
    s_eye_draw = ImageDraw.Draw(smile_img)
    if eye_rects:
        for x0, y0, x1, y1 in eye_rects:
            s_eye_draw.rectangle([x0, y0, x1, y1], fill=skin_rgb + (255,))
            ym = (y0 + y1) // 2
            w_e = max(4, x1 - x0)
            h_e = max(4, y1 - y0)
            lash_w = max(4, h_e // 8)
            s_eye_draw.arc([x0 + w_e // 10, ym - h_e // 4, x1 - w_e // 10, ym + h_e // 4], start=195, end=345, fill=(45, 30, 30, 255), width=lash_w)
    if face_rects:
        ov = Image.new("RGBA", (aw, ah), (0, 0, 0, 0))
        sdraw = ImageDraw.Draw(ov)
        for x0, y0, x1, y1 in face_rects:
            fw = max(8, x1 - x0)
            fh = max(8, y1 - y0)
            cy = y0 + int(fh * 0.62)
            rx = max(4, fw // 9)
            ry = max(3, fh // 15)
            for cx_f in (0.30, 0.70):
                cx = x0 + int(fw * cx_f)
                sdraw.ellipse([cx - rx, cy - ry, cx + rx, cy + ry], fill=(255, 105, 130, 120))
        smile_img = Image.alpha_composite(smile_img, ov)
    smile_name = f"{model_name}_smile"
    smile_img.save(os.path.join(tex_dir, f"{smile_name}.png"), "PNG")

    # 3. _hurt.png: subtle crimson hit-flash tint
    hurt_r, hurt_g, hurt_b, hurt_a = atlas_img.split()
    hurt_r = hurt_r.point(lambda v: min(255, int(v * 0.85 + 255 * 0.15)))
    hurt_g = hurt_g.point(lambda v: int(v * 0.82))
    hurt_b = hurt_b.point(lambda v: int(v * 0.82))
    hurt_img = Image.merge("RGBA", (hurt_r, hurt_g, hurt_b, hurt_a))
    hurt_name = f"{model_name}_hurt"
    hurt_img.save(os.path.join(tex_dir, f"{hurt_name}.png"), "PNG")

    # 4. _shy.png: wide soft rosy blush across cheeks + nose bridge
    shy_img = atlas_img.copy()
    if face_rects:
        ov = Image.new("RGBA", (aw, ah), (0, 0, 0, 0))
        shdraw = ImageDraw.Draw(ov)
        for x0, y0, x1, y1 in face_rects:
            fw, fh = max(8, x1 - x0), max(8, y1 - y0)
            cy = y0 + int(fh * 0.60)
            rx, ry = max(5, fw // 7), max(3, fh // 12)
            for cx_f in (0.28, 0.72):
                cx = x0 + int(fw * cx_f)
                shdraw.ellipse([cx - rx, cy - ry, cx + rx, cy + ry], fill=(255, 95, 125, 145))
        shy_img = Image.alpha_composite(shy_img, ov)
    shy_name = f"{model_name}_shy"
    shy_img.save(os.path.join(tex_dir, f"{shy_name}.png"), "PNG")

    # 5. _angry.png: furrowed slanted brows + warm flush
    angry_img = atlas_img.copy()
    adraw = ImageDraw.Draw(angry_img)
    for x0, y0, x1, y1 in face_rects:
        fw, fh = max(8, x1 - x0), max(8, y1 - y0)
        by0 = y0 + int(fh * 0.34)
        by1 = y0 + int(fh * 0.42)
        bw = max(2, fh // 28)
        adraw.line([(x0 + int(fw * 0.18), by0), (x0 + int(fw * 0.44), by1)], fill=(55, 25, 25, 255), width=bw)
        adraw.line([(x0 + int(fw * 0.82), by0), (x0 + int(fw * 0.56), by1)], fill=(55, 25, 25, 255), width=bw)
    angry_name = f"{model_name}_angry"
    angry_img.save(os.path.join(tex_dir, f"{angry_name}.png"), "PNG")

    # 6. _sleep.png: calm closed eyelids + dreamy cheek tint
    sleep_img = blink_img.copy()
    if face_rects:
        ov = Image.new("RGBA", (aw, ah), (0, 0, 0, 0))
        sldraw = ImageDraw.Draw(ov)
        for x0, y0, x1, y1 in face_rects:
            fw, fh = max(8, x1 - x0), max(8, y1 - y0)
            cy = y0 + int(fh * 0.63)
            rx, ry = max(4, fw // 10), max(2, fh // 18)
            for cx_f in (0.30, 0.70):
                cx = x0 + int(fw * cx_f)
                sldraw.ellipse([cx - rx, cy - ry, cx + rx, cy + ry], fill=(255, 130, 155, 70))
        sleep_img = Image.alpha_composite(sleep_img, ov)
    sleep_name = f"{model_name}_sleep"
    sleep_img.save(os.path.join(tex_dir, f"{sleep_name}.png"), "PNG")

    return {
        "default": model_name,
        "blink": blink_name,
        "smile": smile_name,
        "hurt": hurt_name,
        "shy": shy_name,
        "angry": angry_name,
        "sleep": sleep_name,
    }


def make_anim_json(name: str, length: float, tracks: List[dict]) -> dict:
    return {
        "animation": {
            "name": name,
            "ID": "UANI",
            "length": float(length),
            "trackSize": len(tracks),
            "tracks": tracks,
        }
    }


def build_humanoid_animations(
    humanoid_map: Dict[str, int],
    node_names: List[str],
    base_transforms: Dict[str, Tuple[List[float], List[float], List[float]]],
    bone_world_mats: Dict[str, List[float]],
    bone_parents: Dict[str, str],
    is_unrigged: bool = False,
    unit_scale: float = 1.0,
    secondary_sway_bones: Optional[List[str]] = None,
) -> Dict[str, dict]:
    """Generate 11 NetEase skeletal animations using base local transforms + delta rotations."""

    if is_unrigged:
        fallback_bone = "body" if "body" in base_transforms else (next(iter(base_transforms.keys()), "body"))
        bpos, bquat, bscale = base_transforms.get(fallback_bone, ([0.0, 0.0, 0.0], [0.0, 0.0, 0.0, 1.0], [1.0, 1.0, 1.0]))

        def make_static_anim(name: str, length: float, frames: List[Tuple[float, Tuple[float, float, float], Tuple[float, float, float]]]) -> dict:
            kfs = []
            for t, dpos, drot in frames:
                dq = quat_from_euler_deg(drot[0], drot[1], drot[2])
                kfs.append({
                    "time": float(t),
                    "pos": [bpos[0] + dpos[0] * unit_scale, bpos[1] + dpos[1] * unit_scale, bpos[2] + dpos[2] * unit_scale],
                    "quaternion": quat_mul(dq, bquat),
                    "scale": list(bscale),
                })
            return make_anim_json(name, length, [{"bone": fallback_bone, "chanelMask": 3, "keyFramesSize": len(kfs), "keyframes": kfs}])

        return {
            "idle": make_static_anim("idle", 2.0, [(0.0, (0, 0, 0), (0, 0, 0)), (1.0, (0, 1.2, 0), (0, 6, 0)), (2.0, (0, 0, 0), (0, 0, 0))]),
            "walk": make_static_anim("walk", 0.8, [(0.0, (0, 0, 0), (4, 0, -5)), (0.4, (0, 1.5, 0), (-4, 0, 5)), (0.8, (0, 0, 0), (4, 0, -5))]),
            "run": make_static_anim("run", 0.5, [(0.0, (0, 0, 0), (10, 0, -8)), (0.25, (0, 2.2, 0), (10, 0, 8)), (0.5, (0, 0, 0), (10, 0, -8))]),
            "jump": make_static_anim("jump", 0.6, [(0.0, (0, 2.5, 0), (-12, 0, 0)), (0.6, (0, 2.5, 0), (-12, 0, 0))]),
            "sneak": make_static_anim("sneak", 0.6, [(0.0, (0, -2.5, 0), (12, 0, 0)), (0.6, (0, -2.5, 0), (12, 0, 0))]),
            "swim": make_static_anim("swim", 0.8, [(0.0, (0, 1.0, 0), (45, 0, -8)), (0.4, (0, 2.0, 0), (45, 0, 8)), (0.8, (0, 1.0, 0), (45, 0, -8))]),
            "attack": make_static_anim("attack", 0.4, [(0.0, (0, 0, -2.0), (18, 0, 0)), (0.2, (0, 0, 1.0), (-10, 0, 0)), (0.4, (0, 0, 0), (0, 0, 0))]),
            "wave": make_static_anim("wave", 1.2, [(0.0, (0, 0, 0), (0, 0, -15)), (0.6, (0, 1.0, 0), (0, 0, 15)), (1.2, (0, 0, 0), (0, 0, -15))]),
            "dance": make_static_anim("dance", 1.2, [(0.0, (0, 0, 0), (0, 0, 0)), (0.3, (0, 2.0, 0), (0, 90, 8)), (0.6, (0, 0.5, 0), (0, 180, -8)), (0.9, (0, 2.0, 0), (0, 270, 8)), (1.2, (0, 0, 0), (0, 360, 0))]),
            "sit": make_static_anim("sit", 1.0, [(0.0, (0, -4.0, 0), (-8, 0, 0)), (1.0, (0, -4.0, 0), (-8, 0, 0))]),
            "salute": make_static_anim("salute", 1.0, [(0.0, (0, 1.0, 0), (-10, 0, 0)), (1.0, (0, 1.0, 0), (-10, 0, 0))]),
        }

    def bone_for(canon: str) -> Optional[str]:
        nidx = humanoid_map.get(canon)
        if nidx is not None and 0 <= nidx < len(node_names):
            return node_names[nidx]
        return None

    def make_track_q(bname: str, keyframes_spec: List[Tuple[float, Tuple[float, float, float], List[float]]]) -> dict:
        bpos, bquat, bscale = base_transforms.get(bname, ([0.0, 0.0, 0.0], [0.0, 0.0, 0.0, 1.0], [1.0, 1.0, 1.0]))
        kfs = []
        for t, dpos, dq in keyframes_spec:
            q = quat_mul(dq, bquat)
            kfs.append({
                "time": float(t),
                "pos": [bpos[0] + dpos[0] * unit_scale, bpos[1] + dpos[1] * unit_scale, bpos[2] + dpos[2] * unit_scale],
                "quaternion": q,
                "scale": list(bscale),
            })
        return {"bone": bname, "chanelMask": 3, "keyFramesSize": len(kfs), "keyframes": kfs}

    def make_track(bname: str, keyframes_spec: List[Tuple[float, Tuple[float, float, float], Tuple[float, float, float]]]) -> dict:
        return make_track_q(bname, [(t, dpos, quat_from_euler_deg(dr[0], dr[1], dr[2])) for t, dpos, dr in keyframes_spec])

    def add_if(tracks: List[dict], canon: str, spec: List[Tuple[float, Tuple[float, float, float], Tuple[float, float, float]]]) -> None:
        bn = bone_for(canon)
        if bn:
            tracks.append(make_track(bn, spec))

    def add_if_q(tracks: List[dict], canon: str, spec: List[Tuple[float, Tuple[float, float, float], List[float]]]) -> None:
        bn = bone_for(canon)
        if bn:
            tracks.append(make_track_q(bn, spec))

    # Compute universal rig-agnostic downward A-pose rotation for Shoulder (gentle 18 deg slope) & UpperArm
    def solve_shoulder_down_local(shoulder_canon: str, upper_canon: str) -> List[float]:
        sb = bone_for(shoulder_canon)
        ub = bone_for(upper_canon)
        if not sb or not ub or sb not in bone_world_mats or ub not in bone_world_mats:
            return [0.0, 0.0, 0.0, 1.0]
        ps = bone_world_mats[sb]
        pu = bone_world_mats[ub]
        v_sh = [pu[12] - ps[12], pu[13] - ps[13], pu[14] - ps[14]]
        ln = math.sqrt(v_sh[0]*v_sh[0] + v_sh[1]*v_sh[1] + v_sh[2]*v_sh[2])
        if ln < 1e-5:
            return [0.0, 0.0, 0.0, 1.0]
        v_sh = [v_sh[0]/ln, v_sh[1]/ln, v_sh[2]/ln]
        side_sign = 1.0 if v_sh[0] >= 0.0 else -1.0
        # Gentle 14-degree downward slope on shoulder prevents deltoid skin clipping through t-shirt sleeves
        v_target = [side_sign * 0.970, -0.242, 0.0]
        q_world_delta = quat_from_two_vectors(v_sh, v_target)
        pname = bone_parents.get(sb, "root")
        q_parent = mat4_to_quat(bone_world_mats.get(pname, mat4_identity()))
        return quat_mul(quat_mul(quat_conj(q_parent), q_world_delta), q_parent)

    q_ls_down = solve_shoulder_down_local("leftShoulder", "leftUpperArm")
    q_rs_down = solve_shoulder_down_local("rightShoulder", "rightUpperArm")

    def solve_arm_down_local(upper_canon: str, lower_canon: str, fallback_z: float, shoulder_canon: str = "") -> List[float]:
        ub = bone_for(upper_canon)
        lb = bone_for(lower_canon)
        if not ub or ub not in bone_world_mats:
            return quat_from_euler_deg(0, 0, fallback_z)
        if lb and lb in bone_world_mats:
            pu = bone_world_mats[ub]
            pl = bone_world_mats[lb]
            v_arm = [pl[12] - pu[12], pl[13] - pu[13], pl[14] - pu[14]]
        else:
            pu = bone_world_mats[ub]
            v_arm = [1.0 if pu[12] >= 0 else -1.0, 0.0, 0.0]
        ln = math.sqrt(v_arm[0]*v_arm[0] + v_arm[1]*v_arm[1] + v_arm[2]*v_arm[2])
        if ln < 1e-5:
            return quat_from_euler_deg(0, 0, fallback_z)
        v_arm = [v_arm[0]/ln, v_arm[1]/ln, v_arm[2]/ln]
        side_sign = 1.0 if v_arm[0] >= 0.0 else -1.0
        # Account for shoulder's 22-deg downward tilt so total arm angle remains ~74 deg down
        v_target = [side_sign * 0.28, -0.96, 0.0]
        q_world_delta = quat_from_two_vectors(v_arm, v_target)
        # Subtract shoulder's 14-deg world tilt if shoulder is posed
        sb = bone_for(shoulder_canon) if shoulder_canon else None
        if sb and sb in bone_world_mats:
            v_sh_tilt = [side_sign * 0.970, -0.242, 0.0]
            v_horiz = [side_sign, 0.0, 0.0]
            q_sh_world = quat_from_two_vectors(v_horiz, v_sh_tilt)
            q_world_delta = quat_mul(quat_conj(q_sh_world), q_world_delta)
        pname = bone_parents.get(ub, "root")
        q_parent = mat4_to_quat(bone_world_mats.get(pname, mat4_identity()))
        return quat_mul(quat_mul(quat_conj(q_parent), q_world_delta), q_parent)

    q_l_down = solve_arm_down_local("leftUpperArm", "leftLowerArm", 70.0, "leftShoulder")
    q_r_down = solve_arm_down_local("rightUpperArm", "rightLowerArm", -70.0, "rightShoulder")

    def world_rot_in_parent(canon: str, q_world: List[float]) -> List[float]:
        bn = bone_for(canon)
        if not bn:
            return q_world
        pname = bone_parents.get(bn, "root")
        q_parent = mat4_to_quat(bone_world_mats.get(pname, mat4_identity()))
        return quat_mul(quat_mul(quat_conj(q_parent), q_world), q_parent)

    def arm_l(sx: float, sz_extra: float = 0.0) -> List[float]:
        return quat_mul(world_rot_in_parent("leftUpperArm", quat_from_euler_deg(sx, 0, sz_extra)), q_l_down)

    def arm_r(sx: float, sz_extra: float = 0.0) -> List[float]:
        return quat_mul(world_rot_in_parent("rightUpperArm", quat_from_euler_deg(sx, 0, sz_extra)), q_r_down)

    def elbow_l(deg: float) -> List[float]:
        return world_rot_in_parent("leftLowerArm", quat_from_euler_deg(0.0, deg, 0.0))

    def elbow_r(deg: float) -> List[float]:
        return world_rot_in_parent("rightLowerArm", quat_from_euler_deg(0.0, -deg, 0.0))

    def reset_bones(tracks: List[dict], dur: float, canons: Tuple[str, ...]) -> None:
        for c in canons:
            add_if(tracks, c, [(0.0, (0, 0, 0), (0, 0, 0)), (dur, (0, 0, 0), (0, 0, 0))])

    def add_shoulders_down(tracks: List[dict], dur: float) -> None:
        add_if_q(tracks, "leftShoulder", [(0.0, (0, 0, 0), q_ls_down), (dur, (0, 0, 0), q_ls_down)])
        add_if_q(tracks, "rightShoulder", [(0.0, (0, 0, 0), q_rs_down), (dur, (0, 0, 0), q_rs_down)])

    def world_vec_in_parent(canon: str, vec: Tuple[float, float, float]) -> Tuple[float, float, float]:
        bn = bone_for(canon)
        if not bn or bn not in bone_world_mats:
            return vec
        pname = bone_parents.get(bn, "root")
        q_inv = quat_conj(mat4_to_quat(bone_world_mats.get(pname, mat4_identity())))
        # Rotate vec by q_inv: q_inv * (v,0) * conj(q_inv)
        vx, vy, vz = vec
        p = quat_mul(q_inv, [vx, vy, vz, 0.0])
        r = quat_mul(p, quat_conj(q_inv))
        return (r[0], r[1], r[2])

    anims: Dict[str, dict] = {}

    # 1. idle (explicitly reset ALL core humanoid bones so zero residual twist remains)
    t_idle: List[dict] = []
    reset_bones(t_idle, 2.0, (
        "hips", "spine", "neck", "head",
        "leftLowerArm", "rightLowerArm",
        "leftUpperLeg", "leftLowerLeg", "leftFoot",
        "rightUpperLeg", "rightLowerLeg", "rightFoot",
    ))
    add_shoulders_down(t_idle, 2.0)
    add_if(t_idle, "chest", [(0.0, (0, 0, 0), (0, 0, 0)), (1.0, (0, 0, 0), (2.0, 0, 0)), (2.0, (0, 0, 0), (0, 0, 0))])
    add_if_q(t_idle, "leftUpperArm", [(0.0, (0, 0, 0), q_l_down), (1.0, (0, 0, 0), arm_l(0, 2)), (2.0, (0, 0, 0), q_l_down)])
    add_if_q(t_idle, "rightUpperArm", [(0.0, (0, 0, 0), q_r_down), (1.0, (0, 0, 0), arm_r(0, -2)), (2.0, (0, 0, 0), q_r_down)])
    anims["idle"] = make_anim_json("idle", 2.0, t_idle)

    # 2. walk (9-keyframe 12-bone world-space sinusoidal anime locomotion, 0.72s)
    def _build_locomotion(dur: float, is_run: bool = False, is_sneak: bool = False) -> List[dict]:
        tracks: List[dict] = []
        n_kf = 9
        ts = [dur * i / (n_kf - 1) for i in range(n_kf)]
        ph = [2.0 * math.pi * i / (n_kf - 1) for i in range(n_kf)]

        if is_sneak:
            hip_base_y = -3.2
            hip_amp, hip_yaw, hip_roll = 0.25, 2.5, 1.5
            leg_amp, leg_bias = 14.0, 28.0
            knee_base, knee_amp = 28.0, 22.0
            foot_amp = 8.0
            lean_deg, twist_deg = -18.0, 3.0
            arm_amp, elb_base, elb_amp = 12.0, 24.0, 6.0
        elif is_run:
            hip_base_y = 0.20
            hip_amp, hip_yaw, hip_roll = 0.70, 6.0, 3.0
            leg_amp, leg_bias = 40.0, 6.0
            knee_base, knee_amp = 7.0, 65.0
            foot_amp = 15.0
            lean_deg, twist_deg = -14.0, 7.0
            arm_amp, elb_base, elb_amp = 48.0, 68.0, 14.0
        else:
            hip_base_y = 0.08
            hip_amp, hip_yaw, hip_roll = 0.42, 4.5, 2.5
            leg_amp, leg_bias = 23.0, 3.0
            knee_base, knee_amp = 5.0, 36.0
            foot_amp = 12.0
            lean_deg, twist_deg = -4.0, 5.0
            arm_amp, elb_base, elb_amp = 22.0, 20.0, 8.0

        add_if_q(tracks, "hips", [
            (ts[i], world_vec_in_parent("hips", (0.0, hip_base_y - hip_amp * math.cos(2.0 * ph[i]), 0.0)),
             world_rot_in_parent("hips", quat_from_euler_deg(0.0, hip_yaw * math.sin(ph[i]), hip_roll * math.cos(ph[i]))))
            for i in range(n_kf)
        ])
        add_if_q(tracks, "leftUpperLeg", [
            (ts[i], (0, 0, 0), world_rot_in_parent("leftUpperLeg", quat_from_euler_deg(leg_bias + leg_amp * math.sin(ph[i]), 0.0, 0.0)))
            for i in range(n_kf)
        ])
        add_if_q(tracks, "rightUpperLeg", [
            (ts[i], (0, 0, 0), world_rot_in_parent("rightUpperLeg", quat_from_euler_deg(leg_bias - leg_amp * math.sin(ph[i]), 0.0, 0.0)))
            for i in range(n_kf)
        ])
        add_if_q(tracks, "leftLowerLeg", [
            (ts[i], (0, 0, 0), world_rot_in_parent("leftLowerLeg", quat_from_euler_deg(-(knee_base + max(0.0, -math.cos(ph[i])) * knee_amp), 0.0, 0.0)))
            for i in range(n_kf)
        ])
        add_if_q(tracks, "rightLowerLeg", [
            (ts[i], (0, 0, 0), world_rot_in_parent("rightLowerLeg", quat_from_euler_deg(-(knee_base + max(0.0, math.cos(ph[i])) * knee_amp), 0.0, 0.0)))
            for i in range(n_kf)
        ])
        add_if_q(tracks, "leftFoot", [
            (ts[i], (0, 0, 0), world_rot_in_parent("leftFoot", quat_from_euler_deg(foot_amp * math.cos(ph[i]), 0.0, 0.0)))
            for i in range(n_kf)
        ])
        add_if_q(tracks, "rightFoot", [
            (ts[i], (0, 0, 0), world_rot_in_parent("rightFoot", quat_from_euler_deg(-foot_amp * math.cos(ph[i]), 0.0, 0.0)))
            for i in range(n_kf)
        ])
        add_if_q(tracks, "spine", [
            (ts[i], (0, 0, 0), world_rot_in_parent("spine", quat_from_euler_deg(lean_deg * 0.5, -twist_deg * 0.5 * math.sin(ph[i]), 0.0)))
            for i in range(n_kf)
        ])
        add_if_q(tracks, "chest", [
            (ts[i], (0, 0, 0), world_rot_in_parent("chest", quat_from_euler_deg(lean_deg * 0.5, -twist_deg * 0.5 * math.sin(ph[i]), 0.0)))
            for i in range(n_kf)
        ])
        add_shoulders_down(tracks, dur)
        add_if_q(tracks, "leftUpperArm", [
            (ts[i], (0, 0, 0), arm_l(-arm_amp * math.sin(ph[i])))
            for i in range(n_kf)
        ])
        add_if_q(tracks, "rightUpperArm", [
            (ts[i], (0, 0, 0), arm_r(arm_amp * math.sin(ph[i])))
            for i in range(n_kf)
        ])
        add_if_q(tracks, "leftLowerArm", [
            (ts[i], (0, 0, 0), elbow_l(elb_base - elb_amp * math.sin(ph[i])))
            for i in range(n_kf)
        ])
        add_if_q(tracks, "rightLowerArm", [
            (ts[i], (0, 0, 0), elbow_r(elb_base + elb_amp * math.sin(ph[i])))
            for i in range(n_kf)
        ])
        add_if_q(tracks, "head", [
            (ts[i], (0, 0, 0), world_rot_in_parent("head", quat_from_euler_deg(-lean_deg * 0.85, 2.0 * math.sin(ph[i]), 0.0)))
            for i in range(n_kf)
        ])
        return tracks

    anims["walk"] = make_anim_json("walk", 0.72, _build_locomotion(0.72, is_run=False))
    anims["run"] = make_anim_json("run", 0.52, _build_locomotion(0.52, is_run=True))
    anims["sneak_walk"] = make_anim_json("sneak_walk", 0.80, _build_locomotion(0.80, is_sneak=True))

    # 4. jump
    t_jump: List[dict] = []
    add_if_q(t_jump, "leftUpperArm", [(0.0, (0, 0, 0), arm_l(25, 25)), (0.6, (0, 0, 0), arm_l(25, 25))])
    add_if_q(t_jump, "rightUpperArm", [(0.0, (0, 0, 0), arm_r(25, -25)), (0.6, (0, 0, 0), arm_r(25, -25))])
    add_if(t_jump, "leftUpperLeg", [(0.0, (0, 0, 0), (25, 0, 0)), (0.6, (0, 0, 0), (25, 0, 0))])
    anims["jump"] = make_anim_json("jump", 0.6, t_jump)

    # 5. sneak
    t_sneak: List[dict] = []
    add_if(t_sneak, "hips", [(0.0, (0, -3.5, 0), (0, 0, 0)), (0.5, (0, -3.5, 0), (0, 0, 0))])
    add_if(t_sneak, "spine", [(0.0, (0, 0, 0), (-18, 0, 0)), (0.5, (0, 0, 0), (-18, 0, 0))])
    add_if_q(t_sneak, "leftUpperArm", [(0.0, (0, 0, 0), q_l_down), (0.5, (0, 0, 0), q_l_down)])
    add_if_q(t_sneak, "rightUpperArm", [(0.0, (0, 0, 0), q_r_down), (0.5, (0, 0, 0), q_r_down)])
    add_if(t_sneak, "leftUpperLeg", [(0.0, (0, 0, 0), (30, 0, 0)), (0.5, (0, 0, 0), (30, 0, 0))])
    add_if(t_sneak, "rightUpperLeg", [(0.0, (0, 0, 0), (30, 0, 0)), (0.5, (0, 0, 0), (30, 0, 0))])
    anims["sneak"] = make_anim_json("sneak", 0.5, t_sneak)

    # 6. swim
    t_swim: List[dict] = []
    add_if(t_swim, "hips", [(0.0, (0, 0, 0), (-70, 0, 0)), (0.8, (0, 0, 0), (-70, 0, 0))])
    add_if_q(t_swim, "leftUpperArm", [(0.0, (0, 0, 0), arm_l(130)), (0.4, (0, 0, 0), arm_l(20)), (0.8, (0, 0, 0), arm_l(130))])
    add_if_q(t_swim, "rightUpperArm", [(0.0, (0, 0, 0), arm_r(20)), (0.4, (0, 0, 0), arm_r(130)), (0.8, (0, 0, 0), arm_r(20))])
    anims["swim"] = make_anim_json("swim", 0.8, t_swim)

    # 7. attack (5-keyframe right-hand slash)
    t_atk: List[dict] = []
    reset_bones(t_atk, 0.36, ("hips", "spine", "leftUpperLeg", "leftLowerLeg", "rightUpperLeg", "rightLowerLeg"))
    add_shoulders_down(t_atk, 0.36)
    add_if_q(t_atk, "leftUpperArm", [(0.0, (0, 0, 0), q_l_down), (0.36, (0, 0, 0), q_l_down)])
    add_if_q(t_atk, "rightUpperArm", [
        (0.0, (0, 0, 0), q_r_down),
        (0.08, (0, 0, 0), arm_r(115, -18)),
        (0.18, (0, 0, 0), arm_r(-35, 12)),
        (0.28, (0, 0, 0), arm_r(-15, 5)),
        (0.36, (0, 0, 0), q_r_down),
    ])
    add_if_q(t_atk, "rightLowerArm", [
        (0.0, (0, 0, 0), elbow_r(15)),
        (0.08, (0, 0, 0), elbow_r(45)),
        (0.18, (0, 0, 0), elbow_r(10)),
        (0.36, (0, 0, 0), elbow_r(15)),
    ])
    add_if(t_atk, "chest", [(0.0, (0, 0, 0), (0, 0, 0)), (0.08, (0, 0, 0), (0, -16, 0)), (0.18, (0, 0, 0), (0, 20, 0)), (0.36, (0, 0, 0), (0, 0, 0))])
    anims["attack"] = make_anim_json("attack", 0.36, t_atk)

    # 8. wave (-X side true right hand raised waving naturally at shoulder/side level)
    t_wave: List[dict] = []
    reset_bones(t_wave, 1.2, ("hips", "spine", "leftUpperLeg", "leftLowerLeg", "rightUpperLeg", "rightLowerLeg"))
    add_shoulders_down(t_wave, 1.2)
    add_if_q(t_wave, "leftUpperArm", [(0.0, (0, 0, 0), q_l_down), (1.2, (0, 0, 0), q_l_down)])
    add_if_q(t_wave, "leftLowerArm", [(0.0, (0, 0, 0), elbow_l(10)), (1.2, (0, 0, 0), elbow_l(10))])
    add_if_q(t_wave, "rightUpperArm", [(0.0, (0, 0, 0), arm_r(30, -85)), (0.6, (0, 0, 0), arm_r(30, -90)), (1.2, (0, 0, 0), arm_r(30, -85))])
    add_if_q(t_wave, "rightLowerArm", [
        (0.0, (0, 0, 0), elbow_r(55)),
        (0.3, (0, 0, 0), elbow_r(85)),
        (0.6, (0, 0, 0), elbow_r(55)),
        (0.9, (0, 0, 0), elbow_r(85)),
        (1.2, (0, 0, 0), elbow_r(55)),
    ])
    add_if(t_wave, "head", [(0.0, (0, 0, 0), (0, 0, -5)), (1.2, (0, 0, 0), (0, 0, -5))])
    anims["wave"] = make_anim_json("wave", 1.2, t_wave)

    # 9. dance
    t_dance: List[dict] = []
    reset_bones(t_dance, 1.0, ("leftUpperLeg", "leftLowerLeg", "rightUpperLeg", "rightLowerLeg"))
    add_if(t_dance, "hips", [(0.0, (0, 0, 0), (0, 0, -6)), (0.5, (0, 0, 0), (0, 0, 6)), (1.0, (0, 0, 0), (0, 0, -6))])
    add_if_q(t_dance, "leftUpperArm", [(0.0, (0, 0, 0), arm_l(65, 35)), (0.5, (0, 0, 0), arm_l(105, 15)), (1.0, (0, 0, 0), arm_l(65, 35))])
    add_if_q(t_dance, "rightUpperArm", [(0.0, (0, 0, 0), arm_r(105, -15)), (0.5, (0, 0, 0), arm_r(65, -35)), (1.0, (0, 0, 0), arm_r(105, -15))])
    anims["dance"] = make_anim_json("dance", 1.0, t_dance)

    # 10. sit (grounded seat: lower hips ~78% of hip height, bend thighs forward toward -Z in world space, shins down -Y)
    t_sit: List[dict] = []
    hips_bn = bone_for("hips")
    hip_y = bone_world_mats[hips_bn][13] if (hips_bn and hips_bn in bone_world_mats) else 17.0
    hip_drop = -max(8.0, min(15.5, abs(hip_y) * 0.78))
    sit_dpos = world_vec_in_parent("hips", (0.0, hip_drop, 0.0))
    add_if(t_sit, "hips", [(0.0, sit_dpos, (0, 0, 0)), (1.0, sit_dpos, (0, 0, 0))])
    add_if_q(t_sit, "leftUpperArm", [(0.0, (0, 0, 0), arm_l(15)), (1.0, (0, 0, 0), arm_l(15))])
    add_if_q(t_sit, "rightUpperArm", [(0.0, (0, 0, 0), arm_r(15)), (1.0, (0, 0, 0), arm_r(15))])
    q_lul = world_rot_in_parent("leftUpperLeg", quat_from_euler_deg(85, 8, 0))
    q_rul = world_rot_in_parent("rightUpperLeg", quat_from_euler_deg(85, -8, 0))
    add_if_q(t_sit, "leftUpperLeg", [(0.0, (0, 0, 0), q_lul), (1.0, (0, 0, 0), q_lul)])
    add_if_q(t_sit, "rightUpperLeg", [(0.0, (0, 0, 0), q_rul), (1.0, (0, 0, 0), q_rul)])
    for u_canon, l_canon in (("leftUpperLeg", "leftLowerLeg"), ("rightUpperLeg", "rightLowerLeg")):
        ubn = bone_for(u_canon)
        lbn = bone_for(l_canon)
        if ubn and lbn and ubn in bone_world_mats:
            q_u_sit_world = quat_mul(quat_from_euler_deg(85, 0, 0), mat4_to_quat(bone_world_mats[ubn]))
            q_knee = quat_mul(quat_mul(quat_conj(q_u_sit_world), quat_from_euler_deg(-80, 0, 0)), q_u_sit_world)
            add_if_q(t_sit, l_canon, [(0.0, (0, 0, 0), q_knee), (1.0, (0, 0, 0), q_knee)])
    anims["sit"] = make_anim_json("sit", 1.0, t_sit)

    # 11. salute (explicitly reset lower body so it never inherits sit/swim)
    t_sal: List[dict] = []
    reset_bones(t_sal, 1.0, ("hips", "spine", "leftUpperLeg", "leftLowerLeg", "rightUpperLeg", "rightLowerLeg"))
    add_shoulders_down(t_sal, 1.0)
    add_if_q(t_sal, "leftUpperArm", [(0.0, (0, 0, 0), q_l_down), (1.0, (0, 0, 0), q_l_down)])
    add_if_q(t_sal, "rightUpperArm", [(0.0, (0, 0, 0), arm_r(95, 15)), (1.0, (0, 0, 0), arm_r(95, 15))])
    add_if_q(t_sal, "rightLowerArm", [(0.0, (0, 0, 0), elbow_r(75)), (1.0, (0, 0, 0), elbow_r(75))])
    add_if(t_sal, "head", [(0.0, (0, 0, 0), (4, 0, 0)), (1.0, (0, 0, 0), (4, 0, 0))])
    anims["salute"] = make_anim_json("salute", 1.0, t_sal)

    # 12. use_item
    t_use: List[dict] = []
    add_shoulders_down(t_use, 0.4)
    add_if_q(t_use, "rightUpperArm", [(0.0, (0, 0, 0), arm_r(55, 8)), (0.2, (0, 0, 0), arm_r(70, 8)), (0.4, (0, 0, 0), arm_r(55, 8))])
    add_if_q(t_use, "rightLowerArm", [(0.0, (0, 0, 0), elbow_r(45)), (0.4, (0, 0, 0), elbow_r(45))])
    anims["use_item"] = make_anim_json("use_item", 0.4, t_use)

    # 13. bow_charge
    t_bow: List[dict] = []
    add_shoulders_down(t_bow, 0.6)
    add_if_q(t_bow, "leftUpperArm", [(0.0, (0, 0, 0), arm_l(85, 0)), (0.6, (0, 0, 0), arm_l(85, 0))])
    add_if_q(t_bow, "rightUpperArm", [(0.0, (0, 0, 0), arm_r(85, -10)), (0.6, (0, 0, 0), arm_r(85, -10))])
    add_if_q(t_bow, "rightLowerArm", [(0.0, (0, 0, 0), elbow_r(95)), (0.6, (0, 0, 0), elbow_r(95))])
    anims["bow_charge"] = make_anim_json("bow_charge", 0.6, t_bow)

    # 14. shield_block
    t_shd: List[dict] = []
    add_shoulders_down(t_shd, 0.4)
    add_if_q(t_shd, "leftUpperArm", [(0.0, (0, 0, 0), arm_l(60, -30)), (0.4, (0, 0, 0), arm_l(60, -30))])
    add_if_q(t_shd, "leftLowerArm", [(0.0, (0, 0, 0), elbow_l(65)), (0.4, (0, 0, 0), elbow_l(65))])
    anims["shield_block"] = make_anim_json("shield_block", 0.4, t_shd)

    # 15. climb
    t_clm: List[dict] = []
    add_if_q(t_clm, "leftUpperArm", [(0.0, (0, 0, 0), arm_l(120)), (0.3, (0, 0, 0), arm_l(55)), (0.6, (0, 0, 0), arm_l(120))])
    add_if_q(t_clm, "rightUpperArm", [(0.0, (0, 0, 0), arm_r(55)), (0.3, (0, 0, 0), arm_r(120)), (0.6, (0, 0, 0), arm_r(55))])
    add_if_q(t_clm, "leftUpperLeg", [(0.0, (0, 0, 0), world_rot_in_parent("leftUpperLeg", quat_from_euler_deg(25, 0, 0))), (0.3, (0, 0, 0), world_rot_in_parent("leftUpperLeg", quat_from_euler_deg(55, 0, 0))), (0.6, (0, 0, 0), world_rot_in_parent("leftUpperLeg", quat_from_euler_deg(25, 0, 0)))])
    add_if_q(t_clm, "rightUpperLeg", [(0.0, (0, 0, 0), world_rot_in_parent("rightUpperLeg", quat_from_euler_deg(55, 0, 0))), (0.3, (0, 0, 0), world_rot_in_parent("rightUpperLeg", quat_from_euler_deg(25, 0, 0))), (0.6, (0, 0, 0), world_rot_in_parent("rightUpperLeg", quat_from_euler_deg(55, 0, 0)))])
    anims["climb"] = make_anim_json("climb", 0.6, t_clm)

    # 16. elytra_glide
    t_ely: List[dict] = []
    add_if(t_ely, "hips", [(0.0, (0, 0, 0), (-75, 0, 0)), (0.8, (0, 0, 0), (-75, 0, 0))])
    add_if_q(t_ely, "leftUpperArm", [(0.0, (0, 0, 0), arm_l(-35, 25)), (0.8, (0, 0, 0), arm_l(-35, 25))])
    add_if_q(t_ely, "rightUpperArm", [(0.0, (0, 0, 0), arm_r(-35, -25)), (0.8, (0, 0, 0), arm_r(-35, -25))])
    anims["elytra_glide"] = make_anim_json("elytra_glide", 0.8, t_ely)

    # 17. hurt
    t_hrt: List[dict] = []
    add_if(t_hrt, "spine", [(0.0, (0, 0, 0), (14, 0, 0)), (0.3, (0, 0, 0), (0, 0, 0))])
    add_if(t_hrt, "head", [(0.0, (0, 0, 0), (12, 0, 0)), (0.3, (0, 0, 0), (0, 0, 0))])
    anims["hurt"] = make_anim_json("hurt", 0.3, t_hrt)

    # 18. carry_hold (social: carrying someone in front)
    t_ch: List[dict] = []
    add_shoulders_down(t_ch, 1.0)
    add_if_q(t_ch, "leftUpperArm", [(0.0, (0, 0, 0), arm_l(75, -18)), (1.0, (0, 0, 0), arm_l(75, -18))])
    add_if_q(t_ch, "rightUpperArm", [(0.0, (0, 0, 0), arm_r(75, 18)), (1.0, (0, 0, 0), arm_r(75, 18))])
    add_if_q(t_ch, "leftLowerArm", [(0.0, (0, 0, 0), elbow_l(65)), (1.0, (0, 0, 0), elbow_l(65))])
    add_if_q(t_ch, "rightLowerArm", [(0.0, (0, 0, 0), elbow_r(65)), (1.0, (0, 0, 0), elbow_r(65))])
    anims["carry_hold"] = make_anim_json("carry_hold", 1.0, t_ch)

    # 19. carried (social: being carried, legs tucked, arms wrapped)
    t_cd: List[dict] = []
    add_if_q(t_cd, "leftUpperLeg", [(0.0, (0, 0, 0), world_rot_in_parent("leftUpperLeg", quat_from_euler_deg(78, 6, 0))), (1.0, (0, 0, 0), world_rot_in_parent("leftUpperLeg", quat_from_euler_deg(78, 6, 0)))])
    add_if_q(t_cd, "rightUpperLeg", [(0.0, (0, 0, 0), world_rot_in_parent("rightUpperLeg", quat_from_euler_deg(78, -6, 0))), (1.0, (0, 0, 0), world_rot_in_parent("rightUpperLeg", quat_from_euler_deg(78, -6, 0)))])
    add_if_q(t_cd, "leftUpperArm", [(0.0, (0, 0, 0), arm_l(80, -35)), (1.0, (0, 0, 0), arm_l(80, -35))])
    add_if_q(t_cd, "rightUpperArm", [(0.0, (0, 0, 0), arm_r(80, 35)), (1.0, (0, 0, 0), arm_r(80, 35))])
    anims["carried"] = make_anim_json("carried", 1.0, t_cd)

    # 20. gun_aim (popular mod clip: two-handed aim forward)
    t_gun: List[dict] = []
    add_shoulders_down(t_gun, 0.6)
    add_if_q(t_gun, "rightUpperArm", [(0.0, (0, 0, 0), arm_r(88, 5)), (0.6, (0, 0, 0), arm_r(88, 5))])
    add_if_q(t_gun, "leftUpperArm", [(0.0, (0, 0, 0), arm_l(82, -28)), (0.6, (0, 0, 0), arm_l(82, -28))])
    add_if_q(t_gun, "leftLowerArm", [(0.0, (0, 0, 0), elbow_l(55)), (0.6, (0, 0, 0), elbow_l(55))])
    anims["gun_aim"] = make_anim_json("gun_aim", 0.6, t_gun)

    # 21. katana_slash (popular mod clip: dramatic diagonal slash)
    t_kat: List[dict] = []
    add_shoulders_down(t_kat, 0.4)
    add_if_q(t_kat, "rightUpperArm", [(0.0, (0, 0, 0), arm_r(125, -25)), (0.14, (0, 0, 0), arm_r(-40, 22)), (0.4, (0, 0, 0), q_r_down)])
    add_if_q(t_kat, "leftUpperArm", [(0.0, (0, 0, 0), arm_l(105, -20)), (0.14, (0, 0, 0), arm_l(-20, -15)), (0.4, (0, 0, 0), q_l_down)])
    add_if(t_kat, "chest", [(0.0, (0, 0, 0), (0, -22, 0)), (0.14, (0, 0, 0), (0, 26, 0)), (0.4, (0, 0, 0), (0, 0, 0))])
    anims["katana_slash"] = make_anim_json("katana_slash", 0.4, t_kat)

    # 22. hold_sword (natural raised-forearm sword idle with subtle breathing)
    t_hs: List[dict] = []
    reset_bones(t_hs, 2.0, ("hips", "spine", "neck", "head", "leftUpperLeg", "leftLowerLeg", "leftFoot", "rightUpperLeg", "rightLowerLeg", "rightFoot"))
    add_shoulders_down(t_hs, 2.0)
    add_if(t_hs, "chest", [(0.0, (0, 0, 0), (0, 0, 0)), (1.0, (0, 0, 0), (1.8, 0, 0)), (2.0, (0, 0, 0), (0, 0, 0))])
    add_if_q(t_hs, "leftUpperArm", [(0.0, (0, 0, 0), q_l_down), (1.0, (0, 0, 0), arm_l(0, 2)), (2.0, (0, 0, 0), q_l_down)])
    add_if_q(t_hs, "leftLowerArm", [(0.0, (0, 0, 0), elbow_l(10)), (2.0, (0, 0, 0), elbow_l(10))])
    add_if_q(t_hs, "rightUpperArm", [(0.0, (0, 0, 0), arm_r(28, -4)), (1.0, (0, 0, 0), arm_r(30, -3)), (2.0, (0, 0, 0), arm_r(28, -4))])
    add_if_q(t_hs, "rightLowerArm", [(0.0, (0, 0, 0), elbow_r(38)), (1.0, (0, 0, 0), elbow_r(42)), (2.0, (0, 0, 0), elbow_r(38))])
    anims["hold_sword"] = make_anim_json("hold_sword", 2.0, t_hs)

    # 23. hold_bow (natural left-arm bow-ready idle)
    t_hb: List[dict] = []
    reset_bones(t_hb, 2.0, ("hips", "spine", "neck", "head", "leftUpperLeg", "leftLowerLeg", "leftFoot", "rightUpperLeg", "rightLowerLeg", "rightFoot"))
    add_shoulders_down(t_hb, 2.0)
    add_if(t_hb, "chest", [(0.0, (0, 0, 0), (0, 0, 0)), (1.0, (0, 0, 0), (1.8, 0, 0)), (2.0, (0, 0, 0), (0, 0, 0))])
    add_if_q(t_hb, "leftUpperArm", [(0.0, (0, 0, 0), arm_l(42, 4)), (1.0, (0, 0, 0), arm_l(44, 4)), (2.0, (0, 0, 0), arm_l(42, 4))])
    add_if_q(t_hb, "leftLowerArm", [(0.0, (0, 0, 0), elbow_l(22)), (2.0, (0, 0, 0), elbow_l(22))])
    add_if_q(t_hb, "rightUpperArm", [(0.0, (0, 0, 0), q_r_down), (1.0, (0, 0, 0), arm_r(6, -3)), (2.0, (0, 0, 0), q_r_down)])
    add_if_q(t_hb, "rightLowerArm", [(0.0, (0, 0, 0), elbow_r(18)), (2.0, (0, 0, 0), elbow_r(18))])
    anims["hold_bow"] = make_anim_json("hold_bow", 2.0, t_hb)

    # 24+. V17.0 full vanilla weapon/tool/utility/offhand/status clips (data-driven)
    def _add_pose_clip(cname: str, dur: float, la=None, ra=None, le: float = 12.0, re: float = 14.0, sp=None, hd=None, ws=None) -> None:
        tr: List[dict] = []
        add_shoulders_down(tr, dur)
        if la is not None:
            add_if_q(tr, "leftUpperArm", [(t, (0, 0, 0), arm_l(*ang)) for t, ang in la])
        if ra is not None:
            add_if_q(tr, "rightUpperArm", [(t, (0, 0, 0), arm_r(*ang)) for t, ang in ra])
        add_if_q(tr, "leftLowerArm", [(0.0, (0, 0, 0), elbow_l(le)), (dur, (0, 0, 0), elbow_l(le))])
        add_if_q(tr, "rightLowerArm", [(0.0, (0, 0, 0), elbow_r(re)), (dur, (0, 0, 0), elbow_r(re))])
        if sp is not None:
            add_if(tr, "spine", [(t, (0, 0, 0), rot) for t, rot in sp])
        if hd is not None:
            add_if(tr, "head", [(t, (0, 0, 0), rot) for t, rot in hd])
        if ws is not None:
            add_if(tr, "hips", [(t, pos, rot) for t, pos, rot in ws])
        anims[cname] = make_anim_json(cname, dur, tr)

    anims["sprint"] = make_anim_json("sprint", 0.48, _build_locomotion(0.48, is_run=True))
    anims["sneak_idle"] = anims["sneak"]
    _add_pose_clip("fall", 0.4, la=[(0.0, (15, 42)), (0.2, (18, 46)), (0.4, (15, 42))], ra=[(0.0, (15, -42)), (0.2, (18, -46)), (0.4, (15, -42))], le=25.0, re=25.0)
    _add_pose_clip("swim_idle", 1.0, la=[(0.0, (25, 25)), (0.5, (32, 30)), (1.0, (25, 25))], ra=[(0.0, (25, -25)), (0.5, (32, -30)), (1.0, (25, -25))], sp=[(0.0, (-35, 0, 0)), (1.0, (-35, 0, 0))])
    _add_pose_clip("fly_idle", 1.0, la=[(0.0, (10, 12)), (0.5, (12, 16)), (1.0, (10, 12))], ra=[(0.0, (10, -12)), (0.5, (12, -16)), (1.0, (10, -12))])
    _add_pose_clip("fly_move", 0.8, la=[(0.0, (-15, 18)), (0.8, (-15, 18))], ra=[(0.0, (-15, -18)), (0.8, (-15, -18))], sp=[(0.0, (-22, 0, 0)), (0.8, (-22, 0, 0))])
    _add_pose_clip("climb_idle", 0.8, la=[(0.0, (85, 0)), (0.8, (85, 0))], ra=[(0.0, (85, 0)), (0.8, (85, 0))], le=45.0, re=45.0)
    _add_pose_clip("hold_shield", 1.0, la=[(0.0, (35, -15)), (0.5, (38, -15)), (1.0, (35, -15))], le=40.0)
    _add_pose_clip("hold_trident", 1.0, ra=[(0.0, (32, -5)), (0.5, (35, -5)), (1.0, (32, -5))], re=36.0)
    _add_pose_clip("trident_charge", 0.5, ra=[(0.0, (135, -12)), (0.25, (140, -12)), (0.5, (135, -12))], sp=[(0.0, (0, 18, 0)), (0.25, (0, 20, 0)), (0.5, (0, 18, 0))], re=28.0)
    _add_pose_clip("trident_throw", 0.35, ra=[(0.0, (135, -10)), (0.15, (45, 5)), (0.35, (15, 0))], re=15.0)
    _add_pose_clip("hold_spear", 1.0, la=[(0.0, (24, 12)), (1.0, (24, 12))], ra=[(0.0, (38, -4)), (0.5, (40, -4)), (1.0, (38, -4))], le=32.0, re=38.0)
    _add_pose_clip("attack_spear", 0.35, ra=[(0.0, (25, 0)), (0.12, (95, 0)), (0.35, (35, 0))], sp=[(0.0, (0, 0, 0)), (0.12, (-10, -14, 0)), (0.35, (0, 0, 0))], re=18.0)
    _add_pose_clip("attack_sword", 0.36, ra=[(0.0, (115, -15)), (0.16, (-15, 15)), (0.36, (25, 0))], sp=[(0.0, (0, -15, 0)), (0.16, (0, 18, 0)), (0.36, (0, 0, 0))], re=22.0)
    _add_pose_clip("jump_attack_sword", 0.4, ra=[(0.0, (135, -10)), (0.18, (-25, 15)), (0.4, (20, 0))], sp=[(0.0, (10, 0, 0)), (0.18, (-18, 0, 0)), (0.4, (0, 0, 0))], re=20.0)
    _add_pose_clip("hold_mace", 1.0, ra=[(0.0, (36, -8)), (0.5, (40, -8)), (1.0, (36, -8))], re=38.0)
    _add_pose_clip("mace_smash", 0.4, la=[(0.0, (130, 0)), (0.2, (-20, 0)), (0.4, (20, 0))], ra=[(0.0, (145, 0)), (0.2, (-25, 0)), (0.4, (20, 0))], sp=[(0.0, (10, 0, 0)), (0.2, (-22, 0, 0)), (0.4, (0, 0, 0))])
    _add_pose_clip("hold_pickaxe", 1.0, ra=[(0.0, (32, -5)), (0.5, (34, -5)), (1.0, (32, -5))], re=36.0)
    _add_pose_clip("mine_pickaxe", 0.36, ra=[(0.0, (105, 0)), (0.18, (20, 0)), (0.36, (105, 0))], re=24.0)
    _add_pose_clip("hold_axe", 1.0, ra=[(0.0, (34, -6)), (0.5, (36, -6)), (1.0, (34, -6))], re=36.0)
    _add_pose_clip("attack_axe", 0.38, ra=[(0.0, (125, -10)), (0.18, (-10, 10)), (0.38, (28, 0))], re=22.0)
    _add_pose_clip("jump_attack_axe", 0.42, ra=[(0.0, (140, -10)), (0.2, (-25, 10)), (0.42, (25, 0))], sp=[(0.0, (10, 0, 0)), (0.2, (-16, 0, 0)), (0.42, (0, 0, 0))])
    _add_pose_clip("hold_shovel", 1.0, ra=[(0.0, (28, -4)), (0.5, (30, -4)), (1.0, (28, -4))], re=32.0)
    _add_pose_clip("dig_shovel", 0.36, ra=[(0.0, (65, 0)), (0.18, (15, 0)), (0.36, (65, 0))], re=28.0)
    _add_pose_clip("hold_hoe", 1.0, ra=[(0.0, (30, -4)), (0.5, (32, -4)), (1.0, (30, -4))], re=32.0)
    _add_pose_clip("till_hoe", 0.36, ra=[(0.0, (90, 0)), (0.18, (10, 0)), (0.36, (90, 0))], re=24.0)
    _add_pose_clip("bow_release", 0.25, la=[(0.0, (85, 0)), (0.25, (45, 0))], ra=[(0.0, (70, -25)), (0.25, (20, 0))], le=22.0, re=25.0)
    _add_pose_clip("hold_crossbow", 1.0, la=[(0.0, (60, -18)), (1.0, (60, -18))], ra=[(0.0, (72, 8)), (1.0, (72, 8))], le=35.0, re=38.0)
    _add_pose_clip("crossbow_charge", 0.6, la=[(0.0, (65, -15)), (0.6, (65, -15))], ra=[(0.0, (55, 20)), (0.3, (72, 12)), (0.6, (55, 20))], le=40.0, re=55.0)
    _add_pose_clip("crossbow_shoot", 0.25, la=[(0.0, (80, -15)), (0.25, (60, -15))], ra=[(0.0, (85, 8)), (0.25, (70, 8))], le=25.0, re=28.0)
    _add_pose_clip("hold_fishing_rod", 1.0, ra=[(0.0, (45, -5)), (0.5, (48, -5)), (1.0, (45, -5))], re=32.0)
    _add_pose_clip("fishing_cast", 0.35, ra=[(0.0, (125, 0)), (0.2, (45, 0)), (0.35, (45, 0))], re=22.0)
    _add_pose_clip("fishing", 1.2, ra=[(0.0, (48, -4)), (0.6, (52, -4)), (1.2, (48, -4))], re=35.0)
    _add_pose_clip("hold_spyglass", 1.0, ra=[(0.0, (35, -5)), (1.0, (35, -5))], re=30.0)
    _add_pose_clip("use_spyglass", 0.6, ra=[(0.0, (105, 12)), (0.6, (105, 12))], hd=[(0.0, (-6, 0, 0)), (0.6, (-6, 0, 0))], re=75.0)
    _add_pose_clip("throw_item", 0.3, ra=[(0.0, (115, 0)), (0.15, (35, 0)), (0.3, (10, 0))], re=18.0)
    _add_pose_clip("use_eat", 0.4, ra=[(0.0, (95, 18)), (0.2, (108, 18)), (0.4, (95, 18))], re=78.0)
    _add_pose_clip("use_drink", 0.4, ra=[(0.0, (102, 15)), (0.2, (105, 15)), (0.4, (102, 15))], hd=[(0.0, (12, 0, 0)), (0.2, (14, 0, 0)), (0.4, (12, 0, 0))], re=80.0)
    _add_pose_clip("hold_map", 1.0, ra=[(0.0, (62, 12)), (0.5, (64, 12)), (1.0, (62, 12))], re=42.0)
    _add_pose_clip("hold_map_both_hands", 1.0, la=[(0.0, (65, -15)), (1.0, (65, -15))], ra=[(0.0, (65, 15)), (1.0, (65, 15))], le=42.0, re=42.0)
    _add_pose_clip("hold_brush", 1.0, ra=[(0.0, (35, -5)), (1.0, (35, -5))], re=35.0)
    _add_pose_clip("use_brush", 0.4, ra=[(0.0, (70, -12)), (0.2, (70, 12)), (0.4, (70, -12))], re=45.0)
    _add_pose_clip("place_block", 0.25, ra=[(0.0, (72, 0)), (0.12, (35, 0)), (0.25, (15, 0))], re=28.0)
    _add_pose_clip("hold_lead", 1.0, ra=[(0.0, (32, -12)), (0.5, (34, -12)), (1.0, (32, -12))], re=35.0)
    _add_pose_clip("leashed", 0.8, sp=[(0.0, (-6, 0, 0)), (0.8, (-6, 0, 0))], hd=[(0.0, (10, 0, 0)), (0.8, (10, 0, 0))])
    _add_pose_clip("hold_compass", 1.0, ra=[(0.0, (55, 10)), (1.0, (55, 10))], re=45.0)
    _add_pose_clip("hold_clock", 1.0, ra=[(0.0, (55, 10)), (1.0, (55, 10))], re=45.0)
    _add_pose_clip("hold_goat_horn", 1.0, ra=[(0.0, (40, -5)), (1.0, (40, -5))], re=38.0)
    _add_pose_clip("use_goat_horn", 0.6, ra=[(0.0, (108, 15)), (0.6, (108, 15))], hd=[(0.0, (10, 0, 0)), (0.6, (10, 0, 0))], re=82.0)
    _add_pose_clip("offhand_hold", 1.0, la=[(0.0, (30, 5)), (0.5, (32, 5)), (1.0, (30, 5))], le=32.0)
    _add_pose_clip("offhand_shield", 1.0, la=[(0.0, (36, -12)), (1.0, (36, -12))], le=38.0)
    _add_pose_clip("offhand_torch", 1.0, la=[(0.0, (48, 8)), (0.5, (50, 8)), (1.0, (48, 8))], le=38.0)
    _add_pose_clip("offhand_totem", 1.0, la=[(0.0, (42, -10)), (0.5, (45, -10)), (1.0, (42, -10))], le=36.0)
    _add_pose_clip("offhand_map", 1.0, la=[(0.0, (62, -12)), (0.5, (64, -12)), (1.0, (62, -12))], le=42.0)
    _add_pose_clip("offhand_item", 1.0, la=[(0.0, (28, 4)), (0.5, (31, 4)), (1.0, (28, 4))], le=30.0)
    _add_pose_clip("crossbow_aim", 1.0, la=[(0.0, (78, -15)), (0.5, (80, -15)), (1.0, (78, -15))], ra=[(0.0, (82, 8)), (0.5, (84, 8)), (1.0, (82, 8))], le=28.0, re=30.0)
    _add_pose_clip("sleep", 2.0, ws=[(0.0, (0, -10.5, 0), (-90, 0, 0)), (1.0, (0, -10.4, 0), (-90, 0, 0)), (2.0, (0, -10.5, 0), (-90, 0, 0))], la=[(0.0, (12, 8)), (1.0, (14, 10)), (2.0, (12, 8))], ra=[(0.0, (12, -8)), (1.0, (14, -10)), (2.0, (12, -8))], le=10.0, re=10.0)
    _add_pose_clip("crawl", 0.8, ws=[(0.0, (0, -10.5, 0), (-75, 0, 0)), (0.4, (0, -10.2, 0), (-75, 0, 0)), (0.8, (0, -10.5, 0), (-75, 0, 0))], la=[(0.0, (95, 10)), (0.4, (55, 10)), (0.8, (95, 10))], ra=[(0.0, (55, -10)), (0.4, (95, -10)), (0.8, (55, -10))], hd=[(0.0, (65, 0, 0)), (0.8, (65, 0, 0))], le=35.0, re=35.0)
    _add_pose_clip("ride_mount", 1.2, ws=[(0.0, (0, -4.5, 0), (0, 0, 0)), (0.6, (0, -4.2, 0), (0, 0, 0)), (1.2, (0, -4.5, 0), (0, 0, 0))], la=[(0.0, (42, 8)), (0.6, (44, 8)), (1.2, (42, 8))], ra=[(0.0, (42, -8)), (0.6, (44, -8)), (1.2, (42, -8))], le=38.0, re=38.0)
    _add_pose_clip("ride_boat", 1.2, ws=[(0.0, (0, -5.0, 0), (0, 0, 0)), (0.6, (0, -4.8, 0), (0, 0, 0)), (1.2, (0, -5.0, 0), (0, 0, 0))], la=[(0.0, (35, 12)), (0.6, (40, 12)), (1.2, (35, 12))], ra=[(0.0, (35, -12)), (0.6, (40, -12)), (1.2, (35, -12))], le=35.0, re=35.0)
    _add_pose_clip("land", 0.25, ws=[(0.0, (0, -2.5, 0), (8, 0, 0)), (0.12, (0, -1.2, 0), (4, 0, 0)), (0.25, (0, 0, 0), (0, 0, 0))], la=[(0.0, (-12, 20)), (0.25, (0, 0))], ra=[(0.0, (-12, -20)), (0.25, (0, 0))])
    _add_pose_clip("idle_long", 4.0, sp=[(0.0, (0, 0, 0)), (2.0, (1.5, 0, 0)), (4.0, (0, 0, 0))], hd=[(0.0, (0, 0, 0)), (1.0, (2, 10, 0)), (3.0, (2, -10, 0)), (4.0, (0, 0, 0))], la=[(0.0, (4, 6)), (2.0, (6, 8)), (4.0, (4, 6))], ra=[(0.0, (4, -6)), (2.0, (6, -8)), (4.0, (4, -6))])
    _add_pose_clip("jump_attack", 0.4, ra=[(0.0, (130, -8)), (0.18, (-20, 12)), (0.4, (20, 0))], sp=[(0.0, (10, 0, 0)), (0.18, (-16, 0, 0)), (0.4, (0, 0, 0))], re=20.0)
    _add_pose_clip("jump_attack_mace", 0.44, la=[(0.0, (140, 0)), (0.2, (-22, 0)), (0.44, (22, 0))], ra=[(0.0, (150, 0)), (0.2, (-25, 0)), (0.44, (22, 0))], sp=[(0.0, (12, 0, 0)), (0.2, (-24, 0, 0)), (0.44, (0, 0, 0))])
    _add_pose_clip("shield_bash", 0.35, la=[(0.0, (35, -15)), (0.16, (85, -5)), (0.35, (35, -15))], sp=[(0.0, (0, 0, 0)), (0.16, (0, -18, 0)), (0.35, (0, 0, 0))], le=42.0)
    _add_pose_clip("trident_riptide", 0.5, sp=[(0.0, (-35, 0, 0)), (0.25, (-35, 180, 0)), (0.5, (-35, 360, 0))], ra=[(0.0, (135, 0)), (0.5, (135, 0))], re=15.0)
    _add_pose_clip("chop_axe", 0.38, ra=[(0.0, (120, -12)), (0.18, (-12, 12)), (0.38, (28, 0))], sp=[(0.0, (0, -12, 0)), (0.18, (0, 16, 0)), (0.38, (0, 0, 0))], re=22.0)
    _add_pose_clip("mine_block", 0.36, ra=[(0.0, (100, 0)), (0.18, (20, 0)), (0.36, (100, 0))], re=26.0)
    _add_pose_clip("fishing_reel", 0.36, ra=[(0.0, (48, -4)), (0.18, (88, -6)), (0.36, (48, -4))], re=36.0)
    _add_pose_clip("interact", 0.25, ra=[(0.0, (12, 0)), (0.12, (62, 0)), (0.25, (12, 0))], re=24.0)
    _add_pose_clip("drop_item", 0.25, ra=[(0.0, (15, 0)), (0.12, (55, 0)), (0.25, (15, 0))], re=20.0)
    _add_pose_clip("item_pickup", 0.25, ra=[(0.0, (25, 8)), (0.12, (48, 12)), (0.25, (25, 8))], re=30.0)
    _add_pose_clip("item_switch", 0.22, ra=[(0.0, (10, 0)), (0.11, (38, -4)), (0.22, (10, 0))], re=25.0)
    _add_pose_clip("on_fire", 0.4, la=[(0.0, (95, 25)), (0.2, (135, 35)), (0.4, (95, 25))], ra=[(0.0, (135, -35)), (0.2, (95, -25)), (0.4, (135, -35))], sp=[(0.0, (-4, -6, 0)), (0.2, (-4, 6, 0)), (0.4, (-4, -6, 0))])
    _add_pose_clip("respawn", 0.5, ws=[(0.0, (0, -4.0, 0), (15, 0, 0)), (0.5, (0, 0, 0), (0, 0, 0))], la=[(0.0, (35, 25)), (0.5, (4, 6))], ra=[(0.0, (35, -25)), (0.5, (4, -6))])
    _add_pose_clip("death", 0.6, ws=[(0.0, (0, 0, 0), (0, 0, 0)), (0.6, (0, -12.0, 0), (0, 0, 85))])

    # Multi-level secondary sway clips ONLY when real secondary sway bones exist (never fallback to chest/Spine1!)
    if secondary_sway_bones:
        sway_specs = {
            "sway_wind": (1.6, lambda sgn: [(0.0, (0, 0, 0), (4.0 * sgn, 0, 3.0 * sgn)), (0.8, (0, 0, 0), (-4.0 * sgn, 0, -3.0 * sgn)), (1.6, (0, 0, 0), (4.0 * sgn, 0, 3.0 * sgn))]),
            "sway_run": (0.6, lambda sgn: [(0.0, (0, 0, 0), (-8.0, 0, 4.0 * sgn)), (0.3, (0, 0, 0), (-10.0, 0, -4.0 * sgn)), (0.6, (0, 0, 0), (-8.0, 0, 4.0 * sgn))]),
            "sway_fall": (0.5, lambda sgn: [(0.0, (0, 0, 0), (14.0, 0, 5.0 * sgn)), (0.25, (0, 0, 0), (18.0, 0, -5.0 * sgn)), (0.5, (0, 0, 0), (14.0, 0, 5.0 * sgn))]),
            "sway_turn_l": (0.4, lambda sgn: [(0.0, (0, 0, 0), (0, 0, 0)), (0.2, (0, 0, 0), (-3.0, 6.0, 10.0)), (0.4, (0, 0, 0), (0, 0, 0))]),
            "sway_turn_r": (0.4, lambda sgn: [(0.0, (0, 0, 0), (0, 0, 0)), (0.2, (0, 0, 0), (-3.0, -6.0, -10.0)), (0.4, (0, 0, 0), (0, 0, 0))]),
        }
        for sname, (sdur, fn) in sway_specs.items():
            stracks = [make_track(sbname, fn(1.0 if (bi % 2 == 0) else -1.0)) for bi, sbname in enumerate(secondary_sway_bones)]
            anims[sname] = make_anim_json(sname, sdur, stracks)

        # Bake gentle natural sway directly into idle/walk/run/jump/dance
        for aname, amp_deg in (("idle", 3.5), ("walk", 6.5), ("run", 9.0), ("jump", 7.0), ("dance", 7.5)):
            aobj = anims.get(aname, {}).get("animation")
            if not aobj:
                continue
            dur = float(aobj.get("length", 1.0))
            tracks = aobj.get("tracks", [])
            for bi, sbname in enumerate(secondary_sway_bones):
                sgn = 1.0 if (bi % 2 == 0) else -1.0
                tracks.append(make_track(sbname, [
                    (0.0, (0, 0, 0), (amp_deg * 0.5 * sgn, 0, amp_deg * 0.3 * sgn)),
                    (dur * 0.5, (0, 0, 0), (-amp_deg * sgn, 0, -amp_deg * 0.3 * sgn)),
                    (dur, (0, 0, 0), (amp_deg * 0.5 * sgn, 0, amp_deg * 0.3 * sgn)),
                ]))
            aobj["trackSize"] = len(tracks)

    return anims


def _v3_norm(v: List[float]) -> List[float]:
    ln = math.sqrt(v[0]*v[0] + v[1]*v[1] + v[2]*v[2])
    return [v[0]/ln, v[1]/ln, v[2]/ln] if ln > 1e-6 else [1.0, 0.0, 0.0]


def _v3_cross(a: List[float], b: List[float]) -> List[float]:
    return [a[1]*b[2] - a[2]*b[1], a[2]*b[0] - a[0]*b[2], a[0]*b[1] - a[1]*b[0]]


def build_aligned_arm_model(
    all_verts: List[dict],
    all_tris: List[List[int]],
    humanoid_map: Dict[str, int],
    node_names: List[str],
    bone_world_mats: Dict[str, List[float]],
    model_name: str,
    models_dir: str,
) -> str:
    """Extract forearm+hand ONLY and align onto NetEase 1st-person arm pose (bone '222')."""
    arm_bones_set = set()
    for canon in ("rightLowerArm", "rightHand"):
        if canon in humanoid_map:
            arm_bones_set.add(node_names[humanoid_map[canon]])
    if "rightLowerArm" not in humanoid_map and "rightUpperArm" in humanoid_map:
        arm_bones_set.add(node_names[humanoid_map["rightUpperArm"]])
    if not arm_bones_set:
        return ""

    arm_verts_idx = {vi for vi, v in enumerate(all_verts) if any(w[0] in arm_bones_set for w in v["weight"])}
    remap_arm: Dict[int, int] = {}
    raw_arm_verts = []
    for vi in sorted(arm_verts_idx):
        remap_arm[vi] = len(raw_arm_verts)
        raw_arm_verts.append(all_verts[vi])
    arm_tris = [
        [remap_arm[t[0]], remap_arm[t[1]], remap_arm[t[2]]]
        for t in all_tris
        if t[0] in remap_arm and t[1] in remap_arm and t[2] in remap_arm
    ]
    if not raw_arm_verts:
        return ""

    # Compute exact right-forearm orthonormal basis (elbow -> hand)
    p_el = None
    p_ha = None
    if "rightLowerArm" in humanoid_map:
        bn = node_names[humanoid_map["rightLowerArm"]]
        if bn in bone_world_mats:
            m = bone_world_mats[bn]
            p_el = [m[12], m[13], m[14]]
    elif "rightUpperArm" in humanoid_map:
        bn = node_names[humanoid_map["rightUpperArm"]]
        if bn in bone_world_mats:
            m = bone_world_mats[bn]
            p_el = [m[12], m[13], m[14]]
    if "rightHand" in humanoid_map:
        bn = node_names[humanoid_map["rightHand"]]
        if bn in bone_world_mats:
            m = bone_world_mats[bn]
            p_ha = [m[12], m[13], m[14]]

    if p_el is not None and p_ha is not None:
        u_len = _v3_norm([p_ha[0] - p_el[0], p_ha[1] - p_el[1], p_ha[2] - p_el[2]])
    else:
        u_len = [-1.0, 0.0, 0.0]
        p_el = [
            sum(v["pos"][0] for v in raw_arm_verts) / len(raw_arm_verts),
            sum(v["pos"][1] for v in raw_arm_verts) / len(raw_arm_verts),
            sum(v["pos"][2] for v in raw_arm_verts) / len(raw_arm_verts),
        ]

    wy = [0.0, 1.0, 0.0]
    dot_y = wy[0]*u_len[0] + wy[1]*u_len[1] + wy[2]*u_len[2]
    if abs(dot_y) > 0.95:
        wy = [0.0, 0.0, 1.0]
        dot_y = wy[0]*u_len[0] + wy[1]*u_len[1] + wy[2]*u_len[2]
    u_up = _v3_norm([wy[0] - dot_y * u_len[0], wy[1] - dot_y * u_len[1], wy[2] - dot_y * u_len[2]])
    u_side = _v3_norm(_v3_cross(u_up, u_len))

    # Target NetEase 1st-person arm basis (elbow at bottom-right [-12, 4.5, -5], extending along PC0)
    dst_len = _v3_norm([-0.963, -0.047, -0.266])
    dot_dy = dst_len[1]
    dst_up = _v3_norm([-dot_dy * dst_len[0], 1.0 - dot_dy * dst_len[1], -dot_dy * dst_len[2]])
    dst_side = _v3_norm(_v3_cross(dst_up, dst_len))

    def rot_vec(v: List[float]) -> List[float]:
        p0 = v[0]*u_len[0] + v[1]*u_len[1] + v[2]*u_len[2]
        p1 = v[0]*u_side[0] + v[1]*u_side[1] + v[2]*u_side[2]
        p2 = v[0]*u_up[0] + v[1]*u_up[1] + v[2]*u_up[2]
        return [
            p0*dst_len[0] + p1*dst_side[0] + p2*dst_up[0],
            p0*dst_len[1] + p1*dst_side[1] + p2*dst_up[1],
            p0*dst_len[2] + p1*dst_side[2] + p2*dst_up[2],
        ]

    rot_pts = [rot_vec([ov["pos"][0] - p_el[0], ov["pos"][1] - p_el[1], ov["pos"][2] - p_el[2]]) for ov in raw_arm_verts]
    projs = [rp[0]*dst_len[0] + rp[1]*dst_len[1] + rp[2]*dst_len[2] for rp in rot_pts]
    min_l, max_l = min(projs), max(projs)
    span_l = max(1e-4, max_l - min_l)
    ys = [rp[1] for rp in rot_pts]
    zs = [rp[2] for rp in rot_pts]
    u_scale = min(20.5 / span_l, 9.0 / max(1e-4, max(ys) - min(ys)), 11.0 / max(1e-4, max(zs) - min(zs)))

    # Place elbow (min_l along dst_len) cleanly at [-12.0, 4.5, -5.0]
    elbow_anchor = [-12.0, 4.5, -5.0]
    arm_verts = []
    for ov, rp in zip(raw_arm_verts, rot_pts):
        nv = dict(ov)
        nv["pos"] = [
            elbow_anchor[0] + (rp[0] - min_l * dst_len[0]) * u_scale,
            elbow_anchor[1] + (rp[1] - min_l * dst_len[1]) * u_scale,
            elbow_anchor[2] + (rp[2] - min_l * dst_len[2]) * u_scale,
        ]
        nv["normal"] = rot_vec(ov["normal"])
        nv["weight"] = [["222", 1.0]]
        arm_verts.append(nv)

    arm_model_name = f"{model_name}_arm"
    arm_skel_rel = f"skeleton/{arm_model_name}_skeleton.json"
    arm_mesh_rel = f"mesh/{arm_model_name}_mesh.json"
    arm_skel_bones = [
        {
            "name": "222",
            "parent": "222",
            "initpos": [-17.8348331451416, 9.772735595703125, -18.807043075561523],
            "initquaternion": [-0.013069548644125462, 0.9608960747718811, 0.27427300810813904, 0.035807881504297256],
            "initscale": [1.385622501373291, 1.3856223821640015, 1.3856223821640015],
            "offmtx": [
                [-0.46432560682296753, -0.09877941012382507, 0.8801386952400208, -0.72711181640625],
                [-0.15084704756736755, 0.9880610108375549, 0.03131094574928284, -10.593477249145508],
                [-0.8727237582206726, -0.11822792887687683, -0.473682701587677, -19.013633728027344],
            ],
            "boundingbox": [[-7.4928741455078125, -9.235828399658203, -5.56201171875], [6.441642761230469, 2.9446182250976562, 17.189983367919922]],
        }
    ]
    arm_bb = [
        [min(v["pos"][k] for v in arm_verts) for k in range(3)],
        [max(v["pos"][k] for v in arm_verts) for k in range(3)],
    ] if arm_verts else [[-5.0, -5.0, -5.0], [5.0, 5.0, 5.0]]
    with open(os.path.join(models_dir, arm_skel_rel), "w", encoding="utf-8") as f:
        json.dump({"skeleton": arm_skel_bones, "boundingbox": arm_bb}, f)
    with open(os.path.join(models_dir, arm_mesh_rel), "w", encoding="utf-8") as f:
        json.dump({"mesh": [{"material": model_name, "indices": arm_tris, "vertices": arm_verts}]}, f)

    # Generate 1st-person arm animations (idle, attack, use_item) on bone "222"
    arm_anim_map: Dict[str, str] = {}
    b222 = arm_skel_bones[0]
    bp, bq, bs = b222["initpos"], b222["initquaternion"], b222["initscale"]
    arm_clips = {
        "idle": (0.8, [
            (0.0, (0.0, 0.0, 0.0), (0.0, 0.0, 0.0)),
            (0.4, (0.0, -0.25, 0.0), (0.0, 0.0, 0.0)),
            (0.8, (0.0, 0.0, 0.0), (0.0, 0.0, 0.0)),
        ]),
        "attack": (0.32, [
            (0.0, (0.0, 0.0, 0.0), (0.0, 0.0, 0.0)),
            (0.08, (1.5, 2.5, -1.5), (14.0, -10.0, 12.0)),
            (0.18, (-3.5, -2.5, -3.5), (-22.0, 16.0, -18.0)),
            (0.32, (0.0, 0.0, 0.0), (0.0, 0.0, 0.0)),
        ]),
        "use_item": (0.36, [
            (0.0, (0.0, 0.0, 0.0), (0.0, 0.0, 0.0)),
            (0.18, (-1.5, 1.8, -1.5), (10.0, 6.0, 0.0)),
            (0.36, (0.0, 0.0, 0.0), (0.0, 0.0, 0.0)),
        ]),
    }
    os.makedirs(os.path.join(models_dir, "animation"), exist_ok=True)
    for caname, (clen, cframes) in arm_clips.items():
        kfs = []
        for t, dp, dr in cframes:
            dq = quat_from_euler_deg(dr[0], dr[1], dr[2])
            kfs.append({
                "time": float(t),
                "pos": [bp[0] + dp[0], bp[1] + dp[1], bp[2] + dp[2]],
                "quaternion": quat_mul(dq, bq),
                "scale": list(bs),
            })
        crel = f"animation/{arm_model_name}_{caname}.json"
        arm_anim_map[caname] = crel
        with open(os.path.join(models_dir, crel), "w", encoding="utf-8") as f:
            json.dump(make_anim_json(caname, clen, [{"bone": "222", "chanelMask": 3, "keyFramesSize": len(kfs), "keyframes": kfs}]), f)

    return arm_model_name, arm_anim_map


def _quat_slerp(q0: List[float], q1: List[float], t: float) -> List[float]:
    dot = q0[0] * q1[0] + q0[1] * q1[1] + q0[2] * q1[2] + q0[3] * q1[3]
    q1c = list(q1)
    if dot < 0.0:
        dot = -dot
        q1c = [-x for x in q1c]
    if dot > 0.9995:
        out = [q0[i] + t * (q1c[i] - q0[i]) for i in range(4)]
        ln = math.sqrt(sum(x * x for x in out)) or 1.0
        return [x / ln for x in out]
    theta0 = math.acos(max(-1.0, min(1.0, dot)))
    theta = theta0 * t
    sin_t = math.sin(theta)
    sin_t0 = math.sin(theta0)
    s0 = math.cos(theta) - dot * sin_t / sin_t0
    s1 = sin_t / sin_t0
    return [s0 * q0[i] + s1 * q1c[i] for i in range(4)]


def _sample_gltf_channel(times: List[float], values: List[Tuple[float, ...]], interp: str, path_name: str, t: float) -> List[float]:
    if not times or not values:
        return [0.0, 0.0, 0.0, 1.0] if path_name == "rotation" else ([1.0, 1.0, 1.0] if path_name == "scale" else [0.0, 0.0, 0.0])
    stride = 3 if interp == "CUBICSPLINE" else 1
    if t <= times[0]:
        v = list(values[1 if stride == 3 else 0])
        if path_name == "rotation":
            ln = math.sqrt(sum(x * x for x in v)) or 1.0
            return [x / ln for x in v]
        return v
    if t >= times[-1]:
        idx = (len(times) - 1) * stride + (1 if stride == 3 else 0)
        v = list(values[min(idx, len(values) - 1)])
        if path_name == "rotation":
            ln = math.sqrt(sum(x * x for x in v)) or 1.0
            return [x / ln for x in v]
        return v

    lo, hi = 0, len(times) - 1
    while lo + 1 < hi:
        mid = (lo + hi) // 2
        if times[mid] <= t:
            lo = mid
        else:
            hi = mid
    t0, t1 = times[lo], times[hi]
    dt = max(1e-6, t1 - t0)
    u = max(0.0, min(1.0, (t - t0) / dt))

    if interp == "STEP":
        v = list(values[lo * stride + (1 if stride == 3 else 0)])
        if path_name == "rotation":
            ln = math.sqrt(sum(x * x for x in v)) or 1.0
            return [x / ln for x in v]
        return v

    if interp == "CUBICSPLINE" and (hi * 3 + 1) < len(values):
        v0 = values[lo * 3 + 1]
        b0 = values[lo * 3 + 2]
        a1 = values[hi * 3 + 0]
        v1 = values[hi * 3 + 1]
        u2, u3 = u * u, u * u * u
        h00 = 2 * u3 - 3 * u2 + 1
        h10 = u3 - 2 * u2 + u
        h01 = -2 * u3 + 3 * u2
        h11 = u3 - u2
        res = [h00 * v0[k] + h10 * dt * b0[k] + h01 * v1[k] + h11 * dt * a1[k] for k in range(len(v0))]
        if path_name == "rotation":
            ln = math.sqrt(sum(x * x for x in res)) or 1.0
            return [x / ln for x in res]
        return res

    v0 = list(values[lo * stride])
    v1 = list(values[hi * stride])
    if path_name == "rotation":
        return _quat_slerp(v0, v1, u)
    return [v0[k] + u * (v1[k] - v0[k]) for k in range(len(v0))]


def extract_embedded_gltf_animations(
    gltf: dict,
    bin_chunk: bytes,
    nodes: List[dict],
    node_names: List[str],
    parent_of: List[int],
    local_trs: List[Tuple[List[float], List[float], List[float]]],
    ordered_nodes: List[int],
    kept_node_set: set,
    root_name: str,
    norm_point,
    do_flip: bool,
    anim_map: Optional[Dict[str, str]] = None,
) -> Dict[str, dict]:
    """Extract embedded glTF/GLB skeletal animations into NetEase bone-track format at 15 FPS."""
    raw_anims = gltf.get("animations", [])
    if not raw_anims or not ordered_nodes:
        return {}

    anim_map = anim_map or {}
    out_anims: Dict[str, dict] = {}
    used_clip_names = set()

    for a_idx, anim in enumerate(raw_anims):
        raw_name = (anim.get("name") or f"clip_{a_idx}").strip()
        mapped = anim_map.get(raw_name) or anim_map.get(raw_name.lower()) or ""
        if not mapped:
            segs = [seg.strip() for seg in raw_name.split("|") if seg.strip()]
            mapped = segs[-1] if segs else raw_name
        clip_name = re.sub(r"[^a-z0-9_]+", "_", mapped.lower()).strip("_") or f"clip_{a_idx}"
        base_clip = clip_name
        k = 1
        while clip_name in used_clip_names:
            clip_name = f"{base_clip}_{k}"
            k += 1
        used_clip_names.add(clip_name)

        samplers = anim.get("samplers", [])
        channels_by_node: Dict[int, Dict[str, Tuple[List[float], List[Tuple[float, ...]], str]]] = {}
        max_time = 0.0
        for ch in anim.get("channels", []):
            tgt = ch.get("target", {})
            nidx = tgt.get("node")
            path_name = tgt.get("path")
            sidx = ch.get("sampler")
            if nidx is None or path_name not in ("translation", "rotation", "scale") or sidx is None:
                continue
            if nidx not in kept_node_set:
                continue
            smp = samplers[sidx]
            times = [float(x[0]) for x in read_accessor(gltf, bin_chunk, smp["input"])]
            vals = read_accessor(gltf, bin_chunk, smp["output"])
            interp = smp.get("interpolation", "LINEAR")
            if times:
                max_time = max(max_time, times[-1])
            channels_by_node.setdefault(nidx, {})[path_name] = (times, vals, interp)

        if not channels_by_node:
            continue

        length = max(0.05, max_time)
        step = 1.0 / 15.0
        n_frames = min(300, max(2, int(math.ceil(length / step)) + 1))
        sample_times = [min(length, i * (length / max(1, n_frames - 1))) for i in range(n_frames)]

        tracks_by_bone: Dict[str, List[dict]] = {node_names[n]: [] for n in ordered_nodes}
        prev_q_by_bone: Dict[str, List[float]] = {}
        for st in sample_times:
            frame_world: List[Optional[List[float]]] = [None] * len(nodes)
            frame_local_scale: Dict[int, List[float]] = {}

            def get_fw(idx: int) -> List[float]:
                if frame_world[idx] is not None:
                    return frame_world[idx]  # type: ignore
                if idx in channels_by_node:
                    bt, bq, bs = local_trs[idx]
                    ch_d = channels_by_node[idx]
                    t_v = _sample_gltf_channel(*ch_d["translation"], "translation", st) if "translation" in ch_d else list(bt)
                    q_v = _sample_gltf_channel(*ch_d["rotation"], "rotation", st) if "rotation" in ch_d else list(bq)
                    s_v = _sample_gltf_channel(*ch_d["scale"], "scale", st) if "scale" in ch_d else list(bs)
                    frame_local_scale[idx] = s_v
                    lm = mat4_from_trs(t_v, q_v, s_v)
                elif "matrix" in nodes[idx]:
                    lm = list(nodes[idx]["matrix"])
                    frame_local_scale[idx] = list(local_trs[idx][2])
                else:
                    bt, bq, bs = local_trs[idx]
                    frame_local_scale[idx] = list(bs)
                    lm = mat4_from_trs(bt, bq, bs)
                p = parent_of[idx]
                frame_world[idx] = lm if p == -1 else mat4_mul(get_fw(p), lm)
                return frame_world[idx]  # type: ignore

            for nidx in ordered_nodes:
                get_fw(nidx)

            bone_w_anim: Dict[str, List[float]] = {root_name: mat4_identity()}
            for nidx in ordered_nodes:
                bname = node_names[nidx]
                p = parent_of[nidx]
                pname = node_names[p] if (p != -1 and p in kept_node_set) else root_name
                wm_raw = frame_world[nidx]  # type: ignore
                pw_norm = norm_point([wm_raw[12], wm_raw[13], wm_raw[14]])
                qw_raw = mat4_to_quat(wm_raw)
                qw_180 = quat_mul([0.0, 1.0, 0.0, 0.0], qw_raw) if do_flip else qw_raw
                qw_norm = [qw_180[0], -qw_180[1], -qw_180[2], qw_180[3]]

                pmat = bone_w_anim[pname]
                pp_norm = [pmat[12], pmat[13], pmat[14]]
                pq_norm = mat4_to_quat(pmat)
                pq_inv = quat_conj(pq_norm)
                diff = [pw_norm[0] - pp_norm[0], pw_norm[1] - pp_norm[1], pw_norm[2] - pp_norm[2]]
                q_diff = quat_mul(quat_mul(pq_inv, [diff[0], diff[1], diff[2], 0.0]), pq_norm)
                t_out = [q_diff[0], q_diff[1], q_diff[2]]
                q_out = quat_mul(pq_inv, qw_norm)
                if bname in prev_q_by_bone:
                    pq_prev = prev_q_by_bone[bname]
                    if sum(a * b for a, b in zip(pq_prev, q_out)) < 0.0:
                        q_out = [-c for c in q_out]
                prev_q_by_bone[bname] = q_out
                s_out = frame_local_scale.get(nidx, [1.0, 1.0, 1.0])
                bone_w_anim[bname] = mat4_mul(pmat, mat4_from_trs(t_out, q_out, s_out))
                tracks_by_bone[bname].append({"time": float(st), "pos": t_out, "quaternion": q_out, "scale": s_out})

        tracks = [
            {"bone": bname, "chanelMask": 3, "keyFramesSize": len(kfs), "keyframes": kfs}
            for bname, kfs in tracks_by_bone.items() if kfs
        ]
        if tracks:
            out_anims[clip_name] = make_anim_json(clip_name, length, tracks)
    return out_anims


def convert_vrm_or_glb(
    input_path: str,
    out_rp_dir: str,
    model_name: str,
    max_tris: int = 0,
    target_height: float = 31.0,
    atlas_size: int = 2048,
    flip_facing: Optional[bool] = None,
    double_sided: str = "off",
    import_embedded_anims: bool = True,
    prefer_embedded: bool = False,
    clip_name_map: Optional[Dict[str, str]] = None,
) -> dict:
    gltf, bin_chunk, base_dir = parse_gltf_or_glb(input_path)
    nodes = gltf.get("nodes", [])
    meshes = gltf.get("meshes", [])
    skins = gltf.get("skins", [])
    is_vrm0 = "VRM" in gltf.get("extensions", {})
    # NetEase SetModel player forward is -Z. VRM 0.x already faces -Z (no flip); VRM 1.0 / glTF 2.0 face +Z (flip 180 to -Z).
    do_flip = (not is_vrm0) if flip_facing is None else bool(flip_facing)
    facing_sign = -1.0 if do_flip else 1.0

    # Build node names (unique) & parent links & world matrices
    node_names: List[str] = []
    used_names = set()
    used_names_lower = set()
    for i, nd in enumerate(nodes):
        raw = nd.get("name") or f"bone_{i}"
        clean = raw
        k = 1
        while clean in used_names or clean.lower() in used_names_lower:
            clean = f"{raw}_{k}"
            k += 1
        used_names.add(clean)
        used_names_lower.add(clean.lower())
        node_names.append(clean)

    parent_of = [-1] * len(nodes)
    for i, nd in enumerate(nodes):
        for ch in nd.get("children", []):
            parent_of[ch] = i

    local_trs: List[Tuple[List[float], List[float], List[float]]] = []
    local_mats: List[List[float]] = []
    for nd in nodes:
        t = list(nd.get("translation", [0.0, 0.0, 0.0]))
        q = list(nd.get("rotation", [0.0, 0.0, 0.0, 1.0]))
        s = list(nd.get("scale", [1.0, 1.0, 1.0]))
        if "matrix" in nd:
            m = [float(x) for x in nd["matrix"]]
            local_mats.append(m)
            mt = [m[12], m[13], m[14]]
            sx = math.sqrt(m[0] * m[0] + m[1] * m[1] + m[2] * m[2]) or 1.0
            sy = math.sqrt(m[4] * m[4] + m[5] * m[5] + m[6] * m[6]) or 1.0
            sz = math.sqrt(m[8] * m[8] + m[9] * m[9] + m[10] * m[10]) or 1.0
            if mat4_det3(m) < 0.0:
                sz = -sz
            mq = mat4_to_quat(m)
            local_trs.append((mt, mq, [sx, sy, sz]))
        else:
            local_trs.append((t, q, s))
            local_mats.append(mat4_from_trs(t, q, s))

    world_mats: List[Optional[List[float]]] = [None] * len(nodes)

    def get_world_mat(idx: int) -> List[float]:
        if world_mats[idx] is not None:
            return world_mats[idx]  # type: ignore
        p = parent_of[idx]
        if p == -1:
            world_mats[idx] = local_mats[idx]
        else:
            world_mats[idx] = mat4_mul(get_world_mat(p), local_mats[idx])
        return world_mats[idx]  # type: ignore

    for i in range(len(nodes)):
        get_world_mat(i)

    # Collect mesh primitives attached to nodes (or standalone meshes)
    mesh_instances: List[Tuple[int, dict]] = []  # (node_idx, mesh_dict)
    for i, nd in enumerate(nodes):
        if "mesh" in nd:
            mesh_instances.append((i, meshes[nd["mesh"]]))

    # Collect used material indices & COLOR_0 vertex-color palettes (for untextured COLOR_0 primitives)
    mats_all = gltf.get("materials", [])
    used_mats: List[int] = []
    vcolor_pal_sets: Dict[int, Dict[Tuple[int, int, int, int], None]] = {}

    def _color0_to_rgba(c_tuple, bcf):
        r_lin = float(c_tuple[0]) * float(bcf[0])
        g_lin = float(c_tuple[1]) * float(bcf[1])
        b_lin = float(c_tuple[2]) * float(bcf[2])
        a_lin = (float(c_tuple[3]) if len(c_tuple) > 3 else 1.0) * float(bcf[3])
        r = int(max(0, min(255, round((max(0.0, min(1.0, r_lin)) ** (1.0 / 2.2)) * 255.0))))
        g = int(max(0, min(255, round((max(0.0, min(1.0, g_lin)) ** (1.0 / 2.2)) * 255.0))))
        b = int(max(0, min(255, round((max(0.0, min(1.0, b_lin)) ** (1.0 / 2.2)) * 255.0))))
        a = int(max(0, min(255, round(max(0.0, min(1.0, a_lin)) * 255.0))))
        return ((r // 2) * 2, (g // 2) * 2, (b // 2) * 2, a)

    for _, mesh in mesh_instances:
        for prim in mesh.get("primitives", []):
            mi = prim.get("material", -1)
            if mi not in used_mats:
                used_mats.append(mi)
            attrs = prim.get("attributes", {})
            if "COLOR_0" in attrs:
                has_bct = (0 <= mi < len(mats_all)) and ("baseColorTexture" in mats_all[mi].get("pbrMetallicRoughness", {}))
                if not has_bct:
                    bcf = mats_all[mi].get("pbrMetallicRoughness", {}).get("baseColorFactor", [1.0, 1.0, 1.0, 1.0]) if (0 <= mi < len(mats_all)) else [1.0, 1.0, 1.0, 1.0]
                    pal_d = vcolor_pal_sets.setdefault(mi, {})
                    for ct in read_accessor(gltf, bin_chunk, attrs["COLOR_0"]):
                        pal_d[_color0_to_rgba(ct, bcf)] = None
    if not used_mats:
        used_mats = [-1]

    vcolor_palettes = {mi: list(d.keys()) for mi, d in vcolor_pal_sets.items() if d}
    atlas_img, uv_rects, vcolor_uvs = build_texture_atlas(
        gltf, bin_chunk, used_mats, atlas_size=atlas_size, vcolor_palettes=vcolor_palettes, base_dir=base_dir
    )

    # First pass: compute global bounding box in world space
    min_pt = [1e9, 1e9, 1e9]
    max_pt = [-1e9, -1e9, -1e9]
    for nidx, mesh in mesh_instances:
        wm = world_mats[nidx]  # type: ignore
        for prim in mesh.get("primitives", []):
            pos_idx = prim.get("attributes", {}).get("POSITION")
            if pos_idx is None:
                continue
            for p in read_accessor(gltf, bin_chunk, pos_idx):
                wp = mat4_transform_point(wm, list(p))
                for k in range(3):
                    min_pt[k] = min(min_pt[k], wp[k])
                    max_pt[k] = max(max_pt[k], wp[k])

    cur_h = max(1e-4, max_pt[1] - min_pt[1])
    norm_scale = target_height / cur_h
    cx = (min_pt[0] + max_pt[0]) * 0.5
    cz = (min_pt[2] + max_pt[2]) * 0.5
    y_base = min_pt[1]

    def norm_point(wp: List[float]) -> List[float]:
        # Convert right-handed VRM/glTF -> NetEase left-handed (-Z forward, +Y up, -X right, +X left)
        return [
            -(wp[0] - cx) * norm_scale * facing_sign,
            (wp[1] - y_base) * norm_scale,
            (wp[2] - cz) * norm_scale * facing_sign,
        ]

    # Detect double-sided materials (glTF doubleSided, VRM0 MToon _CullMode==0, or cloth/hair/skirt keywords)
    mats_list = gltf.get("materials", [])
    vrm0_mats = gltf.get("extensions", {}).get("VRM", {}).get("materialProperties", [])
    ds_keywords = ("skirt", "hair", "dress", "ribbon", "sleeve", "cape", "cloth", "wing", "frill", "lace", "wear", "other")
    double_sided_mats = set()
    for mi, mat in enumerate(mats_list):
        mname_low = (mat.get("name") or "").lower()
        is_ds = bool(mat.get("doubleSided", False))
        if mi < len(vrm0_mats):
            fp = vrm0_mats[mi].get("floatProperties", {})
            if fp.get("_CullMode") == 0 or fp.get("_CullMode") == 0.0:
                is_ds = True
        if any(kw in mname_low for kw in ds_keywords):
            is_ds = True
        if is_ds:
            double_sided_mats.add(mi)

    # Build combined mesh vertices & triangles
    all_verts: List[dict] = []
    all_tris: List[List[int]] = []
    tri_ds: List[bool] = []
    used_bone_indices = set()
    ibm_world_mats: Dict[int, List[float]] = {}

    for nidx, mesh in mesh_instances:
        wm = world_mats[nidx]  # type: ignore
        inv_wm = mat4_invert_rigid_or_affine(wm)
        det3 = mat4_det3(wm)
        nd = nodes[nidx]
        skin_idx = nd.get("skin")
        joints = skins[skin_idx]["joints"] if skin_idx is not None and skin_idx < len(skins) else []
        if skin_idx is not None and skin_idx < len(skins) and "inverseBindMatrices" in skins[skin_idx]:
            ibm_acc = read_accessor(gltf, bin_chunk, skins[skin_idx]["inverseBindMatrices"])
            for ji, b_node in enumerate(joints):
                if ji < len(ibm_acc) and b_node not in ibm_world_mats:
                    ibm_m = [float(x) for x in ibm_acc[ji]]
                    ibm_world_mats[b_node] = mat4_mul(wm, mat4_invert_rigid_or_affine(ibm_m))

        for prim in mesh.get("primitives", []):
            attrs = prim.get("attributes", {})
            if "POSITION" not in attrs:
                continue
            prim_mode = prim.get("mode", 4)
            if prim_mode not in (4, 5, 6):
                continue
            positions = read_accessor(gltf, bin_chunk, attrs["POSITION"])
            if "indices" in prim:
                raw_idx = [int(x[0]) for x in read_accessor(gltf, bin_chunk, prim["indices"])]
            else:
                raw_idx = list(range(len(positions)))

            # Triangulate TRIANGLES (4), TRIANGLE_STRIP (5), TRIANGLE_FAN (6)
            prim_tris: List[Tuple[int, int, int]] = []
            if prim_mode == 4:
                for ti in range(0, len(raw_idx) - 2, 3):
                    prim_tris.append((raw_idx[ti], raw_idx[ti + 1], raw_idx[ti + 2]))
            elif prim_mode == 5:
                for ti in range(len(raw_idx) - 2):
                    a, b, c = raw_idx[ti], raw_idx[ti + 1], raw_idx[ti + 2]
                    if a == b or b == c or a == c:
                        continue
                    prim_tris.append((a, b, c) if (ti % 2 == 0) else (b, a, c))
            elif prim_mode == 6:
                for ti in range(1, len(raw_idx) - 1):
                    prim_tris.append((raw_idx[0], raw_idx[ti], raw_idx[ti + 1]))

            if "NORMAL" in attrs:
                normals = read_accessor(gltf, bin_chunk, attrs["NORMAL"])
            else:
                acc_n = [[0.0, 0.0, 0.0] for _ in positions]
                for ia, ib, ic in prim_tris:
                    if ia < len(positions) and ib < len(positions) and ic < len(positions):
                        pa, pb, pc = positions[ia], positions[ib], positions[ic]
                        e1 = [pb[k] - pa[k] for k in range(3)]
                        e2 = [pc[k] - pa[k] for k in range(3)]
                        fn = [
                            e1[1] * e2[2] - e1[2] * e2[1],
                            e1[2] * e2[0] - e1[0] * e2[2],
                            e1[0] * e2[1] - e1[1] * e2[0],
                        ]
                        for vi in (ia, ib, ic):
                            acc_n[vi][0] += fn[0]
                            acc_n[vi][1] += fn[1]
                            acc_n[vi][2] += fn[2]
                normals = []
                for v_n in acc_n:
                    nl = math.sqrt(v_n[0] * v_n[0] + v_n[1] * v_n[1] + v_n[2] * v_n[2])
                    normals.append((v_n[0] / nl, v_n[1] / nl, v_n[2] / nl) if nl > 1e-8 else (0.0, 1.0, 0.0))

            uvs = read_accessor(gltf, bin_chunk, attrs["TEXCOORD_0"]) if "TEXCOORD_0" in attrs else [(0.5, 0.5)] * len(positions)
            c0 = read_accessor(gltf, bin_chunk, attrs["COLOR_0"]) if "COLOR_0" in attrs else None
            j0 = read_accessor(gltf, bin_chunk, attrs["JOINTS_0"]) if "JOINTS_0" in attrs else None
            w0 = read_accessor(gltf, bin_chunk, attrs["WEIGHTS_0"]) if "WEIGHTS_0" in attrs else None

            mi = prim.get("material", -1)
            ux, uy, uw, uh = uv_rects.get(mi, (0.0, 0.0, 1.0, 1.0))
            vc_map = vcolor_uvs.get(mi)
            bcf_prim = mats_all[mi].get("pbrMetallicRoughness", {}).get("baseColorFactor", [1.0, 1.0, 1.0, 1.0]) if (0 <= mi < len(mats_all)) else [1.0, 1.0, 1.0, 1.0]

            def _wrap_uv_val(val: float) -> float:
                if -1e-3 <= val <= 1.0 + 1e-3:
                    return max(0.0, min(1.0, val))
                m = val % 1.0
                return 1.0 if (abs(m) < 1e-5 and val > 0.5) else m

            v_offset = len(all_verts)
            for vi in range(len(positions)):
                wp = mat4_transform_point(wm, list(positions[vi]))
                np_pt = norm_point(wp)
                wn = mat4_transform_normal(inv_wm, list(normals[vi]))
                wn = [-wn[0] * facing_sign, wn[1], wn[2] * facing_sign]

                if vc_map is not None and c0 is not None:
                    au, av = vc_map.get(_color0_to_rgba(c0[vi], bcf_prim), (ux + 0.5 * uw, uy + 0.5 * uh))
                else:
                    u0, v0 = uvs[vi][0], uvs[vi][1]
                    raw_u = _wrap_uv_val(u0)
                    raw_v = _wrap_uv_val(v0)
                    au = ux + raw_u * uw
                    av = uy + raw_v * uh

                weights_list: List[List[object]] = []
                if j0 is not None and w0 is not None and joints:
                    pairs = []
                    for j_i, w_val in zip(j0[vi], w0[vi]):
                        ji_int = int(j_i)
                        if w_val > 1e-4 and 0 <= ji_int < len(joints):
                            b_node = joints[ji_int]
                            pairs.append((b_node, float(w_val)))
                    if pairs:
                        tot = sum(w for _, w in pairs) or 1.0
                        for b_node, w_val in pairs:
                            used_bone_indices.add(b_node)
                            weights_list.append([node_names[b_node], w_val / tot])

                if not weights_list:
                    used_bone_indices.add(nidx)
                    weights_list = [[node_names[nidx], 1.0]]

                all_verts.append({
                    "pos": np_pt,
                    "normal": wn,
                    "uvcoord": [au, av],
                    "weight": weights_list,
                })

            prim_ds = (double_sided == "all") or (double_sided == "auto" and mi in double_sided_mats)
            for ia, ib, ic in prim_tris:
                # Flip front winding [a, b, c] -> [a, c, b] for X-reflected NetEase left-handed space when det3 >= 0
                if det3 < 0.0:
                    all_tris.append([v_offset + ia, v_offset + ib, v_offset + ic])
                else:
                    all_tris.append([v_offset + ia, v_offset + ic, v_offset + ib])
                tri_ds.append(prim_ds)

    if not all_verts or not all_tris:
        raise ValueError(
            "glTF/GLB/VRM 模型不包含任何有效顶点或网格图元 / "
            "Model contains 0 vertices or 0 mesh primitives."
        )

    # In auto mode, also mark any open-boundary triangles (edges shared by only 1 tri) as double-sided
    if double_sided == "auto" and all_tris:
        edge_counts: Dict[Tuple[Tuple[int, int, int], Tuple[int, int, int]], int] = {}
        def pos_key(vi: int) -> Tuple[int, int, int]:
            p = all_verts[vi]["pos"]
            return (int(round(p[0] * 1000)), int(round(p[1] * 1000)), int(round(p[2] * 1000)))
        tri_pkeys = [(pos_key(a), pos_key(b), pos_key(c)) for a, b, c in all_tris]
        for pa, pb, pc in tri_pkeys:
            for e0, e1 in ((pa, pb), (pb, pc), (pc, pa)):
                ek = (e0, e1) if e0 <= e1 else (e1, e0)
                edge_counts[ek] = edge_counts.get(ek, 0) + 1
        for ti, (pa, pb, pc) in enumerate(tri_pkeys):
            if not tri_ds[ti]:
                for e0, e1 in ((pa, pb), (pb, pc), (pc, pa)):
                    ek = (e0, e1) if e0 <= e1 else (e1, e0)
                    if edge_counts.get(ek, 0) == 1:
                        tri_ds[ti] = True
                        break

    # Decimate if above max_tris
    if max_tris > 0 and len(all_tris) > max_tris:
        front_budget = int(max_tris * 0.72) if any(tri_ds) else max_tris
        all_verts, all_tris, tri_ds = decimate_mesh_spatial(all_verts, all_tris, tri_ds, front_budget, target_height)

    # Compact unused vertices (VRoid primitives often share one giant POSITION accessor per material)
    if all_tris:
        used_vis = sorted({vi for t in all_tris for vi in t})
        if len(used_vis) < len(all_verts):
            v_remap = {old_i: new_i for new_i, old_i in enumerate(used_vis)}
            all_verts = [all_verts[old_i] for old_i in used_vis]
            all_tris = [[v_remap[t[0]], v_remap[t[1]], v_remap[t[2]]] for t in all_tris]

    humanoid_map = extract_humanoid_bones(gltf, node_names)
    is_unrigged = (len(skins) == 0 and len(humanoid_map) == 0)
    ordered_nodes: List[int] = []
    keep_nodes = set()

    if is_unrigged:
        # Auto-generate a clean 2-bone animated skeleton (root + body) for static/weird GLB models
        root_name = "root"
        skel_bones = [
            {
                "name": "root",
                "parent": "root",
                "initpos": [0.0, 0.0, 0.0],
                "initquaternion": [0.0, 0.0, 0.0, 1.0],
                "initscale": [1.0, 1.0, 1.0],
                "offmtx": mat4_to_offmtx(mat4_identity()),
            },
            {
                "name": "body",
                "parent": "root",
                "initpos": [0.0, target_height * 0.5, 0.0],
                "initquaternion": [0.0, 0.0, 0.0, 1.0],
                "initscale": [1.0, 1.0, 1.0],
                "offmtx": [
                    [1.0, 0.0, 0.0, 0.0],
                    [0.0, 1.0, 0.0, -target_height * 0.5],
                    [0.0, 0.0, 1.0, 0.0],
                ],
            },
        ]
        for v in all_verts:
            v["weight"] = [["body", 1.0]]
        base_transforms = {"body": ([0.0, target_height * 0.5, 0.0], [0.0, 0.0, 0.0, 1.0], [1.0, 1.0, 1.0])}
        bone_world_mats = {"root": mat4_identity(), "body": mat4_from_trs([0.0, target_height * 0.5, 0.0], [0.0, 0.0, 0.0, 1.0], [1.0, 1.0, 1.0])}
        bone_parents = {"root": "root", "body": "root"}
    else:
        core_humanoid_keys = {
            "hips", "spine", "chest", "neck", "head",
            "leftShoulder", "leftUpperArm", "leftLowerArm", "leftHand",
            "rightShoulder", "rightUpperArm", "rightLowerArm", "rightHand",
            "leftUpperLeg", "leftLowerLeg", "leftFoot",
            "rightUpperLeg", "rightLowerLeg", "rightFoot",
        }
        keep_nodes = {nidx for k, nidx in humanoid_map.items() if k in core_humanoid_keys}
        if not keep_nodes:
            keep_nodes = set(used_bone_indices)
        for bn in list(keep_nodes):
            cur = bn
            while cur != -1:
                keep_nodes.add(cur)
                cur = parent_of[cur]

        # Keep up to 6 secondary spring/sway bones (VRM0 secondaryAnimation, VRM1 VRMC_springBone, or keyword fallback) within <= 26 bones
        secondary_sway_bones: List[str] = []
        spring_roots: List[int] = []
        exts_sway = gltf.get("extensions", {})
        if "VRM" in exts_sway:
            for grp in exts_sway["VRM"].get("secondaryAnimation", {}).get("boneGroups", []):
                for bn in grp.get("bones", []):
                    if isinstance(bn, int) and bn not in spring_roots:
                        spring_roots.append(bn)
        elif "VRMC_springBone" in exts_sway:
            for spr in exts_sway["VRMC_springBone"].get("springs", []):
                jnts = spr.get("joints", [])
                if jnts and isinstance(jnts[0].get("node"), int):
                    bn = jnts[0]["node"]
                    if bn not in spring_roots:
                        spring_roots.append(bn)

        sway_kw = ("hair", "skirt", "cape", "ribbon", "coat", "tail", "bust", "ear", "twin", "ahoge", "wing")
        sway_excl = ("bang", "front", "forehead", "face", "eye", "brow", "jaw", "mouth", "cheek", "tongue", "teeth")
        room = 25 - len(keep_nodes)
        if room > 0:
            cands = spring_roots + sorted(used_bone_indices)
            for bidx in cands:
                if bidx in keep_nodes or bidx < 0 or bidx >= len(node_names):
                    continue
                p_idx = parent_of[bidx]
                if p_idx not in keep_nodes:
                    continue
                nm_low = node_names[bidx].lower()
                if any(ex in nm_low for ex in sway_excl):
                    continue
                if bidx in spring_roots or any(k in nm_low for k in sway_kw):
                    keep_nodes.add(bidx)
                    secondary_sway_bones.append(node_names[bidx])
                    if len(secondary_sway_bones) >= min(6, room):
                        break

        fallback_root_node = min(keep_nodes)
        bone_remap: Dict[str, str] = {}
        for idx, nm in enumerate(node_names):
            if idx in keep_nodes:
                bone_remap[nm] = nm
                continue
            # VRM1 constraint/twist/aim/sec bones may be parented to Shoulder/Hips instead of UpperArm/UpperLeg.
            # Match explicit side+limb tokens to kept humanoid bones before walking up parent_of.
            nm_low = nm.lower()
            matched_canon = None
            if any(tok in nm_low for tok in ("_aim_", "_roll_", "_sec_", "twist")):
                side = "left" if ("_l_" in nm_low or "left" in nm_low) else ("right" if ("_r_" in nm_low or "right" in nm_low) else None)
                if side:
                    for limb in ("UpperArm", "LowerArm", "UpperLeg", "LowerLeg", "Hand", "Foot"):
                        if limb.lower() in nm_low:
                            cand = side + limb
                            if cand in humanoid_map and humanoid_map[cand] in keep_nodes:
                                matched_canon = node_names[humanoid_map[cand]]
                            break
                    if matched_canon is None and "_aim_" in nm_low and "shoulder" in nm_low:
                        cand = side + "UpperArm"
                        if cand in humanoid_map and humanoid_map[cand] in keep_nodes:
                            matched_canon = node_names[humanoid_map[cand]]
            if matched_canon is not None:
                bone_remap[nm] = matched_canon
                continue
            cur = idx
            while cur != -1 and cur not in keep_nodes:
                cur = parent_of[cur]
            bone_remap[nm] = node_names[cur] if cur != -1 else node_names[fallback_root_node]

        for v in all_verts:
            merged_w: Dict[str, float] = {}
            for bname, wval in v["weight"]:
                kb = bone_remap.get(bname, node_names[fallback_root_node])
                merged_w[kb] = merged_w.get(kb, 0.0) + float(wval)
            sorted_w = sorted(merged_w.items(), key=lambda x: -x[1])[:4]
            tot_top = sum(w for _, w in sorted_w) or 1.0
            v["weight"] = [[kb, w / tot_top] for kb, w in sorted_w]

        children_of: Dict[int, List[int]] = {}
        root_nodes: List[int] = []
        for nidx in sorted(keep_nodes):
            p = parent_of[nidx]
            if p == -1 or p not in keep_nodes:
                root_nodes.append(nidx)
            else:
                children_of.setdefault(p, []).append(nidx)

        ordered_nodes: List[int] = []
        stack = list(reversed(root_nodes))
        while stack:
            cur = stack.pop()
            ordered_nodes.append(cur)
            for ch in reversed(children_of.get(cur, [])):
                stack.append(ch)

        root_name = "root"
        if root_name in used_names or root_name.lower() in used_names_lower:
            root_name = "jm3d_root"

        skel_bones = [
            {
                "name": root_name,
                "parent": root_name,
                "initpos": [0.0, 0.0, 0.0],
                "initquaternion": [0.0, 0.0, 0.0, 1.0],
                "initscale": [1.0, 1.0, 1.0],
                "offmtx": mat4_to_offmtx(mat4_identity()),
            }
        ]
        base_transforms = {}
        bone_world_mats = {root_name: mat4_identity()}
        bone_parents = {root_name: root_name}

        for nidx in ordered_nodes:
            bname = node_names[nidx]
            p = parent_of[nidx]
            pname = node_names[p] if (p != -1 and p in keep_nodes) else root_name
            bone_parents[bname] = pname

            # Derive local (t_out, q_out, [1,1,1]) directly from normalized world position & rotation
            # so any Armature parent scale (e.g. Mixamo 0.01) or rotation is 100% absorbed cleanly!
            wm_raw = ibm_world_mats.get(nidx, world_mats[nidx])  # type: ignore
            pw_norm = norm_point([wm_raw[12], wm_raw[13], wm_raw[14]])
            qw_raw = mat4_to_quat(wm_raw)
            qw_180 = quat_mul([0.0, 1.0, 0.0, 0.0], qw_raw) if do_flip else qw_raw
            # X-reflection similarity transform S_x * R * S_x: [qx, -qy, -qz, qw]
            qw_norm = [qw_180[0], -qw_180[1], -qw_180[2], qw_180[3]]

            pmat = bone_world_mats[pname]
            pp_norm = [pmat[12], pmat[13], pmat[14]]
            pq_norm = mat4_to_quat(pmat)
            pq_inv = quat_conj(pq_norm)

            diff = [pw_norm[0] - pp_norm[0], pw_norm[1] - pp_norm[1], pw_norm[2] - pp_norm[2]]
            # Rotate diff by pq_inv: v' = q_inv * (0, diff) * q
            q_diff = quat_mul(quat_mul(pq_inv, [diff[0], diff[1], diff[2], 0.0]), pq_norm)
            t_out = [q_diff[0], q_diff[1], q_diff[2]]
            q_out = quat_mul(pq_inv, qw_norm)
            s_out = [1.0, 1.0, 1.0]

            lm = mat4_from_trs(t_out, q_out, s_out)
            wm_bind = mat4_mul(pmat, lm)
            bone_world_mats[bname] = wm_bind
            inv_bind = mat4_invert_rigid_or_affine(wm_bind)

            prod = mat4_mul(wm_bind, inv_bind)
            max_err = max(abs(prod[c * 4 + r] - (1.0 if r == c else 0.0)) for r in range(4) for c in range(4))
            if max_err > 1e-4:
                raise ValueError(f"Bone {bname} offmtx invariant failed: err={max_err}")

            skel_bones.append({
                "name": bname,
                "parent": pname,
                "initpos": t_out,
                "initquaternion": q_out,
                "initscale": s_out,
                "offmtx": mat4_to_offmtx(inv_bind),
            })
            base_transforms[bname] = (t_out, q_out, s_out)

    # Smooth front-facing head normals (nz < 0 outward) to prevent forehead/face shadow patches
    if not is_unrigged and "head" in humanoid_map:
        head_bn_norm = node_names[humanoid_map["head"]]
        head_verts = [v for v in all_verts if any(w[0] == head_bn_norm and w[1] >= 0.4 for w in v.get("weight", []))]
        if head_verts:
            hz = sum(v["pos"][2] for v in head_verts) / len(head_verts)
            for v in head_verts:
                if v["pos"][2] <= hz + 0.35:
                    nx, ny, nz = v["normal"]
                    if nz > -0.15:
                        nx = nx * 0.45
                        ny = ny * 0.45 + 0.08
                        nz = min(nz, -0.15) * 0.35 - 0.85
                        nl = math.sqrt(nx * nx + ny * ny + nz * nz) or 1.0
                        v["normal"] = [nx / nl, ny / nl, nz / nl]

    # Bounding box in normalized coords
    bb_min = [min(v["pos"][k] for v in all_verts) for k in range(3)] if all_verts else [-5.0, 0.0, -5.0]
    bb_max = [max(v["pos"][k] for v in all_verts) for k in range(3)] if all_verts else [5.0, 31.0, 5.0]

    # Animations & Portrait (render portrait from front-facing mesh before appending backfaces)
    is_non_humanoid = is_unrigged or (len(humanoid_map) == 0)
    sway_list = secondary_sway_bones if not is_non_humanoid else []
    anims = build_humanoid_animations(
        humanoid_map, node_names, base_transforms, bone_world_mats, bone_parents,
        is_unrigged=is_non_humanoid, secondary_sway_bones=sway_list,
    )
    embedded_clips: List[str] = []
    if import_embedded_anims and ordered_nodes and gltf.get("animations"):
        emb_anims = extract_embedded_gltf_animations(
            gltf, bin_chunk, nodes, node_names, parent_of, local_trs,
            ordered_nodes, keep_nodes, root_name, norm_point, do_flip, anim_map=clip_name_map,
        )
        for ename, edata in emb_anims.items():
            embedded_clips.append(ename)
            existing_tracks = anims.get(ename, {}).get("animation", {}).get("tracks", [])
            if prefer_embedded or ename not in anims or not existing_tracks:
                anims[ename] = edata
    posed_verts = apply_idle_pose_to_vertices(all_verts, skel_bones, anims.get("idle"))
    thumb_path = os.path.join(out_rp_dir, "textures", "thumbnails", f"thumb_{model_name}.png")
    render_portrait_thumbnail(posed_verts, all_tris, atlas_img, thumb_path, size=(128, 160))

    tex_models_dir = os.path.join(out_rp_dir, "textures", "models")
    os.makedirs(tex_models_dir, exist_ok=True)
    expressions_map: Dict[str, str] = {}
    if not is_unrigged and "head" in humanoid_map:
        head_bn = node_names[humanoid_map["head"]]
        expressions_map = bake_expression_textures(
            atlas_img, tex_models_dir, model_name, mats_all, uv_rects, all_verts, head_bn
        )

    # Emit reversed-winding backfaces [c, b, a] with inverted outward normals for double-sided triangles
    backface_tris = 0
    if double_sided != "off" and any(tri_ds):
        back_vert_cache: Dict[int, int] = {}
        orig_len = len(all_tris)
        for ti in range(orig_len):
            if not tri_ds[ti]:
                continue
            a, b, c = all_tris[ti]
            b_idx = []
            for vi in (c, b, a):
                bvi = back_vert_cache.get(vi)
                if bvi is None:
                    ov = all_verts[vi]
                    nv = dict(ov)
                    on = ov["normal"]
                    nv["normal"] = [-on[0], -on[1], -on[2]]
                    bvi = len(all_verts)
                    all_verts.append(nv)
                    back_vert_cache[vi] = bvi
                b_idx.append(bvi)
            all_tris.append(b_idx)
            backface_tris += 1

    # Write output files
    models_dir = os.path.join(out_rp_dir, "models")
    os.makedirs(os.path.join(models_dir, "skeleton"), exist_ok=True)
    os.makedirs(os.path.join(models_dir, "mesh"), exist_ok=True)
    os.makedirs(os.path.join(models_dir, "animation"), exist_ok=True)
    os.makedirs(os.path.join(out_rp_dir, "textures", "models"), exist_ok=True)

    atlas_path = os.path.join(out_rp_dir, "textures", "models", f"{model_name}.png")
    atlas_img.save(atlas_path, "PNG")

    skel_rel = f"skeleton/{model_name}_skeleton.json"
    mesh_rel = f"mesh/{model_name}_mesh.json"
    with open(os.path.join(models_dir, skel_rel), "w", encoding="utf-8") as f:
        json.dump({"skeleton": skel_bones, "boundingbox": [bb_min, bb_max]}, f)
    with open(os.path.join(models_dir, mesh_rel), "w", encoding="utf-8") as f:
        json.dump({"mesh": [{"material": model_name, "indices": all_tris, "vertices": all_verts}]}, f)

    anim_map = {}
    for aname, adata in anims.items():
        arel = f"animation/{model_name}_{aname}.json"
        anim_map[aname] = arel
        with open(os.path.join(models_dir, arel), "w", encoding="utf-8") as f:
            json.dump(adata, f)

    # Arm model subset: forearm + hand ONLY (rightLowerArm + rightHand; fallback rightUpperArm)
    # Aligned via exact 3x3 forearm basis onto NetEase official 1st-person arm volume
    arm_model_name, arm_anim_map = ("", {})
    arm_res = build_aligned_arm_model(
        all_verts, all_tris, humanoid_map, node_names, bone_world_mats, model_name, models_dir
    )
    if isinstance(arm_res, tuple):
        arm_model_name, arm_anim_map = arm_res
    elif arm_res:
        arm_model_name = arm_res

    # Update or create models/netease_models.json
    is_vrm_anime = ("VRM" in gltf.get("extensions", {})) or ("VRMC_vrm" in gltf.get("extensions", {}))
    default_mat = "jm3dskin_skeleton_emissive" if is_vrm_anime else "jm3dskin_skeleton_alpha_nocull"
    nm_path = os.path.join(models_dir, "netease_models.json")
    nm_data = {}
    if os.path.isfile(nm_path):
        with open(nm_path, "r", encoding="utf-8") as f:
            nm_data = json.load(f)
    nm_data[model_name] = {
        "skeleton": skel_rel,
        "mesh": mesh_rel,
        "animation": anim_map,
        "texture": {"tex0": model_name},
        "material": default_mat,
    }
    if arm_model_name:
        nm_data[model_name]["arm_model"] = arm_model_name
        nm_data[arm_model_name] = {
            "skeleton": f"skeleton/{arm_model_name}_skeleton.json",
            "mesh": f"mesh/{arm_model_name}_mesh.json",
            "animation": arm_anim_map,
            "texture": {"tex0": model_name},
            "material": default_mat,
        }
    with open(nm_path, "w", encoding="utf-8") as f:
        json.dump(nm_data, f, ensure_ascii=False, indent=4)

    bone_aliases = {}
    alias_pairs = {
        "root": "hips",
        "waist": "hips",
        "body": "spine",
        "head": "head",
        "leftArm": "leftUpperArm",
        "rightArm": "rightUpperArm",
        "leftLeg": "leftUpperLeg",
        "rightLeg": "rightUpperLeg",
        "leftItem": "leftHand",
        "rightItem": "rightHand",
    }
    for k_canon, vrm_canon in alias_pairs.items():
        if vrm_canon in humanoid_map:
            bone_aliases[k_canon] = node_names[humanoid_map[vrm_canon]]

    return {
        "model_name": model_name,
        "vertices": len(all_verts),
        "triangles": len(all_tris),
        "backface_triangles": backface_tris,
        "bones": len(skel_bones),
        "animations": list(anim_map.keys()),
        "embedded_clips": embedded_clips,
        "arm_model": arm_model_name,
        "bone_aliases": bone_aliases,
        "expressions": expressions_map,
    }


def compute_dual_hash_slots(pack_id: str) -> Tuple[str, str]:
    pid = pack_id.encode("utf-8")
    h1, h2 = 0x811C9DC5, 0x9E3779B9
    for b in pid:
        h1 = ((h1 ^ b) * 0x01000193) & 0xFFFFFFFF
        h2 = ((h2 ^ b) * 0x85EBCA6B) & 0xFFFFFFFF
    h2 = (h2 ^ (h2 >> 13)) & 0xFFFFFFFF
    return ("%04d" % (h1 & 1023), "%04d" % (h2 & 1023))


def scaffold_pack_metadata(
    out_rp_dir: str,
    pack_id: str,
    pack_name: str,
    author: str,
    category: str,
    conv_res: dict,
    preview_anim: str = "",
    preview_bg: str = "",
    card_bg: str = "",
    card_cover: str = "",
    cover_anim: str = "idle",
    cover_time: float = 0.0,
) -> None:
    """Generate/update manifest.json, dual-hash texts/*.lang, 256x320 portrait, pack_icon.png, and pack config."""
    model_name = conv_res["model_name"]
    arm_model = conv_res.get("arm_model", "")
    anim_keys = conv_res.get("animations", [])
    bone_aliases = conv_res.get("bone_aliases", {})

    # 1. manifest.json (fresh UUIDv4s if missing)
    mf_path = os.path.join(out_rp_dir, "manifest.json")
    if not os.path.isfile(mf_path):
        mf = {
            "format_version": 2,
            "header": {
                "name": pack_name,
                "description": f"{pack_name} - JM3DSkin Pure Resource Pack",
                "uuid": str(uuid.uuid4()),
                "version": [1, 0, 0],
                "min_engine_version": [1, 18, 0],
            },
            "modules": [
                {
                    "description": f"{pack_name} Resources",
                    "type": "resources",
                    "uuid": str(uuid.uuid4()),
                    "version": [1, 0, 0],
                }
            ],
        }
        with open(mf_path, "w", encoding="utf-8") as f:
            json.dump(mf, f, ensure_ascii=False, indent=4)

    # 2. texts/zh_CN.lang & texts/en_US.lang (dual-hash registration)
    h1, h2 = compute_dual_hash_slots(pack_id)
    texts_dir = os.path.join(out_rp_dir, "texts")
    os.makedirs(texts_dir, exist_ok=True)
    for lang_fn in ("zh_CN.lang", "en_US.lang"):
        lp = os.path.join(texts_dir, lang_fn)
        lines = []
        if os.path.isfile(lp):
            with open(lp, "r", encoding="utf-8") as f:
                lines = [ln.rstrip("\r\n") for ln in f.readlines() if ln.strip()]
        kv_add = {
            f"jm3dskin.h1.{h1}": pack_id,
            f"jm3dskin.h2.{h2}": pack_id,
        }
        existing_keys = {ln.split("=", 1)[0].strip() for ln in lines if "=" in ln}
        for k, v in kv_add.items():
            if k not in existing_keys:
                lines.append(f"{k}={v}")
        with open(lp, "w", encoding="utf-8") as f:
            f.write("\n".join(lines) + "\n")

    # 3. 256x320 A-pose portrait & pack_icon.png
    thumb_rel = f"textures/{pack_id}/thumb_{model_name}"
    thumb_png = os.path.join(out_rp_dir, f"{thumb_rel}.png")
    pack_icon_rel = f"textures/{pack_id}/pack_icon"
    pack_icon_png = os.path.join(out_rp_dir, f"{pack_icon_rel}.png")
    mesh_path = os.path.join(out_rp_dir, "models", "mesh", f"{model_name}_mesh.json")
    skel_path = os.path.join(out_rp_dir, "models", "skeleton", f"{model_name}_skeleton.json")
    cover_clip = (cover_anim or "idle").strip() or "idle"
    cover_anim_path = os.path.join(out_rp_dir, "models", "animation", f"{model_name}_{cover_clip}.json")
    if not os.path.isfile(cover_anim_path):
        cover_anim_path = os.path.join(out_rp_dir, "models", "animation", f"{model_name}_idle.json")
    tex_path = os.path.join(out_rp_dir, "textures", "models", f"{model_name}.png")
    if os.path.isfile(mesh_path) and os.path.isfile(skel_path) and os.path.isfile(tex_path):
        with open(mesh_path, "r", encoding="utf-8") as f:
            mdata = json.load(f)["mesh"][0]
        with open(skel_path, "r", encoding="utf-8") as f:
            sdata = json.load(f)["skeleton"]
        idle_anim = None
        if os.path.isfile(cover_anim_path):
            with open(cover_anim_path, "r", encoding="utf-8") as f:
                idle_anim = json.load(f)
        atlas_img = Image.open(tex_path).convert("RGBA")
        posed = apply_idle_pose_to_vertices(mdata["vertices"], sdata, idle_anim, anim_time=float(cover_time or 0.0))
        os.makedirs(os.path.dirname(thumb_png), exist_ok=True)
        render_portrait_thumbnail(posed, mdata["indices"], atlas_img, thumb_png, size=(256, 320))
        pimg = Image.open(thumb_png).convert("RGBA")
        sq = Image.new("RGBA", (256, 256), (0, 0, 0, 0))
        sq.paste(pimg.crop((0, 0, 256, 256)), (0, 0))
        icon_resized = sq.resize((128, 128), getattr(Image, "Resampling", Image).LANCZOS)
        if not os.path.isfile(pack_icon_png):
            icon_resized.save(pack_icon_png, "PNG")
        root_icon_path = os.path.join(out_rp_dir, "pack_icon.png")
        if not os.path.isfile(root_icon_path):
            icon_resized.save(root_icon_path, "PNG")

    # Clean up temporary textures/thumbnails/ directory
    import shutil
    shutil.rmtree(os.path.join(out_rp_dir, "textures", "thumbnails"), ignore_errors=True)

    # 4. modconfigs/jm3dskin_packs/<pack_id>.json
    cfg_dir = os.path.join(out_rp_dir, "modconfigs", "jm3dskin_packs")
    os.makedirs(cfg_dir, exist_ok=True)
    cfg_path = os.path.join(cfg_dir, f"{pack_id}.json")
    cfg = {
        "schema_version": 1,
        "pack_id": pack_id,
        "name": pack_name,
        "author": author,
        "version": "1.0.0",
        "description": f"{pack_name} - JM3DSkin 3D Skin Pack",
        "category": category,
        "icon": pack_icon_rel,
        "skins": [],
        "accessories": [],
        "emotes": [
            {"emote_id": "wave", "name": "挥手", "engine": "skeleton", "skeleton_anim": "wave", "duration": 1.2, "loop": True},
            {"emote_id": "dance", "name": "舞蹈", "engine": "skeleton", "skeleton_anim": "dance", "duration": 1.0, "loop": True},
            {"emote_id": "sit", "name": "坐姿", "engine": "skeleton", "skeleton_anim": "sit", "duration": 1.0, "loop": True},
            {"emote_id": "salute", "name": "敬礼", "engine": "skeleton", "skeleton_anim": "salute", "duration": 1.0, "loop": True},
        ],
    }
    if os.path.isfile(cfg_path):
        with open(cfg_path, "r", encoding="utf-8") as f:
            cfg = json.load(f)

    anim_map_out = {k: k for k in anim_keys}
    _alias_defaults = {
        "in_water": "swim_idle",
        "attack_tool": "attack",
        "hold_tool": "hold_pickaxe",
        "attack_pickaxe": "mine_pickaxe",
        "attack_shovel": "dig_shovel",
        "attack_hoe": "till_hoe",
        "throw_snowball": "throw_item",
        "throw_ender_pearl": "throw_item",
        "throw_potion": "throw_item",
        "throw_egg": "throw_item",
        "throw_wind_charge": "throw_item",
        "hold_map_offhand": "offhand_map",
        "offhand_bow": "hold_bow",
        "offhand_crossbow": "hold_crossbow",
        "inventory_open": "idle",
        "chat_open": "idle",
        "gun_reload": "gun_aim",
        "katana_sheath": "hold_sword",
        "parkour_roll": "jump",
        "magic_cast": "use_item",
        "dance_sync": "dance",
        "sway_wind": "idle",
        "sway_run": "run",
        "sway_fall": "fall",
        "sway_turn_l": "idle",
        "sway_turn_r": "idle",
    }
    for _ak, _av in _alias_defaults.items():
        if _ak not in anim_map_out and _av in anim_map_out:
            anim_map_out[_ak] = anim_map_out[_av]

    skin_entry = {
        "skin_id": model_name,
        "name": model_name.replace("_", " ").title(),
        "engine": "skeleton",
        "category": category,
        "icon": thumb_rel,
        "preview_texture": thumb_rel,
        "scale": 1.0,
        "model_name": model_name,
        "animations": anim_map_out,
        "bone_aliases": bone_aliases,
        "tuning_defaults": {"scale": 1.0, "y_offset": 0.0},
    }
    if arm_model:
        skin_entry["first_person_arm"] = {"enabled": True, "arm_model": arm_model}
    if conv_res.get("expressions"):
        skin_entry["expressions"] = conv_res["expressions"]
    hand_bindings = {}
    if bone_aliases.get("rightItem"):
        hand_bindings["right"] = {"bone": "rightItem", "offset": [0.0, -0.06, -0.04], "rot": [-75.0, 0.0, 0.0], "scale": [0.85, 0.85, 0.85]}
    if bone_aliases.get("leftItem"):
        hand_bindings["left"] = {"bone": "leftItem", "offset": [0.0, -0.06, -0.04], "rot": [-75.0, 0.0, 0.0], "scale": [0.85, 0.85, 0.85]}
    if hand_bindings:
        skin_entry["hand_bindings"] = hand_bindings
        skin_entry["item_bindings"] = {
            "default": hand_bindings,
            "sword": {"right": {"bone": "rightItem", "offset": [0.0, -0.08, -0.06], "rot": [-55.0, 0.0, 12.0], "scale": [0.95, 0.95, 0.95]}},
            "tool": {"right": {"bone": "rightItem", "offset": [0.0, -0.08, -0.05], "rot": [-60.0, 0.0, 10.0], "scale": [0.9, 0.9, 0.9]}},
            "food": {"right": {"bone": "rightItem", "offset": [0.0, -0.05, -0.05], "rot": [-25.0, 15.0, 0.0], "scale": [0.65, 0.65, 0.65]}},
        }
    if bone_aliases.get("head"):
        skin_entry["fp_hide_bones"] = ["head"]
    if preview_anim:
        skin_entry["preview_anim"] = preview_anim
    if card_bg:
        skin_entry["card_bg"] = card_bg
    if card_cover:
        skin_entry["card_cover"] = card_cover

    skins = [s for s in cfg.get("skins", []) if s.get("skin_id") != model_name]
    skins.append(skin_entry)
    cfg["skins"] = skins

    std_clips = {
        "idle", "walk", "run", "sneak_walk", "jump", "sneak", "swim", "attack",
        "wave", "dance", "sit", "salute", "use_item", "bow_charge", "shield_block",
        "climb", "elytra_glide", "hurt", "carry_hold", "carried", "gun_aim", "katana_slash", "hold_sword", "hold_bow",
        "sprint", "fall", "sneak_idle", "swim_idle", "fly_idle", "fly_move", "climb_idle",
        "hold_shield", "hold_trident", "trident_charge", "trident_throw", "hold_spear", "attack_spear",
        "attack_sword", "jump_attack_sword", "hold_mace", "mace_smash", "hold_pickaxe", "mine_pickaxe",
        "hold_axe", "attack_axe", "jump_attack_axe", "hold_shovel", "dig_shovel", "hold_hoe", "till_hoe",
        "bow_release", "hold_crossbow", "crossbow_charge", "crossbow_shoot", "hold_fishing_rod",
        "fishing_cast", "fishing", "hold_spyglass", "use_spyglass", "throw_item", "use_eat", "use_drink",
        "hold_map", "hold_map_both_hands", "hold_brush", "use_brush", "place_block", "hold_lead",
        "leashed", "hold_compass", "hold_clock", "hold_goat_horn", "use_goat_horn",
        "offhand_hold", "offhand_shield", "offhand_torch", "death",
    }
    existing_emotes = {e.get("emote_id") for e in cfg.get("emotes", []) if isinstance(e, dict)}
    for clip_id in conv_res.get("embedded_clips", []):
        if clip_id not in std_clips and clip_id not in existing_emotes:
            cfg.setdefault("emotes", []).append({
                "emote_id": clip_id,
                "name": clip_id.replace("_", " ").title(),
                "engine": "skeleton",
                "skeleton_anim": clip_id,
                "duration": 1.5,
                "loop": True,
            })
            existing_emotes.add(clip_id)

    with open(cfg_path, "w", encoding="utf-8") as f:
        json.dump(cfg, f, ensure_ascii=False, indent=4)


def main() -> int:
    parser = argparse.ArgumentParser(description="Convert VRM/GLB to JM3DSkin NetEase skeletal pack")
    parser.add_argument("--input", required=True, help="Path to .vrm or .glb file")
    parser.add_argument("--out", required=True, help="Target resource pack directory")
    parser.add_argument("--name", required=True, help="Lowercase ASCII model_name")
    parser.add_argument("--max-tris", type=int, default=9000, help="Max triangles (0 = 100%% lossless, default 9000)")
    parser.add_argument("--atlas-size", type=int, default=2048, help="Texture atlas size in pixels (default 2048)")
    parser.add_argument("--flip-facing", action="store_true", help="Force 180-deg Y facing flip")
    parser.add_argument("--no-flip-facing", action="store_true", help="Disable auto 180-deg Y facing flip")
    parser.add_argument("--double-sided", choices=("auto", "all", "off"), default="off", help="Double-sided backface generation (default off, since DisableCulling material handles culling)")
    parser.add_argument("--pack-id", default="", help="Optional pack_id to scaffold full upload-ready RP pack")
    parser.add_argument("--pack-name", default="", help="Display name for generated pack (defaults to pack_id)")
    parser.add_argument("--author", default="JM3DSkinCreator", help="Author name for generated pack")
    parser.add_argument("--category", default="anime", help="Default skin category (default anime)")
    parser.add_argument("--preview-anim", default="", help="Optional wardrobe preview animation clip")
    parser.add_argument("--preview-bg", default="", help="Deprecated (ignored in V11.0 pure stage)")
    parser.add_argument("--card-bg", default="", help="Optional wardrobe skin card background texture path")
    parser.add_argument("--card-cover", default="", help="Optional custom wardrobe card cover texture path")
    parser.add_argument("--cover-anim", default="idle", help="Animation clip used when rendering cover portrait")
    parser.add_argument("--cover-time", type=float, default=0.0, help="Timestamp (sec) for cover portrait render")
    parser.add_argument("--vpd", default="", help="Optional .vpd static pose file to import as vpd_pose clip")
    parser.add_argument("--extra-anim", action="append", default=[], help="Optional extra clip=path.{glb,vmd} (repeatable)")
    parser.add_argument("--import-embedded-anims", action="store_true", default=True, help="Extract embedded glTF/GLB animations (default on)")
    parser.add_argument("--no-embedded-anims", action="store_true", help="Disable extracting embedded glTF/GLB animations")
    parser.add_argument("--prefer-embedded", action="store_true", help="Prefer embedded glTF/GLB clips over procedural defaults when names collide")
    parser.add_argument("--anim-map", action="append", default=[], help="Rename embedded clip src=dst (repeatable)")
    args = parser.parse_args()

    anim_map_dict: Dict[str, str] = {}
    for item in args.anim_map:
        if "=" in item:
            sk, dv = item.split("=", 1)
            anim_map_dict[sk.strip()] = dv.strip()

    flip_arg = True if args.flip_facing else (False if args.no_flip_facing else None)
    res = convert_vrm_or_glb(
        args.input, args.out, args.name.lower(),
        max_tris=args.max_tris, atlas_size=args.atlas_size, flip_facing=flip_arg,
        double_sided=args.double_sided,
        import_embedded_anims=(not args.no_embedded_anims),
        prefer_embedded=args.prefer_embedded,
        clip_name_map=anim_map_dict,
    )
    model_name = args.name.lower()
    if args.vpd and os.path.isfile(args.vpd):
        try:
            from pmx_vmd_to_jm3dskin import parse_vpd, resolve_mmd_canon
            vpd_poses = parse_vpd(args.vpd)
            skel_p = os.path.join(args.out, "models", "skeleton", f"{model_name}_skeleton.json")
            nm_p = os.path.join(args.out, "models", "netease_models.json")
            if os.path.isfile(skel_p) and os.path.isfile(nm_p):
                with open(skel_p, "r", encoding="utf-8") as f:
                    skel_list = json.load(f).get("skeleton", [])
                skel_by_name = {b["name"]: b for b in skel_list}
                aliases = res.get("bone_aliases", {})
                canon_to_bone = {
                    "hips": aliases.get("root") or aliases.get("waist", ""),
                    "spine": aliases.get("body", ""),
                    "head": aliases.get("head", ""),
                    "leftUpperArm": aliases.get("leftArm", ""),
                    "rightUpperArm": aliases.get("rightArm", ""),
                    "leftUpperLeg": aliases.get("leftLeg", ""),
                    "rightUpperLeg": aliases.get("rightLeg", ""),
                    "leftHand": aliases.get("leftItem", ""),
                    "rightHand": aliases.get("rightItem", ""),
                }
                vpd_tracks = []
                for mmd_bn, (dp, dq) in vpd_poses.items():
                    canon = resolve_mmd_canon(mmd_bn)
                    target_bn = canon_to_bone.get(canon or "", "")
                    if not target_bn or target_bn not in skel_by_name:
                        continue
                    b_info = skel_by_name[target_bn]
                    bpos = b_info.get("initpos", [0.0, 0.0, 0.0])
                    bquat = b_info.get("initquaternion", [0.0, 0.0, 0.0, 1.0])
                    bscale = b_info.get("initscale", [1.0, 1.0, 1.0])
                    ql = math.sqrt(sum(c * c for c in dq)) or 1.0
                    dq_n = [c / ql for c in dq]
                    kf = {
                        "pos": [bpos[0] + dp[0], bpos[1] + dp[1], bpos[2] + dp[2]],
                        "quaternion": quat_mul(dq_n, bquat),
                        "scale": list(bscale),
                    }
                    vpd_tracks.append({
                        "bone": target_bn, "chanelMask": 3, "keyFramesSize": 2,
                        "keyframes": [dict(kf, time=0.0), dict(kf, time=1.0)],
                    })
                if vpd_tracks:
                    vpd_rel = f"animation/{model_name}_vpd_pose.json"
                    with open(os.path.join(args.out, "models", vpd_rel), "w", encoding="utf-8") as f:
                        json.dump(make_anim_json("vpd_pose", 1.0, vpd_tracks), f)
                    with open(nm_p, "r", encoding="utf-8") as f:
                        nm_data = json.load(f)
                    if model_name in nm_data:
                        nm_data[model_name].setdefault("animation", {})["vpd_pose"] = vpd_rel
                        with open(nm_p, "w", encoding="utf-8") as f:
                            json.dump(nm_data, f, ensure_ascii=False, indent=4)
                    res.setdefault("animations", [])
                    if "vpd_pose" not in res["animations"]:
                        res["animations"].append("vpd_pose")
        except Exception as exc:
            sys.stderr.write(f"[WARN] Failed to apply --vpd {args.vpd}: {exc}\n")

    for extra_item in args.extra_anim:
        if "=" not in extra_item:
            continue
        clip_raw, anim_path = extra_item.split("=", 1)
        clip_name = re.sub(r"[^a-z0-9_]+", "_", clip_raw.strip().lower()).strip("_")
        anim_path = anim_path.strip()
        if not clip_name or not os.path.isfile(anim_path):
            continue
        try:
            ext_a = os.path.splitext(anim_path)[1].lower()
            skel_p = os.path.join(args.out, "models", "skeleton", f"{model_name}_skeleton.json")
            nm_p = os.path.join(args.out, "models", "netease_models.json")
            if not (os.path.isfile(skel_p) and os.path.isfile(nm_p)):
                continue
            with open(skel_p, "r", encoding="utf-8") as f:
                skel_list = json.load(f).get("skeleton", [])
            skel_by_name = {b["name"]: b for b in skel_list}
            extra_anim_json = None
            if ext_a == ".vmd":
                from pmx_vmd_to_jm3dskin import parse_vmd, resolve_mmd_canon
                vmd_tracks = parse_vmd(anim_path)
                max_t = max((frames[-1][0] for frames in vmd_tracks.values() if frames), default=1.0)
                max_t = max(0.2, max_t)
                aliases = res.get("bone_aliases", {})
                canon_to_bone = {
                    "hips": aliases.get("root") or aliases.get("waist", ""),
                    "spine": aliases.get("body", ""),
                    "head": aliases.get("head", ""),
                    "leftUpperArm": aliases.get("leftArm", ""),
                    "rightUpperArm": aliases.get("rightArm", ""),
                    "leftUpperLeg": aliases.get("leftLeg", ""),
                    "rightUpperLeg": aliases.get("rightLeg", ""),
                    "leftHand": aliases.get("leftItem", ""),
                    "rightHand": aliases.get("rightItem", ""),
                }
                ne_tracks = []
                for mmd_bn, frames in vmd_tracks.items():
                    canon = resolve_mmd_canon(mmd_bn)
                    target_bn = canon_to_bone.get(canon or "", "")
                    if not target_bn or target_bn not in skel_by_name or not frames:
                        continue
                    b_info = skel_by_name[target_bn]
                    bpos = b_info.get("initpos", [0.0, 0.0, 0.0])
                    bquat = b_info.get("initquaternion", [0.0, 0.0, 0.0, 1.0])
                    bscale = b_info.get("initscale", [1.0, 1.0, 1.0])
                    kfs = []
                    prev_q = None
                    for t_sec, dp, dq in frames:
                        ql = math.sqrt(sum(c * c for c in dq)) or 1.0
                        dq_n = [c / ql for c in dq]
                        q_ne = quat_mul(dq_n, bquat)
                        if prev_q is not None and sum(a * b for a, b in zip(prev_q, q_ne)) < 0.0:
                            q_ne = [-c for c in q_ne]
                        prev_q = q_ne
                        kfs.append({
                            "time": float(t_sec),
                            "pos": [bpos[0] + dp[0], bpos[1] + dp[1], bpos[2] + dp[2]],
                            "quaternion": q_ne,
                            "scale": list(bscale),
                        })
                    ne_tracks.append({"bone": target_bn, "chanelMask": 3, "keyFramesSize": len(kfs), "keyframes": kfs})
                if ne_tracks:
                    extra_anim_json = make_anim_json(clip_name, max_t, ne_tracks)
            elif ext_a in (".glb", ".gltf"):
                egltf, ebin, _ = parse_gltf_or_glb(anim_path)
                enodes = egltf.get("nodes", [])
                enode_names = [nd.get("name") or f"node_{i}" for i, nd in enumerate(enodes)]
                eparent_of = [-1] * len(enodes)
                for i, nd in enumerate(enodes):
                    for ch in nd.get("children", []):
                        eparent_of[ch] = i
                elocal_trs = [
                    (list(nd.get("translation", [0.0, 0.0, 0.0])), list(nd.get("rotation", [0.0, 0.0, 0.0, 1.0])), list(nd.get("scale", [1.0, 1.0, 1.0])))
                    for nd in enodes
                ]
                ekept = {i for i, nm in enumerate(enode_names) if nm in skel_by_name}
                if ekept and egltf.get("animations"):
                    emb = extract_embedded_gltf_animations(
                        egltf, ebin, enodes, enode_names, eparent_of, elocal_trs,
                        sorted(ekept), ekept, "root", lambda p: p, False,
                    )
                    if emb:
                        first_anim = next(iter(emb.values()))
                        extra_anim_json = make_anim_json(clip_name, first_anim["animation"]["length"], first_anim["animation"]["tracks"])
            if extra_anim_json:
                arel = f"animation/{model_name}_{clip_name}.json"
                with open(os.path.join(args.out, "models", arel), "w", encoding="utf-8") as f:
                    json.dump(extra_anim_json, f)
                with open(nm_p, "r", encoding="utf-8") as f:
                    nm_data = json.load(f)
                if model_name in nm_data:
                    nm_data[model_name].setdefault("animation", {})[clip_name] = arel
                    with open(nm_p, "w", encoding="utf-8") as f:
                        json.dump(nm_data, f, ensure_ascii=False, indent=4)
                res.setdefault("animations", [])
                if clip_name not in res["animations"]:
                    res["animations"].append(clip_name)
        except Exception as exc:
            sys.stderr.write(f"[WARN] Failed to apply --extra-anim {extra_item}: {exc}\n")

    if args.pack_id:
        pid = args.pack_id.strip().lower()
        pname = args.pack_name.strip() or pid
        scaffold_pack_metadata(
            args.out, pid, pname, args.author, args.category, res,
            preview_anim=args.preview_anim.strip(),
            card_bg=args.card_bg.strip(),
            card_cover=args.card_cover.strip(),
            cover_anim=args.cover_anim.strip(),
            cover_time=args.cover_time,
        )
        res["pack_id"] = pid
    print(json.dumps(res, ensure_ascii=False, indent=2))
    return 0


if __name__ == "__main__":
    sys.exit(main())
