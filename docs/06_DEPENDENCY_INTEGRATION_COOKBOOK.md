# JM3DSkin 前置联动实战手册（Dependency Integration Cookbook）

> **适用版本**：JM3DSkin V18.0（Mod `4.6.0` / `api_version: 9`）  
> **接口存根**：[`api_stubs/`](../api_stubs/)（`jm3dskin_constants.py` / `jm3dskin_client_api.py` / `jm3dskin_server_api.py`）  
> **完整 API 参考**：[`API_REFERENCE.md`](./API_REFERENCE.md)

本手册面向将 **JM3DSkin** 作为前置依赖模组的第三方开发者，演示 5 类最常见的实战联动方式（全部代码严格遵循网易我的世界基岩版 Python 2.7 与双端隔离规范）。

---

## 1. 仅上传纯资源包接入自定义 3D 皮肤、动作、封面与第一人称偏移

无需编写任何 Python 代码即可作为纯资源包扩展：
1. 使用 [`tools/pack_wizard.html`](../tools/pack_wizard.html) 或复制 [`templates/skeleton_pack/`](../templates/skeleton_pack/)。
2. **必须**将 `manifest.json` 中的 `header.uuid` 与 `modules[0].uuid` 替换为全新生成的 UUIDv4。
3. 在 `texts/en_US.lang` 与 `texts/zh_CN.lang` 中保留工具生成的双哈希注册键：
   ```ini
   jm3dskin.h1.<4位槽位>=<your_pack_id>
   jm3dskin.h2.<4位槽位>=<your_pack_id>
   ```
4. 在 `modconfigs/jm3dskin_packs/<your_pack_id>.json` 中配置皮肤封面、预览相机与第一人称手臂偏移：
   ```json
   {
     "skin_id": "my_hero",
     "name": "示例角色",
     "engine": "skeleton",
     "model_name": "my_hero",
     "preview_texture": "textures/my_pack_rp/thumb_my_hero",
     "first_person_arm": { "enabled": true, "arm_model": "my_hero_arm" },
     "first_person_config": { "offset_x": 0.0, "offset_y": -0.05, "offset_z": 0.12 },
     "camera_config": { "fov": 45.0, "preview_rot_y": 180.0, "preview_scale": 1.0 }
   }
   ```
5. 使用校验工具验收：
   ```bash
   python tools/validate_skin_pack.py --target <你的资源包目录>
   ```

---

## 2. 服务端 / 客户端获取 JM3DSkin PublicAPI 实例

> **重要**：严禁在同一个 Python 文件顶层同时导入 `extraServerApi` 和 `extraClientApi`，否则纯服务端/纯客户端会 `ImportError`。

### 客户端（等待 `JM3DSkin_ApiReady`）
```python
# -*- coding: utf-8 -*-
import mod.client.extraClientApi as clientApi

class MyAddonClient(clientApi.GetClientSystemCls()):
    def __init__(self, ns, name):
        super(MyAddonClient, self).__init__(ns, name)
        self._jm3d_ready = False
        self.ListenForEvent('JM3DSkin', 'JM3DSkinClientSystem', 'JM3DSkin_ApiReady', self, self._on_ready)

    def _on_ready(self, args):
        self._jm3d_ready = True
        from JM3DSkinScripts.client import public_api as jm3d
        info = jm3d.get_api_info()
        # info['api_version'] == 9
```

### 服务端
```python
# -*- coding: utf-8 -*-
import mod.server.extraServerApi as serverApi

def on_server_action(player_id):
    from JM3DSkinScripts.server import public_api as jm3d_srv
    jm3d_srv.equip_player_skin(player_id, 'my_pack_rp', 'my_hero')
```

---

## 3. 替换原版生物 / NPC 模型

### 全局按生物类型自动替换（服务端推荐）
```python
from JM3DSkinScripts.server import public_api as jm3d_srv

jm3d_srv.register_entity_type_model(
    'minecraft:zombie',
    'my_pack_rp',
    'my_zombie_3d',
    scale=1.0,
    default_anim='idle',
    auto_anim=True,
)
```

### 对单个已生成实体应用 3D 模型并绑定手持武器
```python
jm3d_srv.apply_entity_model(npc_id, 'my_pack_rp', 'my_maid', default_anim='idle', persist=True)
jm3d_srv.bind_item_to_entity_bone(npc_id, 'rightItem', 'minecraft:iron_sword')
jm3d_srv.play_entity_action(npc_id, 'wave', loop=True)
```
> 完整可运行范例见 [`examples/01_mob_replacer_example.py`](../examples/01_mob_replacer_example.py)。

---

## 4. 女仆/伙伴模组 & 恐怖模组自定义动作状态机与触发条件联动

### 女仆/伙伴模组
- 使用 `apply_entity_model(..., auto_anim=True)` 开启自动待机/移动动画驱动；
- 战斗或交互时用 `play_entity_action(maid_id, 'attack_sword', loop=False)` 与 `set_entity_expression(maid_id, 'smile', duration=2.0)`，不覆盖皮肤本体；
- 完整范例见 [`examples/02_maid_companion_example.py`](../examples/02_maid_companion_example.py)。

### 恐怖模组（突脸 + 锁定 + 事件动作）
- 服务端用 `lock_player_skin(player_id, ..., source_mod='my_horror_mod')` 锁定玩家皮肤（支持多模组 LIFO 栈，`unlock_player_skin` 自动回退）；
- 客户端或服务端调用 `spawn_jumpscare_model(pack_id, skin_id, anim='attack', duration=1.2, distance=1.2)` 触发镜头前突脸模型；
- 客户端可用 `register_state_detector(...)` 与 `register_event_action(...)` 挂载自定义状态机动作；
- 完整范例见 [`examples/03_horror_stalker_example.py`](../examples/03_horror_stalker_example.py)。

---

## 5. 动画覆盖栈与动作优化模组联动注意事项

1. **皮肤优先级覆盖栈（`push_skin_override` / `pop_skin_override`）**：
   - 变身、载具、剧情演出请使用 `push_skin_override(source_mod, pack_id, skin_id, priority=20)` 而非直接 `equip_skin`，退出时调用 `pop_skin_override(source_mod)` 即可无损恢复玩家原本装扮；
   - 同优先级下后入胜出（LIFO），不同模组请使用各自的 `source_mod` 标识。
2. **让位外部动作驱动模组**：
   - 如果你的模组自己接管玩家动作播放，请调用：
     ```python
     jm3d.set_external_anim_driver(player_id, 'my_combat_mod', active=True)
     jm3d.pause_builtin_locomotion(player_id, 'my_combat_mod', paused=True)
     ```
   - 演出/技能结束后务必传 `active=False` / `paused=False` 归还控制权。
3. **120 种标准动作状态（`CANONICAL_ANIM_STATES`）**：
   - 所有内置动作状态名定义在 [`api_stubs/jm3dskin_constants.py`](../api_stubs/jm3dskin_constants.py)，建议第三方动作包与生物模型优先对齐这些规范键名以获得完整状态机联动。
