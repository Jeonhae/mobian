# Design

## Context

- 素材：用户提供的 1024 x 1024 RGBA PNG，透明四角；有效内容 bbox `(160, 72, 868, 848)`，约 708 x 776。原图只在本机使用，不提交到仓库。
- 当前 `app.py` 创建 `QApplication` 和 `MainWindow`，没有 `setWindowIcon`；`scripts/build.ps1` 没有 `--icon`；`src/mobian/` 下没有图标资产目录。
- Windows 的图标来源分三层：窗口图标（标题栏、任务栏按钮、Alt+Tab）、exe 文件图标（Explorer、固定快捷方式）、AppUserModelID（任务栏分组与固定身份）。
- 构建使用 `--collect-data mobian` 收集包内数据；`src/mobian/assets/` 需要额外通过 `--add-data` 或包数据机制进入打包结果。

## Goals / Non-Goals

**Goals:**

- 一套混合尺寸图标：16 / 20 / 24 / 32 / 40 px 用简化笔尖，48 / 64 / 128 / 256 px 用原始徽章。
- 生成多尺寸 `mobian.ico`，供 exe、Explorer 和固定快捷方式使用。
- 运行时设置窗口图标，并设置稳定的 AppUserModelID。
- 图标随程序分发，离线、任意工作目录可用。
- 图标加载有自动化测试；构建后有 smoke 和手动任务栏验证。

**Non-Goals:**

- 不重新设计或矢量化整张徽章素材。
- 不改变应用内 UI、截图、查询、生词本或字库。
- 不支持非 Windows 平台的图标约定。
- 不在运行期动态生成图标；所有尺寸在开发期生成并提交。
- 不把 README 头图改为新图标（可作为后续单独改动）。

## Decisions

### 1. 混合尺寸策略

- `<= 40 px`：简化版——深蓝圆底、金色圆环、居中金色笔尖；16 px 仍保留笔尖轮廓。
- `>= 48 px`：原始徽章——钢笔、放大镜、墨滴、星点和金色描边。
- 选择 40 px 使用简化版，而不是原图：40 px 是 Windows 常见的中间尺寸，原图细节仍偏密；简化版在该尺寸更干净。
- 备选方案：
  - 全部用原图：忠实，但 16–32 px 糊成一枚深蓝金色圆点。
  - 全部用简化版：最清晰，但丢失原图的钢笔/放大镜辨识度。

### 2. 裁剪与母版

- 以 alpha bbox 中心 `(514, 460)` 为基准，取 816 x 816 正方形：`(106, 52, 922, 868)`。
- 该裁剪包含钢笔顶部和徽章底部，四周约 20 px 透明留白；避免直接使用 1024 原图导致图标显示偏小。
- 母版保存为 512 x 512（LANCZOS 缩放），再派生所有尺寸；不提交 1024 原图，避免仓库里出现带 AIGC 元数据的大文件。
- 所有派生 PNG 保存为 RGBA，保留透明角；ICO 使用 32-bit RGBA。

### 3. 简化笔尖

- 颜色取自原图：深蓝 `#1A3052`、金色 `#C9A45C`、笔尖 `#D9B56A`、高光 `#F0E6C8`。
- 形状：圆形徽章 + 约 4% 金色圆环 + 居中、笔尖朝下的钢笔尖；笔尖中央有细缝和呼吸孔。
- 先在 1024 画布绘制，再降采样到 16 / 20 / 24 / 32 / 40；线宽按最终像素预览调整，确保 16 px 不糊成一团。
- 生成脚本放在 `scripts/build_app_icons.py`，输入裁剪后的母版，输出尺寸集和 ICO；脚本可重复运行，不依赖网络。

### 4. 资产布局与打包

```text
src/mobian/assets/
  icon-master.png     512 x 512
  icon-16.png
  icon-20.png
  icon-24.png
  icon-32.png
  icon-40.png
  icon-48.png
  icon-64.png
  icon-128.png
  icon-256.png
  mobian.ico
```

- `scripts/build.ps1` 增加：
  - `--icon` 与 `--add-data`，并解析为绝对路径（PyInstaller 以 spec 目录为基准解析相对源路径）
  - `--specpath build`
- 运行时通过 `Path(__file__).resolve().parent.parent / "assets"` 定位（`icons.py` 位于 `mobian/ui/`）；源码和 PyInstaller onedir 下路径都成立。
- 不把图标放进 `data/`，避免与字库数据混在一起。

### 5. 运行时加载

- 新增 `load_app_icon() -> QIcon`：按 16/20/24/32/40/48/64/128/256 顺序 `addFile`，每个文件指定对应 `QSize`；缺失的尺寸跳过。
- 在 `QApplication` 创建后、`MainWindow` 创建前调用 `setWindowIcon`，并显式给窗口设置同一图标。
- 如果所有资产都缺失，返回空 `QIcon`，应用仍可启动；打包检查保证正常情况下不会发生。
- 备选方案：只加载 ICO 让 Qt 自行选帧；不同 Qt 平台对 ICO 多帧支持不一致，显式 PNG 更可控。

### 6. Windows 任务栏身份

- 在创建窗口前调用：
  ```text
  SetCurrentProcessExplicitAppUserModelID("mobian")
  ```
- 通过 `ctypes` 调用，失败时静默忽略（非 Windows 或受限环境）。
- 选择稳定字符串 `mobian`，不随版本或工作目录变化；这样从源码和 exe 启动都归到同一任务栏分组。
- 备选方案：不设置 AUMID，依赖 exe 图标；从源码运行时任务栏可能仍显示 Python。

### 7. 验证策略

- 单元测试：`load_app_icon()` 非空，`availableSizes()` 包含 16/32/48/256；每个资产文件存在且可解码。
- 构建验证：`scripts/build.ps1` 成功，`dist/mobian/mobian.exe` 存在，smoke 退出 0。
- 手动验证：资源管理器 exe 图标、标题栏图标、任务栏按钮、固定到任务栏、Alt+Tab、150%/200% 缩放。
- 小尺寸预览：生成 16/20/24/32/40 的放大对比图，确认笔尖轮廓可辨。

## Risks / Trade-offs

- **16 px 仍可能糊** → 使用简化笔尖并单独预览；必要时加粗笔尖、去掉呼吸孔。
- **任务栏缓存旧图标** → Windows 可能缓存 exe/固定项图标；需要取消固定再固定，或重启 Explorer。
- **从源码启动仍显示 Python 图标** → 同时设置 AUMID 和窗口图标；以打包 exe 为最终验收对象。
- **Explorer 固定的 exe 快捷方式可能产生第二个任务栏按钮** → 右键 `mobian.exe` 创建的快捷方式不带 `System.AppUserModel.ID`，运行时 AUMID 无法覆盖；手动检查改为固定运行中的应用的任务栏按钮，必要时再给 exe 写入 `System.AppUserModel.ID`。
- **圆形图标在方形槽位中偏小** → 裁剪时保留约 20 px 透明留白，避免贴边；接受圆形轮廓。
- **AIGC 元数据** → 派生 PNG/ICO 由 Pillow 重新编码，默认不保留原 AIGC chunk；母版不提交 1024 原图。
- **资源未进包** → `--add-data` 显式加入 assets；从非仓库目录和打包环境各验证一次。
- **Qt 对 ICO 多帧支持差异** → 运行时使用显式 PNG 尺寸，ICO 只用于 exe 文件图标。
- **打包体积** → 现有构建使用 `--collect-all PySide6`（WebEngine、PDF、QML、翻译），onedir 约 742 MB；图标资产只增加约 0.66 MB（打包资产 674,404 字节），体积主要由此前的 Qt 收集策略决定，精简属于独立变更。

## Migration Plan

1. 生成母版、尺寸集和 ICO，加入 `src/mobian/assets/`。
2. 增加 `load_app_icon()` 与 AUMID 设置，接入 `app.py`。
3. 更新 `scripts/build.ps1` 的 `--icon` 与 `--add-data`。
4. 增加图标测试，运行全量测试、ruff、mypy。
5. 重建 exe，smoke，并手动检查标题栏/任务栏/固定项。
6. 回滚：移除 assets、`load_app_icon`/AUMID 调用和构建参数；无数据迁移。

## Open Questions

无。尺寸阈值、AUMID 字符串、资产目录和简化图形均已确定。
