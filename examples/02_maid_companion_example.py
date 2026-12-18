# -*- coding: utf-8 -*-
"""
JM3DSkin 联动范例 02：女仆 / NPC 伴侣模组接入 (Strict Python 2.7, api_version: 9)
===================================================================================
演示：
1. 玩家点击女仆打开可复用 OreUI 模型选择器 (`open_skin_picker_ui`)，不改变玩家自身皮肤
2. 选定后以 `persist=True` 持久化绑定到女仆实体（重载存档自动恢复）
3. 动态切换女仆表情 (`set_entity_expression`)、手持物 (`bind_item_to_entity_bone`)、
   骨骼部位显隐 (`set_entity_part_visible`) 与播放互动动作 (`play_entity_action`)
"""

# 注意：实际项目中请将客户端与服务端类分别置于独立的 client_system.py 与 server_system.py 中
try:
    import mod.client.extraClientApi as clientApi
    ClientSystem = clientApi.GetClientSystemCls()
except Exception:
    clientApi = None
    ClientSystem = object

try:
    import mod.server.extraServerApi as serverApi
    ServerSystem = serverApi.GetServerSystemCls()
except Exception:
    serverApi = None
    ServerSystem = object


class MaidCompanionClient(ClientSystem):
    def __init__(self, namespace, systemName):
        ClientSystem.__init__(self, namespace, systemName)
        self._pending_maid_id = ''
        self.ListenForEvent('JM3DSkin', 'JM3DSkinClientSystem', 'MyMaid_OnSkinPicked', self, self._on_skin_picked)

    def open_maid_skin_picker(self, maid_entity_id):
        """打开可复用选肤器让玩家为指定女仆挑外观。"""
        self._pending_maid_id = maid_entity_id
        from JM3DSkinScripts.client import public_api as jm3d
        jm3d.open_skin_picker_ui(
            title='选择女仆外观模型',
            category='anime',
            callback_event='MyMaid_OnSkinPicked',
            request_id=maid_entity_id,
        )

    def _on_skin_picked(self, args):
        if not isinstance(args, dict) or args.get('cancelled'):
            return
        maid_id = args.get('request_id') or self._pending_maid_id
        pack_id = args.get('pack_id', '')
        skin_id = args.get('skin_id', '')
        variant_id = args.get('variant_id', '')
        if maid_id and pack_id and skin_id:
            self.NotifyToServer('MyMaid_ApplySkinReq', {
                'entity_id': maid_id,
                'pack_id': pack_id,
                'skin_id': skin_id,
                'variant_id': variant_id,
            })


class MaidCompanionServer(ServerSystem):
    def __init__(self, namespace, systemName):
        ServerSystem.__init__(self, namespace, systemName)
        self.ListenForEvent('MyMaidMod', 'MaidCompanionClient', 'MyMaid_ApplySkinReq', self, self._on_apply_req)

    def _on_apply_req(self, args):
        if not isinstance(args, dict):
            return
        eid = args.get('entity_id', '')
        pid = args.get('pack_id', '')
        sid = args.get('skin_id', '')
        vid = args.get('variant_id', '')
        if not (eid and pid and sid):
            return
        from JM3DSkinScripts.server import public_api as jm3d_srv
        # persist=True 写入实体 ExtraData，重载存档后自动恢复
        jm3d_srv.apply_entity_model(
            eid, pid, sid, variant_id=vid,
            scale=0.92, default_anim='idle', persist=True, auto_anim=True,
        )
        # 切换微笑表情、右手绑定扫帚/剑、隐藏头饰部位、播放挥手动作
        jm3d_srv.set_entity_expression(eid, 'smile', duration=3.0)
        jm3d_srv.bind_item_to_entity_bone(
            eid, 'rightItem', 'minecraft:iron_sword',
            offset=(0.0, -0.06, -0.04), rot=(-55.0, 0.0, 10.0), scale=(0.85, 0.85, 0.85),
        )
        jm3d_srv.set_entity_part_visible(eid, 'cape', False)
        jm3d_srv.play_entity_action(eid, 'wave', loop=False, upper_body=True)
