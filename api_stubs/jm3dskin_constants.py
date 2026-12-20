# -*- coding: utf-8 -*-
"""JM3DSkin Public Constants & Event Names (API v11 / Mod v4.7.0).

Pure public contract constants for third-party addon integration.
"""

MOD_NAME = 'JM3DSkin'
MOD_VERSION = '4.7.0'
API_VERSION = 11

API_CAPABILITIES = (
    'dual_engine',
    'series',
    'wheel_actions',
    'engine_only',
    'direct_model',
    'ui_entry_policy',
    'model_info',
    'bone_attach',
    'synced_free_model',
    'entity_override_stack',
    'entity_bindings',
    'conditional_entity_replace',
    'hitbox_sync',
    'action_priority_markers',
    'paperdoll_helper',
    'diagnose',
)

CLIENT_SYSTEM = 'JM3DSkinClientSystem'
SERVER_SYSTEM = 'JM3DSkinServerSystem'

# Public Client Event Bus Names (Broadcast / Listen on JM3DSkinClientSystem)
EVT_API_READY = 'JM3DSkin_ApiReady'
EVT_SKIN_CHANGED = 'JM3DSkin_SkinChanged'
EVT_EQUIP_SKIN = 'JM3DSkin_EquipSkin'
EVT_PLAY_EMOTE = 'JM3DSkin_PlayEmote'
EVT_QUERY_CATALOG = 'JM3DSkin_QueryCatalog'
EVT_ADD_EMOTE = 'JM3DSkin_AddEmote'
EVT_REMOVE_EMOTE = 'JM3DSkin_RemoveEmote'
EVT_REGISTER_EVENT_ACTION = 'JM3DSkin_RegisterEventAction'
EVT_ON_ACTION_EVENT = 'JM3DSkin_OnActionEvent'
EVT_OPEN_SKIN_PICKER_UI = 'JM3DSkin_OpenSkinPickerUI'
EVT_SPAWN_JUMPSCARE_MODEL = 'JM3DSkin_SpawnJumpscareModel'

# Public Server Event Bus Names (Broadcast on JM3DSkinServerSystem)
EVT_SERVER_APPLY_ENTITY_MODEL = 'JM3DSkin_Server_ApplyEntityModel'
EVT_SERVER_PLAY_ENTITY_ACTION = 'JM3DSkin_Server_PlayEntityAction'
EVT_SERVER_RESET_ENTITY_MODEL = 'JM3DSkin_Server_ResetEntityModel'
EVT_SERVER_REGISTER_ENTITY_TYPE_MODEL = 'JM3DSkin_Server_RegisterEntityTypeModel'
EVT_SERVER_UNREGISTER_ENTITY_TYPE_MODEL = 'JM3DSkin_Server_UnregisterEntityTypeModel'
EVT_SERVER_EQUIP_PLAYER_SKIN = 'JM3DSkin_Server_EquipPlayerSkin'
EVT_SERVER_RESET_PLAYER_SKIN = 'JM3DSkin_Server_ResetPlayerSkin'
EVT_SERVER_PLAY_PLAYER_EMOTE = 'JM3DSkin_Server_PlayPlayerEmote'
EVT_SERVER_PLAY_PLAYER_ACTION = 'JM3DSkin_Server_PlayPlayerAction'
EVT_SERVER_LOCK_PLAYER_SKIN = 'JM3DSkin_Server_LockPlayerSkin'
EVT_SERVER_UNLOCK_PLAYER_SKIN = 'JM3DSkin_Server_UnlockPlayerSkin'
EVT_SERVER_SET_ENTITY_EXPRESSION = 'JM3DSkin_Server_SetEntityExpression'
EVT_SERVER_SET_ENTITY_VISIBLE = 'JM3DSkin_Server_SetEntityVisible'
EVT_SERVER_SET_ENTITY_PART_VISIBLE = 'JM3DSkin_Server_SetEntityPartVisible'
EVT_SERVER_BIND_ITEM_TO_ENTITY_BONE = 'JM3DSkin_Server_BindItemToEntityBone'
EVT_SERVER_UNBIND_ENTITY_ACCESSORY = 'JM3DSkin_Server_UnbindEntityAccessory'
EVT_SERVER_SPAWN_JUMPSCARE_MODEL = 'JM3DSkin_Server_SpawnJumpscareModel'

AUTO_RULE_ACTIONS = ('set_part', 'set_variant', 'set_accessory', 'play_emote')

AUTO_RULE_CONDITIONS = (
    'weather_rain',
    'weather_thunder',
    'in_water',
    'on_fire',
    'is_night',
    'is_sneaking',
    'is_flying',
    'biome_snow',
    'biome_nether',
    'biome_end',
    'biome_desert',
    'dimension_nether',
    'dimension_end',
    'health_low',
)

# 120 Canonical Action States supported by JM3DSkin State Machine
CANONICAL_ANIM_STATES = (
    'idle',
    'idle_long',
    'walk',
    'sprint',
    'jump',
    'fall',
    'sneak_idle',
    'sneak_walk',
    'crawl',
    'swim',
    'swim_idle',
    'in_water',
    'fly_idle',
    'fly_move',
    'elytra_glide',
    'climb',
    'climb_idle',
    'ride_boat',
    'ride_mount',
    'sleep',
    'attack',
    'attack_sword',
    'attack_tool',
    'use_item',
    'use_eat',
    'use_drink',
    'bow_charge',
    'bow_release',
    'crossbow_charge',
    'crossbow_aim',
    'crossbow_shoot',
    'shield_block',
    'trident_charge',
    'trident_throw',
    'fishing',
    'use_spyglass',
    'use_goat_horn',
    'use_brush',
    'hold_sword',
    'hold_bow',
    'hold_crossbow',
    'hold_shield',
    'hold_tool',
    'hold_trident',
    'hold_spear',
    'attack_spear',
    'hold_mace',
    'mace_smash',
    'jump_attack',
    'jump_attack_sword',
    'jump_attack_axe',
    'jump_attack_mace',
    'shield_bash',
    'trident_riptide',
    'hold_pickaxe',
    'mine_pickaxe',
    'attack_pickaxe',
    'hold_axe',
    'attack_axe',
    'chop_axe',
    'hold_shovel',
    'dig_shovel',
    'attack_shovel',
    'hold_hoe',
    'till_hoe',
    'attack_hoe',
    'throw_item',
    'throw_snowball',
    'throw_ender_pearl',
    'throw_potion',
    'throw_egg',
    'throw_wind_charge',
    'hold_fishing_rod',
    'fishing_cast',
    'fishing_reel',
    'hold_spyglass',
    'hold_brush',
    'hold_goat_horn',
    'hold_map',
    'hold_map_both_hands',
    'hold_map_offhand',
    'hold_compass',
    'hold_clock',
    'place_block',
    'mine_block',
    'hold_lead',
    'leashed',
    'offhand_hold',
    'offhand_shield',
    'offhand_torch',
    'offhand_map',
    'offhand_totem',
    'offhand_bow',
    'offhand_crossbow',
    'offhand_item',
    'hurt',
    'on_fire',
    'death',
    'respawn',
    'interact',
    'drop_item',
    'item_pickup',
    'item_switch',
    'inventory_open',
    'chat_open',
    'land',
    'gun_aim',
    'gun_reload',
    'katana_sheath',
    'katana_slash',
    'parkour_roll',
    'magic_cast',
    'carry_hold',
    'carried',
    'dance_sync',
    'sway_wind',
    'sway_run',
    'sway_fall',
    'sway_turn_l',
    'sway_turn_r',
)

# Series Folding API Events
API_EVT_REGISTER_SERIES = 'JM3DSkin_RegisterSeries'
API_EVT_UNREGISTER_SERIES = 'JM3DSkin_UnregisterSeries'
API_EVT_ASSIGN_SKIN_SERIES = 'JM3DSkin_AssignSkinSeries'
API_EVT_SET_SERIES_EXPANDED = 'JM3DSkin_SetSeriesExpanded'
API_EVT_SERIES_CHANGED = 'JM3DSkin_SeriesChanged'

# Open Action Wheel API Events (v10)
API_EVT_REGISTER_WHEEL_ACTION = 'JM3DSkin_RegisterWheelAction'
API_EVT_UNREGISTER_WHEEL_ACTION = 'JM3DSkin_UnregisterWheelAction'
API_EVT_WHEEL_ACTION_TRIGGERED = 'JM3DSkin_WheelActionTriggered'
API_EVT_SRV_WHEEL_ACTION_TRIGGERED = 'JM3DSkin_Server_WheelActionTriggered'

# Pure-Engine & Multi-Mod Collaboration API Events (v11)
EVT_S2C_UI_ENTRY_POLICY = 'JM3DSkinS2CUIEntryPolicy'
EVT_S2C_BONE_ATTACH = 'JM3DSkinS2CBoneAttach'
EVT_S2C_SYNCED_FREE_MODEL = 'JM3DSkinS2CSyncedFreeModel'
EVT_S2C_ENTITY_OVERRIDE = 'JM3DSkinS2CEntityOverride'
EVT_S2C_DIAGNOSE_REQ = 'JM3DSkinS2CDiagnoseReq'
EVT_C2S_DIAGNOSE_RESP = 'JM3DSkinC2SDiagnoseResp'

API_EVT_SRV_SET_UI_ENTRY_POLICY = 'JM3DSkin_Server_SetUIEntryPolicy'
API_EVT_SRV_SET_MAX_FREE_MODELS = 'JM3DSkin_Server_SetMaxFreeModels'
API_EVT_SRV_ATTACH_MODEL_TO_BONE = 'JM3DSkin_Server_AttachModelToBone'
API_EVT_SRV_DETACH_MODEL_FROM_BONE = 'JM3DSkin_Server_DetachModelFromBone'
API_EVT_SRV_SPAWN_SYNCED_FREE_MODEL = 'JM3DSkin_Server_SpawnSyncedFreeModel'
API_EVT_SRV_UPDATE_SYNCED_FREE_MODEL = 'JM3DSkin_Server_UpdateSyncedFreeModel'
API_EVT_SRV_REMOVE_SYNCED_FREE_MODEL = 'JM3DSkin_Server_RemoveSyncedFreeModel'
API_EVT_SRV_PUSH_ENTITY_OVERRIDE = 'JM3DSkin_Server_PushEntityOverride'
API_EVT_SRV_POP_ENTITY_OVERRIDE = 'JM3DSkin_Server_PopEntityOverride'
API_EVT_SRV_CLEANUP_SOURCE_MOD = 'JM3DSkin_Server_CleanupSourceMod'
