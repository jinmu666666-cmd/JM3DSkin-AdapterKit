#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
Blender Headless Converter to JM3DSkin NetEase Skeletal Pack
=============================================================
Imports .vrm, .glb, .gltf (incl. Draco), .fbx, .obj, .usd/.usda/.usdc/.usdz,
or .blend in Blender, recovers external FBX textures, preserves skeletal skinning
weights (`export_apply=False` when an Armature exists), exports a clean temporary
.glb, and invokes `vrm_glb_to_jm3dskin.py`.

Explicitly rejects 3D printing formats (.stl / .3mf) with guidance.

Usage:
    "C:\\Program Files\\Blender Foundation\\Blender 5.2\\blender.exe" -b ^
        --python blender_to_jm3dskin.py -- ^
        --input model.fbx --out <rp_dir> --name my_anime_skin --pack-id my_pack
"""

from __future__ import annotations

import json
import os
import shutil
import struct
import subprocess
import sys
import tempfile

import bpy


def parse_args():
    argv = sys.argv
    if "--" in argv:
        argv = argv[argv.index("--") + 1:]
    else:
        argv = []
    import argparse
    p = argparse.ArgumentParser(description="Blender headless converter to JM3DSkin RP")
    p.add_argument("--input", required=True)
    p.add_argument("--out", required=True)
    p.add_argument("--name", required=True)
    p.add_argument("--max-tris", type=int, default=0, help="Max triangles (0 = lossless, default 0)")
    p.add_argument("--double-sided", choices=("auto", "all", "off"), default="off")
    p.add_argument("--pack-id", default="")
    p.add_argument("--pack-name", default="")
    p.add_argument("--author", default="JM3DSkinCreator")
    p.add_argument("--category", default="anime")
    p.add_argument("--preview-anim", default="")
    p.add_argument("--card-bg", default="")
    p.add_argument("--card-cover", default="")
    p.add_argument("--no-embedded-anims", action="store_true")
    p.add_argument("--prefer-embedded", action="store_true")
    p.add_argument("--anim-map", action="append", default=[])
    p.add_argument("--python-bin", default="", help="External Python 3 executable with Pillow installed")
    return p.parse_args(argv)


def recover_external_textures(input_path: str) -> None:
    """Relink missing bpy.data.images by basename from input_dir and textures/ subdirs, then pack."""
    base_dir = os.path.dirname(os.path.abspath(input_path))
    search_dirs = [
        base_dir,
        os.path.join(base_dir, "textures"),
        os.path.join(base_dir, "Textures"),
    ]
    index_by_name = {}
    for sd in search_dirs:
        if not os.path.isdir(sd):
            continue
        for dp, _, fns in os.walk(sd):
            for fn in fns:
                index_by_name.setdefault(fn.lower(), os.path.join(dp, fn))

    relinked = 0
    for img in bpy.data.images:
        if img.packed_file is not None:
            continue
        fp = bpy.path.abspath(img.filepath) if img.filepath else ""
        if fp and os.path.isfile(fp):
            continue
        cand_name = os.path.basename(fp or img.name).lower()
        if cand_name in index_by_name:
            img.filepath = index_by_name[cand_name]
            img.reload()
            relinked += 1
    if relinked or bpy.data.images:
        try:
            bpy.ops.file.pack_all()
        except Exception:
            pass


def _find_real_python(explicit_bin: str = "") -> str:
    """Find a real Python 3 executable, skipping Windows Store WindowsApps stubs."""
    if explicit_bin and explicit_bin.strip():
        return explicit_bin.strip()
    path_dirs = os.environ.get("PATH", "").split(os.pathsep)
    names = ("python.exe", "python3.exe", "python", "python3") if os.name == "nt" else ("python3", "python")
    for d in path_dirs:
        if not d or "windowsapps" in d.lower():
            continue
        for name in names:
            cand = os.path.join(d, name)
            if os.path.isfile(cand):
                try:
                    if os.path.getsize(cand) > 0:
                        return cand
                except OSError:
                    continue
    for name in ("python", "python3"):
        cand = shutil.which(name)
        if cand and "windowsapps" not in cand.lower():
            return cand
    return "python"


def _read_glb_json(path: str) -> dict:
    with open(path, "rb") as f:
        data = f.read()
    if len(data) < 20 or struct.unpack_from("<I", data, 0)[0] != 0x46546C67:
        return {}
    offset = 12
    while offset + 8 <= len(data):
        chunk_len, chunk_type = struct.unpack_from("<II", data, offset)
        offset += 8
        if chunk_type == 0x4E4F534A:
            return json.loads(data[offset:offset + chunk_len].decode("utf-8"))
        offset += chunk_len
    return {}


def _patch_glb_vrm_metadata(src_vrm_path: str, dst_glb_path: str) -> None:
    """Preserve VRM 0.x / 1.0 extensions from source .vrm into exported .glb so facing/humanoid/spring metadata is not lost."""
    src_gltf = _read_glb_json(src_vrm_path)
    src_exts = src_gltf.get("extensions", {})
    vrm_keys = [k for k in ("VRM", "VRMC_vrm", "VRMC_springBone") if k in src_exts]
    if not vrm_keys:
        return

    with open(dst_glb_path, "rb") as f:
        data = f.read()
    if len(data) < 20 or struct.unpack_from("<I", data, 0)[0] != 0x46546C67:
        return
    magic, version, _ = struct.unpack_from("<III", data, 0)
    offset = 12
    json_chunk = None
    rest_chunks = b""
    while offset + 8 <= len(data):
        chunk_len, chunk_type = struct.unpack_from("<II", data, offset)
        payload = data[offset + 8:offset + 8 + chunk_len]
        offset += 8 + chunk_len
        if chunk_type == 0x4E4F534A and json_chunk is None:
            json_chunk = json.loads(payload.decode("utf-8"))
        else:
            rest_chunks += struct.pack("<II", chunk_len, chunk_type) + payload
    if json_chunk is None:
        return

    src_node_names = [n.get("name", "") for n in src_gltf.get("nodes", [])]
    dst_node_map = {n.get("name", ""): i for i, n in enumerate(json_chunk.get("nodes", [])) if n.get("name")}
    src_mat_names = [m.get("name", "") for m in src_gltf.get("materials", [])]
    dst_mat_map = {m.get("name", ""): i for i, m in enumerate(json_chunk.get("materials", [])) if m.get("name")}

    def _remap_node(idx):
        if isinstance(idx, int) and 0 <= idx < len(src_node_names):
            nm = src_node_names[idx]
            if nm in dst_node_map:
                return dst_node_map[nm]
        return idx

    dst_exts = json_chunk.setdefault("extensions", {})
    used = json_chunk.setdefault("extensionsUsed", [])
    import copy
    for k in vrm_keys:
        ext_obj = copy.deepcopy(src_exts[k])
        if k == "VRM":
            for hb in ext_obj.get("humanoid", {}).get("humanBones", []):
                if "node" in hb:
                    hb["node"] = _remap_node(hb["node"])
            for grp in ext_obj.get("secondaryAnimation", {}).get("boneGroups", []):
                if "center" in grp and isinstance(grp["center"], int) and grp["center"] >= 0:
                    grp["center"] = _remap_node(grp["center"])
                if "bones" in grp:
                    grp["bones"] = [_remap_node(b) for b in grp["bones"]]
            # Remap materialProperties order by material name if possible
            if "materialProperties" in ext_obj and src_mat_names and dst_mat_map:
                new_mp = [{} for _ in json_chunk.get("materials", [])]
                for si, mp in enumerate(ext_obj["materialProperties"]):
                    if si < len(src_mat_names) and src_mat_names[si] in dst_mat_map:
                        new_mp[dst_mat_map[src_mat_names[si]]] = mp
                if any(new_mp):
                    ext_obj["materialProperties"] = new_mp
        elif k == "VRMC_vrm":
            for hb in ext_obj.get("humanoid", {}).get("humanBones", {}).values():
                if isinstance(hb, dict) and "node" in hb:
                    hb["node"] = _remap_node(hb["node"])
        elif k == "VRMC_springBone":
            for spr in ext_obj.get("springs", []):
                if "center" in spr and isinstance(spr["center"], int):
                    spr["center"] = _remap_node(spr["center"])
                for j in spr.get("joints", []):
                    if isinstance(j, dict) and "node" in j:
                        j["node"] = _remap_node(j["node"])
        dst_exts[k] = ext_obj
        if k not in used:
            used.append(k)

    json_bytes = json.dumps(json_chunk, ensure_ascii=False, separators=(",", ":")).encode("utf-8")
    pad = (4 - (len(json_bytes) % 4)) % 4
    json_bytes += b" " * pad
    out_body = struct.pack("<II", len(json_bytes), 0x4E4F534A) + json_bytes + rest_chunks
    total_len = 12 + len(out_body)
    with open(dst_glb_path, "wb") as f:
        f.write(struct.pack("<III", magic, version, total_len) + out_body)


def _prepare_mesh_for_modifier_apply(obj) -> None:
    """Make multi-user mesh single-user and clear shape keys so modifier_apply never throws RuntimeError."""
    if obj.data.users > 1:
        obj.data = obj.data.copy()
    if obj.data.shape_keys is not None:
        obj.shape_key_clear()


def _safe_apply_modifier(obj, mod_name: str) -> None:
    _prepare_mesh_for_modifier_apply(obj)
    bpy.context.view_layer.objects.active = obj
    try:
        bpy.ops.object.modifier_apply(modifier=mod_name)
    except RuntimeError:
        pass


def main():
    args = parse_args()
    ext = os.path.splitext(args.input)[1].lower()

    if ext in (".stl", ".3mf"):
        sys.stderr.write(
            f"[ERROR] 不支持 3D 打印格式 {ext}：STL/3MF 仅包含三角网格，不含骨骼权重与标准 UV 贴图。"
            "请先在 Blender 中重拓扑、展开 UV 并绘制/烘焙贴图后，导出为 .glb 或 .obj 再转换。\n"
            f"[ERROR] 3D printing format {ext} is not supported: STL/3MF lack skeletal weights and standard UV maps. "
            "Please retopologize, UV-unwrap, and bake textures in Blender, then export as .glb or .obj.\n"
        )
        sys.exit(2)

    bpy.ops.wm.read_factory_settings(use_empty=True)

    if ext in (".vrm", ".glb", ".gltf"):
        bpy.ops.import_scene.gltf(filepath=args.input)
    elif ext == ".fbx":
        bpy.ops.import_scene.fbx(filepath=args.input)
        recover_external_textures(args.input)
    elif ext == ".obj":
        bpy.ops.wm.obj_import(filepath=args.input)
        recover_external_textures(args.input)
    elif ext in (".usd", ".usda", ".usdc", ".usdz"):
        bpy.ops.wm.usd_import(filepath=args.input)
        recover_external_textures(args.input)
    elif ext == ".blend":
        bpy.ops.wm.open_mainfile(filepath=args.input)
    else:
        raise ValueError(f"Unsupported extension: {ext}")

    meshes = [o for o in bpy.data.objects if o.type == "MESH"]
    total_polys = sum(len(m.data.polygons) for m in meshes)
    if args.max_tris > 0 and total_polys > args.max_tris:
        ratio = max(0.05, min(1.0, float(args.max_tris) / float(total_polys)))
        for m in meshes:
            if len(m.data.polygons) < 4:
                continue
            mod = m.modifiers.new(name="JM3DDecimate", type="DECIMATE")
            mod.ratio = ratio
            _safe_apply_modifier(m, mod.name)

    has_armature = any(o.type == "ARMATURE" for o in bpy.data.objects)
    if has_armature:
        for m in meshes:
            for mod in list(m.modifiers):
                if mod.type == "ARMATURE":
                    continue
                if not mod.show_viewport:
                    m.modifiers.remove(mod)
                    continue
                _safe_apply_modifier(m, mod.name)

    with tempfile.NamedTemporaryFile(suffix=".glb", delete=False) as tf:
        tmp_glb = tf.name
    try:
        if has_armature:
            bpy.ops.export_scene.gltf(
                filepath=tmp_glb,
                export_format="GLB",
                export_apply=False,
                export_skins=True,
                export_animations=True,
            )
        else:
            bpy.ops.export_scene.gltf(
                filepath=tmp_glb,
                export_format="GLB",
                export_apply=True,
            )
        if ext == ".vrm":
            _patch_glb_vrm_metadata(args.input, tmp_glb)

        tools_dir = os.path.dirname(os.path.abspath(__file__))
        vrm_script = os.path.join(tools_dir, "vrm_glb_to_jm3dskin.py")
        has_pil = False
        try:
            import PIL  # noqa: F401
            has_pil = True
        except ImportError:
            has_pil = False

        if has_pil:
            if tools_dir not in sys.path:
                sys.path.insert(0, tools_dir)
            from vrm_glb_to_jm3dskin import convert_vrm_or_glb, scaffold_pack_metadata

            anim_map_dict = {}
            for item in args.anim_map:
                if "=" in item:
                    sk, dv = item.split("=", 1)
                    anim_map_dict[sk.strip()] = dv.strip()

            res = convert_vrm_or_glb(
                tmp_glb,
                args.out,
                args.name.lower(),
                max_tris=args.max_tris,
                double_sided=args.double_sided,
                import_embedded_anims=(not args.no_embedded_anims),
                prefer_embedded=args.prefer_embedded,
                clip_name_map=anim_map_dict,
            )
            if args.pack_id:
                pid = args.pack_id.strip().lower()
                pname = args.pack_name.strip() or pid
                scaffold_pack_metadata(
                    args.out,
                    pid,
                    pname,
                    args.author,
                    args.category,
                    res,
                    preview_anim=args.preview_anim.strip(),
                    card_bg=args.card_bg.strip(),
                    card_cover=args.card_cover.strip(),
                )
                res["pack_id"] = pid
            print("BLENDER_CONVERT_OK:", json.dumps(res, ensure_ascii=False))
        else:
            py_bin = _find_real_python(args.python_bin)
            cmd = [
                py_bin, "-X", "utf8", vrm_script,
                "--input", tmp_glb,
                "--out", args.out,
                "--name", args.name.lower(),
                "--max-tris", str(args.max_tris),
                "--double-sided", args.double_sided,
                "--author", args.author,
                "--category", args.category,
            ]
            if args.pack_id:
                cmd.extend(["--pack-id", args.pack_id.strip().lower()])
            if args.pack_name:
                cmd.extend(["--pack-name", args.pack_name.strip()])
            if args.preview_anim:
                cmd.extend(["--preview-anim", args.preview_anim.strip()])
            if args.card_bg:
                cmd.extend(["--card-bg", args.card_bg.strip()])
            if args.card_cover:
                cmd.extend(["--card-cover", args.card_cover.strip()])
            if args.no_embedded_anims:
                cmd.append("--no-embedded-anims")
            if args.prefer_embedded:
                cmd.append("--prefer-embedded")
            for am in args.anim_map:
                cmd.extend(["--anim-map", am])
            proc = subprocess.run(cmd, capture_output=True, text=True, encoding="utf-8", errors="replace")
            if proc.stdout:
                print(proc.stdout)
            if proc.returncode != 0:
                if proc.stderr:
                    sys.stderr.write(proc.stderr)
                sys.exit(proc.returncode)
            print("BLENDER_CONVERT_OK")
    finally:
        if os.path.isfile(tmp_glb):
            os.remove(tmp_glb)


if __name__ == "__main__":
    try:
        main()
    except SystemExit:
        raise
    except Exception as exc:
        sys.stderr.write(f"[ERROR] blender_to_jm3dskin failed: {exc}\n")
        sys.exit(1)
