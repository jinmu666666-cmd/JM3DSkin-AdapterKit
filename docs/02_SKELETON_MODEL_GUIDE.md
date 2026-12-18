# 指南 02：网易骨骼模型 (`skeleton`) 皮肤制作与多包合并指南

**JM3DSkin** 原生支持网易《我的世界》特有的骨骼模型格式（`models/netease_models.json` + `skeleton/` + `mesh/` + `animation/`），适合高精度二次元/MMD/VRM/自定义骨骼角色。

> **重要提示**：若基于 `templates/skeleton_pack/` 模板制作新包，请**务必**先更换 `manifest.json` 中的 `header.uuid` 与 `modules[0].uuid` 为新的 UUIDv4。

---

## 第一步：准备网易骨骼模型资源

1. 将以下文件放入资源包 `models/` 目录（全部纯小写英文文件名）：
   - `models/skeleton/<模型名>_skeleton.json`
   - `models/mesh/<模型名>_mesh.json`
   - `models/animation/<模型名>_idle.json`、`run.json`、`emote.json` 等
   - `models/netease_models.json`
2. 贴图放入：`textures/models/<贴图名>.png`（与 `mesh` 材质名及 `netease_models.json` 中的 `"texture": {"tex0": "..."}` 对应）。
3. 推荐同时提供第一人称手臂模型（`arm_model`），以便第一人称视角也能显示专属手部模型。

---

## 第二步：配置 `bone_aliases`（支持 MMD / VRM / 自定义骨骼）

如果你的骨骼命名不是标准的 `head` / `body` / `rightArm`，可以在 `modconfigs/jm3dskin_packs/<pack_id>.json` 中为皮肤配置 `bone_aliases`：

```json
"bone_aliases": {
    "root": "全ての親",
    "waist": "下半身",
    "body": "上半身",
    "head": "頭",
    "leftArm": "左腕",
    "rightArm": "右腕",
    "leftLeg": "左足",
    "rightLeg": "右足",
    "rightItem": "右手首"
}
```

> **懒人技巧**：在 [`tools/pack_wizard.html`](../tools/pack_wizard.html) 中选择引擎为 `skeleton`，即可一键点击 **「MMD 日文一键映射」** 或 **「VRM 一键映射」** 自动填充！
>
> **V10.0 作者自定义衣橱展示**：可在皮肤条目中配置可选字段 `"preview_anim"`（如 `"wave"` / `"dance"`）、`"preview_bg"`（左侧 3D 舞台背景贴图路径）与 `"card_bg"`（右侧皮肤卡片背景贴图路径）。

---

## 第三步：多骨骼资源包原生共存与可选合并

经网易 3.10 (`haldra` RenderDragon) 实机验证：
- 多个纯资源包同时挂载时，各包的 `models/netease_models.json` 会**自动原生合并**（只要模型键名不重名即可直接共存，`skeleton` 与 `bedrock_geo` 纯资源包均可零代码叠加！）。
- 注意：`models/netease_models/*.json` 子目录不会被引擎加载，所有骨骼模型键必须写在 `models/netease_models.json` 中。

**可选省位合并（Bonus 工具）**：
如果你想把多个骨骼资源包合并为单个资源包以减少挂载数量，或排查重名模型键冲突：
1. 打开 [`tools/pack_wizard.html`](../tools/pack_wizard.html)，切换到顶部 **「多骨骼包合并器」** 标签页。
2. 选择多个骨骼资源包的 `models/netease_models.json`（或粘贴并用 `---` 分隔）。
3. 点击 **「合并 JSON」**，工具会自动检测重名键冲突并生成统一的 `netease_models.json`。
