#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
PMX (MMD Model 2.0/2.1) + VMD (MMD Motion) to JM3DSkin NetEase Converter
========================================================================
Pure Python 3 + Pillow binary parser & converter (zero Blender required):
- Parses PMX 2.0 / 2.1 binary (UTF-16LE / UTF-8, BDEF1/BDEF2/BDEF4/SDEF weights,
  materials, textures, and bone hierarchy).
- Maps Japanese MMD bone names (センター, グルーブ, 上半身, 首, 頭, 左肩/左腕/左ひじ/左手首,
  左足/左ひざ/左足首, etc.) to JM3DSkin canonical humanoid rig, prunes to <= 26 bones,
  converts PMX +Z forward -> NetEase -Z forward, and normalizes height to 31.0 units.
- Parses optional VMD binary bone motion clips (--vmd wave=wave.vmd --vmd dance=dance.vmd)
  and resamples at 15 FPS into NetEase skeletal animation JSONs.
- Supports 1-command pure-RP pack scaffolding via --pack-id / --pack-name / --author.
"""

from __future__ import annotations

import argparse
import json
import math
import os
import struct
import sys
from typing import Dict, List, Optional, Tuple

from PIL import Image

_TOOLS_DIR = os.path.dirname(os.path.abspath(__file__))
if _TOOLS_DIR not in sys.path:
    sys.path.insert(0, _TOOLS_DIR)

from vrm_glb_to_jm3dskin import (
    apply_idle_pose_to_vertices,
    bake_expression_textures,
    build_aligned_arm_model,
    build_humanoid_animations,
    make_anim_json,
    mat4_from_trs,
    mat4_identity,
    mat4_invert_rigid_or_affine,
    mat4_mul,
    mat4_to_offmtx,
    mat4_to_quat,
    quat_conj,
    quat_from_euler_deg,
    quat_mul,
    render_portrait_thumbnail,
    scaffold_pack_metadata,
)

MMD_TO_CANON: Dict[str, str] = {
    "センター": "hips",
    "腰": "hips",
    "下半身": "hips",
    "上半身": "spine",
    "上半身2": "chest",
    "首": "neck",
    "頭": "head",
    "左肩": "leftShoulder",
    "左腕": "leftUpperArm",
    "左ひじ": "leftLowerArm",
    "左手首": "leftHand",
    "右肩": "rightShoulder",
    "右腕": "rightUpperArm",
    "右ひじ": "rightLowerArm",
    "右手首": "rightHand",
    "左足": "leftUpperLeg",
    "左ひざ": "leftLowerLeg",
    "左足首": "leftFoot",
    "左つま先": "leftToes",
    "右足": "rightUpperLeg",
    "右ひざ": "rightLowerLeg",
    "右足首": "rightFoot",
    "右つま先": "rightToes",
}


MMD_EN_TO_CANON: Dict[str, str] = {
    "center": "hips", "hips": "hips", "pelvis": "hips", "lowerbody": "hips", "lower_body": "hips",
    "upperbody": "spine", "upper_body": "spine", "spine": "spine",
    "upperbody2": "chest", "upper_body2": "chest", "chest": "chest",
    "neck": "neck", "head": "head",
    "shoulder_l": "leftShoulder", "leftshoulder": "leftShoulder", "l_shoulder": "leftShoulder",
    "arm_l": "leftUpperArm", "leftarm": "leftUpperArm", "l_arm": "leftUpperArm",
    "elbow_l": "leftLowerArm", "leftelbow": "leftLowerArm", "l_elbow": "leftLowerArm",
    "wrist_l": "leftHand", "leftwrist": "leftHand", "lefthand": "leftHand", "l_hand": "leftHand",
    "shoulder_r": "rightShoulder", "rightshoulder": "rightShoulder", "r_shoulder": "rightShoulder",
    "arm_r": "rightUpperArm", "rightarm": "rightUpperArm", "r_arm": "rightUpperArm",
    "elbow_r": "rightLowerArm", "rightelbow": "rightLowerArm", "r_elbow": "rightLowerArm",
    "wrist_r": "rightHand", "rightwrist": "rightHand", "righthand": "rightHand", "r_hand": "rightHand",
    "leg_l": "leftUpperLeg", "leftleg": "leftUpperLeg", "l_leg": "leftUpperLeg",
    "knee_l": "leftLowerLeg", "leftknee": "leftLowerLeg", "l_knee": "leftLowerLeg",
    "ankle_l": "leftFoot", "leftankle": "leftFoot", "leftfoot": "leftFoot", "l_foot": "leftFoot",
    "leg_r": "rightUpperLeg", "rightleg": "rightUpperLeg", "r_leg": "rightUpperLeg",
    "knee_r": "rightLowerLeg", "rightknee": "rightLowerLeg", "r_knee": "rightLowerLeg",
    "ankle_r": "rightFoot", "rightankle": "rightFoot", "rightfoot": "rightFoot", "r_foot": "rightFoot",
}


def resolve_mmd_canon(raw_name: str) -> Optional[str]:
    if not raw_name:
        return None
    s = raw_name.strip()
    if s in MMD_TO_CANON:
        return MMD_TO_CANON[s]
    low = s.lower().replace(" ", "").replace("-", "_")
    if low in MMD_EN_TO_CANON:
        return MMD_EN_TO_CANON[low]
    return MMD_EN_TO_CANON.get(low.replace("_", ""))


class _BinReader:
    def __init__(self, data: bytes):
        self.data = data
        self.pos = 0

    def read(self, n: int) -> bytes:
        out = self.data[self.pos:self.pos + n]
        self.pos += n
        return out

    def unpack(self, fmt: str) -> tuple:
        sz = struct.calcsize(fmt)
        out = struct.unpack_from(fmt, self.data, self.pos)
        self.pos += sz
        return out

    def read_text(self, encoding_flag: int) -> str:
        length = self.unpack("<i")[0]
        if length <= 0:
            return ""
        raw = self.read(length)
        enc = "utf-16-le" if encoding_flag == 0 else "utf-8"
        return raw.decode(enc, errors="replace")

    def read_idx(self, size: int, signed: bool = True) -> int:
        if size == 1:
            return self.unpack("<b" if signed else "<B")[0]
        if size == 2:
            return self.unpack("<h" if signed else "<H")[0]
        if size == 4:
            return self.unpack("<i" if signed else "<I")[0]
        raise ValueError(f"Unsupported PMX index size: {size}")


def parse_pmx(pmx_path: str) -> dict:
    with open(pmx_path, "rb") as f:
        r = _BinReader(f.read())

    magic = r.read(4)
    if magic != b"PMX ":
        raise ValueError(f"Invalid PMX magic: {magic!r}")
    version = r.unpack("<f")[0]
    gcount = r.unpack("<B")[0]
    globals_arr = list(r.unpack(f"<{gcount}B"))
    enc_flag = globals_arr[0] if gcount > 0 else 0
    add_uv = globals_arr[1] if gcount > 1 else 0
    v_idx_sz = globals_arr[2] if gcount > 2 else 2
    t_idx_sz = globals_arr[3] if gcount > 3 else 1
    m_idx_sz = globals_arr[4] if gcount > 4 else 1
    b_idx_sz = globals_arr[5] if gcount > 5 else 2

    model_name_jp = r.read_text(enc_flag)
    _model_name_en = r.read_text(enc_flag)
    _comment_jp = r.read_text(enc_flag)
    _comment_en = r.read_text(enc_flag)

    # Vertices
    v_count = r.unpack("<i")[0]
    vertices = []
    for _ in range(v_count):
        px, py, pz, nx, ny, nz, u, v = r.unpack("<8f")
        if add_uv > 0:
            r.read(16 * add_uv)
        wtype = r.unpack("<B")[0]
        weights: List[Tuple[int, float]] = []
        if wtype == 0:  # BDEF1
            b0 = r.read_idx(b_idx_sz, True)
            weights = [(b0, 1.0)]
        elif wtype == 1:  # BDEF2
            b0 = r.read_idx(b_idx_sz, True)
            b1 = r.read_idx(b_idx_sz, True)
            w0 = r.unpack("<f")[0]
            weights = [(b0, w0), (b1, 1.0 - w0)]
        elif wtype in (2, 4):  # BDEF4 / PMX 2.1 QDEF
            b0 = r.read_idx(b_idx_sz, True)
            b1 = r.read_idx(b_idx_sz, True)
            b2 = r.read_idx(b_idx_sz, True)
            b3 = r.read_idx(b_idx_sz, True)
            w0, w1, w2, w3 = r.unpack("<4f")
            weights = [(b0, w0), (b1, w1), (b2, w2), (b3, w3)]
        elif wtype == 3:  # SDEF (treat as BDEF2 + skip C/R0/R1)
            b0 = r.read_idx(b_idx_sz, True)
            b1 = r.read_idx(b_idx_sz, True)
            w0 = r.unpack("<f")[0]
            r.read(36)
            weights = [(b0, w0), (b1, 1.0 - w0)]
        else:
            raise ValueError(f"Unsupported PMX weight type: {wtype}")
        _edge_scale = r.unpack("<f")[0]
        vertices.append({
            "pos": [px, py, pz],
            "normal": [nx, ny, nz],
            "uv": [u, v],
            "weights": [(bi, w) for bi, w in weights if bi >= 0 and w > 1e-4],
        })

    # Surfaces (indices)
    i_count = r.unpack("<i")[0]
    indices = [r.read_idx(v_idx_sz, False) for _ in range(i_count)]

    # Textures
    tex_count = r.unpack("<i")[0]
    tex_paths = [r.read_text(enc_flag) for _ in range(tex_count)]

    # Materials
    mat_count = r.unpack("<i")[0]
    materials = []
    for _ in range(mat_count):
        mname_jp = r.read_text(enc_flag)
        _mname_en = r.read_text(enc_flag)
        diffuse = r.unpack("<4f")
        _specular = r.unpack("<3f")
        _spec_power = r.unpack("<f")[0]
        ambient = r.unpack("<3f")
        bit_flags = r.unpack("<B")[0]
        _edge_col = r.unpack("<4f")
        _edge_sz = r.unpack("<f")[0]
        tex_idx = r.read_idx(t_idx_sz, True)
        _sph_idx = r.read_idx(t_idx_sz, True)
        _sph_mode = r.unpack("<B")[0]
        toon_flag = r.unpack("<B")[0]
        if toon_flag == 0:
            _ = r.read_idx(t_idx_sz, True)
        else:
            _ = r.unpack("<B")[0]
        _memo = r.read_text(enc_flag)
        face_vert_count = r.unpack("<i")[0]
        materials.append({
            "name": mname_jp or f"mat_{len(materials)}",
            "diffuse": diffuse,
            "ambient": ambient,
            "double_sided": bool(bit_flags & 0x01),
            "tex_idx": tex_idx,
            "face_vert_count": face_vert_count,
        })

    # Bones
    bone_count = r.unpack("<i")[0]
    bones = []
    for _ in range(bone_count):
        bname_jp = r.read_text(enc_flag)
        _bname_en = r.read_text(enc_flag)
        bx, by, bz = r.unpack("<3f")
        parent_idx = r.read_idx(b_idx_sz, True)
        _layer = r.unpack("<i")[0]
        flags = r.unpack("<H")[0]
        if flags & 0x0001:
            _ = r.read_idx(b_idx_sz, True)
        else:
            _ = r.unpack("<3f")
        if flags & 0x0100 or flags & 0x0200:
            _ = r.read_idx(b_idx_sz, True)
            _ = r.unpack("<f")[0]
        if flags & 0x0400:
            _ = r.unpack("<3f")
        if flags & 0x0800:
            _ = r.unpack("<6f")
        if flags & 0x2000:
            _ = r.unpack("<i")[0]
        if flags & 0x0020:
            _ik_target = r.read_idx(b_idx_sz, True)
            _ik_loop = r.unpack("<i")[0]
            _ik_limit = r.unpack("<f")[0]
            ik_links = r.unpack("<i")[0]
            for _ in range(ik_links):
                _lb = r.read_idx(b_idx_sz, True)
                lim = r.unpack("<B")[0]
                if lim:
                    _ = r.unpack("<6f")
        bones.append({
            "name": bname_jp or f"bone_{len(bones)}",
            "pos": [bx, by, bz],
            "parent": parent_idx,
        })

    return {
        "version": version,
        "name": model_name_jp,
        "vertices": vertices,
        "indices": indices,
        "textures": tex_paths,
        "materials": materials,
        "bones": bones,
    }


def parse_vmd(vmd_path: str) -> Dict[str, List[Tuple[float, Tuple[float, float, float], Tuple[float, float, float, float]]]]:
    """Parse VMD binary bone keyframes -> {mmd_bone_name: [(time_sec, pos, quat_xyzw), ...]}."""
    with open(vmd_path, "rb") as f:
        data = f.read()
    if len(data) < 54 or not data[:25].startswith(b"Vocaloid Motion Data"):
        raise ValueError(f"Invalid VMD header in {vmd_path}")
    pos = 50  # 30-byte header + 20-byte model name
    frame_count = struct.unpack_from("<I", data, pos)[0]
    pos += 4
    tracks: Dict[str, List[Tuple[float, Tuple[float, float, float], Tuple[float, float, float, float]]]] = {}
    for _ in range(frame_count):
        if pos + 111 > len(data):
            break
        raw_name = data[pos:pos + 15].split(b"\x00", 1)[0]
        bname = raw_name.decode("shift_jis", errors="replace")
        frame_no = struct.unpack_from("<I", data, pos + 15)[0]
        tx, ty, tz, qx, qy, qz, qw = struct.unpack_from("<7f", data, pos + 19)
        pos += 111
        t_sec = frame_no / 30.0
        tracks.setdefault(bname, []).append((t_sec, (tx, ty, tz), (qx, qy, qz, qw)))
    for bn in tracks:
        tracks[bn].sort(key=lambda x: x[0])
    return tracks


def parse_vpd(vpd_path: str) -> Dict[str, Tuple[Tuple[float, float, float], Tuple[float, float, float, float]]]:
    """Parse Vocaloid Pose Data (.vpd) text file -> {mmd_bone_name: (pos, quat_xyzw)}."""
    raw = open(vpd_path, "rb").read()
    text = raw.decode("shift_jis", errors="replace")
    poses: Dict[str, Tuple[Tuple[float, float, float], Tuple[float, float, float, float]]] = {}
    cur_bone = None
    cur_pos = None
    for line in text.splitlines():
        s = line.strip()
        if s.startswith("Bone") and "{" in s:
            cur_bone = s.split("{", 1)[1].strip()
            cur_pos = None
        elif cur_bone and ";" in s and s != "}":
            vals = [float(x.strip()) for x in s.split(";", 1)[0].split(",") if x.strip()]
            if cur_pos is None and len(vals) >= 3:
                cur_pos = (vals[0], vals[1], vals[2])
            elif cur_pos is not None and len(vals) >= 4:
                poses[cur_bone] = (cur_pos, (vals[0], vals[1], vals[2], vals[3]))
                cur_bone = None
    return poses


def convert_pmx_to_jm3dskin(
    pmx_path: str,
    out_rp_dir: str,
    model_name: str,
    vmd_clips: Optional[Dict[str, str]] = None,
    vpd_path: str = "",
    atlas_size: int = 2048,
) -> dict:
    pmx = parse_pmx(pmx_path)
    pmx_dir = os.path.dirname(os.path.abspath(pmx_path))
    target_height = 31.0

    raw_verts = pmx["vertices"]
    raw_indices = pmx["indices"]
    raw_mats = pmx["materials"]
    raw_bones = pmx["bones"]

    if not raw_verts or len(raw_indices) < 3:
        raise ValueError(
            "PMX 模型不包含有效顶点或三角面 / PMX model contains no valid vertices or faces."
        )

    # Normalize coordinates: PMX faces +Z; flip X & Z by -1 so model faces NetEase -Z forward
    ys = [v["pos"][1] for v in raw_verts]
    xs = [v["pos"][0] for v in raw_verts]
    zs = [v["pos"][2] for v in raw_verts]
    y_min, y_max = min(ys), max(ys)
    if (y_max - y_min) < 1e-6:
        raise ValueError(
            "PMX 模型高度为零 (max_y == min_y)，无法归一化 / PMX model has zero height (max_y == min_y)."
        )
    cx = (min(xs) + max(xs)) * 0.5
    cz = (min(zs) + max(zs)) * 0.5
    norm_scale = target_height / max(1e-4, y_max - y_min)

    def norm_pt(p: List[float]) -> List[float]:
        # PMX is already left-handed (-Z forward, +Y up, -X right, +X left) matching NetEase SetModel
        return [
            (p[0] - cx) * norm_scale,
            (p[1] - y_min) * norm_scale,
            (p[2] - cz) * norm_scale,
        ]

    # Build 2048x2048 RGBA texture atlas from PMX materials
    n_mats = max(1, len(raw_mats))
    cols = math.ceil(math.sqrt(n_mats))
    rows = math.ceil(n_mats / cols)
    cell_w = atlas_size // cols
    cell_h = atlas_size // rows
    pad = 4
    atlas = Image.new("RGBA", (atlas_size, atlas_size), (0, 0, 0, 0))
    uv_rects: Dict[int, Tuple[float, float, float, float]] = {}

    for mi, mat in enumerate(raw_mats):
        tidx = mat["tex_idx"]
        tile = None
        if 0 <= tidx < len(pmx["textures"]):
            tp = os.path.join(pmx_dir, pmx["textures"][tidx].replace("\\", os.sep))
            if os.path.isfile(tp):
                try:
                    tile = Image.open(tp).convert("RGBA")
                except Exception:
                    tile = None
        diff_alpha = max(0.0, min(1.0, float(mat["diffuse"][3])))
        if tile is None:
            d = mat["diffuse"]
            rgba = tuple(int(max(0, min(255, c * 255))) for c in d[:4])
            tile = Image.new("RGBA", (64, 64), rgba)
        elif diff_alpha < 0.999:
            r_ch, g_ch, b_ch, a_ch = tile.split()
            a_ch = a_ch.point(lambda a: int(round(a * diff_alpha)))
            tile = Image.merge("RGBA", (r_ch, g_ch, b_ch, a_ch))
        c = mi % cols
        r = mi // cols
        x0 = c * cell_w + pad
        y0 = r * cell_h + pad
        tw = max(4, cell_w - pad * 2)
        th = max(4, cell_h - pad * 2)
        resized = tile.resize((tw, th), getattr(Image, "Resampling", Image).LANCZOS)
        if pad > 0 and tw > 0 and th > 0:
            atlas.paste(resized.crop((0, 0, tw, 1)).resize((tw, pad)), (x0, y0 - pad))
            atlas.paste(resized.crop((0, th - 1, tw, th)).resize((tw, pad)), (x0, y0 + th))
            atlas.paste(resized.crop((0, 0, 1, th)).resize((pad, th)), (x0 - pad, y0))
            atlas.paste(resized.crop((tw - 1, 0, tw, th)).resize((pad, th)), (x0 + tw, y0))
        atlas.paste(resized, (x0, y0))
        uv_rects[mi] = (
            (x0 + 0.5) / atlas_size,
            (y0 + 0.5) / atlas_size,
            max(1.0, tw - 1.0) / atlas_size,
            max(1.0, th - 1.0) / atlas_size,
        )

    # Collect per-material triangles (splitting shared vertices across materials)
    tri_raw_with_mat: List[Tuple[int, int, int, int]] = []
    cursor = 0
    for mi, mat in enumerate(raw_mats):
        cnt = mat["face_vert_count"]
        for k in range(0, cnt - 2, 3):
            if cursor + k + 2 >= len(raw_indices):
                break
            i0, i1, i2 = raw_indices[cursor + k], raw_indices[cursor + k + 1], raw_indices[cursor + k + 2]
            if i0 < len(raw_verts) and i1 < len(raw_verts) and i2 < len(raw_verts):
                tri_raw_with_mat.append((mi, i0, i1, i2))
        cursor += cnt

    # Build clean unique bone names & humanoid_map
    node_names: List[str] = []
    used_lower = set()
    for i, b in enumerate(raw_bones):
        nm = b["name"]
        clean = nm
        k = 1
        while clean.lower() in used_lower:
            clean = f"{nm}_{k}"
            k += 1
        used_lower.add(clean.lower())
        node_names.append(clean)

    humanoid_map: Dict[str, int] = {}
    for i, b in enumerate(raw_bones):
        canon = resolve_mmd_canon(b["name"])
        if canon and canon not in humanoid_map:
            humanoid_map[canon] = i

    parent_of = [b["parent"] if (0 <= b["parent"] < len(raw_bones) and b["parent"] != i) else -1 for i, b in enumerate(raw_bones)]
    core_keys = {
        "hips", "spine", "chest", "neck", "head",
        "leftShoulder", "leftUpperArm", "leftLowerArm", "leftHand",
        "rightShoulder", "rightUpperArm", "rightLowerArm", "rightHand",
        "leftUpperLeg", "leftLowerLeg", "leftFoot", "leftToes",
        "rightUpperLeg", "rightLowerLeg", "rightFoot", "rightToes",
    }
    keep_nodes = {nidx for k, nidx in humanoid_map.items() if k in core_keys}
    if not keep_nodes:
        keep_nodes = set(range(min(len(raw_bones), 24)))
    for bn in list(keep_nodes):
        cur = bn
        while cur != -1:
            keep_nodes.add(cur)
            cur = parent_of[cur]

    # Prune or merge bones if > 25 (so total with root <= 26)
    max_kept = 25
    if len(keep_nodes) > max_kept:
        core_node_set = {nidx for k, nidx in humanoid_map.items() if k in core_keys}
        optional_order = ("leftToes", "rightToes", "leftShoulder", "rightShoulder", "neck", "chest")
        optional_nodes = [humanoid_map[k] for k in optional_order if k in humanoid_map]
        # First prune non-core leaves, then optional core leaves
        while len(keep_nodes) > max_kept:
            kept_children: Dict[int, int] = {}
            for nidx in keep_nodes:
                p = parent_of[nidx]
                if p in keep_nodes:
                    kept_children[p] = kept_children.get(p, 0) + 1
            leaves = [n for n in keep_nodes if kept_children.get(n, 0) == 0]
            if not leaves:
                break
            non_core_leaves = [n for n in leaves if n not in core_node_set]
            if non_core_leaves:
                keep_nodes.remove(max(non_core_leaves))
                continue
            cand = next((n for n in optional_nodes if n in leaves), None)
            if cand is not None:
                keep_nodes.remove(cand)
            else:
                keep_nodes.remove(max(leaves))

    fallback_root = min(keep_nodes)
    bone_remap: Dict[int, str] = {}
    for i in range(len(raw_bones)):
        cur = i
        while cur != -1 and cur not in keep_nodes:
            cur = parent_of[cur]
        bone_remap[i] = node_names[cur] if cur != -1 else node_names[fallback_root]

    root_name = "jm3d_root" if "root" in used_lower else "root"
    skel_bones = [{
        "name": root_name,
        "parent": root_name,
        "initpos": [0.0, 0.0, 0.0],
        "initquaternion": [0.0, 0.0, 0.0, 1.0],
        "initscale": [1.0, 1.0, 1.0],
        "offmtx": mat4_to_offmtx(mat4_identity()),
    }]
    bone_world_mats: Dict[str, List[float]] = {root_name: mat4_identity()}
    bone_parents: Dict[str, str] = {root_name: root_name}
    base_transforms: Dict[str, Tuple[List[float], List[float], List[float]]] = {}

    children_of: Dict[int, List[int]] = {}
    roots: List[int] = []
    for nidx in sorted(keep_nodes):
        p = parent_of[nidx]
        if p == -1 or p not in keep_nodes:
            roots.append(nidx)
        else:
            children_of.setdefault(p, []).append(nidx)

    ordered: List[int] = []
    stk = list(reversed(roots))
    while stk:
        cur = stk.pop()
        ordered.append(cur)
        for ch in reversed(children_of.get(cur, [])):
            stk.append(ch)

    for nidx in ordered:
        bname = node_names[nidx]
        pidx = parent_of[nidx]
        pname = node_names[pidx] if (pidx != -1 and pidx in keep_nodes) else root_name
        bone_parents[bname] = pname
        pw = norm_pt(raw_bones[nidx]["pos"])
        pmat = bone_world_mats[pname]
        t_out = [pw[0] - pmat[12], pw[1] - pmat[13], pw[2] - pmat[14]]
        q_out = [0.0, 0.0, 0.0, 1.0]
        s_out = [1.0, 1.0, 1.0]
        wm_bind = mat4_mul(pmat, mat4_from_trs(t_out, q_out, s_out))
        bone_world_mats[bname] = wm_bind
        inv_bind = mat4_invert_rigid_or_affine(wm_bind)
        skel_bones.append({
            "name": bname,
            "parent": pname,
            "initpos": t_out,
            "initquaternion": q_out,
            "initscale": s_out,
            "offmtx": mat4_to_offmtx(inv_bind),
        })
        base_transforms[bname] = (t_out, q_out, s_out)

    # Convert vertices (split per (vertex_idx, material_idx)) and validate triangle winding against normals
    all_verts = []
    vert_cache: Dict[Tuple[int, int], int] = {}

    def _get_or_create_vert(vi: int, mi: int) -> int:
        key = (vi, mi)
        existing = vert_cache.get(key)
        if existing is not None:
            return existing
        rv = raw_verts[vi]
        ux, uy, uw, uh = uv_rects.get(mi, (0.0, 0.0, 1.0, 1.0))
        raw_u, raw_v = rv["uv"][0], rv["uv"][1]
        u = raw_u if 0.0 <= raw_u <= 1.0 else (raw_u % 1.0)
        v = raw_v if 0.0 <= raw_v <= 1.0 else (raw_v % 1.0)
        merged: Dict[str, float] = {}
        for bi, wv in rv["weights"]:
            kb = bone_remap.get(bi, node_names[fallback_root])
            merged[kb] = merged.get(kb, 0.0) + wv
        if not merged:
            merged[node_names[fallback_root]] = 1.0
        top4 = sorted(merged.items(), key=lambda x: -x[1])[:4]
        tot = sum(w for _, w in top4) or 1.0
        nx, ny, nz = rv["normal"]
        nl = math.sqrt(nx * nx + ny * ny + nz * nz) or 1.0
        idx = len(all_verts)
        all_verts.append({
            "pos": norm_pt(rv["pos"]),
            "normal": [nx / nl, ny / nl, nz / nl],
            "uvcoord": [ux + u * uw, uy + v * uh],
            "weight": [[kb, w / tot] for kb, w in top4],
        })
        vert_cache[key] = idx
        return idx

    tri_list: List[List[int]] = []
    tri_ds: List[bool] = []
    for mi, i0, i1, i2 in tri_raw_with_mat:
        v0 = _get_or_create_vert(i0, mi)
        v1 = _get_or_create_vert(i1, mi)
        v2 = _get_or_create_vert(i2, mi)
        p0, p1, p2 = all_verts[v0]["pos"], all_verts[v1]["pos"], all_verts[v2]["pos"]
        e1 = [p1[k] - p0[k] for k in range(3)]
        e2 = [p2[k] - p0[k] for k in range(3)]
        fn = [
            e1[1] * e2[2] - e1[2] * e2[1],
            e1[2] * e2[0] - e1[0] * e2[2],
            e1[0] * e2[1] - e1[1] * e2[0],
        ]
        n_avg = [all_verts[v0]["normal"][k] + all_verts[v1]["normal"][k] + all_verts[v2]["normal"][k] for k in range(3)]
        dot_n = fn[0] * n_avg[0] + fn[1] * n_avg[1] + fn[2] * n_avg[2]
        if dot_n < 0.0:
            tri_list.append([v0, v2, v1])
        else:
            tri_list.append([v0, v1, v2])
        tri_ds.append(bool(raw_mats[mi].get("double_sided", False)) if mi < len(raw_mats) else False)

    # Smooth front-facing head normals (nz < 0 outward) & verify y_min == 0.0 grounding
    if "head" in humanoid_map:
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

    # Generate default procedural humanoid animations + merge any VMD clips (15 FPS)
    anims = build_humanoid_animations(
        humanoid_map, node_names, base_transforms, bone_world_mats, bone_parents, is_unrigged=(not humanoid_map)
    )
    # Ensure idle-posed lowest vertex touches y == 0.0 (no floating)
    if "idle" in anims and all_verts:
        from vrm_glb_to_jm3dskin import apply_idle_pose_to_vertices
        posed_idle = apply_idle_pose_to_vertices(all_verts, skel_bones, anims.get("idle"))
        idle_min_y = min(v["pos"][1] for v in posed_idle)
        if abs(idle_min_y) > 1e-3:
            hips_bn = node_names[humanoid_map["hips"]] if "hips" in humanoid_map else root_name
            for tr in anims["idle"].get("animation", {}).get("tracks", []):
                if tr.get("bone") == hips_bn:
                    for kf in tr.get("keyframes", []):
                        kf["pos"][1] -= idle_min_y
    def _quat_norm(q: List[float]) -> List[float]:
        l = math.sqrt(sum(c * c for c in q)) or 1.0
        return [c / l for c in q]

    def _quat_slerp(q0: List[float], q1: List[float], t: float) -> List[float]:
        q0 = _quat_norm(q0)
        q1 = _quat_norm(q1)
        dot = sum(a * b for a, b in zip(q0, q1))
        if dot < 0.0:
            q1 = [-c for c in q1]
            dot = -dot
        if dot > 0.9995:
            return _quat_norm([a + t * (b - a) for a, b in zip(q0, q1)])
        theta_0 = math.acos(max(-1.0, min(1.0, dot)))
        theta = theta_0 * t
        sin_theta = math.sin(theta)
        sin_theta_0 = math.sin(theta_0)
        s0 = math.cos(theta) - dot * sin_theta / sin_theta_0
        s1 = sin_theta / sin_theta_0
        return _quat_norm([s0 * a + s1 * b for a, b in zip(q0, q1)])

    if vmd_clips:
        for clip_name, vmd_path in vmd_clips.items():
            vmd_tracks = parse_vmd(vmd_path)
            max_t = max((frames[-1][0] for frames in vmd_tracks.values() if frames), default=1.0)
            max_t = max(0.2, max_t)
            step = 1.0 / 15.0
            sample_times = []
            cur_t = 0.0
            while cur_t < max_t - 1e-4:
                sample_times.append(cur_t)
                cur_t += step
            sample_times.append(max_t)
            ne_tracks = []
            for mmd_bn, frames in vmd_tracks.items():
                canon = resolve_mmd_canon(mmd_bn)
                if not canon or canon not in humanoid_map or not frames:
                    continue
                target_bn = node_names[humanoid_map[canon]]
                bpos, bquat, bscale = base_transforms.get(target_bn, ([0.0, 0.0, 0.0], [0.0, 0.0, 0.0, 1.0], [1.0, 1.0, 1.0]))
                kfs = []
                prev_q = None
                fi = 0
                for st in sample_times:
                    while fi + 1 < len(frames) and frames[fi + 1][0] <= st:
                        fi += 1
                    f0 = frames[fi]
                    if fi + 1 < len(frames) and frames[fi + 1][0] > f0[0]:
                        f1 = frames[fi + 1]
                        alpha = max(0.0, min(1.0, (st - f0[0]) / (f1[0] - f0[0])))
                        dp = [f0[1][k] + alpha * (f1[1][k] - f0[1][k]) for k in range(3)]
                        dq = _quat_slerp(list(f0[2]), list(f1[2]), alpha)
                    else:
                        dp = list(f0[1])
                        dq = _quat_norm(list(f0[2]))
                    q_ne = quat_mul(dq, bquat)
                    if prev_q is not None and sum(a * b for a, b in zip(prev_q, q_ne)) < 0.0:
                        q_ne = [-c for c in q_ne]
                    prev_q = q_ne
                    kfs.append({
                        "time": float(st),
                        "pos": [bpos[0] + dp[0] * norm_scale, bpos[1] + dp[1] * norm_scale, bpos[2] + dp[2] * norm_scale],
                        "quaternion": q_ne,
                        "scale": list(bscale),
                    })
                ne_tracks.append({"bone": target_bn, "chanelMask": 3, "keyFramesSize": len(kfs), "keyframes": kfs})
            if ne_tracks:
                anims[clip_name] = make_anim_json(clip_name, max_t, ne_tracks)
    if vpd_path and os.path.isfile(vpd_path):
        vpd_poses = parse_vpd(vpd_path)
        vpd_tracks = []
        for mmd_bn, (dp, dq) in vpd_poses.items():
            canon = resolve_mmd_canon(mmd_bn)
            if not canon or canon not in humanoid_map:
                continue
            target_bn = node_names[humanoid_map[canon]]
            bpos, bquat, bscale = base_transforms.get(target_bn, ([0.0, 0.0, 0.0], [0.0, 0.0, 0.0, 1.0], [1.0, 1.0, 1.0]))
            dq_ne = _quat_norm(list(dq))
            kf = {
                "pos": [bpos[0] + dp[0] * norm_scale, bpos[1] + dp[1] * norm_scale, bpos[2] + dp[2] * norm_scale],
                "quaternion": quat_mul(dq_ne, bquat),
                "scale": list(bscale),
            }
            vpd_tracks.append({
                "bone": target_bn, "chanelMask": 3, "keyFramesSize": 2,
                "keyframes": [dict(kf, time=0.0), dict(kf, time=1.0)],
            })
        if vpd_tracks:
            anims["vpd_pose"] = make_anim_json("vpd_pose", 1.0, vpd_tracks)

    # Emit double-sided backfaces ONLY if not using DisableCulling material (disabled by default to avoid Z-fighting)
    final_tris = list(tri_list)
    backface_tris = 0

    # Write RP files
    models_dir = os.path.join(out_rp_dir, "models")
    for sub in ("skeleton", "mesh", "animation"):
        os.makedirs(os.path.join(models_dir, sub), exist_ok=True)
    tex_models_dir = os.path.join(out_rp_dir, "textures", "models")
    os.makedirs(tex_models_dir, exist_ok=True)

    atlas.save(os.path.join(tex_models_dir, f"{model_name}.png"), "PNG")
    expressions_map: Dict[str, str] = {}
    if "head" in humanoid_map:
        expressions_map = bake_expression_textures(
            atlas, tex_models_dir, model_name, raw_mats, uv_rects, all_verts, node_names[humanoid_map["head"]]
        )

    bb_min = [min(v["pos"][k] for v in all_verts) for k in range(3)]
    bb_max = [max(v["pos"][k] for v in all_verts) for k in range(3)]
    skel_rel = f"skeleton/{model_name}_skeleton.json"
    mesh_rel = f"mesh/{model_name}_mesh.json"
    with open(os.path.join(models_dir, skel_rel), "w", encoding="utf-8") as f:
        json.dump({"skeleton": skel_bones, "boundingbox": [bb_min, bb_max]}, f)
    with open(os.path.join(models_dir, mesh_rel), "w", encoding="utf-8") as f:
        json.dump({"mesh": [{"material": model_name, "indices": final_tris, "vertices": all_verts}]}, f)

    anim_map = {}
    for aname, adata in anims.items():
        arel = f"animation/{model_name}_{aname}.json"
        anim_map[aname] = arel
        with open(os.path.join(models_dir, arel), "w", encoding="utf-8") as f:
            json.dump(adata, f)

    arm_model_name, arm_anim_map = ("", {})
    arm_res = build_aligned_arm_model(
        all_verts, final_tris, humanoid_map, node_names, bone_world_mats, model_name, models_dir
    )
    if isinstance(arm_res, tuple):
        arm_model_name, arm_anim_map = arm_res
    elif arm_res:
        arm_model_name = arm_res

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
        "material": "jm3dskin_skeleton_emissive",
    }
    if arm_model_name:
        nm_data[model_name]["arm_model"] = arm_model_name
        nm_data[arm_model_name] = {
            "skeleton": f"skeleton/{arm_model_name}_skeleton.json",
            "mesh": f"mesh/{arm_model_name}_mesh.json",
            "animation": arm_anim_map,
            "texture": {"tex0": model_name},
            "material": "jm3dskin_skeleton_emissive",
        }
    with open(nm_path, "w", encoding="utf-8") as f:
        json.dump(nm_data, f, ensure_ascii=False, indent=4)

    bone_aliases = {}
    for k_canon, mmd_canon in {
        "root": "hips", "waist": "hips", "body": "spine", "head": "head",
        "leftArm": "leftUpperArm", "rightArm": "rightUpperArm",
        "leftLeg": "leftUpperLeg", "rightLeg": "rightUpperLeg",
        "leftItem": "leftHand", "rightItem": "rightHand",
    }.items():
        if mmd_canon in humanoid_map:
            bone_aliases[k_canon] = node_names[humanoid_map[mmd_canon]]

    return {
        "model_name": model_name,
        "vertices": len(all_verts),
        "triangles": len(final_tris),
        "backface_triangles": backface_tris,
        "bones": len(skel_bones),
        "animations": list(anim_map.keys()),
        "arm_model": arm_model_name,
        "bone_aliases": bone_aliases,
        "expressions": expressions_map,
    }


def main() -> int:
    parser = argparse.ArgumentParser(description="Convert MMD .pmx + .vmd to JM3DSkin pure-RP pack")
    parser.add_argument("--pmx", required=True, help="Path to .pmx file")
    parser.add_argument("--vmd", action="append", default=[], help="Optional clip=path.vmd (repeatable)")
    parser.add_argument("--vpd", default="", help="Optional .vpd static pose file")
    parser.add_argument("--out", required=True, help="Target resource pack directory")
    parser.add_argument("--name", required=True, help="Lowercase ASCII model_name")
    parser.add_argument("--atlas-size", type=int, default=2048, help="Texture atlas size (default 2048)")
    parser.add_argument("--pack-id", default="", help="Optional pack_id to scaffold full upload-ready RP pack")
    parser.add_argument("--pack-name", default="", help="Display name for generated pack")
    parser.add_argument("--author", default="MMDCreator", help="Author name")
    parser.add_argument("--category", default="anime", help="Skin category (default anime)")
    parser.add_argument("--preview-anim", default="", help="Optional wardrobe preview animation clip")
    parser.add_argument("--card-bg", default="", help="Optional wardrobe skin card background texture path")
    parser.add_argument("--card-cover", default="", help="Optional custom wardrobe card cover texture path")
    args = parser.parse_args()

    vmd_map = {}
    for item in args.vmd:
        if "=" in item:
            k, p = item.split("=", 1)
            vmd_map[k.strip().lower()] = p.strip()

    res = convert_pmx_to_jm3dskin(args.pmx, args.out, args.name.lower(), vmd_clips=vmd_map, vpd_path=args.vpd, atlas_size=args.atlas_size)
    if args.pack_id:
        pid = args.pack_id.strip().lower()
        pname = args.pack_name.strip() or pid
        scaffold_pack_metadata(
            args.out, pid, pname, args.author, args.category, res,
            preview_anim=args.preview_anim.strip(),
            card_bg=args.card_bg.strip(),
            card_cover=args.card_cover.strip(),
        )
        res["pack_id"] = pid
    print(json.dumps(res, ensure_ascii=False, indent=2))
    return 0


if __name__ == "__main__":
    sys.exit(main())
