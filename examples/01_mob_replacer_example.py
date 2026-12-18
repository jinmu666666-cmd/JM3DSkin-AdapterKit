# -*- coding: utf-8 -*-
"""
JM3DSkin 联动范例 01：生物/怪物全局 3D 替换 (Strict Python 2.7, api_version: 9)
================================================================================
演示如何在服务端/客户端将原版生物（如僵尸、骷髅、铁傀儡）全局替换为 3D 骨骼模型，
开启 `auto_anim=True` 自动驱动 AI 移动/跳跃/跌落/游泳/受伤/死亡动画，并通过
`anim_map` 映射自定义剪辑名。
"""

# 注意：实际项目中请将服务端与客户端类分别置于独立的 server_system.py 与 client_system.py 中
try:
    import mod.server.extraServerApi as serverApi
    ServerSystem = serverApi.GetServerSystemCls()
except Exception:
    serverApi = None
    ServerSystem = object

try:
    import mod.client.extraClientApi as clientApi
    ClientSystem = clientApi.GetClientSystemCls()
except Exception:
    clientApi = None
    ClientSystem = object


class MobReplacerServer(ServerSystem):
    def __init__(self, namespace, systemName):
        ServerSystem.__init__(self, namespace, systemName)
        self.ListenForEvent(
            serverApi.GetEngineNamespace(),
            serverApi.GetEngineSystemName(),
            'LoadServerAddonScriptsAfter',
            self,
            self._on_server_ready,
        )

    def _on_server_ready(self, args):
        try:
            from JM3DSkinScripts.server import public_api as jm3d_srv
            jm3d_srv.register_entity_type_model(
                'minecraft:zombie',
                'my_skin_pack',
                'my_anime_hero',
                scale=1.05,
                default_anim='idle',
                auto_anim=True,
                anim_map={'walk': 'walk', 'sprint': 'run', 'hurt': 'hurt'},
            )
            jm3d_srv.register_entity_type_model(
                'minecraft:skeleton',
                'my_skin_pack',
                'my_boss_skin',
                scale=1.0,
                default_anim='hold_bow',
                auto_anim=True,
                anim_map={'idle': 'hold_bow'},
            )
        except Exception:
            jm_srv = serverApi.GetSystem('JM3DSkin', 'JM3DSkinServerSystem')
            if jm_srv is not None:
                jm_srv.BroadcastEvent('JM3DSkin_Server_RegisterEntityTypeModel', {
                    'entity_type': 'minecraft:zombie',
                    'pack_id': 'my_skin_pack',
                    'skin_id': 'my_anime_hero',
                    'scale': 1.05,
                    'default_anim': 'idle',
                    'auto_anim': True,
                    'anim_map': {'walk': 'walk', 'sprint': 'run', 'hurt': 'hurt'},
                })

    def clear_zombie_replacement(self):
        from JM3DSkinScripts.server import public_api as jm3d_srv
        jm3d_srv.unregister_entity_type_model('minecraft:zombie')


class MobReplacerClient(ClientSystem):
    def __init__(self, namespace, systemName):
        ClientSystem.__init__(self, namespace, systemName)
        self.ListenForEvent('JM3DSkin', 'JM3DSkinClientSystem', 'JM3DSkin_ApiReady', self, self._on_jm3d_ready)

    def _on_jm3d_ready(self, args):
        api_ver = args.get('api_version', 0) if isinstance(args, dict) else 0
        if api_ver >= 7:
            jm_cli = clientApi.GetSystem('JM3DSkin', 'JM3DSkinClientSystem')
            if jm_cli is not None:
                jm_cli.BroadcastEvent('JM3DSkin_RegisterEntityTypeModel', {
                    'engine_type': 'minecraft:creeper',
                    'pack_id': 'my_skin_pack',
                    'skin_id': 'my_npc_skin',
                    'auto_anim': True,
                    'anim_map': {'walk': 'walk', 'sprint': 'run'},
                })
