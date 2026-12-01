# Add App Icon Design

**Date:** 2026-12-01

**Status:** Approved for planning

**OpenSpec change:** `openspec/changes/add-app-icon/`

## Context

程序目前没有自定义图标。标题栏、任务栏、固定快捷方式和 Explorer 中的 exe 都使用 Python / PyInstaller 的默认图标，应用缺少可识别的桌面身份。

现有素材是用户提供的 1024 x 1024 RGBA PNG：深蓝金色圆形徽章，带钢笔、放大镜、墨滴和星点；四角透明，alpha bbox `(160, 72, 868, 848)`，约 708 x 776。原图只在本机使用，不提交到仓库。

Windows 的图标来源分三层：

```text
窗口图标       标题栏 / 任务栏按钮 / Alt+Tab
exe 文件图标   Explorer / 固定快捷方式 / 文件属性
AUMID          任务栏分组、固定身份、从源码或 exe 启动的一致性
```

当前 `app.py` 没有 `setWindowIcon`；`scripts/build.ps1` 没有 `--icon`；`src/mobian/` 下没有图标资产目录。

## Goals / Non-Goals

**Goals:**

- 混合尺寸图标：16 / 20 / 24 / 32 / 40 px 用简化笔尖，48 / 64 / 128 / 256 px 用原图。
- 生成多尺寸 `mobian.ico`，覆盖标题栏、任务栏、Alt+Tab、Explorer 和固定快捷方式。
- 运行时设置 QIcon 和稳定的 AppUserModelID。
- 图标随程序分发，离线、任意工作目录可用。
- 图标加载有单元测试；构建和任务栏有可验证步骤。

**Non-Goals:**

- 不重新设计或矢量化完整徽章。
- 不改变应用内 UI、截图、查询、生词本或字库。
- 不支持非 Windows 的图标约定。
- 不在运行期生成图标；尺寸集在开发期生成并提交。
- 不把 README 头图改成新图标。

## Decisions

### 1. 混合尺寸

- `<= 40 px`：深蓝圆底、金色圆环、居中金色笔尖；16 px 仍保留笔尖轮廓。
- `>= 48 px`：原徽章（钢笔、放大镜、墨滴、金色描边）。
- 40 px 用简化版，因为它是 Windows 常见的中间尺寸，原图细节仍偏密。
- 备选方案：
  - 全部原图：忠实，但 16–32 px 糊成深蓝金色圆点。
  - 全部简化：小尺寸清晰，但丢失原图辨识度。

### 2. 裁剪与母版

- 以 alpha bbox 中心 `(514, 460)` 为基准，裁 816 x 816：`(106, 52, 922, 868)`。
- 裁剪包含钢笔顶部和徽章底部，四周约 20 px 留白，避免图标在槽位中显得偏小。
- 母版 512 x 512（LANCZOS），再派生尺寸；提交 `icon-master.png`，不提交 1024 原图。
- 派生 PNG 为 RGBA，保留透明角；ICO 使用 32-bit RGBA。

### 3. 简化笔尖

- 颜色取自原图：深蓝 `#1A3052`、金色 `#C9A45C`、笔尖 `#D9B56A`、高光 `#F0E6C8`。
- 圆形徽章 + 约 4% 金环 + 居中、笔尖朝下的钢笔尖；中央细缝和呼吸孔。
- 先在 1024 画布绘制，再降采样到 16/20/24/32/40；按最终像素预览调整线宽。
- `scripts/build_app_icons.py` 生成母版、尺寸集、ICO 和预览图；可重复运行，无网络依赖。

### 4. 资产布局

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

- 不放进 `src/mobian/data/`，避免与字库数据混淆。
- `scripts/build.ps1` 增加：
  - `--icon src/mobian/assets/mobian.ico`
  - `--add-data "src/mobian/assets;mobian/assets"`

### 5. 运行时加载

- 新增 `src/mobian/ui/icons.py`：`load_app_icon()` 按尺寸 `addFile`，缺失尺寸跳过。
- 在 `QApplication` 创建后、`MainWindow` 创建前设置 `setWindowIcon`，并显式给窗口设置同一图标。
- 资产路径基于 `Path(__file__).resolve().parent.parent / "assets"`；源码与 PyInstaller onedir 下都成立。
- 所有资产缺失时返回空 QIcon，应用仍可启动；打包验证保证正常情况下不会发生。
- 备选：只加载 ICO 让 Qt 选帧；不同平台对 ICO 多帧支持不一致，显式 PNG 更可控。

### 6. Windows 任务栏身份

- 在窗口创建前调用 `SetCurrentProcessExplicitAppUserModelID("mobian")`。
- 通过 `ctypes`，非 Windows 或调用失败时静默忽略。
- 固定字符串 `mobian`，不随版本/工作目录变化，使源码和 exe 归入同一任务栏分组。

### 7. 构建

- `scripts/build.ps1` 把 `--icon` 和 `--add-data` 解析为绝对路径，并传 `--specpath build`；PyInstaller 按 spec 目录解析相对源路径，绝对路径避免找不到资产。
- PyInstaller 使用 `--icon <绝对路径>/mobian.ico` 设置 exe 图标。
- `--add-data` 把 assets 放入打包目录；保留 `--collect-data mobian` 以收集字库。
- 构建后检查 `dist/mobian/_internal/mobian/assets/` 和 exe 图标。

### 8. 测试与验证

- 单元测试：`load_app_icon()` 非空、包含 16/32/48/256、资产可解码、缺失尺寸回退、AUMID 调用不抛异常。
- 构建验证：assets 进入 dist、exe 图标可提取、smoke 退出 0。
- 手动验证：Explorer exe 图标、标题栏、任务栏、固定项、Alt+Tab、100%/150%/200% 缩放。
- 16 px 预览确认笔尖轮廓可辨。

## Risks / Trade-offs

- **16 px 仍可能糊** → 使用简化笔尖并单独预览；必要时加粗笔尖、去掉呼吸孔。
- **任务栏缓存旧图标** → 取消固定再固定，或重启 Explorer 后再验证。
- **从源码启动仍显示 Python 图标** → 同时设置 AUMID 和窗口图标；以打包 exe 为最终验收对象。
- **Explorer 固定的 exe 快捷方式可能产生第二个任务栏按钮** → 右键 `mobian.exe` 创建的快捷方式不带 `System.AppUserModel.ID`，运行时 AUMID 无法覆盖；手动检查改为固定运行中的应用的任务栏按钮，必要时再给 exe 写入 `System.AppUserModel.ID`。
- **圆形图标在方形槽位中偏小** → 保留约 20 px 透明留白，接受圆形轮廓。
- **AIGC 元数据** → 派生 PNG/ICO 重新编码，不保留原 AIGC chunk；不提交 1024 原图。
- **资源未进包** → `--add-data` 显式加入，并在非仓库目录和打包环境各验证一次。
- **Qt 对 ICO 多帧支持差异** → 运行时用显式 PNG 尺寸，ICO 只用于 exe 文件图标。
- **打包体积** → 现有构建使用 `--collect-all PySide6`（WebEngine、PDF、QML、翻译），onedir 约 742 MB；图标资产只增加约 0.66 MB（打包资产 674,404 字节），体积主要由此前的 Qt 收集策略决定，精简属于独立变更。

## Migration Plan

1. 生成母版、尺寸集、ICO 和预览图，加入 `src/mobian/assets/`。
2. 增加 `load_app_icon()` 与 AUMID 设置，接入 `app.py`。
3. 更新 `scripts/build.ps1`。
4. 增加图标测试，运行全量测试、ruff、mypy。
5. 重建 exe，smoke，并手动检查标题栏/任务栏/固定项。
6. 回滚：移除 assets、图标调用和构建参数；无数据迁移。

## Open Questions

无。尺寸阈值、AUMID、资产目录和简化图形均已确定。
