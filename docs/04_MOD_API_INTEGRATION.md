# 指南 04：第三方 Mod 跨模组事件总线接入指南 (Python 2.7 ModSDK)

**JM3DSkin V18.0 (`4.6.0`)** 对所有第三方 Mod 开放完整的跨模组事件总线（`api_version: 9`，支持全套客户端 `JM3DSkin_*` 事件与服务端 `JM3DSkin_Server_*` 事件，以及 `JM3DSkinScripts.client.public_api` / `JM3DSkinScripts.server.public_api` 直接 Python SDK）。

完整可运行代码见：[`examples/third_party_mod_adapter.py`](../examples/third_party_mod_adapter.py)，全量签名表见 [`docs/API_REFERENCE.md`](./API_REFERENCE.md)。

---

## 一、网易 ModSDK 跨模组调用必读

在网易 ModSDK 中，**`self.BroadcastEvent(...)` 只会在当前 Mod 自己的 System 命名空间内广播**。  
调用 JM3DSkin 时，必须获取 JM3DSkin System 并调用它的 `.BroadcastEvent(...)`，且回调监听同样注册在 `("JM3DSkin", "JM3DSkinClientSystem")`：

```python
jm_cli = clientApi.GetSystem("JM3DSkin", "JM3DSkinClientSystem")
if jm_cli:
    jm_cli.BroadcastEvent("JM3DSkin_EquipSkin", {
        "pack_id": "my_skin_pack",
        "skin_id": "my_anime_hero",
    })
```

---

## 二、常用公开事件速查（全量 98 个客户端 + 45 个服务端）

| 事件名 | 方向 | 说明与主要参数 |
| :--- | :--- | :--- |
| `JM3DSkin_ApiReady` | JM3DSkin → 第三方 | 初始化完成广播：`api_version` (`9`), `mod_name`, `mod_version`, `events` |
| `JM3DSkin_SkinChanged` | JM3DSkin → 第三方 | 玩家皮肤/配饰变化广播：`player_id`, `state` |
| `JM3DSkin_OnActionEvent` | JM3DSkin → 第三方 | 动作事件触发广播：`api_version`, `player_id`, `event_name`, `action` |
| `JM3DSkin_QueryCatalog` | 第三方 → JM3DSkin | 查询全部已发现资源包/模型/动作：`callback_event`, `request_id` |
| `JM3DSkin_QueryState` | 第三方 → JM3DSkin | 查询玩家当前装扮：`player_id`, `callback_event`, `request_id` |
| `JM3DSkin_EquipSkin` | 第三方 → JM3DSkin | 穿戴皮肤：`pack_id`, `skin_id`, `variant_id` (可选) |
| `JM3DSkin_ResetSkin` | 第三方 → JM3DSkin | 还原原版皮肤：`{}` |
| `JM3DSkin_SetPartVariant` | 第三方 → JM3DSkin | 切换部件显隐/变体：`part_id`, `visible`, `variant_id` |
| `JM3DSkin_SetAccessory` | 第三方 → JM3DSkin | 穿戴/卸下饰品：`slot`, `accessory_id` (空字符串卸下) |
| `JM3DSkin_SetArmorHide` | 第三方 → JM3DSkin | 隐藏原版护甲槽位：`helmet`, `chestplate`, `leggings`, `boots` |
| `JM3DSkin_SetFirstPersonArm` | 第三方 → JM3DSkin | 开关第一人称 3D 手臂：`enabled` (bool) |
| `JM3DSkin_PlayEmote` / `JM3DSkin_StopEmote` | 第三方 → JM3DSkin | 播放/停止动作表情：`emote_id`, `loop` |
| `JM3DSkin_RegisterEventAction` / `JM3DSkin_UnregisterEventAction` | 第三方 → JM3DSkin | 绑定原版客户端事件动作：`event_name`, `action`, `source_mod` |
| `JM3DSkin_RegisterCustomTrigger` / `JM3DSkin_TriggerCustomAction` | 第三方 → JM3DSkin | 注册并触发自定义动作触发器 |
| `JM3DSkin_AddEmote` / `JM3DSkin_RemoveEmote` | 第三方 → JM3DSkin | 动态向动作轮盘增删表情：`emote_id`, `name`, `skeleton_anim`, `duration`, `loop` |
| `JM3DSkin_ApplyEntityModel` / `JM3DSkin_PlayEntityAction` / `JM3DSkin_ResetEntityModel` / `JM3DSkin_BindEntityAccessory` | 第三方 → JM3DSkin | 将 3D 模型、动作与饰品应用到任意 NPC/实体 |
| `JM3DSkin_SpawnFreeModel` / `JM3DSkin_RemoveFreeModel` | 第三方 → JM3DSkin | 在世界坐标创建/销毁独立 `FreeModel` |
| `JM3DSkin_Server_*` (共 45 个) | 第三方 → 服务端 | `EquipSkin`, `ResetSkin`, `PlayEmote`, `ApplyEntityModel`, `PlayEntityAction`, `ResetEntityModel`, `QueryState` 等 |

> **注意**：网易 3.10 ModSDK 运行于严格 Python 2.7，传递给 C++ API 的中文字符串必须为 UTF-8 `str`，禁止使用 f-string、类型注解或无参 `super()`。
