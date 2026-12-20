# -*- coding: utf-8 -*-
"""JM3DSkin Server Public API Interface Stubs (API v11 / Mod v4.7.0).

Pure interface signatures and documentation for IDE autocomplete and third-party
reference. Contains NO mod core implementation.

In-game runtime import (NetEase ModSDK server):
    import mod.server.extraServerApi as serverApi
    from JM3DSkinScripts.server import public_api as jm3d_srv
    # Or broadcast events to serverApi.GetSystem('JM3DSkin', 'JM3DSkinServerSystem')
"""


def equip_player_skin(player_id, pack_id, skin_id, variant_id=''):
    """Equip a 3D skin on player_id from the server and broadcast to all clients. Returns bool."""
    raise NotImplementedError('Runtime stub only; import JM3DSkinScripts.server.public_api in-game.')


def reset_player_skin(player_id):
    """Reset player_id back to vanilla skin (respects skin lock unless unlocked). Returns bool."""
    raise NotImplementedError('Runtime stub only.')


def play_player_emote(player_id, emote_id, loop=False):
    """Play an emote on player_id and broadcast to nearby clients. Returns bool."""
    raise NotImplementedError('Runtime stub only.')


def apply_entity_model(
    entity_id,
    pack_id,
    skin_id,
    variant_id='',
    scale=1.0,
    offset=None,
    default_anim='idle',
    persist=False,
    auto_anim=True,
    material='',
    texture='',
    anim_map=None,
    model_name='',
    hitbox=None,
):
    """Apply a 3D skin/model to any server entity/mob/NPC and sync to clients. Returns bool."""
    raise NotImplementedError('Runtime stub only.')


def play_entity_action(entity_id, action_or_clip, loop=False, speed=None, upper_body=False):
    """Play an action or animation clip on a 3D-modeled server entity. Returns bool."""
    raise NotImplementedError('Runtime stub only.')


def reset_entity_model(entity_id):
    """Restore a server entity back to its vanilla model. Returns bool."""
    raise NotImplementedError('Runtime stub only.')


def get_player_outfit(player_id):
    """Return a copy of player_id's current normalized outfit state dict."""
    raise NotImplementedError('Runtime stub only.')


def push_player_skin_override(player_id, source_mod, pack_id, skin_id, priority=10, variant_id=''):
    """Push a server-authoritative priority skin override on player_id. Returns bool."""
    raise NotImplementedError('Runtime stub only.')


def pop_player_skin_override(player_id, source_mod):
    """Pop a server-authoritative skin override owned by source_mod. Returns bool."""
    raise NotImplementedError('Runtime stub only.')


def play_player_action(player_id, action_or_clip, loop=False, upper_body=True, bone_mask=None, speed=None):
    """Play an action on player_id (including self via include_self=True). Returns bool."""
    raise NotImplementedError('Runtime stub only.')


def carry_player(carrier_id, target_id, height_offset=0.0):
    """Start carrying target_id player (server-authoritative dimension/alive checks)."""
    raise NotImplementedError('Runtime stub only.')


def release_carried_player(player_id):
    """Release carried player for carrier/target player_id."""
    raise NotImplementedError('Runtime stub only.')


def grant_player_model(player_id, pack_or_model):
    """Grant permission for pack_or_model to player_id. Returns bool."""
    raise NotImplementedError('Runtime stub only.')


def revoke_player_model(player_id, pack_or_model):
    """Revoke permission for pack_or_model from player_id. Returns bool."""
    raise NotImplementedError('Runtime stub only.')


def grant_player_all(player_id):
    """Grant all-model access to player_id. Returns bool."""
    raise NotImplementedError('Runtime stub only.')


def clear_player_auth(player_id):
    """Clear all explicit model grants for player_id. Returns bool."""
    raise NotImplementedError('Runtime stub only.')


def set_player_disabled(player_id, disabled=True):
    """Enable or disable 3D skin usage for player_id. Returns bool."""
    raise NotImplementedError('Runtime stub only.')


def register_entity_type_model(
    entity_type,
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
    name_exact='',
    name_contains='',
    tag='',
    model_name='',
    hitbox=None,
):
    """Register server-wide auto-replacement of entity_type (e.g. 'minecraft:zombie') with optional conditional matchers and hitbox."""
    raise NotImplementedError('Runtime stub only.')


def unregister_entity_type_model(entity_type):
    """Unregister server-wide auto-replacement of entity_type."""
    raise NotImplementedError('Runtime stub only.')


def set_entity_expression(entity_id, expression_id, duration=0.0):
    """Set facial expression on a server entity and broadcast to clients."""
    raise NotImplementedError('Runtime stub only.')


def set_entity_part_visible(entity_id, bone_name, visible=True):
    """Show/hide a skeleton bone on a server entity."""
    raise NotImplementedError('Runtime stub only.')


def set_entity_texture(entity_id, texture_path):
    """Swap texture on a server entity."""
    raise NotImplementedError('Runtime stub only.')


def set_entity_material(entity_id, material_name):
    """Swap NetEase material on a server entity."""
    raise NotImplementedError('Runtime stub only.')


def set_entity_visible(entity_id, visible=True):
    """Show/hide a 3D-modeled server entity."""
    raise NotImplementedError('Runtime stub only.')


def set_entity_scale(entity_id, scale):
    """Set scale on a 3D-modeled server entity."""
    raise NotImplementedError('Runtime stub only.')


def set_entity_offset(entity_id, offset):
    """Set offset on a 3D-modeled server entity."""
    raise NotImplementedError('Runtime stub only.')


def set_entity_anim_speed(entity_id, speed=1.0):
    """Set animation playback speed on a server entity."""
    raise NotImplementedError('Runtime stub only.')


def freeze_entity_anim(entity_id, frozen=True):
    """Freeze/unfreeze animation on a server entity."""
    raise NotImplementedError('Runtime stub only.')


def bind_item_to_entity_bone(entity_id, bone_name, item_name, offset=None, rot=None, scale=None):
    """Bind a Minecraft item to a server entity's skeleton bone."""
    raise NotImplementedError('Runtime stub only.')


def unbind_entity_accessory(entity_id, slot):
    """Unbind a bound accessory/item slot from a server entity."""
    raise NotImplementedError('Runtime stub only.')


def attach_particle_to_entity_bone(entity_id, bone_name, particle_name, offset=None):
    """Attach a particle effect to a server entity bone."""
    raise NotImplementedError('Runtime stub only.')


def remove_entity_particles(entity_id):
    """Remove all attached particles on a server entity."""
    raise NotImplementedError('Runtime stub only.')


def play_entity_sequence(entity_id, steps):
    """Play a timed action/expression sequence on a server entity."""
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
    player_id=None,
):
    """Trigger a jumpscare 3D model on player_id (or all players if None)."""
    raise NotImplementedError('Runtime stub only.')


def lock_player_skin(player_id, pack_id, skin_id, variant_id='', reason='', allow_reset=False, source_mod='external'):
    """Lock player_id's skin (LIFO stack keyed by source_mod). Returns bool."""
    raise NotImplementedError('Runtime stub only.')


def unlock_player_skin(player_id, source_mod='external'):
    """Unlock player_id's skin lock owned by source_mod. Returns bool."""
    raise NotImplementedError('Runtime stub only.')


def register_permission_provider(provider_id, fn, priority=50):
    """Register a custom server permission provider fn(player_id, pack_id, skin_id) -> bool/None."""
    raise NotImplementedError('Runtime stub only.')


def unregister_permission_provider(provider_id):
    """Unregister a custom server permission provider."""
    raise NotImplementedError('Runtime stub only.')


def register_hook(hook_name, hook_id, fn, priority=50):
    """Register a server hook. Returns bool."""
    raise NotImplementedError('Runtime stub only.')


def unregister_hook(hook_name, hook_id):
    """Unregister a server hook. Returns bool."""
    raise NotImplementedError('Runtime stub only.')


def set_custom_admin(player_id, enabled=True):
    """Grant or revoke custom JM3DSkin admin status for player_id."""
    raise NotImplementedError('Runtime stub only.')


def set_default_model_perm(perm_val):
    """Set server default model permission ('all', 'builtin_only', 'none')."""
    raise NotImplementedError('Runtime stub only.')


def set_world_default_scale(scale):
    """Set server-wide world default skin scale."""
    raise NotImplementedError('Runtime stub only.')


def set_player_lighting(player_id, cfg):
    """Broadcast lighting config override for player_id."""
    raise NotImplementedError('Runtime stub only.')


def set_entity_lighting(entity_id, cfg):
    """Broadcast lighting config override for entity_id."""
    raise NotImplementedError('Runtime stub only.')


def set_external_anim_driver(player_id, mod_id, active=True):
    """Notify clients that player_id is driven by an external animation mod."""
    raise NotImplementedError('Runtime stub only.')


def pause_builtin_locomotion(player_id, mod_id, paused=True):
    """Pause/resume built-in locomotion for player_id across clients."""
    raise NotImplementedError('Runtime stub only.')


def register_market_item(item_dict):
    """Broadcast a server-registered market item to clients."""
    raise NotImplementedError('Runtime stub only.')


def unregister_market_item(item_id):
    """Remove a server-registered market item across clients."""
    raise NotImplementedError('Runtime stub only.')


# ----------------------------------------------------------------------
# API v11: UI Policy, Synced FreeModels, Bone Attach, Entity Overrides & Cleanup
# ----------------------------------------------------------------------
def set_ui_entry_policy(show_wardrobe_entry=None, show_emote_entry=None, allow_hotkeys=None, player_id=None):
    """Set global or per-player UI entry visibility and hotkey policy. Returns bool."""
    raise NotImplementedError('Runtime stub only.')


def set_max_synced_free_models(limit):
    """Set server soft cap for synced FreeModels (0..1024; 0 = unlimited; default 64). Returns applied int."""
    raise NotImplementedError('Runtime stub only.')


def spawn_synced_free_model(
    key_or_id,
    pack_id='',
    skin_id='',
    model_name='',
    pos=(0, 0, 0),
    rot=(0, 0, 0),
    scale=1.0,
    anim='idle',
    loop=True,
    material='',
    texture='',
    ttl=0.0,
    dimension=0,
    source_mod='external',
):
    """Spawn a server-synced FreeModel across all clients (auto-expires when ttl > 0). Returns bool."""
    raise NotImplementedError('Runtime stub only.')


def update_synced_free_model(key_or_id, **patch):
    """Update transform, animation, material, texture, or ttl of a synced FreeModel. Returns bool."""
    raise NotImplementedError('Runtime stub only.')


def remove_synced_free_model(key_or_id):
    """Remove a synced FreeModel across all clients. Returns bool."""
    raise NotImplementedError('Runtime stub only.')


def attach_model_to_bone(
    target_id,
    slot_key,
    model_name,
    bone_name='body',
    offset=None,
    rot=None,
    scale=1.0,
    anim='',
    loop=True,
    material='',
    texture='',
    source_mod='external',
):
    """Attach a skeleton model to target_id's bone under slot_key and sync to all clients. Returns bool."""
    raise NotImplementedError('Runtime stub only.')


def detach_model_from_bone(target_id, slot_key):
    """Detach slot_key model from target_id and sync to all clients. Returns bool."""
    raise NotImplementedError('Runtime stub only.')


def push_entity_model_override(
    entity_id,
    source_mod,
    pack_id='',
    skin_id='',
    model_name='',
    priority=10,
    variant_id='',
    scale=1.0,
    offset=None,
    default_anim='idle',
    hitbox=None,
):
    """Push a priority-layered server-authoritative entity model override. Returns bool."""
    raise NotImplementedError('Runtime stub only.')


def pop_entity_model_override(entity_id, source_mod):
    """Pop entity model override owned by source_mod and restore underlying model/hitbox. Returns bool."""
    raise NotImplementedError('Runtime stub only.')


def cleanup_source_mod(source_mod):
    """Remove synced FreeModels, bone attachments, entity overrides, hooks, and perm providers for source_mod."""
    raise NotImplementedError('Runtime stub only.')
