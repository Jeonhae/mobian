# Tasks

## 1. 图标资产与生成脚本

- [x] 1.1 新增 `scripts/build_app_icons.py`：读取桌面 1024 PNG，按 alpha bbox 中心 `(514,460)` 裁 816 x 816，输出 512 x 512 的 `src/mobian/assets/icon-master.png`；运行脚本后用 Pillow 验证母版尺寸为 512 x 512、四角 alpha 为 0、主体未贴边
- [x] 1.2 在同一脚本中绘制简化笔尖（深蓝圆底、金色圆环、金色笔尖），输出 `icon-16/20/24/32/40.png`，并生成 `icon-preview.png` 放大对比图；用 16 px 预览确认笔尖轮廓可辨、无文字、四角透明
- [x] 1.3 从母版输出 `icon-48/64/128/256.png`，并生成包含 16/20/24/32/40/48/64/128/256 的 `mobian.ico`；用 Pillow 验证 ICO 包含全部尺寸且为 RGBA
- [x] 1.4 确认 `src/mobian/assets/` 只包含母版、尺寸 PNG、ICO 和预览图；逐个打开 PNG 验证可解码，记录资产总大小（674,404 字节，约 659 KiB）

## 2. 运行时图标

- [x] 2.1 新增 `tests/ui/test_app_icon.py`：断言 `load_app_icon()` 非空、`availableSizes()` 包含 16/32/48/256、每个尺寸文件存在且可解码；运行 `uv run --no-sync pytest tests/ui/test_app_icon.py -q`，确认测试先失败
- [x] 2.2 实现 `src/mobian/ui/icons.py` 的 `load_app_icon()`：按 16/20/24/32/40/48/64/128/256 逐个 `addFile` 并指定 `QSize`，缺失尺寸跳过；运行同一测试通过
- [x] 2.3 在 `src/mobian/app.py` 增加 Windows AppUserModelID 设置（`ctypes` 调用 `SetCurrentProcessExplicitAppUserModelID("mobian")`，非 Windows 或失败时静默忽略），并在创建 `MainWindow` 前设置 `QApplication` 与窗口图标；增加“调用不抛异常”的测试并运行通过
- [x] 2.4 从非仓库目录以 `MOBIAN_SMOKE_TEST=1` 启动 `python -m mobian`，确认进程退出 0 且没有因找不到 assets 而报错

## 3. 构建与打包

- [x] 3.1 更新 `scripts/build.ps1`：增加 `--icon src/mobian/assets/mobian.ico` 和 `--add-data "src/mobian/assets;mobian/assets"`；运行构建，确认 `dist/mobian/_internal/mobian/assets/` 下包含全部 PNG 与 ICO
- [x] 3.2 用 `System.Drawing.Icon.ExtractAssociatedIcon` 提取 `dist/mobian/mobian.exe` 的图标并保存为 PNG，确认不是 PyInstaller 默认图标；同时确认 exe 文件存在且大小合理
- [x] 3.3 用临时 `APPDATA` 和 `MOBIAN_SMOKE_TEST=1` 运行打包后的 exe，确认退出码 0，并删除生成的 `mobian.spec`

## 4. 集成验证

- [x] 4.1 运行 `uv run --no-sync pytest`、`uv run --no-sync ruff check .`、`uv run --no-sync mypy src`、`git diff --check`，确认全部通过
- [x] 4.2 运行 `openspec validate --all --strict`，确认规格与 change 全部通过
- [x] 4.3 手动检查：Explorer 中的 exe 图标、从运行中的任务栏按钮固定、标题栏、Alt+Tab、100%/150%/200% 缩放；并从源码 `python -m mobian` 检查任务栏分组（打包 exe 为主要验收对象）；记录是否出现旧图标缓存

## Workflow follow-up

- 如任务栏仍显示旧图标，取消固定后重新固定，或重启 Explorer 再验证。
- 手动验证通过后，提交 assets、脚本、`app.py`、`build.ps1`、测试与 OpenSpec 文档。
- 推送到 GitHub `origin` 与 Gitee `gitee`，然后归档 `add-app-icon` 并同步主规格。
