# -*- coding: utf-8 -*-
"""Minimal Pure-Engine Integration Example (JM3DSkin API v11 / Mod v4.7.0, Py2.7 strict)."""

import mod.client.extraClientApi as clientApi
import mod.server.extraServerApi as serverApi


class MyPureEngineBridge(object):
    """Shows dual-insurance handshake, engine_only registration, direct entity drive,
    bone weapon attachment, and silent UI entry policy."""

    def __init__(self, mod_system):
        self._sys = mod_system
        self._ready = False
        self._source_mod = 'my_rpg_mod'

    def bind_client(self):
        self._sys.ListenForEvent(
            'JM3DSkin', 'JM3DSkinClientSystem',
            'JM3DSkin_ApiReady', self, self._on_api_ready
        )
        try:
            from JM3DSkinScripts.client import public_api as jm3d
            if jm3d.is_ready():
                self._on_api_ready(jm3d.get_api_info())
        except Exception:
            pass

    def _on_api_ready(self, info):
        if self._ready:
            return
        self._ready = True
        from JM3DSkinScripts.client import public_api as jm3d
        if not jm3d.has_capability('engine_only'):
            return
        jm3d.register_engine_model('my_rpg_pack', 'boss_knight', 'mymod_boss_knight', scale=1.2)
        player_id = clientApi.GetLocalPlayerId()
        jm3d.attach_model_to_bone(
            player_id, 'main_weapon', 'mymod_great_sword',
            bone_name='right_hand', offset=(0.0, 0.0, 0.0), scale=1.0,
            source_mod=self._source_mod
        )

    def setup_server_silent_mode_and_boss(self, boss_entity_id):
        from JM3DSkinScripts.server import public_api as jm3d_srv
        jm3d_srv.set_ui_entry_policy(show_wardrobe_entry=False, show_emote_entry=False, allow_hotkeys=False)
        jm3d_srv.apply_entity_model(
            boss_entity_id, '', '', model_name='mymod_boss_knight',
            scale=1.2, default_anim='idle', hitbox=[1.2, 2.8]
        )

    def cleanup_server(self):
        from JM3DSkinScripts.server import public_api as jm3d_srv
        jm3d_srv.cleanup_source_mod(self._source_mod)
