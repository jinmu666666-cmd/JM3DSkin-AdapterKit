# -*- coding: utf-8 -*-
"""
JM3DSkin 联动范例 04：VIP 商城权限提供者与生命周期钩子 (Strict Python 2.7, api_version: 9)
==========================================================================================
演示：
1. 服务端注册第三方权限提供者 (`register_permission_provider`)：只有已购买 VIP 的玩家可穿戴指定模型
2. 双端注册可取消生命周期钩子 (`register_hook`)：在 `before_equip_skin` / `before_open_wardrobe` /
   `before_entity_apply` 等节点拦截或放行，并在 `after_equip_skin` 记录日志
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


class VipShopServer(ServerSystem):
    def __init__(self, namespace, systemName):
        ServerSystem.__init__(self, namespace, systemName)
        self._vip_players = set()
        self.ListenForEvent(
            serverApi.GetEngineNamespace(),
            serverApi.GetEngineSystemName(),
            'LoadServerAddonScriptsAfter',
            self,
            self._on_ready,
        )

    def _on_ready(self, args):
        from JM3DSkinScripts.server import public_api as jm3d_srv
        jm3d_srv.register_permission_provider('vip_shop_mod', self._check_vip_perm)
        jm3d_srv.register_hook('before_equip_skin', 'vip_shop_mod', self._on_before_equip)
        jm3d_srv.register_hook('after_equip_skin', 'vip_shop_mod', self._on_after_equip)

    def _check_vip_perm(self, player_id, pack_id, skin_id):
        if pack_id == 'my_vip_pack' and player_id not in self._vip_players:
            return (False, '请先在 VIP 商城解锁 Alicia 皮肤')
        return True

    def _on_before_equip(self, ctx):
        # 返回 False 可取消本次换装
        if isinstance(ctx, dict) and ctx.get('skin_id') == 'forbidden_test':
            return False
        return True

    def _on_after_equip(self, ctx):
        if isinstance(ctx, dict):
            print('[VIPShop] Player %s equipped %s' % (str(ctx.get('player_id', '')), str(ctx.get('skin_id', ''))))

    def grant_vip(self, player_id):
        self._vip_players.add(player_id)


class VipShopClient(ClientSystem):
    def __init__(self, namespace, systemName):
        ClientSystem.__init__(self, namespace, systemName)
        self.ListenForEvent('JM3DSkin', 'JM3DSkinClientSystem', 'JM3DSkin_ApiReady', self, self._on_jm3d_ready)

    def _on_jm3d_ready(self, args):
        from JM3DSkinScripts.client import public_api as jm3d
        jm3d.register_hook('before_open_wardrobe', 'vip_shop_mod', self._on_before_wardrobe)

    def _on_before_wardrobe(self, ctx):
        # 可按副本/战斗状态拦截衣橱打开（返回 False 取消）
        return True
