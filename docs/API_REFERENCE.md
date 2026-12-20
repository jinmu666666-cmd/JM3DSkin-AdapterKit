# JM3DSkin 前置模组公共 SDK API 参考 (`V19.0` / `4.7.0` / `api_version: 11`)

> 适用于 **Python 2.7（网易我的世界中国版 ModSDK 3.10）** 第三方模组开发者。  
> 支持 **Client / Server 直接 Python 导入调用** 以及 **跨模组事件总线 (`BroadcastEvent` / `ListenForEvent`)**。

---

## ⚠️ 网易 ModSDK 跨模组事件总线规则（必读）

在网易 ModSDK 中，**`self.BroadcastEvent(...)` 只会在你自己的 System 命名空间内广播**，JM3DSkin 不会收到！  
向 JM3DSkin 发送任何事件时，**必须先获取 JM3DSkin 的 System 实例并调用其 `.BroadcastEvent(...)`**：

```python
import mod.client.extraClientApi as clientApi
import mod.server.extraServerApi as serverApi

# 客户端跨模组调用：
jm_cli = clientApi.GetSystem("JM3DSkin", "JM3DSkinClientSystem")
jm_cli.BroadcastEvent("JM3DSkin_EquipSkin", {
    "pack_id": "my_skin_pack",
    "skin_id": "my_anime_hero",
})

# 服务端跨模组调用：
jm_srv = serverApi.GetSystem("JM3DSkin", "JM3DSkinServerSystem")
jm_srv.BroadcastEvent("JM3DSkin_Server_EquipSkin", {
    "player_id": player_id,
    "pack_id": "my_skin_pack",
    "skin_id": "my_anime_hero",
})
```

接收 JM3DSkin 广播的事件（`JM3DSkin_ApiReady`、`JM3DSkin_SkinChanged`、`JM3DSkin_OnActionEvent` 以及 `callback_event`）时，必须监听 `("JM3DSkin", "JM3DSkinClientSystem")`：

```python
self.ListenForEvent("JM3DSkin", "JM3DSkinClientSystem", "JM3DSkin_ApiReady", self, self._on_ready)
self.ListenForEvent("JM3DSkin", "JM3DSkinClientSystem", "MyMod_OnCatalog", self, self._on_catalog)
```

---

## 一、快速上手：3 行代码接入

### 1. 查询所有已导入的 3D 模型、皮肤与动作
```python
from JM3DSkinScripts.client import public_api as jm3d

catalog = jm3d.get_catalog()             # {"packs": ..., "skins": ..., "models": ..., "emotes": ..., "actions": ..., "vanilla_events": ...}
packs = jm3d.list_packs()                # 所有已加载皮肤包列表
skins = jm3d.list_skins(category="anime")  # 按分类筛选皮肤；支持 pack_id="" 过滤
```

### 2. 为玩家一键换装（客户端 / 服务端）
```python
# 客户端（自动通过 C2S 同步给全服玩家）
jm3d.equip_skin("my_skin_pack", "my_anime_hero")

# 服务端（自动通过 S2C 同步给全服玩家）
from JM3DSkinScripts.server import public_api as jm3d_srv
jm3d_srv.equip_player_skin(player_id, "my_skin_pack", "my_anime_hero")
```

### 3. 将任意已导入的 3D 模型与动作应用到 NPC / 生物 / 实体
```python
from JM3DSkinScripts.client import public_api as jm3d

jm3d.apply_model_to_entity(npc_entity_id, "", "my_anime_hero", default_anim="idle")  # pack_id="" 时自动 find_skin
jm3d.play_entity_action(npc_entity_id, "wave", loop=True)
```
> 服务端同步版本：`jm3d_srv.apply_entity_model(entity_id, "", "my_anime_hero")` 与 `jm3d_srv.play_entity_action(entity_id, "wave", loop=True)`（自动广播 `JM3DSkinS2CEntityModel` / `JM3DSkinS2CEntityAction` 给所有客户端）。

### 4. 在世界任意坐标生成独立 3D 模型 (`FreeModel`) 与合拍伴舞 (`Photo Buddy`)
```python
from JM3DSkinScripts.client import public_api as jm3d

# from_eye_pos=True 时自动减 1.62m 贴地生成
fid = jm3d.spawn_free_model("my_skin_pack", "my_anime_hero", pos=eye_pos, scale=1.0, anim="dance", loop=True, from_eye_pos=True)
# 销毁：jm3d.remove_free_model(fid)

# 合拍伴舞（最多 3 位，贴地且自动同步玩家表情动作）
jm3d.spawn_photo_buddy("my_skin_pack", "my_companion_skin", offset_right=1.8, anim="dance")
# 清除：jm3d.clear_photo_buddies()
```

### 6. V14.0 开放动作/检测器/任意事件与社会互动 (`api_version: 6`)
```python
from JM3DSkinScripts.client import public_api as jm3d

# 1) 注册自定义规范动作槽位与回退链
jm3d.register_action_type("gun_aim", fallback_chain=["bow_charge", "idle"], source_mod="gun_mod")

# 2) 注册自定义状态检测器（支持返回 str 或完整 dict）
def detect_low_hp_limp(player_id, ctx):
    if ctx.get("health_ratio", 1.0) <= 0.25 and ctx.get("is_moving"):
        return {"state": "sneak_walk", "speed": 0.75, "expression": "hurt", "upper_body": False}
    return ""
jm3d.register_state_detector("gun_mod_limp", detect_low_hp_limp, priority=65, source_mod="gun_mod")

# 3) 动态监听任意原版或第三方事件（无需预注册）
jm3d.register_event_action(
    "OnLocalPlayerStopLoading",
    {"state": "salute", "loop": False, "upper_body": True},
    source_mod="gun_mod",
)

# 4) 联机同步动作、就近合舞与实体类型自动套模
jm3d.play_player_action("katana_slash", loop=False, upper_body=True, sync=True)
jm3d.join_nearby_dance()
jm3d.register_entity_type_model("minecraft:zombie", "my_skin_pack", "my_companion_skin")
```

---

## 五、V14.0 原版 69 状态机与纯资源包 JSON `action_rules`

### 55+ 内置规范动作状态（按情境自动触发并支持回退链）
- **基础移动**: `idle`, `idle_long`, `walk`, `sprint`, `jump`, `fall`, `land`, `sneak_idle`, `sneak_walk`, `crawl`
- **水域与飞行**: `swim`, `swim_idle`, `in_water`, `fly_idle`, `fly_move`, `elytra_glide`
- **攀爬/骑乘/睡眠**: `climb`, `climb_idle`, `ride_boat`, `ride_mount`, `sleep`
- **攻击与使用**: `attack`, `attack_sword`, `attack_tool`, `use_item`, `use_eat`, `use_drink`, `use_spyglass`, `use_goat_horn`, `use_brush`, `bow_charge`, `bow_release`, `crossbow_charge`, `crossbow_aim`, `crossbow_shoot`, `shield_block`, `trident_charge`, `trident_throw`, `fishing`
- **持物姿态**: `hold_sword`, `hold_tool`, `hold_bow`, `hold_crossbow`, `hold_shield`, `hold_trident`
- **受伤与交互**: `hurt`, `on_fire`, `death`, `respawn`, `interact`, `drop_item`, `item_pickup`, `item_switch`, `inventory_open`, `chat_open`
- **社交/模组扩展与次级飘动**: `carry_hold`, `carried`, `gun_aim`, `katana_slash`, `sway_wind`, `sway_run`, `sway_fall`, `sway_turn_l`, `sway_turn_r`

### 纯资源包 JSON `action_rules` 条件字段（支持 `all` / `any` / `not` 组合）
- **手持物品**: `holding_item`, `holding_keyword`, `holding_item_in`, `offhand_item`, `offhand_keyword`
- **运动与状态**: `health_below`, `health_above`, `speed_above`, `vy_below`, `vy_above`, `is_using_item`, `is_jumping`, `is_falling`
- **环境采样 (2Hz)**: `weather_rain`, `weather_thunder`, `is_night`, `dimension`, `biome`
- **输出动作字段**: `state` / `clip`, `upper_body`, `bone_mask`, `speed`, `loop`, `particle`, `sound`, `expression`

### 聊天管理指令 (`!jm3d` / `/jm3d`)
- `help`, `ping`, `list`, `status`, `diagnose`, `inspect [player|entity_id]`, `maxfree <n>`, `ui <wardrobe|emote|hotkeys> <on|off> [player]`, `model set`, `model reset`, `model disable`, `auth add|remove|all|clear`, `play`, `carry release`

### 5. 注册自定义原版事件动作绑定 (`JM3DSkin_RegisterEventAction`)
```python
import mod.client.extraClientApi as clientApi
jm_cli = clientApi.GetSystem("JM3DSkin", "JM3DSkinClientSystem")
jm_cli.BroadcastEvent("JM3DSkin_RegisterEventAction", {
    "event_name": "LeftClickBeforeClientEvent",
    "action": {"state": "attack", "priority": 50, "loop": False},
    "source_mod": "my_mod",
})
```

---

## 二、客户端 Python API (`JM3DSkinScripts.client.public_api`)

> 也可通过 `clientApi.GetSystem("JM3DSkin", "JM3DSkinClientSystem")` 调用同名方法。

### 目录查询 (`Catalog Discovery`)
| 方法签名 | 返回值 / 说明 |
| :--- | :--- |
| `get_api_info()` | 返回 `{"api_version": 9, "mod_name": "JM3DSkin", "mod_version": "4.6.0", "events": [...]}` |
| `list_packs()` | 返回所有已发现资源包的列表 |
| `list_skins(pack_id="", category="")` | 返回符合条件的皮肤定义列表 |
| `get_skin(pack_id, skin_id)` | 返回指定皮肤字典，不存在则返回 `None` |
| `find_skin(skin_id)` | 全局按 `skin_id` 查找，返回 `(pack_id, skin_def)` 或 `None` |
| `list_models()` | 返回所有已注册骨骼模型 ID 列表 |
| `list_emotes()` | 返回所有已注册表情动作列表 |
| `list_actions()` | 返回所有支持的标准动作状态列表 |
| `list_vanilla_events()` | 返回所有已支持的原版客户端事件名列表（共 21 项） |
| `get_catalog()` | 返回完整目录汇总字典 |

### 玩家换装与动作 (`Player`)
| 方法签名 | 说明 |
| :--- | :--- |
| `get_state_snapshot(player_id="")` | 获取本地或指定玩家当前穿戴状态快照 |
| `equip_skin(pack_id, skin_id, variant_id="")` | 为本地玩家换装并同步至服务端 |
| `play_emote(emote_id, loop=None)` | 触发本地玩家播放表情动作 |

### 任意实体 / NPC / 生物 (`Entity / NPC / Mob`)
| 方法签名 | 说明 |
| :--- | :--- |
| `apply_model_to_entity(entity_id, pack_id, skin_id, variant_id="", scale=1.0, offset=None, default_anim="idle")` | 将皮肤包 3D 模型应用到任意实体（`pack_id=""` 自动查找） |
| `play_entity_action(entity_id, action_or_clip, loop=False, speed=None, upper_body=False)` | 控制实体播放动作或原始动画剪辑 |
| `stop_entity_action(entity_id)` | 停止实体当前动作并恢复默认待机 |
| `reset_entity_model(entity_id)` | 还原实体原始模型 |
| `bind_accessory_to_entity(entity_id, accessory_id, bone="body", offset=None, rot=None, scale=None)` | 将 3D 饰品挂件绑定到实体骨骼 |

### 独立自由模型与合拍伴舞 (`FreeModel & Photo Buddy`)
| 方法签名 | 说明 |
| :--- | :--- |
| `spawn_free_model(pack_id, skin_id, pos, rot=(0.0, 0.0, 0.0), scale=1.0, anim="idle", loop=True, from_eye_pos=False)` | 创建独立 3D 模型（`from_eye_pos=True` 时自动 `pos[1] - 1.62` 贴地） |
| `remove_free_model(free_model_id)` | 销毁已创建的独立 3D 模型 |
| `spawn_photo_buddy(pack_id="", skin_id="", offset_right=1.8, anim="idle")` | 在玩家右侧生成贴地合拍伴舞模型（最多 3 个，自动同步 `play_emote`/`stop_emote`） |
| `clear_photo_buddies()` | 清除全部合拍伴舞模型 |

### 优先皮肤覆盖栈与表情引擎 (`Skin Override & Expression`)
| 方法签名 | 说明 |
| :--- | :--- |
| `push_skin_override(source_mod, pack_id, skin_id, priority=10, variant_id="", player_id=None)` | 压入第三方临时变身覆盖（按 `priority` 生效，不破坏衣柜存档） |
| `pop_skin_override(source_mod, player_id=None)` | 弹出指定 `source_mod` 的皮肤覆盖，栈空时自动还原玩家原衣柜皮肤 |
| `clear_skin_overrides(player_id=None)` | 清空全部皮肤覆盖 |
| `set_expression(expr_id, duration=0.0, player_id="")` | 切换面部表情贴图（`default` / `blink` / `smile` / `hurt`），`duration > 0` 到期自动还原 |

### 运行时皮肤/饰品/表情注册与材质/镜头/持物开放 API (`api_version: 6`)
| 方法签名 | 说明 |
| :--- | :--- |
| `register_runtime_skin(pack_id, skin_def, pack_meta=None)` | 运行时动态注册/注入纯代码或外部皮肤条目（立即出现在衣柜并可穿戴） |
| `unregister_runtime_skin(pack_id, skin_id)` | 运行时注销指定皮肤条目 |
| `register_runtime_accessory(pack_id, acc_def, pack_meta=None)` | 运行时动态注册 3D 饰品挂件 |
| `unregister_runtime_accessory(pack_id, accessory_id)` | 运行时注销指定饰品挂件 |
| `register_runtime_emote(pack_id, emote_def, pack_meta=None)` | 运行时动态注册动作/表情 |
| `unregister_runtime_emote(pack_id, emote_id)` | 运行时注销指定动作/表情 |
| `set_skin_camera_config(pack_id, skin_id, cfg)` | 动态修改皮肤 `first_person_config`（`tfp_offset`, `fp_hide_bones`, `fp_arm_offset`, `fov`） |
| `get_skin_camera_config(pack_id, skin_id)` | 读取皮肤当前第一人称镜头与隐藏骨骼配置 |
| `set_true_first_person(enabled, offset_x=None, offset_y=None, offset_z=None, hide_head=None)` | 开关真实第一人称全身视角并调节镜头偏移 / 头部隐藏 |
| `get_true_first_person_config()` | 获取当前真实第一人称开关状态与全局偏移配置 |
| `set_skin_item_bindings(pack_id, skin_id, item_bindings)` | 运行时更新皮肤按物品分类的手持骨骼偏移/旋转/缩放（`default`/`sword`/`tool`/`food` 等） |
| `set_skin_material(pack_id, skin_id, material_or_preset)` | 运行时切换皮肤材质或材质预设（如 `jm3dskin_skeleton_emissive`） |
| `set_skin_metadata(pack_id, skin_id, meta_patch)` | 运行时更新皮肤 `meta` 展示元数据（`author`/`version`/`description`/`license`/`tags`） |
| `register_action_rule(pack_id, skin_id, rule_dict, source_mod="external")` | 为指定皮肤动态追加 JSON 条件动作规则（`action_rules`） |
| `get_render_prefs()` / `set_render_prefs(patch)` | 读取或更新客户端全局渲染/外观偏好设置 |
| `play_player_action(action_or_clip, loop=False, upper_body=True, bone_mask=None, speed=None, sync=True)` | 触发本地玩家播放规范动作或原始剪辑（支持 `sync=True` 联机同步） |
| `join_nearby_dance(radius=16.0)` | 加入附近玩家的联机伴舞动作 |
| `register_entity_type_model(engine_type_str, pack_id, skin_id, variant_id="", scale=1.0, offset=None, default_anim="idle", auto_anim=True, material="", texture="", anim_map=None)` | 为指定原版/模组实体类型全局绑定 3D 模型（支持 AI 自动移动/战斗动画与 `anim_map`；服务端同名函数首参为 `entity_type`） |
| `unregister_entity_type_model(engine_type_str)` | 注销指定实体类型的全局 3D 替换（服务端同名函数首参为 `entity_type`） |

### V16.0 开放联机前置平台接口 (`api_version: 7`：生物替换 / 女仆 / 恐怖演出 / 选肤器 / 权限与钩子)

> 支持 **Python Helper 直调**（`JM3DSkinScripts.{client,server}.public_api`）与 **零依赖 ModSDK 事件**（`JM3DSkin_*` / `JM3DSkin_Server_*`）双模式。

| 方法签名 | 端 | 说明 |
| :--- | :--- | :--- |
| `apply_entity_model(entity_id, pack_id, skin_id, ..., persist=True, auto_anim=True, material="", texture="", anim_map=None)` | 服务端/客户端 | 将 3D 模型应用到任意实体；`persist=True` 写入实体 `ExtraData` 重载自动恢复 |
| `set_entity_expression(entity_id, expr_id, duration=0.0)` | 服务端/客户端 | 切换实体面部表情（`default`/`blink`/`smile`/`hurt` 等） |
| `set_entity_part_visible(entity_id, bone_name, visible=True)` | 服务端/客户端 | 显隐实体指定骨骼/部位（如武器/披风/头盔） |
| `set_entity_texture(entity_id, texture_path)` / `set_entity_material(entity_id, material_name)` | 服务端/客户端 | 运行时动态替换实体贴图或材质（如半透明/自发光/幽灵态） |
| `set_entity_visible(entity_id, visible=True)` / `set_entity_scale(entity_id, scale)` / `set_entity_offset(entity_id, offset)` | 服务端/客户端 | 显隐实体 3D 模型、动态调整缩放与位置偏移 |
| `set_entity_anim_speed(entity_id, speed=1.0)` / `freeze_entity_anim(entity_id, frozen=True)` | 服务端/客户端 | 调节实体动画倍速或定格动画帧（恐怖木头人/时停） |
| `bind_item_to_entity_bone(entity_id, bone_name, item_name, offset=None, rot=None, scale=None)` | 服务端/客户端 | 将手持物品绑定到实体指定骨骼 |
| `unbind_entity_accessory(entity_id, slot)` | 服务端/客户端 | 卸下实体身上指定的 3D 饰品挂件 |
| `attach_particle_to_entity_bone(entity_id, bone_name, particle_name, offset=None)` / `remove_entity_particles(entity_id)` | 服务端/客户端 | 将粒子特效绑定到实体骨骼或移除实体粒子 |
| `play_entity_sequence(entity_id, steps)` | 服务端/客户端 | 编排多步演出序列（支持 `delay`/`action`/`anim`/`loop`/`speed`/`expression`/`texture`/`material`/`visible`/`sound`/`particle`/`bone_vis`/`scale`/`freeze`） |
| `update_free_model(free_model_id, pos=None, rot=None, scale=None, anim=None, loop=True, material=None)` | 客户端 | 实时更新已创建的独立 `FreeModel` 位置、朝向、缩放、动作、循环与材质 |
| `spawn_jumpscare_model(pack_id, skin_id, anim="attack", duration=1.2, distance=1.2, sound="", scale=1.0, expression="")` | 服务端/客户端 | 在玩家镜头前生成恐怖跳脸/突袭特写模型并自动销毁（服务端多可选 `player_id=None`） |
| `open_skin_picker_ui(title="", category="", tag="", filter_fn=None, callback=None, callback_event="", request_id="")` | 客户端 | 打开可复用的 OreUI 模型选择器（点击卡片返回选中模型而不直接换装） |
| `lock_player_skin(player_id, pack_id, skin_id, variant_id="", reason="", allow_reset=False, source_mod="external")` / `unlock_player_skin(player_id, source_mod="external")` | 服务端 | 锁定/诅咒玩家皮肤（服务端权威拦截换装）或解锁恢复 |
| `register_permission_provider(provider_id, fn, priority=50)` / `unregister_permission_provider(provider_id)` | 服务端 | 注册第三方鉴权回调 `fn(player_id, pack_id, skin_id)` 控制 VIP/商城解锁 |
| `register_hook(hook_name, hook_id, fn, priority=50)` / `unregister_hook(hook_name, hook_id)` | 服务端/客户端 | 注册可取消生命周期钩子（`before_equip_skin`, `after_equip_skin`, `before_play_anim`, `before_open_wardrobe`, `before_entity_apply`, `after_entity_apply`） |
| `set_custom_admin(player_id, enabled=True)` / `set_default_model_perm(perm_val)` | 服务端 | 运行时设置自定义皮肤管理员与全局默认模型权限（`all`/`whitelist`/`admin_only`） |

### V17.0 动作管线互操作、光影清晰度、预览控制与服装市场 (`api_version: 8`)

| 方法签名 | 端 | 说明 |
| :--- | :--- | :--- |
| `set_anim_blend_time(from_state, to_state, blend_sec)` / `register_anim_transition(from_state, to_state, clip, duration=0.15)` | 客户端 | 配置状态间平滑过渡混合时长或插入自定义过渡动画剪辑，切换时广播 `JM3DSkin_OnAnimTransition` |
| `register_anim_middleware(mod_id, fn, priority=50)` / `unregister_anim_middleware(mod_id)` | 客户端 | 注册动作管线中间件，拦截或改写任意状态动作输出 |
| `modify_builtin_action_cfg(state, patch)` / `replace_builtin_state_fallback(state, chain)` | 客户端 | 动态修改内置状态动作配置或替换状态回退链 |
| `set_external_anim_driver(player_id, mod_id, active=True)` / `pause_builtin_locomotion(player_id, mod_id, paused=True)` | 客户端 | 声明外部动作驱动权或暂停内置移动状态机（兼容动作优化模组共存） |
| `register_custom_condition(cond_name, eval_fn)` / `unregister_custom_condition(cond_name)` | 客户端 | 注册纯资源包 `action_rules` 可直接引用的自定义条件评估器 |
| `set_wardrobe_preview_anim(anim_or_clip, loop=True)` / `play_preview_action(anim_or_clip)` / `set_wardrobe_preview_camera(scale=None, rot_y=None, rot_x=None, offset=None)` | 客户端 | 外部模组控制衣橱预览框动作与预览镜头参数 |
| `set_skin_default_scale(pack_id, skin_id, scale)` / `set_world_default_scale(scale)` | 服务端/客户端 | 动态设置指定皮肤或世界全局默认缩放 |
| `set_camera_config(pack_id, skin_id, cfg)` | 客户端 | 统一设置镜头配置（`tfp_offset`, `fp_arm_offset`, `fp_hide_bones`, `fov`, `camera_distance`, `camera_offset`, `camera_pitch_offset`, `preview_scale`） |
| `set_skin_lighting_config(pack_id, skin_id, cfg)` / `set_player_lighting(player_id, cfg)` / `set_entity_lighting(entity_id, cfg)` | 客户端 | 设置皮肤/玩家/实体光影参数（`material`, `material_preset`, `emissive`, `glow`, `extra_uniforms`, `color_tint`, `alpha`, `ambient_boost`） |
| `set_render_quality(cfg)` / `get_render_quality()` / `set_skin_render_quality(pack_id, skin_id, cfg)` | 客户端 | 配置渲染清晰度（`texture_filter`, `lod_level`, `cull_distance`, `anim_tick_interval`, `high_precision_bones`, `max_render_players`） |
| `register_market_item(item_dict)` / `unregister_market_item(item_id)` / `register_market_provider(mod_id, fn)` / `list_market_items(currency="all", sort_by="time", query="")` | 客户端 | 注册、检索服装市场条目（支持 `free`/`emerald`/`diamond` 与 `market_meta` 自动收集） |
| `open_netease_mod_page(netease_mod_id)` / `get_skin_format(skin_def)` | 客户端 | 跳转网易资源中心模组详情页（离线自动复制 ID 提示）；识别皮肤格式（`VRM`/`PMX`/`GLB`/`FBX`/`OBJ`/`Bedrock Geo`/`Skeleton`） |

---

## 六、纯资源包皮肤 JSON 完整自定义块 (`modconfigs/jm3dskin_packs/<pack_id>.json`)

每条 `skins[]` 条目除基础 `skin_id`/`model_name`/`animations`/`bone_aliases` 外，支持以下全部 V14.0 (`api_version: 6`) 自定义块：
```json
{
    "skin_id": "my_anime_hero",
    "carried_height": 1.75,
    "material_preset": "jm3dskin_skeleton_emissive",
    "first_person_config": {
        "tfp_offset": [0.0, 0.0, 0.0],
        "fp_hide_bones": ["head"],
        "fp_arm_offset": [0.0, 0.0, 0.0],
        "fov": 0.0
    },
    "showcase": {
        "preview_anim": "idle",
        "preview_rot_y": 0.0,
        "preview_scale": 1.0,
        "disable_preview_rotation": false,
        "card_bg": "",
        "card_cover": ""
    },
    "meta": {
        "author": "CreatorName",
        "version": "1.0.0",
        "description": "角色简介",
        "license": "CC-BY-4.0",
        "tags": ["anime", "vrm"]
    },
    "item_bindings": {
        "default": {
            "right": {"bone": "rightItem", "offset": [0.0, -0.06, -0.04], "rot": [-75.0, 0.0, 0.0], "scale": [0.85, 0.85, 0.85]},
            "left": {"bone": "leftItem", "offset": [0.0, -0.06, -0.04], "rot": [-75.0, 0.0, 0.0], "scale": [0.85, 0.85, 0.85]}
        },
        "sword": {"right": {"bone": "rightItem", "offset": [0.0, -0.08, -0.06], "rot": [-55.0, 0.0, 12.0], "scale": [0.95, 0.95, 0.95]}},
        "tool": {"right": {"bone": "rightItem", "offset": [0.0, -0.08, -0.05], "rot": [-60.0, 0.0, 10.0], "scale": [0.9, 0.9, 0.9]}},
        "food": {"right": {"bone": "rightItem", "offset": [0.0, -0.05, -0.05], "rot": [-25.0, 15.0, 0.0], "scale": [0.65, 0.65, 0.65]}}
    },
    "action_rules": []
}
```

---

## 三、服务端 Python API (`JM3DSkinScripts.server.public_api`)

| 方法签名 | 说明 |
| :--- | :--- |
| `equip_player_skin(player_id, pack_id, skin_id, variant_id="")` | 服务端为指定玩家换装并同步全服 |
| `reset_player_skin(player_id)` | 服务端重置指定玩家为原版外观 |
| `play_player_emote(player_id, emote_id, loop=False)` | 服务端广播指定玩家播放表情动作 |
| `apply_entity_model(entity_id, pack_id, skin_id, variant_id="", scale=1.0, offset=None, default_anim="idle", persist=False, auto_anim=True, material="", texture="", anim_map=None)` | 服务端为任意实体应用 3D 模型并广播 `JM3DSkinS2CEntityModel` |
| `play_entity_action(entity_id, action_or_clip, loop=False, speed=None, upper_body=False)` | 服务端广播 `JM3DSkinS2CEntityAction` |
| `reset_entity_model(entity_id)` | 服务端还原实体模型并广播 `JM3DSkinS2CEntityReset` |
| `get_player_outfit(player_id)` | 查询服务端记录的玩家当前穿戴数据 |
| `push_player_skin_override(player_id, source_mod, pack_id, skin_id, priority=10, variant_id="")` | 服务端为玩家压入临时皮肤覆盖并同步全服 |
| `pop_player_skin_override(player_id, source_mod)` | 服务端弹出玩家皮肤覆盖并同步全服还原 |

---

## 四、跨模组事件总线（98 个客户端事件 + 45 个服务端事件）

### 客户端公开事件（`ALL_PUBLIC_API_EVENTS`，共 98 个）
| 分类 | 事件名 |
| :--- | :--- |
| **生命周期与状态回调** (`3`) | `JM3DSkin_ApiReady`, `JM3DSkin_SkinChanged`, `JM3DSkin_OnActionEvent` |
| **目录与状态查询** (`2`) | `JM3DSkin_QueryCatalog`, `JM3DSkin_QueryState` |
| **玩家换装与覆盖栈** (`7`) | `JM3DSkin_EquipSkin`, `JM3DSkin_ResetSkin`, `JM3DSkin_PushSkinOverride`, `JM3DSkin_PopSkinOverride`, `JM3DSkin_SetPartVariant`, `JM3DSkin_SetAccessory`, `JM3DSkin_SetArmorHide` |
| **第一人称、动作与表情** (`6`) | `JM3DSkin_SetFirstPersonArm`, `JM3DSkin_SetTrueFirstPerson`, `JM3DSkin_PlayEmote`, `JM3DSkin_StopEmote`, `JM3DSkin_PlayPlayerAction`, `JM3DSkin_SetExpression` |
| **动态动作、检测器与原版事件** (`11`) | `JM3DSkin_RegisterEventAction`, `JM3DSkin_UnregisterEventAction`, `JM3DSkin_RegisterCustomTrigger`, `JM3DSkin_TriggerCustomAction`, `JM3DSkin_AddEmote`, `JM3DSkin_RemoveEmote`, `JM3DSkin_RegisterActionType`, `JM3DSkin_RegisterStateDetector`, `JM3DSkin_UnregisterStateDetector`, `JM3DSkin_RegisterSkinAnimOverride`, `JM3DSkin_RegisterActionRule` |
| **运行时皮肤/饰品/配置注入** (`11`) | `JM3DSkin_RegisterRuntimeSkin`, `JM3DSkin_UnregisterRuntimeSkin`, `JM3DSkin_RegisterRuntimeAccessory`, `JM3DSkin_UnregisterRuntimeAccessory`, `JM3DSkin_RegisterRuntimeEmote`, `JM3DSkin_UnregisterRuntimeEmote`, `JM3DSkin_SetSkinCameraConfig`, `JM3DSkin_SetSkinItemBindings`, `JM3DSkin_SetSkinMaterial`, `JM3DSkin_SetSkinMetadata`, `JM3DSkin_SetSkinShowcase` |
| **任意实体 / NPC 与社交** (`7`) | `JM3DSkin_ApplyEntityModel`, `JM3DSkin_PlayEntityAction`, `JM3DSkin_ResetEntityModel`, `JM3DSkin_BindEntityAccessory`, `JM3DSkin_RegisterEntityTypeModel`, `JM3DSkin_CarryPlayer`, `JM3DSkin_ReleaseCarry` |
| **FreeModel 与合拍伴舞** (`5`) | `JM3DSkin_SpawnFreeModel`, `JM3DSkin_RemoveFreeModel`, `JM3DSkin_SpawnPhotoBuddy`, `JM3DSkin_ClearPhotoBuddies`, `JM3DSkin_JoinNearbyDance` |

### 服务端公开事件（`ALL_SERVER_PUBLIC_API_EVENTS`，共 45 个）
- `JM3DSkin_Server_EquipSkin`
- `JM3DSkin_Server_ResetSkin`
- `JM3DSkin_Server_PlayEmote`
- `JM3DSkin_Server_ApplyEntityModel`
- `JM3DSkin_Server_PlayEntityAction`
- `JM3DSkin_Server_ResetEntityModel`
- `JM3DSkin_Server_QueryState`
- `JM3DSkin_Server_PushSkinOverride`
- `JM3DSkin_Server_PopSkinOverride`
- `JM3DSkin_Server_CarryPlayer` / `JM3DSkin_Server_ReleaseCarry` / `JM3DSkin_Server_SetPlayerAuth` / `JM3DSkin_Server_SetPlayerDisabled`
- `JM3DSkin_Server_LockPlayerSkin` / `JM3DSkin_Server_UnlockPlayerSkin` / `JM3DSkin_Server_RegisterPermissionProvider` / `JM3DSkin_Server_UnregisterPermissionProvider`
- `JM3DSkin_Server_RegisterHook` / `JM3DSkin_Server_UnregisterHook` / `JM3DSkin_Server_SpawnJumpscare` / `JM3DSkin_Server_SetCustomAdmin` / `JM3DSkin_Server_SetDefaultModelPerm` 等（完整列表见 `constants.ALL_SERVER_PUBLIC_API_EVENTS`）

### 客户端 V16–V18 扩展事件（`ALL_PUBLIC_API_EVENTS` 部分列举）
- `JM3DSkin_OpenSkinPickerUI`、`JM3DSkin_SpawnJumpscareModel`、`JM3DSkin_UpdateFreeModel`、`JM3DSkin_PlayEntitySequence`、`JM3DSkin_FreezeEntityAnim`
- `JM3DSkin_SetEntityExpression`、`JM3DSkin_SetEntityPartVisible`、`JM3DSkin_SetEntityTexture`、`JM3DSkin_SetEntityMaterial`、`JM3DSkin_SetEntityVisible`、`JM3DSkin_SetEntityScale`、`JM3DSkin_SetEntityOffset`、`JM3DSkin_SetEntityAnimSpeed`
- `JM3DSkin_BindItemToEntityBone`、`JM3DSkin_UnbindEntityAccessory`、`JM3DSkin_AttachParticleToEntityBone`、`JM3DSkin_RemoveEntityParticles`、`JM3DSkin_RegisterHook`、`JM3DSkin_UnregisterHook`
- `JM3DSkin_OnAnimTransition`、`JM3DSkin_SetAnimBlendTime`、`JM3DSkin_RegisterAnimTransition`、`JM3DSkin_RegisterAnimMiddleware`、`JM3DSkin_UnregisterAnimMiddleware`、`JM3DSkin_SetExternalAnimDriver`、`JM3DSkin_PauseBuiltinLocomotion`
- `JM3DSkin_RegisterMarketItem`、`JM3DSkin_UnregisterMarketItem`、`JM3DSkin_RegisterMarketProvider`、`JM3DSkin_OpenNetEaseModPage` 等（完整列表见 `constants.ALL_PUBLIC_API_EVENTS`）

## 系列折叠收纳接口（Series API & JSON Schema）

将多款皮肤折叠收纳到衣橱里的单个系列格子中：点击一次原地展开该系列全部成员皮肤，再次点击折叠回单个格子；搜索关键字时自动展开命中成员。

### 1. 纯资源包 JSON 声明（`modconfigs/jm3dskin_packs/<pack_id>.json`）
- 顶层可选 `"series"` 数组：
  ```json
  "series": [
    {
      "series_id": "academy_set",
      "name": "学院系列",
      "icon": "textures/my_pack/thumb_girl",
      "card_bg": "textures/my_pack/bg_academy",
      "description": "可选简介",
      "sort_order": 0,
      "default_expanded": false,
      "skin_ids": ["girl_a", "boy_b"]
    }
  ]
  ```
- 也可直接在单款皮肤内声明 `"series_id"`（兼容别名 `"series"` / `"group_id"`），以及可选 `"series_name"` / `"series_icon"` / `"series_card_bg"` 自动聚合。

### 2. 客户端 Python 接口（`JM3DSkinScripts.client.public_api`）
- `register_series(series_def)`：动态注册/覆盖系列。
- `unregister_series(series_id)`：注销运行时系列并清除绑定覆盖。
- `assign_skin_to_series(pack_id, skin_id, series_id)`：动态归入系列（传 `""` 移出）。
- `get_series(series_id)` / `list_series(pack_id=None)`：查询系列定义与成员列表。
- `set_series_expanded(series_id, expanded=True)` / `toggle_series(series_id)` / `is_series_expanded(series_id)`：控制并查询折叠状态。

### 3. 跨模组事件
- 入站：`JM3DSkin_RegisterSeries`、`JM3DSkin_UnregisterSeries`、`JM3DSkin_AssignSkinSeries`、`JM3DSkin_SetSeriesExpanded`
- 出站通知：`JM3DSkin_SeriesChanged`（`{api_version, series_id, action, expanded?}`）

## 动作轮盘开放扩展接口（Wheel Action API，`api_version: 10`）

动作轮盘（`actions` 页签）不再局限于播放骨骼动画：第三方模组可注册任意自定义回调、客户端/服务端事件、自定义 UI/道具界面跳转与触发器。

### 1. 客户端 Python 接口（`JM3DSkinScripts.client.public_api`）
- `register_wheel_action(action_def, source_mod="external")`：注册或覆盖一个轮盘条目（`action_id` 与 `emote_id` 互为别名）。
- `unregister_wheel_action(action_id, source_mod="external")`：按 ID 注销动态条目。
- `list_wheel_actions(tab="actions")`：获取合并并经条件筛选、排序后的当前可用条目。

### 2. 支持的开放字段（JSON `emotes[]` 与运行时 `register_wheel_action` 通用）
| 字段 | 类型 | 说明 |
| :--- | :--- | :--- |
| `action_id` / `emote_id` | `str` | 唯一条目 ID |
| `name` | `str` | 轮盘显示名称 |
| `kind` | `str` | `'emote'` 或 `'custom'`（无动画字段时运行时默认 `'custom'`） |
| `tab` | `str` | 页签，默认 `'actions'` |
| `callback` | `callable` | （仅运行时）点击时调用 `callback(ctx)` |
| `client_event` | `str` / `dict` | 广播客户端事件（支持 `{'event_name': ..., 'payload': {...}}`） |
| `server_event` | `str` / `dict` | 上报服务端事件（经 `JM3DSkinC2SWheelCustomAction` 限流转发） |
| `open_ui` | `str` / `dict` | 打开界面：快捷字符串 `'wardrobe'` / `'market'` / `'tuner'`，或 `{'mod_name', 'ui_key', 'params', 'mode': 'push'|'create'}` / `{'netease_mod_id', 'category_name'}`；关闭轮盘先于打开 UI |
| `trigger_id` | `str` | 调用 `trigger_custom_action(trigger_id, override=payload)` |
| `payload` | `dict` | 透传给回调/事件的附加参数 |
| `close_wheel` | `bool` / `None` | 点击后是否关闭轮盘（`open_ui` 默认关闭） |
| `tip` | `str` / `None` | 自定义提示文案（传 `""` 关闭默认提示） |
| `order` | `int` | 排序权重（越小越靠前，默认 `0`） |
| `skin_ids` / `pack_ids` | `list[str]` | 仅在当前穿戴匹配皮肤/包时显示 |
| `condition_fn` | `callable` | （仅运行时）`condition_fn(ctx) -> bool` 动态显隐 |
| `skeleton_anim` / `animation` | `str` | 可选联动动画剪辑（空则不触发 `play_emote`） |

### 3. 跨模组事件
- 客户端入站：`JM3DSkin_RegisterWheelAction`、`JM3DSkin_UnregisterWheelAction`
- 客户端出站：`JM3DSkin_WheelActionTriggered`（`{api_version, player_id, action_id, emote_id, kind, name, source_mod, tab, payload}`）
- 服务端出站：`JM3DSkin_Server_WheelActionTriggered`（同时若 `server_event` 非空，会直接 `BroadcastEvent(server_event, out)`）

---

## 纯引擎与多模组协作接口（`4.7.0` / `api_version: 11`）

### 1. 双保险 `JM3DSkin_ApiReady` 握手（推荐写法）
避免模组加载顺序不确定导致的漏接或未就绪调用：
```python
def _init_jm3d_bridge(self):
    self._jm3d_ready = False
    self.ListenForEvent('JM3DSkin', 'JM3DSkinClientSystem', 'JM3DSkin_ApiReady', self, self._on_jm3d_ready)
    from JM3DSkinScripts.client import public_api as jm3d
    if jm3d.is_ready():
        self._on_jm3d_ready(jm3d.get_api_info())
```

### 2. 能力探测 (`API_CAPABILITIES`)
`get_api_info()['capabilities']` 与 `has_capability(cap_name)` 暴露当前能力集合：
`'dual_engine'`, `'series'`, `'wheel_actions'`, `'engine_only'`, `'direct_model'`, `'ui_entry_policy'`, `'model_info'`, `'bone_attach'`, `'synced_free_model'`, `'entity_override_stack'`, `'entity_bindings'`, `'conditional_entity_replace'`, `'hitbox_sync'`, `'action_priority_markers'`, `'paperdoll_helper'`, `'diagnose'`。

### 3. UI 入口策略与静默模式
- 服务端：`set_ui_entry_policy(show_wardrobe_entry=None, show_emote_entry=None, allow_hotkeys=None, player_id=None)`（支持全局或单玩家持久化，自动同步）。
- 聊天指令：`/jm3d ui <wardrobe|emote|hotkeys> <on|off> [player]`。
- 跨模组事件：`JM3DSkin_Server_SetUIEntryPolicy`。

### 4. 服务端同步 FreeModel 与软上限 (`max_synced_free_models`)
- `set_max_synced_free_models(limit)`：默认 `64`，范围 `0..1024`，**`0` 表示不限制**。
- `spawn_synced_free_model(key_or_id, pack_id='', skin_id='', model_name='', pos=(0,0,0), rot=(0,0,0), scale=1.0, anim='idle', loop=True, material='', texture='', ttl=0.0, dimension=0, source_mod='external')`
- `update_synced_free_model(key_or_id, **patch)` / `remove_synced_free_model(key_or_id)`
- 支持 `ttl > 0` 到期自动销毁、新玩家入服及切维度自动 `sync_all`。
- 聊天指令：`/jm3d maxfree <n>`。

### 5. 动态骨骼挂件与实体覆盖栈
- **动态骨骼挂件**：`attach_model_to_bone(target_id, slot_key, model_name, bone_name='body', offset=None, rot=None, scale=1.0, anim='', loop=True, material='', texture='', source_mod='external')` / `detach_model_from_bone(target_id, slot_key)`（服务端与客户端均提供同名接口）。
- **实体模型覆盖栈**：`push_entity_model_override(entity_id, source_mod, pack_id='', skin_id='', model_name='', priority=10, variant_id='', scale=1.0, offset=None, default_anim='idle', hitbox=None)` / `pop_entity_model_override(entity_id, source_mod)`（按优先级生效，`EntityRemoveEvent` 自动清理）。
- **一键清理**：`cleanup_source_mod(source_mod)`（移除该模组注册的同步 FreeModel、骨骼挂件、实体覆盖、钩子与权限提供者）。

### 6. JSON 新增字段：`entity_bindings`、`hitbox`、`hidden_in_wardrobe` / `engine_only`
- 皮肤定义支持：`hidden_in_wardrobe` (`bool`)、`engine_only` (`bool`)、`hitbox` (`[width, height]` 正数)。
- 顶层支持 `entity_bindings` 列表，支持条件替换字段 `name_exact`、`name_contains`、`tag`、`model_name`、`hitbox`。
- 服务端 `apply_entity_model` 传入 `hitbox` 时会自动保存原碰撞箱大小并 `SetSize((w, h))`，`reset_entity_model` 时自动还原。

### 7. 动作优先级与诊断指令
- 动作优先级标记 (`action_priority_markers`)：外部驱动与状态机按优先级仲裁。
- `/jm3d diagnose`：输出服务端统计（版本、API 版本、玩家/实体模型/覆盖/挂件/自由模型数量及上限）并向调用方客户端请求诊断摘要。
- `/jm3d inspect [player|entity_id]`：查看目标的当前模型、碰撞箱覆盖、骨骼挂件与实体覆盖栈。
- 客户端辅助：`get_player_model_info(player_id='')`、`get_entity_model_info(entity_id)`、`render_skin_on_paperdoll(ui_node, control_path, ...)`、`register_engine_model(pack_id, skin_id, model_name, **kwargs)`、`unregister_runtime_pack(pack_id)`。
