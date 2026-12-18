# -*- coding: utf-8 -*-
"""
JM3DSkin 联动范例 05：动作优化中间件、光影清晰度与服装市场 (Strict Python 2.7, api_version: 9)
====================================================================================================
演示：
1. 动作中间件 (`register_anim_middleware`)、过渡混合 (`set_anim_blend_time`) 与自定义条件 (`register_custom_condition`)
2. 外部控制衣橱预览框 (`set_wardrobe_preview_anim` / `set_wardrobe_preview_camera`)
3. 光影材质 (`set_skin_lighting_config`) 与渲染清晰度 (`set_render_quality`)
4. 注册服装市场条目 (`register_market_item`) 并支持跳转网易模组页 (`open_netease_mod_page`)
"""

import mod.client.extraClientApi as clientApi

ClientSystem = clientApi.GetClientSystemCls()


class ActionOverhaulAndMarketClient(ClientSystem):
    def __init__(self, namespace, systemName):
        ClientSystem.__init__(self, namespace, systemName)
        self.ListenForEvent('JM3DSkin', 'JM3DSkinClientSystem', 'JM3DSkin_ApiReady', self, self._on_jm3d_ready)
        self.ListenForEvent('JM3DSkin', 'JM3DSkinClientSystem', 'JM3DSkin_OnAnimTransition', self, self._on_anim_transition)

    def _on_jm3d_ready(self, args):
        api_ver = args.get('api_version', 0) if isinstance(args, dict) else 0
        if api_ver < 8:
            return
        from JM3DSkinScripts.client import public_api as jm3d

        # 1. 动作优化中间件与状态过渡混合
        jm3d.set_anim_blend_time('idle', 'walk', 0.15)
        jm3d.register_anim_transition('walk', 'attack_sword', 'attack_sword', duration=0.12)
        jm3d.register_anim_middleware('action_overhaul_mod', self._anim_middleware, priority=40)
        jm3d.register_custom_condition('is_holding_katana', self._cond_katana)

        # 2. 光影参数与渲染清晰度配置
        jm3d.set_skin_lighting_config('my_skin_pack', 'my_anime_hero', {
            'material_preset': 'jm3dskin_skeleton_emissive',
            'emissive': 0.25,
            'ambient_boost': 1.1,
        })
        jm3d.set_render_quality({
            'cull_distance': 64.0,
            'high_precision_bones': True,
            'max_render_players': 16,
        })

        # 3. 注册服装市场条目（可在衣橱「服装市场」页按免费/绿宝石/钻石筛选与搜索）
        jm3d.register_market_item({
            'item_id': 'example_cyber_suit',
            'name': '赛博星穹套装 (示例)',
            'author': 'MyModTeam',
            'currency': 'diamond',
            'price': 100,
            'netease_mod_id': '4668400000000001',
            'format': 'VRM',
            'created_at': 1766000000,
        })

    def _anim_middleware(self, player_id, state, ctx):
        # 可在此改写目标动作状态或速度
        if state == 'sprint' and isinstance(ctx, dict) and ctx.get('in_water'):
            return {'state': 'swim', 'speed': 1.1}
        return None

    def _cond_katana(self, player_id, ctx):
        item_name = str(ctx.get('main_hand_item', '') or '').lower() if isinstance(ctx, dict) else ''
        return 'katana' in item_name

    def _on_anim_transition(self, args):
        if isinstance(args, dict):
            print('[ActionOverhaul] %s -> %s' % (str(args.get('from_state', '')), str(args.get('to_state', ''))))

    def preview_custom_pose(self):
        from JM3DSkinScripts.client import public_api as jm3d
        jm3d.set_wardrobe_preview_anim('hold_sword', loop=True)
        jm3d.set_wardrobe_preview_camera(scale=1.15, rot_y=25.0)
