# Proposal

## Why

当前 `app-icon` 采用混合策略：16–40 px 使用简化笔尖，48 px 及以上使用原始徽章。在 150% 缩放下，标题栏使用 24 px 简化图，而任务栏/Alt+Tab 使用 48 px 原始徽章；200% 下是 32 px 简化图对 64 px 原始徽章。用户会看到同一个应用在标题栏和任务栏显示两种不同图形，应用身份不一致。

用户已确认选择“全部简化”：所有尺寸统一使用深蓝圆底、金色圆环、金色笔尖的简化标记。这样标题栏、任务栏、Alt+Tab、Explorer 和固定快捷方式在任何 DPI 下都是同一图形。

## What Changes

- 所有尺寸 16 / 20 / 24 / 32 / 40 / 48 / 64 / 128 / 256 px 全部使用 `simplified_icon()`，不再切换到原始徽章。
- `scripts/build_app_icons.py` 不再需要桌面 1024 原图、`square_crop()`、512 母版或 `--input` 参数；直接绘制简化标记并导出尺寸集与 ICO。
- 从 `src/mobian/assets/` 删除 `icon-master.png`（运行时不再需要），assets 从 11 个减为 10 个。
- 重新生成 `icon-*.png`、`mobian.ico` 和 `docs/assets/icon-preview.png`；更新 QIcon 映射测试、构建验证和 README。
- 更新 `app-icon` 规格：删除“混合尺寸/大尺寸使用完整素材”，新增“所有尺寸统一使用简化图形”的要求；归档时同步主规格 Purpose。
- 不影响查询、手写识别、生词本、图标尺寸加载逻辑或 exe 打包方式。

## Capabilities

### New Capabilities

无。

### Modified Capabilities

- `app-icon`: 窗口、任务栏、Alt+Tab、Explorer 和固定项的图标从混合尺寸（小简化、大原图）改为所有尺寸统一简化笔尖；原始徽章不再作为应用图标使用。

## Impact

- `scripts/build_app_icons.py`：移除原图裁剪/母版/`--input`，所有尺寸走简化标记。
- `tests/scripts/test_build_app_icons.py`：删除 crop/master 测试，改为所有尺寸等于 `simplified_icon()` 缩放。
- `src/mobian/assets/`：重新生成 9 个 PNG + `mobian.ico`，删除 `icon-master.png`。
- `docs/assets/icon-preview.png`：更新为全简化预览。
- `README.md`、`openspec/specs/app-icon/spec.md`：同步图形说明。
- 无应用源码行为变更；`ICON_SIZES` 仍覆盖 16–256。
