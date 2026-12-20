# -*- coding: utf-8 -*-
"""JM3DSkin Client Public API Interface Stubs (API v11 / Mod v4.7.0).

Pure interface signatures and documentation for IDE autocomplete and third-party
reference. Contains NO mod core implementation.

In-game runtime import (NetEase ModSDK client):
    import mod.client.extraClientApi as clientApi
    from JM3DSkinScripts.client import public_api as jm3d
    # Or wait for 'JM3DSkin_ApiReady' on ('JM3DSkin', 'JM3DSkinClientSystem')
"""


def get_api_info():
    """Return dict with mod_name, mod_version ('4.7.0'), api_version (11), capabilities, ready (bool)."""
    raise NotImplementedError('Runtime stub only; import JM3DSkinScripts.client.public_api in-game.')


def list_packs():
    """Return list of discovered skin pack summary dicts."""
    raise NotImplementedError('Runtime stub only.')


def get_state_snapshot(player_id=''):
    """Return current outfit/action/override state snapshot dict for player_id (local if empty)."""
    raise NotImplementedError('Runtime stub only.')


def equip_skin(pack_id, skin_id, variant_id=''):
    """Equip a 3D skin on the local player and sync to server. Returns bool."""
    raise NotImplementedError('Runtime stub only.')


def play_emote(emote_id, loop=None):
    """Play a registered emote on the local player. Returns bool."""
    raise NotImplementedError('Runtime stub only.')


def list_skins(pack_id='', category=''):
    """Return list of skin_def dicts, optionally filtered by pack_id and/or category."""
    raise NotImplementedError('Runtime stub only.')


def get_skin(pack_id, skin_id):
    """Return skin_def dict for (pack_id, skin_id), or None."""
    raise NotImplementedError('Runtime stub only.')


def find_skin(skin_id):
    """Search across all packs for skin_id; return (pack_id, skin_def) or (None, None)."""
    raise NotImplementedError('Runtime stub only.')


def list_models():
    """Return list of registered skeleton/geo model names."""
    raise NotImplementedError('Runtime stub only.')


def list_emotes():
    """Return list of all available emote dicts."""
    raise NotImplementedError('Runtime stub only.')


def list_actions():
    """Return list of canonical/registered action state IDs."""
    raise NotImplementedError('Runtime stub only.')


def list_vanilla_events():
    """Return list of supported NetEase ModSDK vanilla client event names."""
    raise NotImplementedError('Runtime stub only.')


def get_catalog():
    """Return full catalog dict: {api_version, packs, models, emotes, actions}."""
    raise NotImplementedError('Runtime stub only.')


def apply_model_to_entity(
    entity_id,
    pack_id,
    skin_id,
    variant_id='',
    scale=1.0,
    offset=None,
    default_anim='idle',
    auto_anim=True,
    material='',
    texture='',
    anim_map=None,
):
    """Apply a 3D skin/model to any client-visible entity/mob/NPC. Returns bool."""
    raise NotImplementedError('Runtime stub only.')


def get_bone_world_pos(entity_id, bone_name):
    """Return (x, y, z) world coordinates of a skeleton bone on entity_id, or None."""
    raise NotImplementedError('Runtime stub only.')


def get_entity_model_id(entity_id):
    """Return NetEase integer model_id for entity_id, or -1."""
    raise NotImplementedError('Runtime stub only.')


def play_entity_action(entity_id, action_or_clip, loop=False, speed=None, upper_body=False):
    """Play an action or animation clip on a 3D-modeled entity. Returns bool."""
    raise NotImplementedError('Runtime stub only.')


def stop_entity_action(entity_id):
    """Stop active custom action on entity_id and return to default_anim. Returns bool."""
    raise NotImplementedError('Runtime stub only.')


def reset_entity_model(entity_id):
    """Restore entity_id to its vanilla model. Returns bool."""
    raise NotImplementedError('Runtime stub only.')


def bind_accessory_to_entity(entity_id, accessory_id, bone='body', offset=None, rot=None, scale=None):
    """Attach a registered accessory to an entity bone. Returns bool."""
    raise NotImplementedError('Runtime stub only.')


def spawn_free_model(
    pack_id,
    skin_id,
    pos,
    rot=(0.0, 0.0, 0.0),
    scale=1.0,
    anim='idle',
    loop=True,
    from_eye_pos=False,
):
    """Spawn a standalone client-side FreeModel statue. Returns integer free_model_id (>0) or -1."""
    raise NotImplementedError('Runtime stub only.')


def update_free_model(free_model_id, pos=None, rot=None, scale=None, anim=None, loop=True, material=None):
    """Update transform, animation, or material on an existing FreeModel. Returns bool."""
    raise NotImplementedError('Runtime stub only.')


def remove_free_model(free_model_id):
    """Destroy a spawned FreeModel by ID. Returns bool."""
    raise NotImplementedError('Runtime stub only.')


def push_skin_override(source_mod, pack_id, skin_id, priority=10, variant_id='', player_id=None):
    """Push a priority-layered skin override (higher priority wins; LIFO on tie). Returns bool."""
    raise NotImplementedError('Runtime stub only.')


def pop_skin_override(source_mod, player_id=None):
    """Pop the skin override owned by source_mod and restore underlying outfit. Returns bool."""
    raise NotImplementedError('Runtime stub only.')


def clear_skin_overrides(player_id=None):
    """Clear all skin overrides for player_id (local if None). Returns bool."""
    raise NotImplementedError('Runtime stub only.')


def set_expression(expr_id, duration=0.0, player_id=''):
    """Set facial expression on a player (duration=0.0 means persistent until cleared). Returns bool."""
    raise NotImplementedError('Runtime stub only.')


def get_available_expressions(player_id=''):
    """Return list of supported expression IDs for the player's current skin."""
    raise NotImplementedError('Runtime stub only.')


def spawn_photo_buddy(pack_id='', skin_id='', offset_right=1.8, anim='idle'):
    """Spawn a FreeModel photo buddy beside the local player. Returns free_model_id or -1."""
    raise NotImplementedError('Runtime stub only.')


def clear_photo_buddies():
    """Remove all spawned photo buddies."""
    raise NotImplementedError('Runtime stub only.')


def register_action_type(state_id, fallback_chain=None, default_cfg=None, source_mod='external'):
    """Register a custom canonical action state ID and fallback chain. Returns bool."""
    raise NotImplementedError('Runtime stub only.')


def register_state_detector(detector_id, detector_fn, priority=50, upper_body=False, source_mod='external'):
    """Register a per-tick custom state detector callback(ctx) -> bool. Returns bool."""
    raise NotImplementedError('Runtime stub only.')


def unregister_state_detector(detector_id, source_mod='external'):
    """Unregister a custom state detector owned by source_mod. Returns bool."""
    raise NotImplementedError('Runtime stub only.')


def register_event_action(event_name, action_cfg, namespace=None, system_name=None, filter_fn=None, source_mod='external'):
    """Bind a ModSDK client event to trigger an action state. Returns bool."""
    raise NotImplementedError('Runtime stub only.')


def register_skin_animation_override(pack_id, skin_id, state_id, clip_name, source_mod='external'):
    """Override a state->clip mapping for a specific skin at runtime. Returns bool."""
    raise NotImplementedError('Runtime stub only.')


def set_skin_showcase(pack_id, skin_id, preview_anim=None, card_bg=None, card_cover=None):
    """Configure showcase preview_anim / card_bg / card_cover for a skin. Returns bool."""
    raise NotImplementedError('Runtime stub only.')


def get_skin_showcase(pack_id, skin_id):
    """Return showcase config dict for (pack_id, skin_id)."""
    raise NotImplementedError('Runtime stub only.')


def play_player_action(action_or_clip, loop=False, upper_body=True, bone_mask=None, speed=None, sync=True):
    """Play an action or clip on the local player (optionally upper-body masked & synced). Returns bool."""
    raise NotImplementedError('Runtime stub only.')


def set_true_first_person(enabled, offset_x=None, offset_y=None, offset_z=None, hide_head=None):
    """Configure True First Person (TFP) mode and camera offsets. Returns bool."""
    raise NotImplementedError('Runtime stub only.')


def get_true_first_person_config():
    """Return current True First Person config dict."""
    raise NotImplementedError('Runtime stub only.')


def register_runtime_skin(pack_id, skin_def, pack_meta=None):
    """Register a 3D skin dynamically at runtime without modifying disk JSON. Returns bool."""
    raise NotImplementedError('Runtime stub only.')


def unregister_runtime_skin(pack_id, skin_id):
    """Unregister a runtime-registered skin (cannot delete built-in/disk skins). Returns bool."""
    raise NotImplementedError('Runtime stub only.')


def set_skin_camera_config(pack_id, skin_id, cfg):
    """Set wardrobe preview camera config {fov, preview_rot_y, preview_scale, offset}. Returns bool."""
    raise NotImplementedError('Runtime stub only.')


def get_skin_camera_config(pack_id, skin_id):
    """Return wardrobe preview camera config dict for (pack_id, skin_id)."""
    raise NotImplementedError('Runtime stub only.')


def set_skin_item_bindings(pack_id, skin_id, item_bindings):
    """Set per-item-category hand_bindings dict for a skin. Returns bool."""
    raise NotImplementedError('Runtime stub only.')


def set_skin_material(pack_id, skin_id, material_or_preset):
    """Set material preset or NetEase material name for a skin. Returns bool."""
    raise NotImplementedError('Runtime stub only.')


def set_skin_metadata(pack_id, skin_id, meta_patch):
    """Merge metadata patch into a skin definition. Returns bool."""
    raise NotImplementedError('Runtime stub only.')


def register_action_rule(pack_id, skin_id, rule_dict, source_mod='external'):
    """Register a dynamic auto/action rule on a skin. Returns bool."""
    raise NotImplementedError('Runtime stub only.')


def get_render_prefs():
    """Return local client render preferences dict."""
    raise NotImplementedError('Runtime stub only.')


def set_render_prefs(patch):
    """Update local client render preferences dict. Returns bool."""
    raise NotImplementedError('Runtime stub only.')


def register_runtime_accessory(pack_id, acc_def, pack_meta=None):
    """Register an accessory dynamically at runtime. Returns bool."""
    raise NotImplementedError('Runtime stub only.')


def unregister_runtime_accessory(pack_id, accessory_id):
    """Unregister a runtime-registered accessory. Returns bool."""
    raise NotImplementedError('Runtime stub only.')


def register_runtime_emote(pack_id, emote_def, pack_meta=None):
    """Register an emote dynamically at runtime. Returns bool."""
    raise NotImplementedError('Runtime stub only.')


def unregister_runtime_emote(pack_id, emote_id):
    """Unregister a runtime-registered emote. Returns bool."""
    raise NotImplementedError('Runtime stub only.')


def join_nearby_dance(radius=16.0):
    """Join a nearby player's active dance emote within radius blocks. Returns bool."""
    raise NotImplementedError('Runtime stub only.')


def register_entity_type_model(
    engine_type_str,
    pack_id,
    skin_id,
    variant_id='',
    scale=1.0,
    offset=None,
    default_anim='idle',
    auto_anim=True,
    material='',
    texture='',
    anim_map=None,
):
    """Auto-replace all entities of engine_type_str (e.g. 'minecraft:zombie') with a 3D model."""
    raise NotImplementedError('Runtime stub only.')


def unregister_entity_type_model(engine_type_str):
    """Remove auto-replacement for engine_type_str and restore existing entities."""
    raise NotImplementedError('Runtime stub only.')


def set_entity_expression(entity_id, expr_id, duration=0.0):
    """Set facial expression on a 3D-modeled entity."""
    raise NotImplementedError('Runtime stub only.')


def set_entity_part_visible(entity_id, bone_name, visible=True):
    """Show or hide a specific skeleton bone on entity_id."""
    raise NotImplementedError('Runtime stub only.')


def set_entity_texture(entity_id, texture_path):
    """Swap texture on a 3D-modeled entity."""
    raise NotImplementedError('Runtime stub only.')


def set_entity_material(entity_id, material_name):
    """Swap NetEase material on a 3D-modeled entity."""
    raise NotImplementedError('Runtime stub only.')


def set_entity_visible(entity_id, visible=True):
    """Show or hide a 3D-modeled entity."""
    raise NotImplementedError('Runtime stub only.')


def set_entity_scale(entity_id, scale):
    """Set uniform or [x, y, z] scale on a 3D-modeled entity."""
    raise NotImplementedError('Runtime stub only.')


def set_entity_offset(entity_id, offset):
    """Set [x, y, z] offset on a 3D-modeled entity."""
    raise NotImplementedError('Runtime stub only.')


def set_entity_anim_speed(entity_id, speed=1.0):
    """Set animation playback speed multiplier on entity_id."""
    raise NotImplementedError('Runtime stub only.')


def freeze_entity_anim(entity_id, frozen=True):
    """Freeze or resume animation playback on entity_id."""
    raise NotImplementedError('Runtime stub only.')


def bind_item_to_entity_bone(entity_id, bone_name, item_name, offset=None, rot=None, scale=None):
    """Bind a Minecraft item (e.g. 'minecraft:iron_sword') to an entity skeleton bone."""
    raise NotImplementedError('Runtime stub only.')


def unbind_entity_accessory(entity_id, slot):
    """Unbind a previously bound accessory/item slot from entity_id."""
    raise NotImplementedError('Runtime stub only.')


def attach_particle_to_entity_bone(entity_id, bone_name, particle_name, offset=None):
    """Attach and play a NetEase particle effect on an entity bone."""
    raise NotImplementedError('Runtime stub only.')


def remove_entity_particles(entity_id):
    """Remove all attached particles on entity_id."""
    raise NotImplementedError('Runtime stub only.')


def play_entity_sequence(entity_id, steps):
    """Play a timed sequence of actions/expressions on entity_id."""
    raise NotImplementedError('Runtime stub only.')


def spawn_jumpscare_model(
    pack_id,
    skin_id,
    anim='attack',
    duration=1.2,
    distance=1.2,
    sound='',
    scale=1.0,
    expression='',
):
    """Spawn a front-of-camera jumpscare 3D model effect for duration seconds."""
    raise NotImplementedError('Runtime stub only.')


def open_skin_picker_ui(title='', category='', tag='', filter_fn=None, callback=None, callback_event='', request_id=''):
    """Open the Wardrobe UI in Picker Mode without mutating the player's local outfit."""
    raise NotImplementedError('Runtime stub only.')


def register_hook(hook_name, hook_id, fn, priority=50):
    """Register a client lifecycle/animation hook (e.g. 'before_play_anim'). Returns bool."""
    raise NotImplementedError('Runtime stub only.')


def unregister_hook(hook_name, hook_id):
    """Unregister a client hook by hook_name and hook_id. Returns bool."""
    raise NotImplementedError('Runtime stub only.')


def carry_player(target_id):
    """Request to carry target_id player."""
    raise NotImplementedError('Runtime stub only.')


def release_carried_player():
    """Release currently carried player."""
    raise NotImplementedError('Runtime stub only.')


def set_anim_blend_time(from_state, to_state, blend_sec):
    """Configure transition blend duration between two animation states."""
    raise NotImplementedError('Runtime stub only.')


def register_anim_transition(from_state, to_state, clip, duration=0.15):
    """Register a transition clip played when switching from_state -> to_state."""
    raise NotImplementedError('Runtime stub only.')


def register_anim_middleware(mod_id, fn, priority=50):
    """Register an animation state middleware fn(ctx, state) -> state."""
    raise NotImplementedError('Runtime stub only.')


def unregister_anim_middleware(mod_id):
    """Unregister an animation middleware owned by mod_id."""
    raise NotImplementedError('Runtime stub only.')


def modify_builtin_action_cfg(key, patch):
    """Patch a built-in action config entry."""
    raise NotImplementedError('Runtime stub only.')


def replace_builtin_state_fallback(state_id, chain):
    """Replace the fallback clip resolution chain for state_id."""
    raise NotImplementedError('Runtime stub only.')


def set_external_anim_driver(player_id, mod_id, active=True):
    """Mark player_id as driven by an external animation mod (yields built-in state machine)."""
    raise NotImplementedError('Runtime stub only.')


def pause_builtin_locomotion(player_id, mod_id, paused=True):
    """Pause/resume built-in locomotion playback for player_id."""
    raise NotImplementedError('Runtime stub only.')


def register_custom_condition(cond_name, eval_fn):
    """Register a custom auto_rule condition evaluator eval_fn(player_id) -> bool."""
    raise NotImplementedError('Runtime stub only.')


def unregister_custom_condition(cond_name):
    """Unregister a custom auto_rule condition."""
    raise NotImplementedError('Runtime stub only.')


def set_wardrobe_preview_anim(anim_or_clip, loop=True):
    """Set animation clip on the Wardrobe preview paper doll."""
    raise NotImplementedError('Runtime stub only.')


def play_preview_action(anim_or_clip):
    """Play a one-shot preview action on the Wardrobe paper doll."""
    raise NotImplementedError('Runtime stub only.')


def set_wardrobe_preview_camera(scale=None, rot_y=None, rot_x=None, offset=None):
    """Adjust the Wardrobe preview paper doll camera/rotation/scale."""
    raise NotImplementedError('Runtime stub only.')


def set_skin_default_scale(pack_id, skin_id, scale):
    """Set default scale for a specific skin."""
    raise NotImplementedError('Runtime stub only.')


def set_world_default_scale(scale):
    """Set client-side world default scale."""
    raise NotImplementedError('Runtime stub only.')


def set_camera_config(cfg):
    """Set global camera config dict."""
    raise NotImplementedError('Runtime stub only.')


def set_skin_lighting_config(pack_id, skin_id, cfg):
    """Set lighting config dict for a specific skin."""
    raise NotImplementedError('Runtime stub only.')


def set_player_lighting(player_id, cfg):
    """Set lighting config dict for a player."""
    raise NotImplementedError('Runtime stub only.')


def set_entity_lighting(entity_id, cfg):
    """Set lighting config dict for a 3D-modeled entity."""
    raise NotImplementedError('Runtime stub only.')


def set_render_quality(cfg):
    """Set global render quality config dict."""
    raise NotImplementedError('Runtime stub only.')


def get_render_quality():
    """Return global render quality config dict."""
    raise NotImplementedError('Runtime stub only.')


def set_skin_render_quality(pack_id, skin_id, cfg):
    """Set render quality override for a specific skin."""
    raise NotImplementedError('Runtime stub only.')


def get_skin_format(skin_def):
    """Return format string ('skeleton' or 'bedrock_geo') for skin_def."""
    raise NotImplementedError('Runtime stub only.')


def register_market_item(item_dict):
    """Register an item entry in the Wardrobe Market tab."""
    raise NotImplementedError('Runtime stub only.')


def unregister_market_item(item_id):
    """Remove an item entry from the Wardrobe Market tab."""
    raise NotImplementedError('Runtime stub only.')


def register_market_provider(provider_id, fn, priority=50):
    """Register a dynamic market item provider fn() -> list[dict]."""
    raise NotImplementedError('Runtime stub only.')


def unregister_market_provider(provider_id):
    """Unregister a dynamic market item provider."""
    raise NotImplementedError('Runtime stub only.')


def list_market_items(currency='all', sort_by='time', query=''):
    """Query registered market items."""
    raise NotImplementedError('Runtime stub only.')


def open_netease_mod_page(netease_mod_id):
    """Open NetEase store detail / copy mod ID via official ModSDK GUI API."""
    raise NotImplementedError('Runtime stub only.')


def register_series(series_def):
    """Register a collapsible wardrobe series folder dict {series_id, name, icon?, card_bg?, skin_ids?, sort_order?, default_expanded?}. Returns bool."""
    raise NotImplementedError('Runtime stub only.')


def unregister_series(series_id):
    """Unregister a runtime wardrobe series folder by series_id. Returns bool."""
    raise NotImplementedError('Runtime stub only.')


def assign_skin_to_series(pack_id, skin_id, series_id):
    """Assign (or unassign with empty series_id) a skin into a wardrobe series folder. Returns bool."""
    raise NotImplementedError('Runtime stub only.')


def get_series(series_id):
    """Return merged series definition dict for series_id, or None."""
    raise NotImplementedError('Runtime stub only.')


def list_series(pack_id=None):
    """List merged wardrobe series folder definitions sorted by (sort_order, name, series_id)."""
    raise NotImplementedError('Runtime stub only.')


def set_series_expanded(series_id, expanded=True):
    """Expand or collapse a wardrobe series folder and refresh open wardrobe UI. Returns bool."""
    raise NotImplementedError('Runtime stub only.')


def toggle_series(series_id):
    """Toggle a wardrobe series folder expanded/collapsed state. Returns new bool state."""
    raise NotImplementedError('Runtime stub only.')


def is_series_expanded(series_id):
    """Return True if the given wardrobe series folder is currently expanded."""
    raise NotImplementedError('Runtime stub only.')


def register_wheel_action(action_def, source_mod='external'):
    """Register an open action-wheel entry (supports callback, client_event, server_event, open_ui, trigger_id, skin_ids, pack_ids, condition_fn, close_wheel, tip, optional animation). Returns bool."""
    raise NotImplementedError('Runtime stub only.')


def unregister_wheel_action(action_id, source_mod='external'):
    """Unregister a dynamic action-wheel entry by action_id/emote_id. Returns bool."""
    raise NotImplementedError('Runtime stub only.')


def list_wheel_actions(tab='actions'):
    """Return merged & filtered action-wheel entries for the given tab ('actions')."""
    raise NotImplementedError('Runtime stub only.')


# ----------------------------------------------------------------------
# API v11: Readiness, Pure-Engine Registration, Info, Attachments,
#          Overrides, PaperDoll Helper & Cleanup
# ----------------------------------------------------------------------
def is_ready():
    """Return True if JM3DSkin client system is initialized and ready."""
    raise NotImplementedError('Runtime stub only.')


def has_capability(cap_name):
    """Return True if cap_name is advertised in API_CAPABILITIES."""
    raise NotImplementedError('Runtime stub only.')


def register_engine_model(pack_id, skin_id, model_name, **kwargs):
    """Register an engine_only / hidden_in_wardrobe skeleton model without cluttering wardrobe UI."""
    raise NotImplementedError('Runtime stub only.')


def unregister_runtime_pack(pack_id):
    """Remove a runtime-registered pack and all its models."""
    raise NotImplementedError('Runtime stub only.')


def cleanup_source_mod(source_mod):
    """Remove all attachments, overrides, hooks, detectors, and runtime entries owned by source_mod."""
    raise NotImplementedError('Runtime stub only.')


def get_player_model_info(player_id=''):
    """Return active model metadata dict for player_id (local if empty)."""
    raise NotImplementedError('Runtime stub only.')


def get_entity_model_info(entity_id):
    """Return active model metadata dict for entity_id (including model_name, hitbox, attachments, overrides)."""
    raise NotImplementedError('Runtime stub only.')


def attach_model_to_bone(target_id, slot_key, model_name, bone_name='body', offset=None, rot=None, scale=1.0, anim='', loop=True, material='', texture='', source_mod='external'):
    """Attach a 3D skeleton model to a bone on target_id under slot_key."""
    raise NotImplementedError('Runtime stub only.')


def detach_model_from_bone(target_id, slot_key):
    """Detach a previously attached model slot_key from target_id."""
    raise NotImplementedError('Runtime stub only.')


def push_entity_model_override(entity_id, source_mod, pack_id='', skin_id='', model_name='', priority=10, variant_id='', scale=1.0, offset=None, default_anim='idle', hitbox=None):
    """Push a priority-layered entity model override keyed by source_mod."""
    raise NotImplementedError('Runtime stub only.')


def pop_entity_model_override(entity_id, source_mod):
    """Pop entity model override owned by source_mod."""
    raise NotImplementedError('Runtime stub only.')


def render_skin_on_paperdoll(ui_node, control_path, pack_id='', skin_id='', model_name='', anim='idle', scale=1.0, rot_y=0.0):
    """Render a 3D skin or skeleton model directly onto a UI PaperDoll control."""
    raise NotImplementedError('Runtime stub only.')
