# 指南 01：5 分钟将 VRM / GLB / FBX 动漫角色转换为 JM3DSkin 纯资源包

**JM3DSkin V18.0 (`4.6.0`)** 专注于高精度无损 3D 动漫骨骼模型（类似 Java 版 MMDSkin）。无需编写任何 Mod 代码，只需一条命令即可将 `.vrm`、`.glb`、`.fbx` 模型打包为可热插拔的纯资源包！

---

## 第一步：准备 VRM / GLB / FBX 模型

- **VRM / GLB（推荐，零依赖）**：任意 VRoid Studio 导出的 `.vrm`（支持 VRM 0.x 与 VRM 1.0）或 `.glb` 模型。
- **FBX / OBJ / BLEND**：如果已有 Blender 5.2，可用内置 `tools/blender_to_jm3dskin.py` 自动减面并转换。

---

## 第二步：一键转换模型与贴图图集

### 方式 A：纯 Python 一条命令无损转换并直接成包（无需 Blender）
```bash
python -X utf8 tools/vrm_glb_to_jm3dskin.py ^
    --input "你的角色.vrm" ^
    --out "MyAnimeSkin_RP" ^
    --name my_anime_girl ^
    --pack-id my_anime_skin_rp ^
    --pack-name "我的高清动漫皮肤" ^
    --author "YourName" ^
    --preview-anim wave ^
    --card-bg "textures/my_anime_skin_rp/bg_card" ^
    --card-cover "textures/my_anime_skin_rp/cover_custom" ^
    --cover-anim wave --cover-time 0.3
```
> 可选 `--preview-anim` / `--card-bg` / `--card-cover` / `--cover-anim` / `--extra-anim`（V11.0）：自动完成右手系→网易左手系转换（`-X` 右手、`+X` 左手、`-Z` 朝前），支持作者自定义卡片封面/背景与额外动作导入！
转换器默认采用 **100% 无损模式（`--max-tris 0`）** 与 **`2048x2048` 透明通道图集**，并自动完成：
1. 将所有材质贴图（含 `emissiveTexture` / `emissiveFactor` 自发光与 `COLOR_0` 顶点色）打包为单张 `2048x2048` 真实透明通道图集 `textures/models/my_anime_girl.png`（含 4px 防溢边采样保护）并重映射 UV；人形角色还会自动烘焙 7 套面部表情贴图（`default` / `blink` / `smile` / `hurt` / `shy` / `angry` / `sleep`）与最多 6 根 VRM/PMX 次级物理飘动骨骼（`sway_wind` / `sway_run` / `sway_fall` / `sway_turn_l` / `sway_turn_r`）。
2. 将模型高度归一化为标准 `31.0` 单位（`Y ∈ [0, 31]`，脚底踩地、`-Z` 正向朝前），并自动生成 `fp_hide_bones: ["head"]` 与 `item_bindings`。
3. 自动生成第一人称手臂子模型 `my_anime_girl_arm` 与全套动作（含 `idle`, `walk`, `run`, `sneak_walk`, `jump`, `sneak`, `swim`, `attack`, `wave`, `dance`, `sit`, `salute`, `use_item`, `bow_charge`, `shield_block`, `climb`, `elytra_glide`, `hurt`, `carry_hold`, `carried`, `gun_aim`, `katana_slash`）。
4. 自动在 `models/netease_models.json` 中注册模型键；当传入 `--pack-id` 时，同时生成 `manifest.json`、双哈希 `texts/zh_CN.lang` & `en_US.lang`、`modconfigs/jm3dskin_packs/<pack_id>.json`、`256x320` A-pose 头像以及 `pack_icon.png`。

### 方式 B：原生 MMD `.pmx` + `.vmd` + `.vpd` 一键转换（无需 Blender）
```bash
python -X utf8 tools/pmx_vmd_to_jm3dskin.py ^
    --pmx "你的角色.pmx" ^
    --vmd "wave=挥手.vmd" ^
    --vpd "pose.vpd" ^
    --out "MyMMDSkin_RP" ^
    --name my_mmd_girl ^
    --pack-id my_mmd_skin_rp ^
    --pack-name "我的 MMD 皮肤"
```

### 方式 B：通过 Blender 5.2 无头转换 `.fbx` / `.vrm` / `.glb`
```bash
"C:\Program Files\Blender Foundation\Blender 5.2\blender.exe" -b ^
    --python tools/blender_to_jm3dskin.py -- ^
    --input "你的角色.fbx" ^
    --out "MyAnimeSkin_RP" ^
    --name my_anime_girl ^
    --max-tris 8500
```

---

## 第三步：用向导生成配置并校验打包

1. 打开 [`tools/pack_wizard.html`](../tools/pack_wizard.html)，填写 `pack_id`、名称与 `model_name`（与上面 `--name` 一致），可一键点击 **「VRM 一键映射」** 或 **「MMD 日文一键映射」** 生成 `bone_aliases`。
2. 将生成的 `manifest.json`、`texts/zh_CN.lang`、`modconfigs/jm3dskin_packs/<pack_id>.json` 放入 `MyAnimeSkin_RP/`。
3. 运行校验器确认 0 错误：
   ```bash
   python -X utf8 tools/validate_skin_pack.py --target "MyAnimeSkin_RP"
   ```
4. 挂载资源包进游戏，按 **`K`** 键或点击背包顶部 **`[衣架]`** 即可试穿！

---

## 三、V18.0 (`4.6.0`) 多格式生态与皮肤 JSON 自定义块

- **多格式转换矩阵**：
  - `.vrm` / `.glb` / 分离式 `.gltf`（外链 `.bin`/贴图/Base64）：使用 `tools/vrm_glb_to_jm3dskin.py`（支持 19 骨 Mixamo/Unity/UE/Biped/Blender/MMD 映射与内嵌骨骼动画提取 `--anim-map`/`--prefer-embedded`）。
  - `.pmx` + `.vmd`/`.vpd`：使用 `tools/pmx_vmd_to_jm3dskin.py`。
  - `.obj` + `.mtl`：使用纯 Python `tools/obj_to_jm3dskin.py`（`--mode accessory` 或 `--mode skin`）。
  - `.bbmodel`：使用纯 Python `tools/bbmodel_to_jm3dskin.py`（输出原生 `bedrock_geo`）。
  - `.fbx` / `.usd`/`.usdz` / Draco `.gltf` / `.blend`：使用 `tools/blender_to_jm3dskin.py`（自动找回 FBX 外链贴图并保留完整蒙皮权重）。
- `vrm_glb_to_jm3dskin.py` 与 `pmx_vmd_to_jm3dskin.py` 默认关闭双面重复三角面（`--double-sided off`，避免刘海/裙摆 Z-fighting）、对 VRM/PMX 二次元模型自动启用 `jm3dskin_skeleton_emissive` 并平滑正面面部法线，并在 `modconfigs/jm3dskin_packs/<pack_id>.json` 中自动生成校准后的 `item_bindings`（区分 `default` / `sword` / `tool` / `food`）。
- 你可在皮肤条目中继续自由配置 `first_person_config`（`tfp_offset`, `fp_hide_bones`, `fp_arm_offset`, `fov`）、`showcase`（`preview_anim`, `preview_rot_y`, `preview_scale`, `disable_preview_rotation`, `card_bg`, `card_cover`）、`meta`（`author`, `version`, `description`, `license`, `tags`）、`carried_height`、`material_preset`、`item_bindings` 与 `action_rules`（详见 `API_REFERENCE.md`）。
