# Proposal

## Why

程序目前没有自定义图标：标题栏、任务栏、固定到任务栏的快捷方式以及 Explorer 中的 exe 都会显示 Python / PyInstaller 的默认图标。这会让应用难以辨认，也不像完整的桌面程序。现有素材是一张 1024 px 的深蓝金色徽章，细节丰富；如果只缩放成一张图，16–32 px 会糊成一团，因此需要按尺寸使用不同细节级别的图标。

## What Changes

- 新增混合尺寸应用图标：16 / 20 / 24 / 32 px 使用同色系的简化“金色笔尖”标记，48 / 64 / 128 / 256 px 使用原徽章素材。
- 生成多尺寸 `mobian.ico`，覆盖标题栏、任务栏、Alt+Tab、Explorer 和固定快捷方式。
- 在运行时设置窗口图标，使标题栏和任务栏使用自定义图标。
- 设置稳定的 Windows AppUserModelID，让任务栏分组、固定和重启后仍使用应用自己的图标。
- 将图标资产放入 `src/mobian/assets/`，由现有 `--collect-data mobian` 随程序打包。
- PyInstaller 构建增加 `--icon src/mobian/assets/mobian.ico`，让 exe 文件本身带图标。
- 增加图标加载测试（QIcon 非空、包含预期尺寸、资产存在），并更新构建与手动验证说明。
- 不改变手写识别、查询路由、结果卡、生词本或离线数据行为。

## Capabilities

### New Capabilities

- `app-icon`: 应用窗口、任务栏和可执行文件使用的多尺寸图标，包括小尺寸简化图形与大尺寸原始素材。

### Modified Capabilities

无。

## Impact

- `src/mobian/app.py`：设置 QIcon 与 AppUserModelID。
- `src/mobian/assets/`：新增 PNG 尺寸集、ICO 与裁剪后的主图。
- `scripts/build.ps1`：增加 `--icon`。
- `tests/`：图标加载与尺寸测试。
- `README.md`：补充图标/品牌说明（可选）。
- 无新增依赖、无 API 变更、无数据格式变更。
