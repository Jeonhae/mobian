# Unify App Icon Artwork Design

**Date:** 2026-12-02

**Status:** Implemented and verified

**OpenSpec change:** `openspec/changes/archive/2026-12-02-unify-app-icon-artwork/`

## Context

当前应用图标采用混合策略：

```text
16 / 20 / 24 / 32 / 40 px   简化笔尖
48 / 64 / 128 / 256 px      原始徽章
```

`ICON_SIZES` 同时加载两套图。实测 150% 缩放下：

```text
标题栏 ICON_SMALL  36x36 物理 = 24px 逻辑  ->  简化笔尖
任务栏 ICON_BIG    72x72 物理 = 48px 逻辑  ->  原始徽章
```

因此同一应用在标题栏和任务栏显示两个不同图形；200% 下是 32px 简化图对 64px 原始徽章。用户已确认选择“全部简化”：所有尺寸统一使用深蓝圆底、金色圆环、金色笔尖的简化标记。

原始徽章不再作为应用图标使用。桌面 1024 原图、`square_crop()`、512 母版和 `--input` 流程都不再需要；生成器可以完全由代码产生图标。

## Goals / Non-Goals

**Goals:**

- 16–256 px 全部使用 `simplified_icon()`。
- 标题栏、任务栏、Alt+Tab、Explorer、固定项在 100%/150%/200% 下显示同一图形。
- 删除原图裁剪/母版/源图输入；生成器可离线、可重复运行。
- 重新生成 9 个 PNG + `mobian.ico` + 预览图，删除 `icon-master.png`（assets 11 → 10）。
- 更新测试、规格、预览和手动验证。

**Non-Goals:**

- 不重新设计简化笔尖的造型、颜色或圆环比例。
- 不改变 `ICON_SIZES`、QIcon 加载逻辑、AUMID、打包参数或 onedir 布局。
- 不改变查询、手写识别、生词本等用户行为。
- 不做第二层体积裁剪。
- 不保留原始徽章作为任何运行时尺寸的应用图标。

## Decisions

### 1. 生成器只保留简化标记

- `SIMPLIFIED_SIZES = (16, 20, 24, 32, 40, 48, 64, 128, 256)`；`ICO_SIZES = SIMPLIFIED_SIZES`。
- 删除 `LARGE_SIZES`、`MASTER_SIZE`、`square_crop()`、`--input` 和源图读取。
- `build_icon_set(output, preview)` 直接调用 `simplified_icon()`，缩放到所有尺寸并写 PNG、ICO、预览。
- 保留现有 ICO 写入器（低于 128 用 DIB，128/256 用 PNG 帧），确保 Windows/PyInstaller 兼容。
- 备选：保留原图裁剪供未来使用；会留下 339 KB 无用母版和死代码，YAGNI，不采用。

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
- `src/mobian/ui/icons.py` 不变；运行时仍按 `ICON_SIZES` 加载 9 个 PNG。
- 构建脚本的 `--collect-data mobian` / `--add-data` 不变。

### 3. 测试

- 删除 `square_crop`/母版相关测试。
- 保留简化图透明角、ICO 编码、资产属性测试。
- 新增/改写映射测试：每个尺寸 PNG 必须等于 `simplified_icon().resize((size, size), LANCZOS)`；覆盖 16–256。
- ICO 帧必须与对应 PNG 一致；资产目录不得出现 `icon-master.png`。
- 构建后提取 exe 图标，并读取窗口小/大图标，确认均为简化图。

### 4. 规格与文档

- Delta：REMOVED “多尺寸窗口图标”，ADDED “统一简化窗口图标”（所有尺寸统一、不切换原始徽章）。
- 归档时把主 `openspec/specs/app-icon/spec.md` 的 Purpose 从“大尺寸保留完整徽章细节”改为“所有尺寸统一简化笔尖”。
- `docs/assets/icon-preview.png` 更新为全简化预览。
- README 当前没有图标造型说明；如实现时发现相关描述，再同步改为统一简化。
- 历史 `2026-12-01-add-app-icon-design.md` 保留，不改写当时决策。

### 5. 构建与桌面验证

- 重建 exe；`ExtractAssociatedIcon` 确认 exe 图标为简化笔尖。
- 启动窗口，读取 `WM_GETICON` 的 ICON_SMALL/ICON_BIG，确认两者均为简化图。
- 手动检查 100%/150%/200% 缩放、Explorer 128/256 大图标、固定项、Alt+Tab。
- 全量 pytest/ruff/mypy/diff-check、`openspec validate --all --strict`。
- Windows 图标缓存：取消固定/重新固定，或重启 Explorer 后再确认。

## Risks / Trade-offs

- **128/256 px 变简洁** → 用户已接受；不再有钢笔/放大镜细节。若未来想要细节，另开“统一扁平徽章”设计。
- **原图流程删除** → 桌面原图只保留在设计历史；若以后恢复，需要重新引入裁剪/母版代码。
- **Windows 图标缓存** → 旧图标可能残留；取消固定/重新固定或重启 Explorer。
- **测试按常量派生** → 仍需显式锁定 16–256 尺寸集合，避免误删尺寸。
- **主规格 Purpose 归档前仍提完整徽章** → 归档任务同步修改，并用 strict validation 检查。
- **ICO 帧编码** → 继续沿用现有 DIB/PNG 写入器；不改变帧格式。

## Migration Plan

1. 改写 `build_app_icons.py` 和测试，全部尺寸使用简化图。
2. 重新生成 assets、ICO、预览，删除 `icon-master.png`。
3. 更新 `docs/assets/icon-preview.png` 和任何图标相关说明。
4. 重建 exe，检查窗口小/大图标、Explorer、任务栏、固定项和手动 DPI。
5. 全量门禁与 OpenSpec 校验后提交。
6. 回滚：恢复混合尺寸生成器/母版/原图流程和旧规格。

## Open Questions

无。用户已明确选择全部简化。
