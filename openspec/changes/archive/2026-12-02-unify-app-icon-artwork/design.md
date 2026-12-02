# Design

## Context

当前图标采用混合策略：

```text
16 / 20 / 24 / 32 / 40 px   简化笔尖
48 / 64 / 128 / 256 px      原始徽章
```

`ICON_SIZES` 同时加载两套图。150% 缩放下，Windows 让标题栏使用 24 px（简化），任务栏/Alt+Tab 使用 48 px（原始徽章）；200% 下是 32 px 对 64 px。实测窗口图标为 36x36 简化图与 72x72 原始徽章，用户看到同一应用的两个不同身份。

用户已确认选择“全部简化”：所有尺寸统一使用简化笔尖。原始徽章不再作为应用图标使用，因此桌面 1024 原图、`square_crop()` 和 512 母版都不再需要。

OpenSpec change: `openspec/changes/unify-app-icon-artwork/`。

## Goals / Non-Goals

**Goals:**

- 所有尺寸 16–256 统一使用 `simplified_icon()`。
- 标题栏、任务栏、Alt+Tab、Explorer、固定项在 100%/150%/200% 下显示同一图形。
- 删除原图裁剪/母版/`--input` 流程，生成器完全由代码产生图标。
- 重新生成 9 个 PNG + `mobian.ico` + 预览图，删除 `icon-master.png`。
- 更新规格、测试、README/预览，并重建 exe 验证。

**Non-Goals:**

- 不重新设计简化笔尖的造型或颜色。
- 不改变 `ICON_SIZES`、QIcon 加载逻辑、AUMID 或打包参数。
- 不改变查询、手写、生词本等用户行为。
- 不做第二层体积裁剪。
- 不保留原始徽章作为任何运行时尺寸的图标。

## Decisions

### 1. 生成器只保留简化标记

- `SIMPLIFIED_SIZES = (16, 20, 24, 32, 40, 48, 64, 128, 256)`；`ICO_SIZES = SIMPLIFIED_SIZES`。
- 删除 `LARGE_SIZES`、`MASTER_SIZE`、`square_crop()`、`--input` 和源图读取。
- `build_icon_set(output, preview)` 直接调用 `simplified_icon()`，缩放到所有尺寸，写 PNG、ICO 和预览。
- 保留现有 ICO 写入器（小尺寸 DIB、128/256 PNG 帧），保证 exe 图标兼容。
- 备选：保留原图裁剪供未来使用；YAGNI，且会留下 339 KB 无用母版和死代码。

### 2. 资产布局

```text
src/mobian/assets/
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

- 删除 `icon-master.png`；assets 从 11 个减为 10 个。
- `src/mobian/ui/icons.py` 的 `ICON_SIZES` 不变；运行时仍加载 9 个 PNG。
- `--collect-data mobian` / `--add-data` 不需要改。

### 3. 测试

- 删除 `square_crop`/母版相关测试；保留简化图透明角、ICO 编码、资产属性测试。
- 新增/改写映射测试：每个尺寸 PNG 必须等于 `simplified_icon().resize((size,size), LANCZOS)`；45/48/64/96/128/256 全部覆盖。
- ICO 帧必须与对应 PNG 一致；资产目录不得再出现 `icon-master.png`。
- 构建后检查 exe 图标和 `WM_GETICON` 小/大图标均为简化图。

### 4. 规格与文档

- Delta：REMOVED “多尺寸窗口图标”，ADDED “统一简化窗口图标”（所有尺寸统一、不切换原始徽章）。
- 归档时把主 `app-icon` 规格 Purpose 从“大尺寸保留完整徽章细节”改为“所有尺寸统一简化笔尖”。
- README 如有图标/构建说明，补充“应用图标统一使用简化笔尖”；`docs/assets/icon-preview.png` 更新为全简化预览。
- 历史 `add-app-icon` 设计/计划不改，保留当时决策记录。

### 5. 验证

- `uv run --no-sync pytest tests/scripts/test_build_app_icons.py -q` 与全量测试。
- 重新生成资产；确认 9 个 PNG 均为简化图、ICO 10 个资产、无 master。
- 重建 exe；提取 exe 图标；启动窗口读取 `WM_GETICON` 小/大图标，确认两者都是简化笔尖。
- 手动检查 100%/150%/200% 的标题栏/任务栏、Explorer 大图标、固定项、Alt+Tab。
- OpenSpec `validate --all --strict`。

## Risks / Trade-offs

- **大尺寸图标变简洁** → 用户已接受；128/256 px 不再有钢笔/放大镜细节。若以后想要细节，另开“统一扁平徽章”设计。
- **Windows 图标缓存** → 改完后取消固定/重新固定，或重启 Explorer；旧图标可能残留。
- **原图流程删除** → 桌面 1024 原图只保留在设计历史；生成器完全可复现，不再需要 `MOBIAN_ICON_SOURCE`。
- **测试按常量派生** → 仍需显式锁定 16–256 的尺寸集合，避免误删尺寸。
- **主规格 Purpose 在归档前仍提“大尺寸完整徽章”** → 归档任务中同步修改，`validate --strict` 检查。

## Migration Plan

1. 改写 `build_app_icons.py` 和测试，所有尺寸使用简化图。
2. 重新生成 assets、ICO、预览，删除 `icon-master.png`。
3. 更新 README/主规格 Purpose（归档时）。
4. 重建 exe，检查窗口小/大图标、Explorer、任务栏、固定项和手动 DPI。
5. 全量门禁、OpenSpec 校验、提交。
6. 回滚：恢复混合尺寸生成器/母版/原图流程与旧规格。

## Open Questions

无。用户已明确选择全部简化。
