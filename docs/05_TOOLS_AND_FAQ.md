# 指南 05：向导网页、校验器使用与常见踩坑排查

---

## 一、工具清单

1. **零门槛生成向导 (`tools/pack_wizard.html`)**：
   - 双击即可在任意现代浏览器离线打开。
   - 内置 **皮肤包生成向导**（支持一键下载 `.zip` 骨架）、**双哈希计算器**、**MMD/VRM 骨骼一键映射**、**实时合规检查** 以及 **多骨骼包合并器**。
2. **命令行校验器 (`tools/validate_skin_pack.py`)**：
   - 纯 Python 3 标准库实现，零额外依赖。
   - 支持同时校验多个资源包并检测跨包 UUIDv4 冲突：
     ```bash
     python -X utf8 tools/validate_skin_pack.py --target "包目录1" "包目录2"
     ```
   - 校验模板骨架时可加 `--template` 参数。

---

## 二、常见踩坑排查 (FAQ)

### Q1：导入纯资源包后，衣橱列表里没有显示我的皮肤包？
请按以下顺序检查：
1. 资源包是否已在世界设置中启用？
2. `texts/zh_CN.lang` 中是否包含 **两行** 正确的双哈希键（`jm3dskin.h1.XXXX=<pack_id>` 与 `jm3dskin.h2.YYYY=<pack_id>`）？请运行 `validate_skin_pack.py` 核对。
3. `modconfigs/jm3dskin_packs/<pack_id>.json` 的文件名是否与 JSON 内的 `pack_id` 完全一致？
4. 如果是基于 `templates/` 模板复制制作的包，是否已更换 `manifest.json` 中的 `header.uuid` 与 `modules[0].uuid`（避免与模板 UUID 冲突）？

### Q2：贴图出现粉黑格子、无法加载或透明背景变成棋盘格？
- **粉黑格子**：检查 `texture` 路径是否含大写字母或中文（网易 3.10 要求纯小写 ASCII 路径），以及是否误加了 `.png` 后缀（配置文件中 `texture` 不带 `.png`）。
- **棋盘格**：请确保导出 PNG 时选择透明背景（RGBA 32-bit），不要把画布棋盘格合并到图层中。

### Q3：多个骨骼资源包同时启用时能否共存？有重名冲突怎么办？
- 网易 3.10 引擎会**自动合并**多个纯资源包的 `models/netease_models.json`（只要模型键名不冲突即可直接共存；注意 `models/netease_models/*.json` 不会被加载，务必写在 `models/netease_models.json` 中）。
- 如需排查重名冲突或将多个骨骼包「合并为单包省位」，可使用 `pack_wizard.html` 中的 **「多骨骼包合并器」**（详见 [`02_SKELETON_MODEL_GUIDE.md`](./02_SKELETON_MODEL_GUIDE.md)）。

### Q4：多人联机时队友看不到我的自定义尺寸缩放？
- 默认出于竞技公平考虑，非房主/非管理员玩家的缩放调整可能受世界政策限制。房主可在官方 Mod 设置或世界规则中开启「允许非管理员缩放」及调整允许范围。

---

## 三、V18.0 (`4.6.0`) 支持格式矩阵与 FAQ

| 格式 | 推荐工具 | 依赖 | 输出引擎 / 说明 |
| :--- | :--- | :--- | :--- |
| `.vrm` (0.x/1.0), `.glb`, `.gltf` (非 Draco) | `vrm_glb_to_jm3dskin.py` | 纯 Python + Pillow | `skeleton`（19 骨全生态映射 + 内嵌动画提取） |
| `.pmx` + `.vmd` / `.vpd` | `pmx_vmd_to_jm3dskin.py` | 纯 Python + Pillow | `skeleton`（MMD 骨骼 + VMD 动作） |
| `.obj` + `.mtl` | `obj_to_jm3dskin.py` | 纯 Python + Pillow | `skeleton`（8 槽位饰品或 2 骨皮肤） |
| `.bbmodel` | `bbmodel_to_jm3dskin.py` | 纯 Python + Pillow | `bedrock_geo`（Blockbench 原生方格几何体 + 动画） |
| `.fbx`, `.usd`/`.usda`/`.usdc`/`.usdz`, `.blend`, Draco `.gltf` | `blender_to_jm3dskin.py` | Blender 无头模式 | `skeleton`（自动找回 FBX 贴图并保留骨骼权重） |
| `.stl`, `.3mf` | **不支持（明确拒绝）** | — | 见下方 Q5 |

### Q5：为什么不直接支持 `.stl` 和 `.3mf`？
- `.stl` 与 `.3mf` 是 **3D 打印网格格式**，只保存三角面片，**不包含骨骼绑定权重、不包含标准 UV 贴图坐标**（且常见数百万高模面数）。直接强行导入无法做动作且无贴图。请先在 Blender 中重拓扑（控制面数）、展开 UV 并绘制/烘焙贴图后，再导出为 `.glb` 或 `.obj` 进行转换。
