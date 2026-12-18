#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
Wavefront .OBJ + .MTL to JM3DSkin NetEase Converter (Pure Python + Pillow)
==========================================================================
Zero-Blender converter for static .obj props/accessories and 2-bone skins:
- Parses .obj (`v`, `vt`, `vn`, `f` incl. polygons & negative indices, `mtllib`, `usemtl`)
- Parses .mtl (`newmtl`, `Kd`, `map_Kd`) and packs a single RGBA atlas PNG
- Converts right-handed OBJ -> NetEase left-handed (`[-x, y, z]`, winding `[a, c, b]`)
- Supports `--mode accessory --slot <slot> --target-size 12.0`
  and `--mode skin --target-height 31.0`
- Optional `--pack-id` to scaffold/append full upload-ready RP pack

Usage:
    python -X utf8 obj_to_jm3dskin.py --input wings.obj --out <rp_dir> --name angel_wings ^
        --mode accessory --slot back --pack-id my_wings_rp
"""

from __future__ import annotations

import argparse
import json
import math
import os
import sys
import uuid
from typing import Dict, List, Optional, Tuple

from PIL import Image

TOOLS_DIR = os.path.dirname(os.path.abspath(__file__))
if TOOLS_DIR not in sys.path:
    sys.path.insert(0, TOOLS_DIR)

from vrm_glb_to_jm3dskin import (
    compute_dual_hash_slots,
    make_anim_json,
    mat4_identity,
    mat4_to_offmtx,
    render_portrait_thumbnail,
    scaffold_pack_metadata,
)

VALID_ACCESSORY_SLOTS = (
    "head_top",
    "face",
    "back",
    "waist",
    "left_hand",
    "right_hand",
    "shoulder_l",
    "shoulder_r",
)

SLOT_DEFAULT_BONE = {
    "head_top": "head",
    "face": "head",
    "back": "body",
    "waist": "waist",
    "left_hand": "leftItem",
    "right_hand": "rightItem",
    "shoulder_l": "leftArm",
    "shoulder_r": "rightArm",
}

SLOT_DEFAULT_OFFSET = {
    "head_top": [0.0, 0.45, 0.0],
    "face": [0.0, 0.15, -0.25],
    "back": [0.0, 0.50, 0.20],
    "waist": [0.0, 0.0, 0.15],
    "left_hand": [0.0, -0.05, -0.04],
    "right_hand": [0.0, -0.05, -0.04],
    "shoulder_l": [0.12, 0.18, 0.0],
    "shoulder_r": [-0.12, 0.18, 0.0],
}


def parse_mtl(mtl_path: str) -> Dict[str, dict]:
    mats: Dict[str, dict] = {}
    if not os.path.isfile(mtl_path):
        return mats
    base_dir = os.path.dirname(os.path.abspath(mtl_path))
    cur_name: Optional[str] = None
    with open(mtl_path, "r", encoding="utf-8", errors="ignore") as f:
        for raw in f:
            line = raw.strip()
            if not line or line.startswith("#"):
                continue
            parts = line.split()
            cmd = parts[0].lower()
            if cmd == "newmtl" and len(parts) >= 2:
                cur_name = line.split(None, 1)[1].strip()
                mats[cur_name] = {"kd": [0.85, 0.85, 0.85, 1.0], "map_kd": ""}
            elif cur_name is not None:
                if cmd == "kd" and len(parts) >= 4:
                    mats[cur_name]["kd"] = [float(parts[1]), float(parts[2]), float(parts[3]), 1.0]
                elif cmd == "d" and len(parts) >= 2:
                    mats[cur_name]["kd"][3] = max(0.0, min(1.0, float(parts[1])))
                elif cmd == "tr" and len(parts) >= 2:
                    mats[cur_name]["kd"][3] = max(0.0, min(1.0, 1.0 - float(parts[1])))
                elif cmd == "map_kd" and len(parts) >= 2:
                    tex_rel = line.split(None, 1)[1].strip().strip('"').replace("\\", os.sep)
                    cand = os.path.join(base_dir, tex_rel)
                    if not os.path.isfile(cand):
                        cand = os.path.join(base_dir, os.path.basename(tex_rel))
                    if os.path.isfile(cand):
                        mats[cur_name]["map_kd"] = cand
    return mats


def parse_obj(obj_path: str) -> Tuple[List[List[float]], List[List[float]], List[List[float]], List[Tuple[str, List[Tuple[int, int, int]]]], Dict[str, dict]]:
    positions: List[List[float]] = []
    uvs: List[List[float]] = []
    normals: List[List[float]] = []
    faces: List[Tuple[str, List[Tuple[int, int, int]]]] = []
    mats: Dict[str, dict] = {}
    base_dir = os.path.dirname(os.path.abspath(obj_path))
    cur_mat = "__default__"

    def _resolve(idx_str: str, length: int) -> int:
        if not idx_str:
            return -1
        v = int(idx_str)
        if v == 0:
            return -1
        idx = (v - 1) if v > 0 else (length + v)
        return idx if 0 <= idx < length else -1

    def _triangulate_poly(poly: List[Tuple[int, int, int]]) -> List[List[Tuple[int, int, int]]]:
        n = len(poly)
        if n < 3:
            return []
        if n == 3:
            return [poly]
        pts3 = [positions[v[0]] for v in poly]
        # Newell normal
        nx = ny = nz = 0.0
        for i in range(n):
            p1 = pts3[i]
            p2 = pts3[(i + 1) % n]
            nx += (p1[1] - p2[1]) * (p1[2] + p2[2])
            ny += (p1[2] - p2[2]) * (p1[0] + p2[0])
            nz += (p1[0] - p2[0]) * (p1[1] + p2[1])
        ax, ay, az = abs(nx), abs(ny), abs(nz)
        if ax < 1e-10 and ay < 1e-10 and az < 1e-10:
            return [[poly[0], poly[k], poly[k + 1]] for k in range(1, n - 1)]
        if ax >= ay and ax >= az:
            pts2 = [(p[1], p[2]) for p in pts3]
        elif ay >= ax and ay >= az:
            pts2 = [(p[2], p[0]) for p in pts3]
        else:
            pts2 = [(p[0], p[1]) for p in pts3]

        area2 = 0.0
        for i in range(n):
            x1, y1 = pts2[i]
            x2, y2 = pts2[(i + 1) % n]
            area2 += x1 * y2 - x2 * y1
        if abs(area2) < 1e-10:
            return [[poly[0], poly[k], poly[k + 1]] for k in range(1, n - 1)]
        ccw = area2 > 0.0

        def _cross(a: Tuple[float, float], b: Tuple[float, float], c: Tuple[float, float]) -> float:
            val = (b[0] - a[0]) * (c[1] - a[1]) - (b[1] - a[1]) * (c[0] - a[0])
            return val if ccw else -val

        def _in_tri(p: Tuple[float, float], a: Tuple[float, float], b: Tuple[float, float], c: Tuple[float, float]) -> bool:
            c1 = _cross(a, b, p)
            c2 = _cross(b, c, p)
            c3 = _cross(c, a, p)
            return c1 >= -1e-9 and c2 >= -1e-9 and c3 >= -1e-9

        rem = list(range(n))
        tris: List[List[Tuple[int, int, int]]] = []
        guard = n * n
        idx = 0
        while len(rem) > 3 and guard > 0:
            guard -= 1
            m = len(rem)
            i_prev = rem[(idx - 1) % m]
            i_curr = rem[idx % m]
            i_next = rem[(idx + 1) % m]
            a, b, c = pts2[i_prev], pts2[i_curr], pts2[i_next]
            if _cross(a, b, c) > 1e-10:
                blocked = False
                for j in rem:
                    if j in (i_prev, i_curr, i_next):
                        continue
                    if _in_tri(pts2[j], a, b, c):
                        blocked = True
                        break
                if not blocked:
                    tris.append([poly[i_prev], poly[i_curr], poly[i_next]])
                    rem.pop(idx % m)
                    idx = idx % max(1, len(rem))
                    continue
            idx = (idx + 1) % m
        if len(rem) == 3:
            tris.append([poly[rem[0]], poly[rem[1]], poly[rem[2]]])
        elif len(rem) > 3:
            for k in range(1, len(rem) - 1):
                tris.append([poly[rem[0]], poly[rem[k]], poly[rem[k + 1]]])
        return tris

    with open(obj_path, "r", encoding="utf-8", errors="ignore") as f:
        for raw in f:
            line = raw.strip()
            if not line or line.startswith("#"):
                continue
            parts = line.split()
            cmd = parts[0].lower()
            if cmd == "mtllib" and len(parts) >= 2:
                rest = line.split(None, 1)[1].strip()
                single_cand = os.path.join(base_dir, rest.strip('"'))
                if os.path.isfile(single_cand):
                    mats.update(parse_mtl(single_cand))
                else:
                    for tok in parts[1:]:
                        mtl_rel = tok.strip('"')
                        if mtl_rel:
                            mats.update(parse_mtl(os.path.join(base_dir, mtl_rel)))
            elif cmd == "usemtl" and len(parts) >= 2:
                cur_mat = line.split(None, 1)[1].strip()
            elif cmd == "v" and len(parts) >= 4:
                positions.append([float(parts[1]), float(parts[2]), float(parts[3])])
            elif cmd == "vt" and len(parts) >= 3:
                uvs.append([float(parts[1]), float(parts[2])])
            elif cmd == "vn" and len(parts) >= 4:
                normals.append([float(parts[1]), float(parts[2]), float(parts[3])])
            elif cmd == "f" and len(parts) >= 4:
                poly: List[Tuple[int, int, int]] = []
                for tok in parts[1:]:
                    segs = tok.split("/")
                    vi = _resolve(segs[0], len(positions))
                    if vi < 0:
                        continue
                    ti = _resolve(segs[1], len(uvs)) if len(segs) > 1 and segs[1] else -1
                    ni = _resolve(segs[2], len(normals)) if len(segs) > 2 and segs[2] else -1
                    poly.append((vi, ti, ni))
                if len(poly) >= 3:
                    for tri in _triangulate_poly(poly):
                        faces.append((cur_mat, tri))
    return positions, uvs, normals, faces, mats


def _build_obj_atlas(used_mats: List[str], mats: Dict[str, dict], atlas_size: int = 1024) -> Tuple[Image.Image, Dict[str, Tuple[float, float, float, float]]]:
    n = max(1, len(used_mats))
    cols = math.ceil(math.sqrt(n))
    rows = math.ceil(n / cols)
    cw = atlas_size // cols
    ch = atlas_size // rows
    pad = 4
    atlas = Image.new("RGBA", (atlas_size, atlas_size), (0, 0, 0, 0))
    rects: Dict[str, Tuple[float, float, float, float]] = {}

    for idx, mname in enumerate(used_mats):
        m = mats.get(mname, {"kd": [0.85, 0.85, 0.85, 1.0], "map_kd": ""})
        if m.get("map_kd") and os.path.isfile(m["map_kd"]):
            tile = Image.open(m["map_kd"]).convert("RGBA")
        else:
            kd = m.get("kd", [0.85, 0.85, 0.85, 1.0])
            rgba = tuple(int(max(0, min(255, round(c * 255)))) for c in kd[:4])
            tile = Image.new("RGBA", (64, 64), rgba)
        col = idx % cols
        row = idx // cols
        x0 = col * cw + pad
        y0 = row * ch + pad
        tw = max(4, cw - pad * 2)
        th = max(4, ch - pad * 2)
        tile_r = tile.resize((tw, th), getattr(Image, "Resampling", Image).LANCZOS)
        # 4px gutter edge-bleed to prevent bilinear/mipmap seam bleeding
        if pad > 0 and tw > 0 and th > 0:
            top_strip = tile_r.crop((0, 0, tw, 1)).resize((tw, pad))
            bot_strip = tile_r.crop((0, th - 1, tw, th)).resize((tw, pad))
            left_strip = tile_r.crop((0, 0, 1, th)).resize((pad, th))
            right_strip = tile_r.crop((tw - 1, 0, tw, th)).resize((pad, th))
            atlas.paste(top_strip, (x0, y0 - pad))
            atlas.paste(bot_strip, (x0, y0 + th))
            atlas.paste(left_strip, (x0 - pad, y0))
            atlas.paste(right_strip, (x0 + tw, y0))
        atlas.paste(tile_r, (x0, y0))
        # Half-pixel inset UV rect
        rects[mname] = (
            (x0 + 0.5) / atlas_size,
            (y0 + 0.5) / atlas_size,
            max(1.0, tw - 1.0) / atlas_size,
            max(1.0, th - 1.0) / atlas_size,
        )
    return atlas, rects


def convert_obj_to_jm3dskin(
    obj_path: str,
    out_rp_dir: str,
    model_name: str,
    mode: str = "accessory",
    slot: str = "back",
    target_size: float = 12.0,
    target_height: float = 31.0,
    atlas_size: int = 1024,
) -> dict:
    positions, uvs, normals, faces, mats = parse_obj(obj_path)
    if not positions or not faces:
        raise ValueError(f"Empty OBJ geometry in {obj_path}")

    xs = [p[0] for p in positions]
    ys = [p[1] for p in positions]
    zs = [p[2] for p in positions]
    cx = (min(xs) + max(xs)) * 0.5
    cz = (min(zs) + max(zs)) * 0.5
    if mode == "accessory":
        cy = (min(ys) + max(ys)) * 0.5
        span = max(1e-4, max(max(xs) - min(xs), max(ys) - min(ys), max(zs) - min(zs)))
        scale = target_size / span
        y_base = cy
    else:
        span = max(1e-4, max(ys) - min(ys))
        scale = target_height / span
        y_base = min(ys)

    used_mats = []
    seen_m = set()
    for mname, _ in faces:
        if mname not in seen_m:
            seen_m.add(mname)
            used_mats.append(mname)

    atlas_img, uv_rects = _build_obj_atlas(used_mats, mats, atlas_size=atlas_size)
    bone_name = "prop_root" if mode == "accessory" else "body"

    # Precompute smooth vertex normals in NetEase left-handed space as fallback when vn is absent
    smooth_normals: List[List[float]] = [[0.0, 0.0, 0.0] for _ in positions]
    for _, tri in faces:
        i0, i1, i2 = tri[0][0], tri[2][0], tri[1][0]
        p0 = [-(positions[i0][0] - cx) * scale, (positions[i0][1] - y_base) * scale, (positions[i0][2] - cz) * scale]
        p1 = [-(positions[i1][0] - cx) * scale, (positions[i1][1] - y_base) * scale, (positions[i1][2] - cz) * scale]
        p2 = [-(positions[i2][0] - cx) * scale, (positions[i2][1] - y_base) * scale, (positions[i2][2] - cz) * scale]
        e1 = [p1[k] - p0[k] for k in range(3)]
        e2 = [p2[k] - p0[k] for k in range(3)]
        fn = [
            e1[1] * e2[2] - e1[2] * e2[1],
            e1[2] * e2[0] - e1[0] * e2[2],
            e1[0] * e2[1] - e1[1] * e2[0],
        ]
        for vi in (i0, i1, i2):
            for k in range(3):
                smooth_normals[vi][k] += fn[k]

    all_verts: List[dict] = []
    all_tris: List[List[int]] = []
    vert_cache: Dict[Tuple[str, int, int, int], int] = {}

    for mname, tri in faces:
        ux, uy, uw, uh = uv_rects[mname]
        tri_idx: List[int] = []
        # Flip winding [a, b, c] -> [a, c, b] for X-reflection
        for vi, ti, ni in (tri[0], tri[2], tri[1]):
            key = (mname, vi, ti, ni)
            idx = vert_cache.get(key)
            if idx is None:
                p = positions[vi]
                np_pt = [
                    -(p[0] - cx) * scale,
                    (p[1] - y_base) * scale,
                    (p[2] - cz) * scale,
                ]
                nn = None
                if 0 <= ni < len(normals):
                    n = normals[ni]
                    nl = math.sqrt(n[0] * n[0] + n[1] * n[1] + n[2] * n[2])
                    if nl > 1e-8:
                        nn = [-n[0] / nl, n[1] / nl, n[2] / nl]
                if nn is None:
                    sn = smooth_normals[vi]
                    snl = math.sqrt(sn[0] * sn[0] + sn[1] * sn[1] + sn[2] * sn[2])
                    nn = [sn[0] / snl, sn[1] / snl, sn[2] / snl] if snl > 1e-8 else [0.0, 0.0, -1.0]
                if 0 <= ti < len(uvs):
                    u0, v0 = uvs[ti][0], 1.0 - uvs[ti][1]
                    ru = u0 if 0.0 <= u0 <= 1.0 else (u0 % 1.0)
                    rv = v0 if 0.0 <= v0 <= 1.0 else (v0 % 1.0)
                    uv_pt = [ux + ru * uw, uy + rv * uh]
                else:
                    uv_pt = [ux + 0.5 * uw, uy + 0.5 * uh]
                idx = len(all_verts)
                all_verts.append({
                    "pos": np_pt,
                    "normal": nn,
                    "uvcoord": uv_pt,
                    "weight": [[bone_name, 1.0]],
                })
                vert_cache[key] = idx
            tri_idx.append(idx)
        all_tris.append(tri_idx)

    bb_min = [min(v["pos"][k] for v in all_verts) for k in range(3)]
    bb_max = [max(v["pos"][k] for v in all_verts) for k in range(3)]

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
            "name": bone_name,
            "parent": "root",
            "initpos": [0.0, 0.0, 0.0],
            "initquaternion": [0.0, 0.0, 0.0, 1.0],
            "initscale": [1.0, 1.0, 1.0],
            "offmtx": mat4_to_offmtx(mat4_identity()),
        },
    ]

    idle_anim = make_anim_json("idle", 1.0, [{
        "bone": bone_name,
        "chanelMask": 3,
        "keyFramesSize": 2,
        "keyframes": [
            {"time": 0.0, "pos": [0.0, 0.0, 0.0], "quaternion": [0.0, 0.0, 0.0, 1.0], "scale": [1.0, 1.0, 1.0]},
            {"time": 1.0, "pos": [0.0, 0.0, 0.0], "quaternion": [0.0, 0.0, 0.0, 1.0], "scale": [1.0, 1.0, 1.0]},
        ],
    }])

    models_dir = os.path.join(out_rp_dir, "models")
    for sub in ("skeleton", "mesh", "animation"):
        os.makedirs(os.path.join(models_dir, sub), exist_ok=True)
    os.makedirs(os.path.join(out_rp_dir, "textures", "models"), exist_ok=True)
    os.makedirs(os.path.join(out_rp_dir, "textures", "thumbnails"), exist_ok=True)

    atlas_img.save(os.path.join(out_rp_dir, "textures", "models", f"{model_name}.png"), "PNG")
    thumb_path = os.path.join(out_rp_dir, "textures", "thumbnails", f"thumb_{model_name}.png")
    render_portrait_thumbnail(all_verts, all_tris, atlas_img, thumb_path, size=(128, 160))

    skel_rel = f"skeleton/{model_name}_skeleton.json"
    mesh_rel = f"mesh/{model_name}_mesh.json"
    idle_rel = f"animation/{model_name}_idle.json"
    with open(os.path.join(models_dir, skel_rel), "w", encoding="utf-8") as f:
        json.dump({"skeleton": skel_bones, "boundingbox": [bb_min, bb_max]}, f)
    with open(os.path.join(models_dir, mesh_rel), "w", encoding="utf-8") as f:
        json.dump({"mesh": [{"material": model_name, "indices": all_tris, "vertices": all_verts}]}, f)
    with open(os.path.join(models_dir, idle_rel), "w", encoding="utf-8") as f:
        json.dump(idle_anim, f)

    nm_path = os.path.join(models_dir, "netease_models.json")
    nm_data = {}
    if os.path.isfile(nm_path):
        with open(nm_path, "r", encoding="utf-8") as f:
            nm_data = json.load(f)
    nm_data[model_name] = {
        "skeleton": skel_rel,
        "mesh": mesh_rel,
        "animation": {"idle": idle_rel},
        "texture": {"tex0": model_name},
        "material": "jm3dskin_skeleton_alpha_nocull",
    }
    with open(nm_path, "w", encoding="utf-8") as f:
        json.dump(nm_data, f, ensure_ascii=False, indent=4)

    return {
        "model_name": model_name,
        "mode": mode,
        "slot": slot if mode == "accessory" else "",
        "vertices": len(all_verts),
        "triangles": len(all_tris),
        "bones": len(skel_bones),
        "animations": ["idle"],
        "bone_aliases": {"root": "root", "body": bone_name} if mode == "skin" else {},
        "expressions": {},
    }


def _scaffold_accessory_pack(out_rp_dir: str, pack_id: str, pack_name: str, author: str, conv_res: dict) -> None:
    model_name = conv_res["model_name"]
    slot = conv_res["slot"]
    manifest_path = os.path.join(out_rp_dir, "manifest.json")
    if not os.path.isfile(manifest_path):
        with open(manifest_path, "w", encoding="utf-8") as f:
            json.dump({
                "format_version": 2,
                "header": {"name": pack_name, "description": f"{pack_name} (JM3DSkin Accessory Pack)", "uuid": str(uuid.uuid4()), "version": [1, 0, 0], "min_engine_version": [1, 18, 0]},
                "modules": [{"type": "resources", "uuid": str(uuid.uuid4()), "version": [1, 0, 0]}],
            }, f, ensure_ascii=False, indent=4)

    texts_dir = os.path.join(out_rp_dir, "texts")
    os.makedirs(texts_dir, exist_ok=True)
    s1, s2 = compute_dual_hash_slots(pack_id)
    h1_key, h2_key = f"jm3dskin.h1.{s1}", f"jm3dskin.h2.{s2}"
    for lfile in ("zh_CN.lang", "en_US.lang"):
        lp = os.path.join(texts_dir, lfile)
        lines = []
        existing = set()
        if os.path.isfile(lp):
            with open(lp, "r", encoding="utf-8") as f:
                for ln in f:
                    s = ln.rstrip("\r\n")
                    if s:
                        lines.append(s)
                        if "=" in s:
                            existing.add(s.split("=", 1)[0].strip())
        for k, v in ((h1_key, pack_id), (h2_key, pack_id)):
            if k not in existing:
                lines.append(f"{k}={v}")
        with open(lp, "w", encoding="utf-8") as f:
            f.write("\n".join(lines) + "\n")

    thumb_rel = f"textures/{pack_id}/thumb_{model_name}"
    thumb_dst = os.path.join(out_rp_dir, f"{thumb_rel}.png")
    thumb_src = os.path.join(out_rp_dir, "textures", "thumbnails", f"thumb_{model_name}.png")
    os.makedirs(os.path.dirname(thumb_dst), exist_ok=True)
    if os.path.isfile(thumb_src):
        Image.open(thumb_src).convert("RGBA").save(thumb_dst, "PNG")
    icon_path = os.path.join(out_rp_dir, "pack_icon.png")
    if not os.path.isfile(icon_path) and os.path.isfile(thumb_dst):
        Image.open(thumb_dst).convert("RGBA").resize((128, 128), getattr(Image, "Resampling", Image).LANCZOS).save(icon_path, "PNG")

    cfg_dir = os.path.join(out_rp_dir, "modconfigs", "jm3dskin_packs")
    os.makedirs(cfg_dir, exist_ok=True)
    cfg_path = os.path.join(cfg_dir, f"{pack_id}.json")
    cfg = {
        "schema_version": 1, "pack_id": pack_id, "name": pack_name, "author": author,
        "version": "1.0.0", "description": f"{pack_name} - JM3DSkin OBJ Pack",
        "category": "custom", "icon": "pack_icon", "skins": [], "accessories": [], "emotes": [],
    }
    if os.path.isfile(cfg_path):
        with open(cfg_path, "r", encoding="utf-8") as f:
            cfg = json.load(f)
    acc_entry = {
        "accessory_id": model_name,
        "name": model_name.replace("_", " ").title(),
        "slot": slot,
        "engine": "skeleton",
        "model_name": model_name,
        "attach_bone": SLOT_DEFAULT_BONE.get(slot, "body"),
        "offset": SLOT_DEFAULT_OFFSET.get(slot, [0.0, 0.0, 0.0]),
        "rot": [0.0, 0.0, 0.0],
        "scale": [1.0, 1.0, 1.0],
        "preview_texture": thumb_rel,
    }
    accs = [a for a in cfg.get("accessories", []) if a.get("accessory_id") != model_name]
    accs.append(acc_entry)
    cfg["accessories"] = accs
    with open(cfg_path, "w", encoding="utf-8") as f:
        json.dump(cfg, f, ensure_ascii=False, indent=4)


def main() -> int:
    parser = argparse.ArgumentParser(description="Convert .obj + .mtl to JM3DSkin accessory or 2-bone skin RP")
    parser.add_argument("--input", required=True, help="Path to .obj file")
    parser.add_argument("--out", required=True, help="Target resource pack directory")
    parser.add_argument("--name", required=True, help="Lowercase ASCII model_name")
    parser.add_argument("--mode", choices=("accessory", "skin"), default="accessory")
    parser.add_argument("--slot", choices=VALID_ACCESSORY_SLOTS, default="back")
    parser.add_argument("--target-size", type=float, default=12.0, help="Accessory bounding size (default 12.0)")
    parser.add_argument("--target-height", type=float, default=31.0, help="Skin normalized height (default 31.0)")
    parser.add_argument("--atlas-size", type=int, default=1024)
    parser.add_argument("--pack-id", default="", help="Optional pack_id to scaffold full upload-ready RP pack")
    parser.add_argument("--pack-name", default="")
    parser.add_argument("--author", default="JM3DSkinCreator")
    args = parser.parse_args()

    res = convert_obj_to_jm3dskin(
        args.input, args.out, args.name.lower(),
        mode=args.mode, slot=args.slot,
        target_size=args.target_size, target_height=args.target_height,
        atlas_size=args.atlas_size,
    )
    if args.pack_id:
        pid = args.pack_id.strip().lower()
        pname = args.pack_name.strip() or pid
        if args.mode == "accessory":
            _scaffold_accessory_pack(args.out, pid, pname, args.author, res)
        else:
            scaffold_pack_metadata(args.out, pid, pname, args.author, "custom", res)
        res["pack_id"] = pid
    print(json.dumps(res, ensure_ascii=False, indent=2))
    return 0


if __name__ == "__main__":
    sys.exit(main())
