# 指南 03：饰品挂件 (`accessories`) 与动作表情 (`emotes`) 扩展包指南

你可以制作**纯饰品/纯动作扩展包**（`skins` 留空），让玩家在使用任意 3D 皮肤时自由混搭你的翅膀、光环、背包、武器挂件与动作轮盘表情！

> **重要提示**：若基于 `templates/accessory_emote_pack/` 模板制作新包，请**务必**先更换 `manifest.json` 中的 `header.uuid` 与 `modules[0].uuid` 为新的 UUIDv4。

---

## 一、饰品挂件 (`accessories`) 规范

JM3DSkin 提供 8 个标准饰品槽位（同一槽位可穿戴 1 件，不同槽位可同时叠加）：
- `head_top`（头顶：皇冠、猫耳、光环）
- `face`（面部：护目镜、面具、单片眼镜）
- `back`（背部：翅膀、披风、喷气背包）
- `waist`（腰部：剑鞘、尾巴、腰包）
- `left_hand` / `right_hand`（左右手：法杖、光剑）
- `shoulder_l` / `shoulder_r`（左右肩：肩甲、宠物小精灵）

配置示例（放入 `modconfigs/jm3dskin_packs/<pack_id>.json` 的 `accessories` 数组）：

```json
{
    "accessory_id": "cyber_wings",
    "name": "赛博光翼",
    "slot": "back",
    "engine": "bedrock_geo",
    "geometry": "geometry.mypack_cyber_wings",
    "texture": "textures/entity/mypack/cyber_wings",
    "attach_bone": "body",
    "offset": [0.0, 0.0, 0.0],
    "rotation": [0.0, 0.0, 0.0],
    "scale": 1.0,
    "preview_texture": "textures/mypack/thumb_wings"
}
```

---

## 二、自定义动作表情 (`emotes`) 规范

动作表情可同时支持基岩几何体（`.animation.json`）和网易骨骼模型（`skeleton_anim`）：

```json
{
    "emote_id": "victory_pose",
    "name": "胜利欢呼",
    "engine": "both",
    "animation": "animation.mypack.victory",
    "skeleton_anim": "emote",
    "duration": 2.0,
    "loop": true,
    "icon": "textures/mypack/thumb_emote"
}
```

- `engine`: 可选 `bedrock_geo`、`skeleton` 或 `both`。
- `loop`: `true` 表示循环播放直到玩家移动或手动停止；`false` 表示播放 `duration` 秒后自动结束。
- 将 Bedrock `.animation.json` 放入资源包的 `animations/` 目录即可自动被客户端识别。
