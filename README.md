# JM3DSkin V18.0 (`4.6.0`) 多格式 3D 生态适配工具包 (`JM3DSkin_AdapterKit`)

欢迎使用 **JM3DSkin V18.0 (`4.6.0` / `api_version: 9`)** 独立生态适配工具包！本工具包专为 **3D 动漫与通用骨骼创作者（VRM 0.x/1.0 / GLB / glTF / PMX+VMD / FBX / USD / Blend / OBJ / Blockbench `.bbmodel`）**、**饰品/动作作者** 与 **第三方 Mod 开发者** 设计，**不包含任何 JM3DSkin 内部源码**。

---

## 一、目录结构导航

| 路径 | 用途说明 |
| :--- | :--- |
| [`tools/vrm_glb_to_jm3dskin.py`](./tools/vrm_glb_to_jm3dskin.py) | VRM 0.x/1.0、GLB 与分离式 `.gltf`（外链 `.bin`/贴图/Base64）一键无损转换（19 骨全生态映射、内嵌骨骼动画提取 `--anim-map`/`--prefer-embedded`、`--max-tris 0`、`2048x2048` 图集、`--pack-id` 成包） |
| [`tools/pmx_vmd_to_jm3dskin.py`](./tools/pmx_vmd_to_jm3dskin.py) | 原生 MMD `.pmx` 2.0/2.1 模型 + `.vmd` 动作纯 Python 一键无损转换与成包 |
| [`tools/obj_to_jm3dskin.py`](./tools/obj_to_jm3dskin.py) | 纯 Python 零 Blender `.obj` + `.mtl` 转换器（支持 8 槽位饰品 `--mode accessory` 与 2 骨皮肤 `--mode skin`） |
| [`tools/bbmodel_to_jm3dskin.py`](./tools/bbmodel_to_jm3dskin.py) | 纯 Python 零 Blender Blockbench `.bbmodel` 转换器（输出原生 `bedrock_geo` 几何体 + 贴图 + 动画） |
| [`tools/blender_to_jm3dskin.py`](./tools/blender_to_jm3dskin.py) | Blender 无头转换器（支持 `.fbx` 外链贴图找回 / `.usd`/`.usdz` / Draco `.gltf` / `.blend` / `.obj` 保留骨骼蒙皮权重；明确拒绝 `.stl`/`.3mf`） |
| [`tools/pack_wizard.html`](./tools/pack_wizard.html) | 离线可视化向导（`.zip` 骨架导出 + 双哈希 + MMD/VRM 骨骼映射 + 多骨骼包合并器） |
| [`tools/validate_skin_pack.py`](./tools/validate_skin_pack.py) | 纯 Python 3 标准库皮肤包校验器（路径、UUIDv4/`dependencies`、`netease_models.json` 实体与 `>28` 骨告警、JSON Schema、双哈希、PNG 头校验） |
| [`templates/skeleton_pack/`](./templates/skeleton_pack/) | 零代码网易骨骼模型 (`skeleton`) 皮肤包空白模板 |
| [`templates/accessory_emote_pack/`](./templates/accessory_emote_pack/) | 零代码 3D 骨骼饰品挂件与动作扩展包空白模板 |
| [`examples/third_party_mod_adapter.py`](./examples/third_party_mod_adapter.py) | 第三方 Mod Python 2.7 跨模组事件总线接入总览示例 |
| [`examples/01_mob_replacer_example.py`](./examples/01_mob_replacer_example.py) | 联动范例 01：生物/怪物全局 3D 替换（`auto_anim` + `anim_map`） |
| [`examples/02_maid_companion_example.py`](./examples/02_maid_companion_example.py) | 联动范例 02：女仆/NPC 伴侣（`persist=True`、可复用选肤器、换装表情与手持） |
| [`examples/03_horror_stalker_example.py`](./examples/03_horror_stalker_example.py) | 联动范例 03：恐怖/Boss 演出（定格、序列演出、粒子挂骨、Jumpscare、玩家锁定） |
| [`examples/04_vip_shop_permission_hook.py`](./examples/04_vip_shop_permission_hook.py) | 联动范例 04：VIP 商城权限提供者与可取消生命周期钩子 (`api_version: 9`) |
| [`examples/05_action_overhaul_and_market_example.py`](./examples/05_action_overhaul_and_market_example.py) | 联动范例 05：动作优化中间件、过渡混合、光影/清晰度、预览控制与服装市场 (`api_version: 9`) |
| [`docs/01_QUICKSTART_VRM_ANIME_PACK.md`](./docs/01_QUICKSTART_VRM_ANIME_PACK.md) | 指南 01：5 分钟将 VRM/GLB/FBX 动漫角色转换为纯资源包 |
| [`docs/02_SKELETON_MODEL_GUIDE.md`](./docs/02_SKELETON_MODEL_GUIDE.md) | 指南 02：网易骨骼模型规范与多包原生共存/合并指南 |
| [`docs/03_ACCESSORY_AND_EMOTE_GUIDE.md`](./docs/03_ACCESSORY_AND_EMOTE_GUIDE.md) | 指南 03：饰品挂件与动作表情扩展包指南 |
| [`docs/04_MOD_API_INTEGRATION.md`](./docs/04_MOD_API_INTEGRATION.md) | 指南 04：第三方 Mod 跨模组事件总线接入指南 |
| [`docs/06_DEPENDENCY_INTEGRATION_COOKBOOK.md`](./docs/06_DEPENDENCY_INTEGRATION_COOKBOOK.md) | 指南 06：前置联动实战手册（纯资源包/API 获取/生物替换/女仆与恐怖模组/动作覆盖栈） |
| [`docs/API_REFERENCE.md`](./docs/API_REFERENCE.md) | 前置模组公共 SDK API 参考 (`api_version: 9`：客户端/服务端 Python API、事件总线与皮肤 JSON 自定义块) |
| [`docs/05_TOOLS_AND_FAQ.md`](./docs/05_TOOLS_AND_FAQ.md) | 指南 05：向导网页、校验器使用与常见踩坑排查 |
| [`api_stubs/`](./api_stubs/) | 纯接口存根（`jm3dskin_constants.py` / `jm3dskin_client_api.py` / `jm3dskin_server_api.py`，供 IDE 自动补全，不含模组本体） |
| [`tools/requirements.txt`](./tools/requirements.txt) | CLI 工具最小依赖说明（`Pillow>=9.0.0`） |
| [`LICENSE`](./LICENSE) | MIT 开源协议（仅适用于 AdapterKit 文档/模板/工具/接口存根） |

---

## 二、快速开始

1. 使用 `tools/vrm_glb_to_jm3dskin.py --pack-id <pack_id>` 一条命令将 `.vrm` 或 `.glb` 无损转换为完整纯资源包（自动生成 `manifest.json`、双哈希 `texts/*.lang`、`modconfigs/jm3dskin_packs/<pack_id>.json` 与 `pack_icon.png`）。
2. 如需可视化批量编辑或合并多骨骼包，可双击打开 [`tools/pack_wizard.html`](./tools/pack_wizard.html)。
3. 运行校验器确认 0 错误：
   ```bash
   python -X utf8 tools/validate_skin_pack.py --target "你的皮肤包目录"
   ```
4. 挂载资源包进游戏，JM3DSkin 将通过双哈希 lang 键自动发现并加载你的高清 3D 动漫皮肤！

> **重要提示（使用 `templates/` 模板必读）**：复制 [`templates/skeleton_pack/`](./templates/skeleton_pack/) 或 [`templates/accessory_emote_pack/`](./templates/accessory_emote_pack/) 制作新皮肤包时，**必须**更换 `manifest.json` 中 `header.uuid` 与 `modules[0].uuid` 为全新的 UUIDv4，否则会与模板或其他皮肤包发生 UUID 冲突导致无法加载或校验失败。
