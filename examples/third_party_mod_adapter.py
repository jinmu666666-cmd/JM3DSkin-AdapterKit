# -*- coding: utf-8 -*-
"""
JM3DSkin 第三方模组跨模组接入示例 (Strict Python 2.7 ModSDK, api_version: 9)
================================================================================
演示如何在独立第三方 Mod 中：
1. 监听 ('JM3DSkin', 'JM3DSkinClientSystem') 的 JM3DSkin_ApiReady / JM3DSkin_SkinChanged / 回调事件
2. 通过 jm_cli.BroadcastEvent(...) 发送 JM3DSkin_QueryCatalog / JM3DSkin_EquipSkin /
   JM3DSkin_SetAccessory / JM3DSkin_AddEmote / JM3DSkin_RegisterEventAction 等事件
3. 直接导入 JM3DSkinScripts.client.public_api 调用 apply_model_to_entity /
   play_entity_action / spawn_free_model 等 v3 Python SDK
"""

import mod.client.extraClientApi as clientApi

ClientSystem = clientApi.GetClientSystemCls()


class ThirdPartySkinBridgeClient(ClientSystem):
    def __init__(self, namespace, systemName):
        ClientSystem.__init__(self, namespace, systemName)
        self._jm3d_ready = False
        self._register_jm3dskin_events()

    def _get_jm_cli(self):
        return clientApi.GetSystem('JM3DSkin', 'JM3DSkinClientSystem')

    def _register_jm3dskin_events(self):
        jm_ns = 'JM3DSkin'
        jm_sys = 'JM3DSkinClientSystem'
        self.ListenForEvent(jm_ns, jm_sys, 'JM3DSkin_ApiReady', self, self._on_jm3d_ready)
        self.ListenForEvent(jm_ns, jm_sys, 'JM3DSkin_SkinChanged', self, self._on_jm3d_skin_changed)
        # 回调事件同样由 JM3DSkinClientSystem 广播，必须监听 ('JM3DSkin', 'JM3DSkinClientSystem')
        self.ListenForEvent(jm_ns, jm_sys, 'MyMod_OnJM3DSkinState', self, self._on_query_result)
        self.ListenForEvent(jm_ns, jm_sys, 'MyMod_OnJM3DSkinCatalog', self, self._on_catalog_result)

    def _on_jm3d_ready(self, args):
        self._jm3d_ready = True
        api_ver = args.get('api_version', 0) if isinstance(args, dict) else 0
        print('[MyMod] JM3DSkin API ready, version=%s' % str(api_ver))

    def _on_jm3d_skin_changed(self, args):
        if not isinstance(args, dict):
            return
        player_id = args.get('player_id', '')
        state = args.get('state', {})
        print('[MyMod] Player %s changed skin: %s' % (str(player_id), str(state.get('skin_id', ''))))

    def _on_query_result(self, args):
        print('[MyMod] Queried JM3DSkin state: %s' % str(args))

    def _on_catalog_result(self, args):
        packs = args.get('packs', []) if isinstance(args, dict) else []
        print('[MyMod] Queried JM3DSkin catalog packs=%d' % len(packs))

    # ------------------------------------------------------------------
    # 事件总线调用示例（必须通过 jm_cli.BroadcastEvent 发送）
    # ------------------------------------------------------------------
    def query_catalog(self):
        jm_cli = self._get_jm_cli()
        if jm_cli:
            jm_cli.BroadcastEvent('JM3DSkin_QueryCatalog', {
                'callback_event': 'MyMod_OnJM3DSkinCatalog',
                'request_id': 'cat_001',
            })

    def equip_builtin_demo_skin(self):
        jm_cli = self._get_jm_cli()
        if jm_cli:
            jm_cli.BroadcastEvent('JM3DSkin_EquipSkin', {
                'pack_id': 'jm3dskin_builtin_demo',
                'skin_id': 'jm3d_anime_girl',
                'variant_id': 'crimson',
            })

    def equip_back_accessory(self):
        jm_cli = self._get_jm_cli()
        if jm_cli:
            jm_cli.BroadcastEvent('JM3DSkin_SetAccessory', {
                'slot': 'back',
                'accessory_id': 'halo_wings',
            })

    def register_custom_attack_action(self):
        jm_cli = self._get_jm_cli()
        if jm_cli:
            jm_cli.BroadcastEvent('JM3DSkin_RegisterEventAction', {
                'event_name': 'LeftClickBeforeClientEvent',
                'action': {'state': 'attack', 'priority': 50, 'loop': False},
                'source_mod': 'my_mod',
            })

    def add_custom_emote(self):
        jm_cli = self._get_jm_cli()
        if jm_cli:
            jm_cli.BroadcastEvent('JM3DSkin_AddEmote', {
                'emote_id': 'mymod_cheer',
                'name': '应援欢呼',
                'skeleton_anim': 'dance',
                'duration': 1.0,
                'loop': True,
            })

    def query_local_outfit(self):
        jm_cli = self._get_jm_cli()
        if jm_cli:
            jm_cli.BroadcastEvent('JM3DSkin_QueryState', {
                'player_id': clientApi.GetLocalPlayerId(),
                'callback_event': 'MyMod_OnJM3DSkinState',
                'request_id': 'req_001',
            })

    def reset_to_vanilla(self):
        jm_cli = self._get_jm_cli()
        if jm_cli:
            jm_cli.BroadcastEvent('JM3DSkin_ResetSkin', {})

    # ------------------------------------------------------------------
    # Python SDK 直接调用示例：NPC / 贴地 FreeModel / 皮肤覆盖栈 / 表情 / 运行时注册 / 检测器
    # ------------------------------------------------------------------
    def showcase_npc_and_freemodel(self, npc_entity_id, eye_pos):
        from JM3DSkinScripts.client import public_api as jm3d
        jm3d.apply_model_to_entity(npc_entity_id, 'my_skin_pack', 'my_anime_hero')
        jm3d.play_entity_action(npc_entity_id, 'wave', loop=True)
        jm3d.spawn_free_model('my_skin_pack', 'my_anime_hero', eye_pos, from_eye_pos=True)

    def showcase_v6_runtime_api(self):
        from JM3DSkinScripts.client import public_api as jm3d

        # 1. 运行时注入皮肤、饰品与动作
        jm3d.register_runtime_skin('mymod_runtime_pack', {
            'skin_id': 'cyber_knight',
            'name': 'Cyber Knight',
            'engine': 'skeleton',
            'model_name': 'my_anime_hero',
            'material_preset': 'jm3dskin_skeleton_emissive',
            'first_person_config': {'tfp_offset': [0.0, 0.0, 0.0], 'fp_hide_bones': ['head'], 'fov': 72.0},
        })
        jm3d.register_runtime_accessory('mymod_runtime_pack', {
            'accessory_id': 'laser_wings',
            'name': 'Laser Wings',
            'slot': 'back',
            'engine': 'skeleton',
            'model_name': 'wing_acc',
            'attach_bone': 'body',
        })
        jm3d.register_runtime_emote('mymod_runtime_pack', {
            'emote_id': 'knight_salute',
            'name': '骑士敬礼',
            'engine': 'skeleton',
            'skeleton_anim': 'salute',
            'duration': 1.2,
            'loop': False,
        })

        # 1b. 动作轮盘开放自定义入口（触发任意 UI / 客户端或服务端事件 / 回调，不限于播放动作）
        jm3d.register_wheel_action({
            'action_id': 'mymod_open_bag',
            'name': '打开道具袋',
            'kind': 'custom',
            'open_ui': {'mod_name': 'MyMod', 'ui_key': 'bag_ui', 'mode': 'push', 'params': {'tab': 'items'}},
            'server_event': 'MyMod_OnOpenBagFromWheel',
            'payload': {'source': 'jm3dskin_wheel'},
            'close_wheel': True,
            'tip': '',
            'order': 10,
        }, source_mod='mymod')

        # 2. 自定义状态检测器（支持返回 dict 控制 speed / expression / upper_body）
        def _low_hp_limp(player_id, ctx):
            if ctx.get('health_ratio', 1.0) <= 0.25 and ctx.get('is_moving'):
                return {'state': 'sneak_walk', 'speed': 0.75, 'expression': 'hurt', 'upper_body': False}
            return ''

        jm3d.register_state_detector('mymod_low_hp', _low_hp_limp, priority=65, source_mod='mymod')

        # 3. 动态事件动作、相机/持物配置与实体类型自动套模
        jm3d.register_event_action(
            'OnLocalPlayerStopLoading',
            {'state': 'salute', 'loop': False, 'upper_body': True},
            source_mod='mymod',
        )
        jm3d.set_skin_camera_config('mymod_runtime_pack', 'cyber_knight', {'fov': 75.0})
        jm3d.set_skin_item_bindings('mymod_runtime_pack', 'cyber_knight', {
            'sword': {'right': {'bone': 'rightItem', 'offset': [0.0, -0.08, -0.06], 'rot': [-55.0, 0.0, 12.0], 'scale': [0.95, 0.95, 0.95]}},
        })
        jm3d.register_entity_type_model('minecraft:zombie', 'my_skin_pack', 'my_anime_hero')


def server_override_example(player_id):
    """服务端临时变身覆盖栈示例 (Strict Python 2.7)."""
    from JM3DSkinScripts.server import public_api as jm3d_srv
    jm3d_srv.push_player_skin_override(player_id, 'mymod_boss_event', 'my_skin_pack', 'my_anime_hero', priority=20)
    # 恢复原装时调用:
    # jm3d_srv.pop_player_skin_override(player_id, 'mymod_boss_event')
