# -*- coding: utf-8 -*-
"""
JM3DSkin 联动范例 03：恐怖 / Boss 演出模组 (Strict Python 2.7, api_version: 9)
=================================================================================
演示：
1. 定格木头人 (`freeze_entity_anim`)、半透明幽灵材质 (`set_entity_material`)、骨骼粒子 (`attach_particle_to_entity_bone`)
2. 多步时间轴演出序列 (`play_entity_sequence`)
3. 独立 FreeModel 追踪更新 (`update_free_model`) 与定向玩家恐怖跳脸 (`spawn_jumpscare_model`)
4. 诅咒强制锁定玩家皮肤 (`lock_player_skin` / `unlock_player_skin`)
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


class HorrorBossServer(ServerSystem):
    def trigger_boss_cutscene(self, boss_entity_id, target_player_id):
        from JM3DSkinScripts.server import public_api as jm3d_srv
        jm3d_srv.apply_entity_model(
            boss_entity_id, 'my_horror_pack', 'my_horror_boss',
            scale=1.35, auto_anim=False, persist=False,
        )
        jm3d_srv.play_entity_sequence(boss_entity_id, [
            {'action': 'salute', 'anim': 'salute', 'speed': 0.5, 'material': 'jm3dskin_skeleton_translucent'},
            {'particle': 'minecraft:soul_particle', 'bone': 'head', 'expression': 'angry'},
            {'delay': 0.8, 'freeze': True, 'sound': 'mob.wither.spawn'},
            {'delay': 1.2, 'freeze': False, 'material': 'jm3dskin_skeleton_emissive', 'action': 'attack', 'speed': 1.6},
        ])
        # 定向对目标玩家触发跳脸特写与诅咒锁肤
        jm3d_srv.spawn_jumpscare_model(
            'my_horror_pack', 'my_horror_boss',
            anim='attack', duration=1.2, distance=1.15,
            sound='mob.endermen.scream', scale=1.1, expression='angry',
            player_id=target_player_id,
        )
        jm3d_srv.lock_player_skin(
            target_player_id, 'my_horror_pack', 'my_horror_boss',
            reason='受到 Boss 幻影诅咒，暂时无法脱下外观',
        )

    def lift_curse(self, target_player_id, boss_entity_id):
        from JM3DSkinScripts.server import public_api as jm3d_srv
        jm3d_srv.unlock_player_skin(target_player_id)
        jm3d_srv.remove_entity_particles(boss_entity_id)
        jm3d_srv.set_entity_visible(boss_entity_id, True)
        jm3d_srv.set_entity_anim_speed(boss_entity_id, 1.0)


class HorrorClientEffect(ClientSystem):
    def spawn_and_move_phantom(self, start_pos, end_pos):
        from JM3DSkinScripts.client import public_api as jm3d
        fid = jm3d.spawn_free_model('my_horror_pack', 'my_horror_boss', start_pos, scale=1.0, anim='idle', loop=True)
        if fid is not None and fid >= 0:
            jm3d.update_free_model(fid, pos=end_pos, rot=(0.0, 180.0, 0.0), scale=1.25, anim='attack')
        return fid
