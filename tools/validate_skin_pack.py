#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
JM3DSkin Skin Pack Validator (Pure Python 3 Stdlib)
===================================================
Validates JM3DSkin pure-RP skin packs, built-in RP, and AdapterKit templates:
1. Pure ASCII & asset lowercase path rules (allowing standard zh_CN.lang / en_US.lang / README.*)
2. UTF-8 & JSON syntax for all .json files
3. manifest.json structure, UUIDv4 format, and cross-pack UUID uniqueness
4. modconfigs/jm3dskin_packs/<pack_id>.json against locked schema_version=1
5. texts/zh_CN.lang dual-hash registration (jm3dskin.h1.XXXX & jm3dskin.h2.XXXX)
   matching JM3DSkinScripts/common/schema.py 100%
6. Referenced geometry identifiers, netease_models.json keys, and PNG IHDR integrity

Usage:
    python -X utf8 validate_skin_pack.py --target <pack_dir> [<pack_dir2> ...]
"""

from __future__ import annotations

import argparse
import json
import os
import re
import struct
import sys
from typing import Dict, List, Optional, Set, Tuple


UUID_V4_RE = re.compile(
    r"^[0-9a-f]{8}-[0-9a-f]{4}-4[0-9a-f]{3}-[89ab][0-9a-f]{3}-[0-9a-f]{12}$",
    re.IGNORECASE,
)
PACK_ID_RE = re.compile(r"^[a-z0-9_.-]{3,48}$")
SKIN_ID_RE = re.compile(r"^[a-z0-9_.-]{2,48}$")

VALID_CATEGORIES = ("character", "anime", "mecha", "fantasy", "animal", "meme", "custom")
VALID_ENGINES = ("bedrock_geo", "skeleton")
VALID_EMOTE_ENGINES = ("bedrock_geo", "skeleton", "both")
VALID_SLOTS = (
    "head_top",
    "face",
    "back",
    "waist",
    "left_hand",
    "right_hand",
    "shoulder_l",
    "shoulder_r",
)

CASE_EXCEPTIONS = {"README.md", "README.txt"}
LANG_FILE_RE = re.compile(r"^[a-z]{2,3}(?:[_-][A-Za-z0-9]{2,8})*\.lang$")
MAX_TEXTURE_DIM_WARN = 2048
MAX_GEO_CUBES_WARN = 1500
MAX_MESH_TRIS_WARN = 15000


def compute_dual_hash_slots(pack_id: str) -> Tuple[str, str]:
    """Exact match of JM3DSkinScripts/common/schema.py compute_dual_hash_slots."""
    pid = pack_id.encode("utf-8")
    h1 = 0x811C9DC5
    h2 = 0x9E3779B9
    for b in pid:
        h1 = ((h1 ^ b) * 0x01000193) & 0xFFFFFFFF
        h2 = ((h2 ^ b) * 0x85EBCA6B) & 0xFFFFFFFF
    h2 = (h2 ^ (h2 >> 13)) & 0xFFFFFFFF
    return ("%04d" % (h1 & 1023), "%04d" % (h2 & 1023))


def is_ascii(text: str) -> bool:
    try:
        text.encode("ascii")
        return True
    except UnicodeEncodeError:
        return False


def is_unsafe_rel_path(p: object) -> Optional[str]:
    if not isinstance(p, str) or not p:
        return None
    if "\\" in p:
        return f"Backslash '\\\\' not allowed in asset path {p!r} (use '/')"
    if p.startswith("/") or (len(p) >= 2 and p[1] == ":"):
        return f"Absolute path not allowed: {p!r}"
    parts = [seg for seg in p.split("/") if seg]
    if ".." in parts:
        return f"Path traversal '..' not allowed: {p!r}"
    return None


def read_json_utf8(path: str) -> Tuple[Optional[object], Optional[str]]:
    try:
        with open(path, "rb") as f:
            text = f.read().decode("utf-8-sig")
    except UnicodeDecodeError as exc:
        return None, f"Invalid UTF-8: {exc}"
    except OSError as exc:
        return None, f"Cannot read file: {exc}"
    try:
        return json.loads(text), None
    except json.JSONDecodeError as exc:
        return None, f"JSON syntax error line {exc.lineno} col {exc.colno}: {exc.msg}"


def check_png_header(path: str) -> Tuple[Optional[str], Optional[Tuple[int, int]]]:
    try:
        with open(path, "rb") as f:
            hdr = f.read(26)
    except OSError as exc:
        return f"Cannot read PNG: {exc}", None
    if len(hdr) < 26 or hdr[:8] != b"\x89PNG\r\n\x1a\n" or hdr[12:16] != b"IHDR":
        return "Invalid PNG signature or IHDR", None
    width, height, bit_depth, color_type = struct.unpack(">IIBB", hdr[16:26])
    if width <= 0 or height <= 0:
        return f"Invalid PNG dimensions {width}x{height}", None
    if color_type not in (2, 3, 4, 6):
        return f"Unsupported PNG color_type={color_type}", None
    return None, (width, height)


def validate_manifest(manifest_path: str, seen_uuids: Dict[str, str]) -> List[str]:
    errors: List[str] = []
    data, err = read_json_utf8(manifest_path)
    if err:
        return [f"manifest.json: {err}"]
    if not isinstance(data, dict):
        return ["manifest.json root must be a JSON object"]

    if data.get("format_version") not in (1, 2):
        errors.append("manifest.json format_version must be 1 or 2")

    header = data.get("header")
    if not isinstance(header, dict):
        errors.append("manifest.json missing header object")
    else:
        huuid = header.get("uuid")
        if not isinstance(huuid, str) or not UUID_V4_RE.match(huuid):
            errors.append(f"manifest.json header.uuid is not a valid UUIDv4: {huuid!r}")
        else:
            low = huuid.lower()
            if low in seen_uuids:
                errors.append(f"Duplicate UUID {huuid} (also in {seen_uuids[low]})")
            else:
                seen_uuids[low] = manifest_path
        ver = header.get("version")
        if not (isinstance(ver, list) and len(ver) == 3 and all(isinstance(x, int) and not isinstance(x, bool) for x in ver)):
            errors.append("manifest.json header.version must be [major, minor, patch]")

    modules = data.get("modules")
    if not isinstance(modules, list) or not modules:
        errors.append("manifest.json modules must be a non-empty array")
    else:
        for idx, mod in enumerate(modules):
            if not isinstance(mod, dict):
                errors.append(f"manifest.json modules[{idx}] must be an object")
                continue
            muuid = mod.get("uuid")
            if not isinstance(muuid, str) or not UUID_V4_RE.match(muuid):
                errors.append(f"manifest.json modules[{idx}].uuid is not a valid UUIDv4: {muuid!r}")
            else:
                low = muuid.lower()
                if low in seen_uuids:
                    errors.append(f"Duplicate UUID {muuid} (also in {seen_uuids[low]})")
                else:
                    seen_uuids[low] = manifest_path
    deps = data.get("dependencies")
    if deps is not None:
        if not isinstance(deps, list):
            errors.append("manifest.json dependencies must be an array")
        else:
            for idx, dep in enumerate(deps):
                if not isinstance(dep, dict):
                    errors.append(f"manifest.json dependencies[{idx}] must be an object")
                    continue
                duuid = dep.get("uuid")
                if duuid is not None and (not isinstance(duuid, str) or not UUID_V4_RE.match(duuid)):
                    errors.append(f"manifest.json dependencies[{idx}].uuid is not a valid UUIDv4: {duuid!r}")
                dver = dep.get("version")
                if dver is not None and not (isinstance(dver, list) and len(dver) == 3 and all(isinstance(x, int) and not isinstance(x, bool) for x in dver)):
                    errors.append(f"manifest.json dependencies[{idx}].version must be [major, minor, patch]")
    return errors


def collect_geo_identifiers(pack_dir: str) -> Set[str]:
    ids: Set[str] = set()
    models_dir = os.path.join(pack_dir, "models")
    if not os.path.isdir(models_dir):
        return ids
    for root, _, files in os.walk(models_dir):
        for fn in files:
            if fn.endswith(".geo.json"):
                data, err = read_json_utf8(os.path.join(root, fn))
                if err or not isinstance(data, dict):
                    continue
                geos = data.get("minecraft:geometry")
                if not isinstance(geos, list):
                    continue
                for entry in geos:
                    if isinstance(entry, dict):
                        desc = entry.get("description")
                        if isinstance(desc, dict) and isinstance(desc.get("identifier"), str):
                            ids.add(desc["identifier"])
    return ids


def collect_netease_models(pack_dir: str) -> Set[str]:
    nm_path = os.path.join(pack_dir, "models", "netease_models.json")
    if not os.path.isfile(nm_path):
        return set()
    data, err = read_json_utf8(nm_path)
    if err or not isinstance(data, dict):
        return set()
    return set(data.keys())


def safe_join_under(base_dir: str, rel_path: str) -> Optional[str]:
    if not isinstance(rel_path, str) or not rel_path:
        return None
    if is_unsafe_rel_path(rel_path):
        return None
    base_real = os.path.realpath(base_dir)
    target_real = os.path.realpath(os.path.join(base_real, *rel_path.split("/")))
    if target_real != base_real and not target_real.startswith(base_real + os.sep):
        return None
    return target_real


def texture_exists(pack_dir: str, tex_rel: object) -> bool:
    if not isinstance(tex_rel, str) or not tex_rel:
        return False
    if is_unsafe_rel_path(tex_rel):
        return False
    norm = tex_rel
    if not norm.endswith(".png"):
        norm += ".png"
    full = safe_join_under(pack_dir, norm)
    return bool(full and os.path.isfile(full))


def _check_asset_path_field(
    errors: List[str],
    ctx: str,
    val: object,
    required_str: bool = False,
) -> Optional[str]:
    if val is None:
        if required_str:
            errors.append(f"{ctx} must be a non-empty string")
        return None
    if not isinstance(val, str):
        errors.append(f"{ctx} must be a string")
        return None
    perr = is_unsafe_rel_path(val)
    if perr:
        errors.append(f"{ctx}: {perr}")
        return None
    return val


def validate_pack_config(
    cfg_path: str,
    pack_dir: str,
    geo_ids: Set[str],
    skel_models: Set[str],
    is_template: bool,
) -> Tuple[List[str], List[str], Optional[str]]:
    errors: List[str] = []
    warnings: List[str] = []
    data, err = read_json_utf8(cfg_path)
    if err:
        return [f"{cfg_path}: {err}"], warnings, None
    if not isinstance(data, dict):
        return [f"{cfg_path}: root must be a JSON object"], warnings, None

    sv = data.get("schema_version")
    if isinstance(sv, bool) or sv != 1:
        errors.append(f"{cfg_path}: schema_version must be 1")

    if "min_api_version" in data and data.get("min_api_version") is not None:
        raw_min_api = data.get("min_api_version")
        if isinstance(raw_min_api, bool) or not isinstance(raw_min_api, (int, float)):
            errors.append(f"{cfg_path}: invalid min_api_version {raw_min_api!r}")
        elif int(raw_min_api) > 11:
            errors.append(f"{cfg_path}: requires min_api_version {int(raw_min_api)} (current API_VERSION=11)")

    pack_id = data.get("pack_id", "")
    if not isinstance(pack_id, str) or not PACK_ID_RE.match(pack_id):
        errors.append(f"{cfg_path}: invalid pack_id {pack_id!r} (must match ^[a-z0-9_.-]{{3,48}}$)")
    else:
        expected_fn = f"{pack_id}.json"
        if os.path.basename(cfg_path) != expected_fn:
            errors.append(f"{cfg_path}: filename must be {expected_fn}")

    for req in ("name", "author"):
        if not isinstance(data.get(req), str) or not data[req].strip():
            errors.append(f"{cfg_path}: missing required field '{req}'")

    cat = data.get("category", "custom") if data.get("category") is not None else "custom"
    if not isinstance(cat, str) or cat not in VALID_CATEGORIES:
        errors.append(f"{cfg_path}: invalid category {cat!r}")

    if "icon" in data and data.get("icon") is not None:
        _check_asset_path_field(errors, f"{cfg_path}: icon", data.get("icon"))

    if "event_actions" in data and data.get("event_actions") is not None:
        if not isinstance(data.get("event_actions"), (dict, list)):
            errors.append(f"{cfg_path}: 'event_actions' must be an object or list")

    skins = data.get("skins", [])
    if not isinstance(skins, list):
        errors.append(f"{cfg_path}: 'skins' must be a list")
        skins = []

    nm_path = os.path.join(pack_dir, "models", "netease_models.json")
    nm_anims_by_model: Dict[str, Set[str]] = {}
    if not is_template and os.path.isfile(nm_path):
        nm_raw, nm_err = read_json_utf8(nm_path)
        if not nm_err and isinstance(nm_raw, dict):
            for mn_k, mv in nm_raw.items():
                if isinstance(mv, dict) and isinstance(mv.get("animation"), dict):
                    nm_anims_by_model[mn_k] = set(mv["animation"].keys())

    seen_skins: Set[str] = set()
    for idx, skin in enumerate(skins):
        if not isinstance(skin, dict):
            errors.append(f"{cfg_path}: skins[{idx}] must be an object")
            continue
        sid = skin.get("skin_id", "")
        if not isinstance(sid, str) or not SKIN_ID_RE.match(sid):
            errors.append(f"{cfg_path}: skins[{idx}].skin_id {sid!r} invalid")
        elif sid in seen_skins:
            errors.append(f"{cfg_path}: duplicate skin_id {sid!r}")
        else:
            seen_skins.add(sid)

        eng = skin.get("engine", "bedrock_geo")
        if not isinstance(eng, str) or eng not in VALID_ENGINES:
            errors.append(f"{cfg_path}: skins[{idx}].engine {eng!r} invalid")
            continue

        if eng == "bedrock_geo":
            geo = skin.get("geometry")
            tex = _check_asset_path_field(errors, f"{cfg_path}: skins[{idx}] ({sid}).texture", skin.get("texture"), required_str=True)
            if not isinstance(geo, str) or not geo.strip():
                errors.append(f"{cfg_path}: skins[{idx}] ({sid}) missing 'geometry'")
            elif not is_template and geo not in geo_ids:
                warnings.append(f"{cfg_path}: skins[{idx}] geometry {geo!r} not found in models/**/*.geo.json")
            if tex is not None and not tex.strip():
                errors.append(f"{cfg_path}: skins[{idx}] ({sid}) missing 'texture'")
            elif tex and not is_template and not texture_exists(pack_dir, tex):
                errors.append(f"{cfg_path}: skins[{idx}] texture {tex!r} PNG not found")
        elif eng == "skeleton":
            mn = skin.get("model_name")
            if not isinstance(mn, str) or not mn.strip():
                errors.append(f"{cfg_path}: skins[{idx}] ({sid}) missing 'model_name'")
            elif not is_template and mn not in skel_models:
                errors.append(f"{cfg_path}: skins[{idx}] model_name {mn!r} not found in models/netease_models.json")
            sk_anims = skin.get("animations")
            if sk_anims is not None:
                if isinstance(sk_anims, dict):
                    clip_names = [str(v) for v in sk_anims.values() if isinstance(v, str) and v]
                elif isinstance(sk_anims, list):
                    clip_names = [str(v) for v in sk_anims if isinstance(v, str) and v]
                else:
                    errors.append(f"{cfg_path}: skins[{idx}] ({sid}) 'animations' must be a dict or list")
                    clip_names = []
                if not is_template and isinstance(mn, str) and mn in nm_anims_by_model:
                    reg_clips = nm_anims_by_model[mn]
                    for cn in clip_names:
                        if cn not in reg_clips:
                            warnings.append(f"{cfg_path}: skins[{idx}] ({sid}) animation '{cn}' not found in netease_models.json['{mn}']['animation']")

        for opt_k in ("preview_anim", "preview_bg", "card_bg", "card_cover", "preview_texture", "icon", "material", "material_preset"):
            if opt_k in skin and skin[opt_k] is not None:
                if opt_k in ("preview_bg", "card_bg", "card_cover", "preview_texture", "icon"):
                    _check_asset_path_field(errors, f"{cfg_path}: skins[{idx}] ({sid}).{opt_k}", skin[opt_k])
                elif not isinstance(skin[opt_k], str):
                    errors.append(f"{cfg_path}: skins[{idx}] ({sid}) '{opt_k}' must be a string")

        # v8/v9/v11 schema field validations
        for bool_k in ("hidden_in_wardrobe", "engine_only"):
            if bool_k in skin and skin[bool_k] is not None and not isinstance(skin[bool_k], bool):
                errors.append(f"{cfg_path}: skins[{idx}] ({sid}).{bool_k} must be a boolean")

        if "hitbox" in skin and skin["hitbox"] is not None:
            hb = skin["hitbox"]
            if (
                not isinstance(hb, list)
                or len(hb) != 2
                or any(isinstance(x, bool) or not isinstance(x, (int, float)) or float(x) <= 0.0 for x in hb)
            ):
                errors.append(f"{cfg_path}: skins[{idx}] ({sid}).hitbox must be [width, height] positive numbers")

        if "carried_height" in skin and skin["carried_height"] is not None:
            ch = skin["carried_height"]
            if isinstance(ch, bool) or not isinstance(ch, (int, float)):
                errors.append(f"{cfg_path}: skins[{idx}] ({sid}).carried_height must be a number")

        for dict_k in ("bone_aliases", "first_person_config", "showcase", "meta", "item_bindings", "first_person_arm", "expressions", "tuning_defaults", "hand_bindings", "market_meta"):
            if dict_k in skin and skin[dict_k] is not None and not isinstance(skin[dict_k], dict):
                errors.append(f"{cfg_path}: skins[{idx}] ({sid}).{dict_k} must be an object")

        fpc = skin.get("first_person_config")
        if isinstance(fpc, dict):
            if "fov" in fpc and fpc["fov"] is not None:
                fov = fpc["fov"]
                if isinstance(fov, bool) or not isinstance(fov, (int, float)):
                    errors.append(f"{cfg_path}: skins[{idx}] ({sid}).first_person_config.fov must be a number")
            if "fp_hide_bones" in fpc and fpc["fp_hide_bones"] is not None and not isinstance(fpc["fp_hide_bones"], list):
                errors.append(f"{cfg_path}: skins[{idx}] ({sid}).first_person_config.fp_hide_bones must be a list")

        sc = skin.get("showcase")
        if isinstance(sc, dict):
            for sc_path_k in ("card_bg", "card_cover"):
                if sc_path_k in sc and sc[sc_path_k] is not None:
                    _check_asset_path_field(errors, f"{cfg_path}: skins[{idx}] ({sid}).showcase.{sc_path_k}", sc[sc_path_k])

        for list_k in ("parts", "variants", "auto_rules", "action_rules"):
            if list_k in skin and skin[list_k] is not None and not isinstance(skin[list_k], list):
                errors.append(f"{cfg_path}: skins[{idx}] ({sid}).{list_k} must be a list")

        if isinstance(skin.get("variants"), list):
            for vidx, var in enumerate(skin["variants"]):
                if not isinstance(var, dict):
                    errors.append(f"{cfg_path}: skins[{idx}].variants[{vidx}] must be an object")
                    continue
                vtex = _check_asset_path_field(errors, f"{cfg_path}: skins[{idx}].variants[{vidx}].texture", var.get("texture"))
                if vtex and not is_template:
                    if eng == "bedrock_geo" and not texture_exists(pack_dir, vtex):
                        errors.append(f"{cfg_path}: skins[{idx}].variants[{vidx}] texture {vtex!r} PNG not found")
                    elif eng == "skeleton" and not (texture_exists(pack_dir, vtex) or texture_exists(pack_dir, f"textures/models/{vtex}")):
                        errors.append(f"{cfg_path}: skins[{idx}].variants[{vidx}] texture {vtex!r} PNG not found")

    series_list = data.get("series", [])
    if not isinstance(series_list, list):
        errors.append(f"{cfg_path}: 'series' must be a list")
    else:
        seen_sr = set()
        for sidx, sr in enumerate(series_list):
            if not isinstance(sr, dict):
                errors.append(f"{cfg_path}: series[{sidx}] must be an object")
                continue
            srid = sr.get("series_id", "")
            if not isinstance(srid, str) or not SKIN_ID_RE.match(srid):
                errors.append(f"{cfg_path}: series[{sidx}].series_id {srid!r} invalid")
            elif srid in seen_sr:
                errors.append(f"{cfg_path}: duplicate series_id {srid!r}")
            else:
                seen_sr.add(srid)
            for opt_sk in ("icon", "card_bg"):
                if opt_sk in sr and sr[opt_sk]:
                    sv_path = _check_asset_path_field(errors, f"{cfg_path}: series[{sidx}].{opt_sk}", sr[opt_sk])
                    if sv_path and not is_template and not texture_exists(pack_dir, sv_path):
                        warnings.append(f"{cfg_path}: series[{sidx}] {opt_sk} {sv_path!r} PNG not found")

    accs = data.get("accessories", [])
    if not isinstance(accs, list):
        errors.append(f"{cfg_path}: 'accessories' must be a list")
        accs = []
    for idx, acc in enumerate(accs):
        if not isinstance(acc, dict):
            errors.append(f"{cfg_path}: accessories[{idx}] must be an object")
            continue
        aid = acc.get("accessory_id", "")
        slot = acc.get("slot", "")
        if not isinstance(aid, str) or not SKIN_ID_RE.match(aid):
            errors.append(f"{cfg_path}: accessories[{idx}].accessory_id {aid!r} invalid")
        if not isinstance(slot, str) or slot not in VALID_SLOTS:
            errors.append(f"{cfg_path}: accessories[{idx}].slot {slot!r} invalid")
        aeng = acc.get("engine", "bedrock_geo")
        if not isinstance(aeng, str) or aeng not in VALID_ENGINES:
            errors.append(f"{cfg_path}: accessories[{idx}].engine {aeng!r} invalid")
        elif aeng == "bedrock_geo":
            ageo = acc.get("geometry")
            atex = _check_asset_path_field(errors, f"{cfg_path}: accessories[{idx}] ({aid}).texture", acc.get("texture"), required_str=True)
            if not isinstance(ageo, str) or not ageo.strip():
                errors.append(f"{cfg_path}: accessories[{idx}] ({aid}) missing 'geometry'")
            elif not is_template and ageo not in geo_ids:
                warnings.append(f"{cfg_path}: accessories[{idx}] geometry {ageo!r} not found in models/**/*.geo.json")
            if atex is not None and not atex.strip():
                errors.append(f"{cfg_path}: accessories[{idx}] ({aid}) missing 'texture'")
            elif atex and not is_template and not texture_exists(pack_dir, atex):
                errors.append(f"{cfg_path}: accessories[{idx}] texture {atex!r} PNG not found")
        elif aeng == "skeleton":
            amn = acc.get("model_name")
            if not isinstance(amn, str) or not amn.strip():
                errors.append(f"{cfg_path}: accessories[{idx}] ({aid}) missing 'model_name'")
            elif not is_template and amn not in skel_models:
                errors.append(f"{cfg_path}: accessories[{idx}] model_name {amn!r} not found in models/netease_models.json")
        for opt_ak in ("preview_texture", "icon"):
            if opt_ak in acc and acc[opt_ak] is not None:
                aprev = _check_asset_path_field(errors, f"{cfg_path}: accessories[{idx}] ({aid}).{opt_ak}", acc[opt_ak])
                if aprev and not is_template and not texture_exists(pack_dir, aprev):
                    warnings.append(f"{cfg_path}: accessories[{idx}] {opt_ak} {aprev!r} PNG not found")

    emotes = data.get("emotes", [])
    if not isinstance(emotes, list):
        errors.append(f"{cfg_path}: 'emotes' must be a list")
        emotes = []
    for idx, emo in enumerate(emotes):
        if not isinstance(emo, dict):
            errors.append(f"{cfg_path}: emotes[{idx}] must be an object")
            continue
        eid = emo.get("emote_id", "")
        eeng = emo.get("engine", "both")
        if not isinstance(eid, str) or not SKIN_ID_RE.match(eid):
            errors.append(f"{cfg_path}: emotes[{idx}].emote_id {eid!r} invalid")
        if not isinstance(eeng, str) or eeng not in VALID_EMOTE_ENGINES:
            errors.append(f"{cfg_path}: emotes[{idx}].engine {eeng!r} invalid")
        else:
            eanim = emo.get("animation")
            eskel = emo.get("skeleton_anim")
            has_geo_anim = isinstance(eanim, str) and bool(eanim.strip())
            has_skel_anim = isinstance(eskel, str) and bool(eskel.strip())
            if eeng == "bedrock_geo" and not has_geo_anim:
                errors.append(f"{cfg_path}: emotes[{idx}] ({eid}) missing 'animation'")
            elif eeng == "skeleton" and not has_skel_anim:
                errors.append(f"{cfg_path}: emotes[{idx}] ({eid}) missing 'skeleton_anim'")
            elif eeng == "both" and not (has_geo_anim or has_skel_anim):
                errors.append(f"{cfg_path}: emotes[{idx}] ({eid}) requires 'animation' or 'skeleton_anim'")
        if "icon" in emo and emo["icon"] is not None:
            eicon = _check_asset_path_field(errors, f"{cfg_path}: emotes[{idx}] ({eid}).icon", emo["icon"])
            if eicon and not is_template and not texture_exists(pack_dir, eicon):
                warnings.append(f"{cfg_path}: emotes[{idx}] icon {eicon!r} PNG not found")

    if "entity_bindings" in data and data.get("entity_bindings") is not None:
        ebinds = data.get("entity_bindings")
        if not isinstance(ebinds, list):
            errors.append(f"{cfg_path}: 'entity_bindings' must be a list")
        else:
            for eidx, eb in enumerate(ebinds):
                if not isinstance(eb, dict):
                    errors.append(f"{cfg_path}: entity_bindings[{eidx}] must be an object")
                    continue
                etype = eb.get("entity_type")
                if not isinstance(etype, str) or not etype.strip():
                    errors.append(f"{cfg_path}: entity_bindings[{eidx}] missing non-empty 'entity_type'")
                eskin = eb.get("skin_id")
                emname = eb.get("model_name")
                if not (isinstance(eskin, str) and eskin.strip()) and not (isinstance(emname, str) and emname.strip()):
                    errors.append(f"{cfg_path}: entity_bindings[{eidx}] requires 'skin_id' or 'model_name'")
                if "hitbox" in eb and eb["hitbox"] is not None:
                    ehb = eb["hitbox"]
                    if (
                        not isinstance(ehb, list)
                        or len(ehb) != 2
                        or any(isinstance(x, bool) or not isinstance(x, (int, float)) or float(x) <= 0.0 for x in ehb)
                    ):
                        errors.append(f"{cfg_path}: entity_bindings[{eidx}].hitbox must be [width, height] positive numbers")
                for opt_ek in ("name_exact", "name_contains", "tag", "model_name"):
                    if opt_ek in eb and eb[opt_ek] is not None and not isinstance(eb[opt_ek], str):
                        errors.append(f"{cfg_path}: entity_bindings[{eidx}].{opt_ek} must be a string")

    return errors, warnings, pack_id if isinstance(pack_id, str) else None


def validate_lang_registration(pack_dir: str, pack_id: str) -> Tuple[List[str], List[str]]:
    errors: List[str] = []
    warnings: List[str] = []
    lang_path = os.path.join(pack_dir, "texts", "zh_CN.lang")
    if not os.path.isfile(lang_path):
        return [f"Missing texts/zh_CN.lang for dual-hash registration of '{pack_id}'"], warnings
    try:
        with open(lang_path, "rb") as f:
            content = f.read().decode("utf-8-sig")
    except (UnicodeDecodeError, OSError) as exc:
        return [f"Cannot read texts/zh_CN.lang as UTF-8: {exc}"], warnings

    s1, s2 = compute_dual_hash_slots(pack_id)
    k1 = f"jm3dskin.h1.{s1}={pack_id}"
    k2 = f"jm3dskin.h2.{s2}={pack_id}"
    lines = {line.strip() for line in content.splitlines() if line.strip() and not line.strip().startswith("#")}
    if k1 not in lines:
        errors.append(f"texts/zh_CN.lang missing exact dual-hash line: {k1}")
    if k2 not in lines:
        errors.append(f"texts/zh_CN.lang missing exact dual-hash line: {k2}")

    en_path = os.path.join(pack_dir, "texts", "en_US.lang")
    if not os.path.isfile(en_path):
        warnings.append("Missing texts/en_US.lang (recommended fallback for non-zh_CN clients)")
    return errors, warnings


def validate_pack(pack_dir: str, seen_uuids: Dict[str, str], is_template: bool = False) -> Tuple[List[str], List[str]]:
    errors: List[str] = []
    warnings: List[str] = []
    if not os.path.isdir(pack_dir):
        return [f"Pack directory does not exist: {pack_dir}"], warnings

    # 1. Walk files & directories: ASCII/lowercase paths, JSON syntax, PNG headers, VRAM/poly checks
    for root, dirs, files in os.walk(pack_dir):
        for dn in dirs:
            drel = os.path.relpath(os.path.join(root, dn), pack_dir).replace("\\", "/")
            if not is_ascii(drel):
                errors.append(f"Non-ASCII directory path: {drel}")
            if drel != drel.lower():
                errors.append(f"Uppercase characters in directory path (must be lowercase ASCII): {drel}")
        for fn in files:
            full = os.path.join(root, fn)
            rel = os.path.relpath(full, pack_dir).replace("\\", "/")
            rel_dir = os.path.dirname(rel)
            if not is_ascii(rel):
                errors.append(f"Non-ASCII path: {rel}")
            is_valid_lang = (rel_dir == "texts" and bool(LANG_FILE_RE.match(fn)))
            if fn not in CASE_EXCEPTIONS and not is_valid_lang and fn != fn.lower():
                errors.append(f"Uppercase characters in asset filename (must be lowercase ASCII): {rel}")

            low_fn = fn.lower()
            if low_fn.endswith(".json"):
                jdata, jerr = read_json_utf8(full)
                if jerr:
                    errors.append(f"{rel}: {jerr}")
                elif not is_template and low_fn.endswith(".animation.json") and isinstance(jdata, dict):
                    anims_obj = jdata.get("animations")
                    if isinstance(anims_obj, dict):
                        for ak, av in anims_obj.items():
                            if isinstance(av, dict) and isinstance(av.get("bones"), dict) and len(av["bones"]) == 0:
                                errors.append(f"{rel}: animation '{ak}' has empty 'bones: {{}}' (Bedrock requires >= 1 bone track)")
                elif not is_template and low_fn.endswith(".geo.json") and isinstance(jdata, dict):
                    geos = jdata.get("minecraft:geometry")
                    if isinstance(geos, list):
                        cube_cnt = 0
                        for g in geos:
                            if isinstance(g, dict) and isinstance(g.get("bones"), list):
                                for b in g["bones"]:
                                    if isinstance(b, dict) and isinstance(b.get("cubes"), list):
                                        cube_cnt += len(b["cubes"])
                        if cube_cnt > MAX_GEO_CUBES_WARN:
                            warnings.append(f"{rel}: high cube count ({cube_cnt} > {MAX_GEO_CUBES_WARN}) may impact VRAM/FPS")
            elif low_fn.endswith(".png"):
                perr, dims = check_png_header(full)
                if perr:
                    errors.append(f"{rel}: {perr}")
                elif dims and (dims[0] > MAX_TEXTURE_DIM_WARN or dims[1] > MAX_TEXTURE_DIM_WARN):
                    warnings.append(f"{rel}: high texture resolution {dims[0]}x{dims[1]} (> {MAX_TEXTURE_DIM_WARN}px may impact VRAM)")

    # 2. manifest.json
    manifest_path = os.path.join(pack_dir, "manifest.json")
    if not os.path.isfile(manifest_path):
        errors.append("Missing manifest.json")
    else:
        errors.extend(validate_manifest(manifest_path, seen_uuids))

    if not is_template and not os.path.isfile(os.path.join(pack_dir, "pack_icon.png")):
        warnings.append("Missing pack_icon.png (recommended 128x128 or 256x256 PNG)")

    # 2b. netease_models.json required keys, file/texture existence, path traversal, bone/poly warnings
    nm_path = os.path.join(pack_dir, "models", "netease_models.json")
    if not is_template and os.path.isfile(nm_path):
        nm_data, nm_err = read_json_utf8(nm_path)
        if not nm_err and not isinstance(nm_data, dict):
            errors.append("models/netease_models.json root must be a JSON object")
        elif not nm_err and isinstance(nm_data, dict):
            models_dir = os.path.join(pack_dir, "models")
            for mname, mdef in nm_data.items():
                if not isinstance(mdef, dict):
                    errors.append(f"netease_models.json[{mname}] must be an object")
                    continue
                for key in ("skeleton", "mesh"):
                    rel_f = mdef.get(key)
                    if not isinstance(rel_f, str) or not rel_f.strip():
                        errors.append(f"netease_models.json[{mname}] missing required key '{key}'")
                        continue
                    perr = is_unsafe_rel_path(rel_f)
                    if perr:
                        errors.append(f"netease_models.json[{mname}].{key}: {perr}")
                        continue
                    full_f = safe_join_under(models_dir, rel_f)
                    if not full_f or not os.path.isfile(full_f):
                        errors.append(f"netease_models.json[{mname}].{key} missing file: models/{rel_f}")
                    elif key == "skeleton":
                        sdata, serr = read_json_utf8(full_f)
                        if not serr and isinstance(sdata, dict):
                            skel_list = sdata.get("skeleton")
                            if isinstance(skel_list, list) and len(skel_list) > 28:
                                warnings.append(f"Model '{mname}' has {len(skel_list)} bones (>28 may impact FPS/skinning limits)")
                    elif key == "mesh":
                        mdata, merr = read_json_utf8(full_f)
                        if not merr and isinstance(mdata, dict):
                            indices = mdata.get("indices")
                            if isinstance(indices, list):
                                tri_cnt = len(indices) // 3
                                if tri_cnt > MAX_MESH_TRIS_WARN:
                                    warnings.append(f"Model '{mname}' mesh has {tri_cnt} triangles (> {MAX_MESH_TRIS_WARN} may impact VRAM/FPS)")
                anims = mdef.get("animation")
                if anims is not None:
                    if not isinstance(anims, dict):
                        errors.append(f"netease_models.json[{mname}].animation must be an object")
                    else:
                        for aname, arel in anims.items():
                            if not isinstance(arel, str) or not arel.strip():
                                errors.append(f"netease_models.json[{mname}].animation.{aname} must be a non-empty string")
                                continue
                            perr = is_unsafe_rel_path(arel)
                            if perr:
                                errors.append(f"netease_models.json[{mname}].animation.{aname}: {perr}")
                                continue
                            full_a = safe_join_under(models_dir, arel)
                            if not full_a or not os.path.isfile(full_a):
                                errors.append(f"netease_models.json[{mname}].animation.{aname} missing file: models/{arel}")
                texs = mdef.get("texture")
                if texs is not None:
                    if not isinstance(texs, dict):
                        errors.append(f"netease_models.json[{mname}].texture must be an object")
                    else:
                        for tslot, tname in texs.items():
                            if not isinstance(tname, str) or not tname.strip():
                                errors.append(f"netease_models.json[{mname}].texture.{tslot} must be a non-empty string")
                                continue
                            perr = is_unsafe_rel_path(tname)
                            if perr:
                                errors.append(f"netease_models.json[{mname}].texture.{tslot}: {perr}")
                                continue
                            if not (texture_exists(pack_dir, tname) or texture_exists(pack_dir, f"textures/models/{tname}")):
                                errors.append(f"netease_models.json[{mname}].texture.{tslot} PNG not found: {tname}")
                            elif not mdef.get("material"):
                                try:
                                    from PIL import Image as _PILImage  # type: ignore
                                    for cand in (
                                        os.path.join(pack_dir, f"{tname}.png"),
                                        os.path.join(pack_dir, "textures", "models", f"{tname}.png"),
                                    ):
                                        if os.path.isfile(cand):
                                            with _PILImage.open(cand) as _im:
                                                if _im.mode in ("RGBA", "LA") and _im.convert("RGBA").getextrema()[3][0] == 0:
                                                    warnings.append(
                                                        f"netease_models.json[{mname}] has no 'material' but texture '{tname}' contains alpha=0 pixels "
                                                        "(may render black eyes/cutouts in RenderSkeletonModel; add 'material': 'jm3dskin_skeleton_emissive' or 'jm3dskin_skeleton_alpha_nocull')"
                                                    )
                                            break
                                except Exception:
                                    pass

    # 3. modconfigs/jm3dskin_packs/*.json
    cfg_dir = os.path.join(pack_dir, "modconfigs", "jm3dskin_packs")
    if not os.path.isdir(cfg_dir):
        errors.append("Missing modconfigs/jm3dskin_packs/ directory")
        return errors, warnings

    cfg_files = [fn for fn in os.listdir(cfg_dir) if fn.endswith(".json")]
    if not cfg_files:
        errors.append("No *.json pack config found in modconfigs/jm3dskin_packs/")
        return errors, warnings

    geo_ids = collect_geo_identifiers(pack_dir)
    skel_models = collect_netease_models(pack_dir)

    for fn in cfg_files:
        cfg_path = os.path.join(cfg_dir, fn)
        perrs, pwarns, pack_id = validate_pack_config(cfg_path, pack_dir, geo_ids, skel_models, is_template)
        errors.extend(perrs)
        warnings.extend(pwarns)
        if pack_id and PACK_ID_RE.match(pack_id):
            lerrs, lwarns = validate_lang_registration(pack_dir, pack_id)
            errors.extend(lerrs)
            warnings.extend(lwarns)

    return errors, warnings


def main() -> int:
    parser = argparse.ArgumentParser(description="Validate JM3DSkin resource packs")
    parser.add_argument("--target", nargs="+", required=True, help="One or more resource pack directories")
    parser.add_argument("--template", action="store_true", help="Allow missing model/texture binaries for blank templates")
    args = parser.parse_args()

    seen_uuids: Dict[str, str] = {}
    total_errors = 0

    for target in args.target:
        target_abs = os.path.abspath(target)
        print(f"=== Validating: {target_abs} ===")
        errs, warns = validate_pack(target_abs, seen_uuids, is_template=args.template)
        for w in warns:
            print(f"  [WARN] {w}")
        for e in errs:
            print(f"  [FAIL] {e}")
        if not errs:
            print("  [PASS] 0 errors")
        total_errors += len(errs)

    return 1 if total_errors > 0 else 0


if __name__ == "__main__":
    sys.exit(main())
