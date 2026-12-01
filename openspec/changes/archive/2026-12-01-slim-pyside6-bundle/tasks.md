# Tasks

## 1. 依赖与构建参数

- [x] 1.1 从 `pyproject.toml` 移除 `numpy>=1.26,<2`，运行 `uv lock --offline` 和 `uv sync --offline --extra dev`；确认 `uv.lock` 不再包含 numpy，`rg -n "numpy" src tests scripts` 无业务引用，运行 `uv run --no-sync pytest` 全量通过
- [x] 1.2 修改 `scripts/build.ps1`：移除 `--collect-all PySide6`，增加 `--exclude-module numpy`，保留 `--collect-all winrt`、`--collect-data mobian`、图标/assets、`--specpath build` 和退出码检查；运行构建，确认产物约 143 MB、无 `numpy`/`Qt6WebEngineCore.dll`、assets 11 个、data 6 个、关键插件存在、exe 图标正确

## 2. 功能与文档

- [x] 2.1 启动 `dist/mobian/mobian.exe`，手动检查：手写单字/词语查询、候选、词语卡、逐字查看、收藏、PNG 渲染、标题栏/任务栏图标；重启应用后收藏仍在（持久化）；记录结果（打包 exe 为主要验收对象）
- [x] 2.2 更新 `README.md` 的构建段落：说明默认 PySide6 hooks、产物约 143 MB、不含 numpy/WebEngine、仍为 onedir；确认文档与 `scripts/build.ps1` 一致

## 3. 集成验证

- [x] 3.1 运行 `uv run --no-sync pytest`、`uv run --no-sync ruff check .`、`uv run --no-sync mypy src`、`git diff --check`、`openspec validate --all --strict`；记录最终产物体积与 smoke 退出码

## Workflow follow-up

- 手动检查通过后提交构建脚本、依赖、lock 和 README，推送到 GitHub `origin` 与 Gitee `gitee`。
- 归档 `slim-pyside6-bundle`（`skip_specs: true`，无主规格需要同步）。
- 第二层裁剪（`opengl32sw`、虚拟键盘/QtQuick、QtPdf、translations、PIL AVIF、QtNetwork/OpenSSL）另开独立变更，需自定义 hook 或构建后清理并做完整功能验证。

## Verification

- 2026-12-01: 143.4 MB; no numpy/WebEngine; assets 11; data 6; smoke exit 0; 502 tests passed; OpenSpec 8/8; manual 8/8.
