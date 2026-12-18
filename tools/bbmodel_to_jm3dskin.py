#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
Blockbench .bbmodel to JM3DSkin Native Bedrock (`bedrock_geo`) Converter
========================================================================
Pure-Python zero-Blender converter for Blockbench `.bbmodel` files:
- Parses `elements`, recursive `outliner` bone hierarchy, `box_uv` & per-face UV,
  `uv_rotation`, `mirror_uv`, multi-texture atlas merging + UV remapping,
  embedded base64 `textures`, `resolution`, and optional `animations`.
- Computes dynamic AABB `visible_bounds_width/height/offset` (no hardcoded 2.5).
- Renders a colored isometric preview thumbnail from the actual cube geometry.
- Outputs native Bedrock `format_version: "1.12.0"` geometry:
  - `models/entity/<name>.geo.json` (`geometry.<name>`)
  - `textures/entity/<name>.png`
  - `textures/thumbnails/thumb_<name>.png`
  - `animations/<name>.animation.json`
- Optional `--pack-id` to scaffold full upload-ready `bedrock_geo` RP pack.
"""

from __future__ import annotations

import argparse
import base64
import io
import json
import math
import os
import re
import sys
import uuid
from typing import Dict, List, Optional, Tuple

from PIL import Image, ImageDraw

TOOLS_DIR = os.path.dirname(os.path.abspath(__file__))
if TOOLS_DIR not in sys.path:
    sys.path.insert(0, TOOLS_DIR)

from vrm_glb_to_jm3dskin import compute_dual_hash_slots


def _sanitize_name(raw: str, fallback: str = "bone") -> str:
    s = re.sub(r"[^a-zA-Z0-9_]+", "_", (raw or "").strip()).strip("_")
    return s or fallback


def _decode_bb_texture(tex: dict, base_dir: str, default_w: int, default_h: int) -> Image.Image:
    src = tex.get("source") or ""
    if src.startswith("data:") and "," in src:
        _, b64 = src.split(",", 1)
        return Image.open(io.BytesIO(base64.b64decode(b64))).convert("RGBA")
    p = tex.get("path") or ""
    for cand in (p, os.path.join(base_dir, os.path.basename(p)) if base_dir and p else ""):
        if cand and os.path.isfile(cand):
            return Image.open(cand).convert("RGBA")
    return Image.new("RGBA", (default_w, default_h), (210, 215, 225, 255))


def _build_bb_atlas(textures: list, base_dir: str, res_w: int, res_h: int) -> Tuple[Image.Image, int, int, Dict[int, Tuple[int, int, int, int]]]:
    """Merge 1 or more .bbmodel textures into a single atlas and return pixel offsets per texture index."""
    if not textures:
        img = Image.new("RGBA", (res_w, res_h), (210, 215, 225, 255))
        return img, res_w, res_h, {0: (0, 0, res_w, res_h)}
    decoded = [_decode_bb_texture(t, base_dir, res_w, res_h) for t in textures]
    if len(decoded) == 1:
        img = decoded[0]
        return img, img.width, img.height, {0: (0, 0, img.width, img.height)}

    cols = math.ceil(math.sqrt(len(decoded)))
    rows = math.ceil(len(decoded) / cols)
    cell_w = max(im.width for im in decoded)
    cell_h = max(im.height for im in decoded)
    atlas_w = cols * cell_w
    atlas_h = rows * cell_h
    atlas = Image.new("RGBA", (atlas_w, atlas_h), (0, 0, 0, 0))
    rects: Dict[int, Tuple[int, int, int, int]] = {}
    for idx, im in enumerate(decoded):
        c = idx % cols
        r = idx // cols
        ox, oy = c * cell_w, r * cell_h
        atlas.paste(im, (ox, oy))
        rects[idx] = (ox, oy, im.width, im.height)
    return atlas, atlas_w, atlas_h, rects


def _convert_cube(el: dict, tex_rects: Dict[int, Tuple[int, int, int, int]], res_w: int, res_h: int) -> dict:
    frm = el.get("from", [0.0, 0.0, 0.0])
    to = el.get("to", [1.0, 1.0, 1.0])
    size = [max(0.0, float(to[i]) - float(frm[i])) for i in range(3)]
    cube: dict = {
        "origin": [float(frm[0]), float(frm[1]), float(frm[2])],
        "size": size,
    }
    if el.get("inflate"):
        cube["inflate"] = float(el["inflate"])
    if el.get("mirror_uv"):
        cube["mirror"] = True
    if el.get("rotation") and any(abs(float(x)) > 1e-4 for x in el["rotation"]):
        rot = [float(x) for x in el["rotation"]]
        cube["rotation"] = [-rot[0], -rot[1], rot[2]]
        piv = el.get("origin", [0.0, 0.0, 0.0])
        cube["pivot"] = [float(piv[0]), float(piv[1]), float(piv[2])]

    faces = el.get("faces", {})
    use_box_uv = bool(el.get("box_uv")) and isinstance(el.get("uv_offset"), list)
    uv_dict: dict = {}
    has_per_face = False
    if not use_box_uv:
        for fname in ("north", "east", "south", "west", "up", "down"):
            f = faces.get(fname)
            if not isinstance(f, dict) or f.get("enabled") is False or f.get("texture") is None:
                continue
            fuv = f.get("uv")
            if isinstance(fuv, list) and len(fuv) == 4:
                has_per_face = True
                tidx = int(f.get("texture", 0) or 0)
                ox, oy, tw, th = tex_rects.get(tidx, (0, 0, res_w, res_h))
                sx = tw / float(max(1, res_w))
                sy = th / float(max(1, res_h))
                u0, v0, u1, v1 = [float(x) for x in fuv]
                face_entry: dict = {
                    "uv": [ox + u0 * sx, oy + v0 * sy],
                    "uv_size": [(u1 - u0) * sx, (v1 - v0) * sy],
                }
                if f.get("rotation"):
                    face_entry["uv_rotation"] = int(f["rotation"])
                uv_dict[fname] = face_entry

    if has_per_face:
        cube["uv"] = uv_dict
    elif isinstance(el.get("uv_offset"), list) and len(el["uv_offset"]) >= 2:
        tidx = 0
        for fname in ("north", "east", "south", "west", "up", "down"):
            f = faces.get(fname)
            if isinstance(f, dict) and f.get("enabled") is not False and f.get("texture") is not None:
                tidx = int(f.get("texture") or 0)
                break
        ox, oy, tw, th = tex_rects.get(tidx, (0, 0, res_w, res_h))
        sx = tw / float(max(1, res_w))
        sy = th / float(max(1, res_h))
        cube["uv"] = [ox + float(el["uv_offset"][0]) * sx, oy + float(el["uv_offset"][1]) * sy]
    else:
        cube["uv"] = [0, 0]
    return cube


def _render_bb_isometric_thumb(cubes_raw: List[dict], atlas_img: Image.Image, tex_rects: Dict[int, Tuple[int, int, int, int]], res_w: int, res_h: int, out_path: str) -> None:
    """Render a colored isometric preview thumbnail from cube AABBs and face texture colors."""
    w, h = 128, 160
    img = Image.new("RGBA", (w, h), (0, 0, 0, 0))
    draw = ImageDraw.Draw(img)
    if not cubes_raw:
        img.save(out_path, "PNG")
        return

    xs, ys, zs = [], [], []
    for el in cubes_raw:
        frm = el.get("from", [0, 0, 0])
        to = el.get("to", [1, 1, 1])
        xs.extend([float(frm[0]), float(to[0])])
        ys.extend([float(frm[1]), float(to[1])])
        zs.extend([float(frm[2]), float(to[2])])
    cx = (min(xs) + max(xs)) * 0.5
    cy = (min(ys) + max(ys)) * 0.5
    cz = (min(zs) + max(zs)) * 0.5
    span = max(1e-3, max(max(xs) - min(xs), max(ys) - min(ys), max(zs) - min(zs)))
    sc = 72.0 / span

    def proj(x: float, y: float, z: float) -> Tuple[float, float]:
        dx, dy, dz = (x - cx) * sc, (y - cy) * sc, (z - cz) * sc
        px = w * 0.5 + (dx * 0.866 - dz * 0.5)
        py = h * 0.52 - dy + (dx * 0.25 + dz * 0.433)
        return (px, py)

    def sample_face(el: dict, fname: str, shade: float) -> Tuple[int, int, int, int]:
        f = (el.get("faces") or {}).get(fname)
        if isinstance(f, dict) and f.get("enabled") is not False and isinstance(f.get("uv"), list) and len(f["uv"]) == 4:
            tidx = int(f.get("texture", 0) or 0)
            ox, oy, tw, th = tex_rects.get(tidx, (0, 0, res_w, res_h))
            u0, v0, u1, v1 = f["uv"]
            uc = int(max(0, min(atlas_img.width - 1, ox + ((u0 + u1) * 0.5) * (tw / max(1, res_w)))))
            vc = int(max(0, min(atlas_img.height - 1, oy + ((v0 + v1) * 0.5) * (th / max(1, res_h)))))
            r, g, b, a = atlas_img.getpixel((uc, vc))
            if a > 10:
                return (int(r * shade), int(g * shade), int(b * shade), 255)
        return (int(180 * shade), int(190 * shade), int(210 * shade), 255)

    # Sort back-to-front by center (x + z - y)
    ordered = sorted(cubes_raw, key=lambda e: ((e["from"][0] + e["to"][0]) * 0.5 + (e["from"][2] + e["to"][2]) * 0.5 - (e["from"][1] + e["to"][1]) * 0.5))
    for el in ordered:
        x0, y0, z0 = [float(v) for v in el.get("from", [0, 0, 0])]
        x1, y1, z1 = [float(v) for v in el.get("to", [1, 1, 1])]
        p001 = proj(x0, y0, z1); p101 = proj(x1, y0, z1); p111 = proj(x1, y1, z1); p011 = proj(x0, y1, z1)
        p010 = proj(x0, y1, z0); p110 = proj(x1, y1, z0); p000 = proj(x0, y0, z0)
        # Front (+Z or -Z), Side (-X), Top (+Y)
        draw.polygon([p001, p101, p111, p011], fill=sample_face(el, "south", 0.92))
        draw.polygon([p000, p001, p011, p010], fill=sample_face(el, "west", 0.78))
        draw.polygon([p010, p011, p111, p110], fill=sample_face(el, "up", 1.0))

    img.save(out_path, "PNG")


def convert_bbmodel_to_jm3dskin(
    bb_path: str,
    out_rp_dir: str,
    model_name: str,
) -> dict:
    with open(bb_path, "r", encoding="utf-8") as f:
        bb = json.load(f)
    base_dir = os.path.dirname(os.path.abspath(bb_path))

    res = bb.get("resolution", {})
    res_w = int(res.get("width", 64) or 64)
    res_h = int(res.get("height", 64) or 64)

    atlas_img, atlas_w, atlas_h, tex_rects = _build_bb_atlas(bb.get("textures", []), base_dir, res_w, res_h)

    elements_by_uuid: Dict[str, dict] = {}
    cubes_raw: List[dict] = []
    for el in bb.get("elements", []):
        if isinstance(el, dict) and el.get("uuid"):
            elements_by_uuid[el["uuid"]] = el
            if el.get("type", "cube") == "cube":
                cubes_raw.append(el)

    if not cubes_raw:
        raise ValueError(
            "Blockbench .bbmodel 不含任何有效立方体 (elements 为空) / "
            ".bbmodel contains no valid cubes (empty elements)."
        )
    has_nonzero_size = any(
        any(abs(float(e.get("to", [0, 0, 0])[k]) - float(e.get("from", [0, 0, 0])[k])) > 1e-5 for k in range(3))
        for e in cubes_raw
    )
    if not has_nonzero_size:
        raise ValueError(
            "Blockbench .bbmodel 所有立方体尺寸为零，无法生成有效几何体 / "
            ".bbmodel cubes all have zero degenerate size."
        )

    bones_out: List[dict] = []
    used_bone_names = set()
    assigned_uuids = set()

    def _unique_bone(raw_name: str) -> str:
        base = _sanitize_name(raw_name, "bone")
        name = base
        k = 1
        while name.lower() in used_bone_names:
            name = f"{base}_{k}"
            k += 1
        used_bone_names.add(name.lower())
        return name

    def _walk_outliner(node_list: list, parent_name: Optional[str]) -> None:
        direct_cubes: List[dict] = []
        for item in node_list:
            if isinstance(item, str):
                el = elements_by_uuid.get(item)
                if el and el.get("type", "cube") == "cube":
                    assigned_uuids.add(item)
                    direct_cubes.append(_convert_cube(el, tex_rects, res_w, res_h))
            elif isinstance(item, dict):
                bname = _unique_bone(item.get("name", "bone"))
                piv = [float(x) for x in item.get("origin", [0.0, 0.0, 0.0])[:3]]
                bone_entry: dict = {"name": bname, "pivot": piv}
                if parent_name:
                    bone_entry["parent"] = parent_name
                rot = item.get("rotation")
                if isinstance(rot, list) and len(rot) >= 3 and any(abs(float(x)) > 1e-4 for x in rot[:3]):
                    bone_entry["rotation"] = [-float(rot[0]), -float(rot[1]), float(rot[2])]
                bone_entry["cubes"] = []
                bones_out.append(bone_entry)

                child_cubes: List[dict] = []
                for ch in item.get("children", []):
                    if isinstance(ch, str):
                        el = elements_by_uuid.get(ch)
                        if el and el.get("type", "cube") == "cube":
                            assigned_uuids.add(ch)
                            child_cubes.append(_convert_cube(el, tex_rects, res_w, res_h))
                    elif isinstance(ch, dict):
                        _walk_outliner([ch], bname)
                if child_cubes:
                    bone_entry["cubes"] = child_cubes
        if direct_cubes:
            bname = parent_name or _unique_bone("root")
            target = next((b for b in bones_out if b["name"] == bname), None)
            if target is None:
                bones_out.append({"name": bname, "pivot": [0.0, 0.0, 0.0], "cubes": direct_cubes})
            else:
                target.setdefault("cubes", []).extend(direct_cubes)

    _walk_outliner(bb.get("outliner", []), None)

    orphan_cubes = []
    for uid, el in elements_by_uuid.items():
        if uid not in assigned_uuids and el.get("type", "cube") == "cube":
            orphan_cubes.append(_convert_cube(el, tex_rects, res_w, res_h))
    if orphan_cubes:
        if not bones_out:
            bones_out.append({"name": "root", "pivot": [0.0, 0.0, 0.0], "cubes": orphan_cubes})
        else:
            bones_out[0].setdefault("cubes", []).extend(orphan_cubes)

    # Dynamic AABB visible_bounds in Minecraft blocks (16 px = 1 block), accounting for inflate & rotation
    if cubes_raw:
        xs_all, ys_all, zs_all = [], [], []
        for e in cubes_raw:
            frm = e.get("from", [0.0, 0.0, 0.0])
            to = e.get("to", [1.0, 1.0, 1.0])
            inf = float(e.get("inflate", 0.0) or 0.0)
            x0, y0, z0 = float(frm[0]) - inf, float(frm[1]) - inf, float(frm[2]) - inf
            x1, y1, z1 = float(to[0]) + inf, float(to[1]) + inf, float(to[2]) + inf
            rot = e.get("rotation")
            has_rot = isinstance(rot, list) and len(rot) >= 3 and any(abs(float(a)) > 1e-4 for a in rot[:3])
            if has_rot:
                piv = e.get("origin", [0.0, 0.0, 0.0])
                px, py, pz = float(piv[0]), float(piv[1]), float(piv[2])
                rx, ry, rz = [math.radians(float(rot[k])) for k in range(3)]
                cx, sx_r = math.cos(rx), math.sin(rx)
                cy, sy_r = math.cos(ry), math.sin(ry)
                cz, sz_r = math.cos(rz), math.sin(rz)
                for cx_i in (x0, x1):
                    for cy_i in (y0, y1):
                        for cz_i in (z0, z1):
                            dx, dy, dz = cx_i - px, cy_i - py, cz_i - pz
                            # Rotate X -> Y -> Z
                            dy1, dz1 = dy * cx - dz * sx_r, dy * sx_r + dz * cx
                            dx2, dz2 = dx * cy + dz1 * sy_r, -dx * sy_r + dz1 * cy
                            dx3, dy3 = dx2 * cz - dy1 * sz_r, dx2 * sz_r + dy1 * cz
                            xs_all.append(px + dx3)
                            ys_all.append(py + dy3)
                            zs_all.append(pz + dz2)
            else:
                xs_all.extend((x0, x1))
                ys_all.extend((y0, y1))
                zs_all.extend((z0, z1))
        min_x, max_x = min(xs_all), max(xs_all)
        min_y, max_y = min(ys_all), max(ys_all)
        min_z, max_z = min(zs_all), max(zs_all)
        vb_w = round(max(1.5, max(max_x - min_x, max_z - min_z) / 16.0 + 0.5), 3)
        vb_h = round(max(1.5, (max_y - min_y) / 16.0 + 0.5), 3)
        vb_off = [
            round(((min_x + max_x) * 0.5) / 16.0, 3),
            round(((min_y + max_y) * 0.5) / 16.0, 3),
            round(((min_z + max_z) * 0.5) / 16.0, 3),
        ]
    else:
        vb_w, vb_h, vb_off = 2.0, 2.5, [0.0, 1.0, 0.0]

    geo_id = f"geometry.{model_name}"
    geo_json = {
        "format_version": "1.12.0",
        "minecraft:geometry": [
            {
                "description": {
                    "identifier": geo_id,
                    "texture_width": atlas_w,
                    "texture_height": atlas_h,
                    "visible_bounds_width": vb_w,
                    "visible_bounds_height": vb_h,
                    "visible_bounds_offset": vb_off,
                },
                "bones": bones_out,
            }
        ],
    }

    anim_out: Dict[str, dict] = {}
    for bb_anim in bb.get("animations", []):
        if not isinstance(bb_anim, dict):
            continue
        aname = _sanitize_name(bb_anim.get("name", "idle"), "idle").lower()
        clip_key = f"animation.{model_name}.{aname}"
        bones_anim: dict = {}
        for _, anim_data in (bb_anim.get("animators") or {}).items():
            if not isinstance(anim_data, dict):
                continue
            bname = _sanitize_name(anim_data.get("name", ""), "")
            if not bname:
                continue
            b_channels: dict = {}
            def _anim_val(v, default_v: float):
                if v is None or v == "":
                    return default_v
                if isinstance(v, (int, float)):
                    return float(v)
                s = str(v).strip()
                if not s:
                    return default_v
                try:
                    return float(s)
                except ValueError:
                    return s

            for kf in anim_data.get("keyframes", []):
                ch = kf.get("channel")
                if ch not in ("rotation", "position", "scale"):
                    continue
                try:
                    t_val = float(kf.get("time", 0.0) or 0.0)
                except (ValueError, TypeError):
                    t_val = 0.0
                t_str = f"{t_val:.3f}"
                dps = kf.get("data_points") or [{}]
                dp = dps[0] if isinstance(dps, list) and dps else {}
                def_v = 1.0 if ch == "scale" else 0.0
                vec = [
                    _anim_val(dp.get("x"), def_v),
                    _anim_val(dp.get("y"), def_v),
                    _anim_val(dp.get("z"), def_v),
                ]
                b_channels.setdefault(ch, {})[t_str] = vec
            if b_channels:
                bones_anim[bname] = b_channels
        if not bones_anim:
            fallback_b = bones_out[0]["name"] if bones_out else "body"
            bones_anim[fallback_b] = {"rotation": {"0.0": [0.0, 0.0, 0.0]}}
        anim_out[clip_key] = {
            "loop": bool(bb_anim.get("loop", "loop") == "loop"),
            "animation_length": float(bb_anim.get("length", 1.0) or 1.0),
            "bones": bones_anim,
        }
    if not anim_out:
        fallback_b = bones_out[0]["name"] if bones_out else "body"
        anim_out[f"animation.{model_name}.idle"] = {
            "loop": True,
            "animation_length": 1.0,
            "bones": {fallback_b: {"rotation": {"0.0": [0.0, 0.0, 0.0]}}},
        }

    ent_dir = os.path.join(out_rp_dir, "models", "entity")
    tex_dir = os.path.join(out_rp_dir, "textures", "entity")
    anim_dir = os.path.join(out_rp_dir, "animations")
    thumb_dir = os.path.join(out_rp_dir, "textures", "thumbnails")
    for d in (ent_dir, tex_dir, anim_dir, thumb_dir):
        os.makedirs(d, exist_ok=True)

    with open(os.path.join(ent_dir, f"{model_name}.geo.json"), "w", encoding="utf-8") as f:
        json.dump(geo_json, f, ensure_ascii=False, indent=2)
    atlas_img.save(os.path.join(tex_dir, f"{model_name}.png"), "PNG")
    with open(os.path.join(anim_dir, f"{model_name}.animation.json"), "w", encoding="utf-8") as f:
        json.dump({"format_version": "1.8.0", "animations": anim_out}, f, ensure_ascii=False, indent=2)

    _render_bb_isometric_thumb(
        cubes_raw, atlas_img, tex_rects, res_w, res_h,
        os.path.join(thumb_dir, f"thumb_{model_name}.png"),
    )

    return {
        "model_name": model_name,
        "geometry": geo_id,
        "bones": len(bones_out),
        "cubes": sum(len(b.get("cubes", [])) for b in bones_out),
        "visible_bounds": [vb_w, vb_h, vb_off],
        "animations": list(anim_out.keys()),
    }


def scaffold_bbmodel_pack(
    out_rp_dir: str,
    pack_id: str,
    pack_name: str,
    author: str,
    conv_res: dict,
) -> None:
    model_name = conv_res["model_name"]
    manifest_path = os.path.join(out_rp_dir, "manifest.json")
    if not os.path.isfile(manifest_path):
        with open(manifest_path, "w", encoding="utf-8") as f:
            json.dump({
                "format_version": 2,
                "header": {"name": pack_name, "description": f"{pack_name} (JM3DSkin Bedrock Geo Pack)", "uuid": str(uuid.uuid4()), "version": [1, 0, 0], "min_engine_version": [1, 18, 0]},
                "modules": [{"type": "resources", "uuid": str(uuid.uuid4()), "version": [1, 0, 0]}],
            }, f, ensure_ascii=False, indent=4)

    texts_dir = os.path.join(out_rp_dir, "texts")
    os.makedirs(texts_dir, exist_ok=True)
    s1, s2 = compute_dual_hash_slots(pack_id)
    h1_key, h2_key = f"jm3dskin.h1.{s1}", f"jm3dskin.h2.{s2}"
    for lfile in ("zh_CN.lang", "en_US.lang"):
        lp = os.path.join(texts_dir, lfile)
        lines, existing = [], set()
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
        resample_lanczos = getattr(Image, "Resampling", Image).LANCZOS
        Image.open(thumb_dst).convert("RGBA").resize((128, 128), resample_lanczos).save(icon_path, "PNG")

    cfg_dir = os.path.join(out_rp_dir, "modconfigs", "jm3dskin_packs")
    os.makedirs(cfg_dir, exist_ok=True)
    cfg_path = os.path.join(cfg_dir, f"{pack_id}.json")
    cfg = {
        "schema_version": 1, "pack_id": pack_id, "name": pack_name, "author": author,
        "version": "1.0.0", "description": f"{pack_name} - JM3DSkin Bedrock Geo Pack",
        "category": "custom", "icon": "pack_icon", "skins": [], "accessories": [], "emotes": [],
    }
    if os.path.isfile(cfg_path):
        with open(cfg_path, "r", encoding="utf-8") as f:
            cfg = json.load(f)
    skin_entry = {
        "skin_id": model_name,
        "name": model_name.replace("_", " ").title(),
        "engine": "bedrock_geo",
        "category": "custom",
        "geometry": conv_res["geometry"],
        "texture": f"textures/entity/{model_name}",
        "preview_texture": thumb_rel,
        "scale": 1.0,
    }
    skins = [s for s in cfg.get("skins", []) if s.get("skin_id") != model_name]
    skins.append(skin_entry)
    cfg["skins"] = skins
    with open(cfg_path, "w", encoding="utf-8") as f:
        json.dump(cfg, f, ensure_ascii=False, indent=4)


def main() -> int:
    parser = argparse.ArgumentParser(description="Convert Blockbench .bbmodel to JM3DSkin bedrock_geo RP")
    parser.add_argument("--input", required=True, help="Path to .bbmodel file")
    parser.add_argument("--out", required=True, help="Target resource pack directory")
    parser.add_argument("--name", required=True, help="Lowercase ASCII skin_id/model_name")
    parser.add_argument("--pack-id", default="", help="Optional pack_id to scaffold full upload-ready RP pack")
    parser.add_argument("--pack-name", default="")
    parser.add_argument("--author", default="BlockbenchCreator")
    args = parser.parse_args()

    res = convert_bbmodel_to_jm3dskin(args.input, args.out, args.name.lower())
    if args.pack_id:
        pid = args.pack_id.strip().lower()
        pname = args.pack_name.strip() or pid
        scaffold_bbmodel_pack(args.out, pid, pname, args.author, res)
        res["pack_id"] = pid
    print(json.dumps(res, ensure_ascii=False, indent=2))
    return 0


if __name__ == "__main__":
    sys.exit(main())
