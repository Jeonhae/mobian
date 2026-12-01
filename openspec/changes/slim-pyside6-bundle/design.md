# Design

## Context

- 当前 `scripts/build.ps1` 使用 `--collect-all PySide6`，把整个 PySide6 包（646.7 MB）收进 onedir；应用只 import `QtCore`、`QtGui`、`QtWidgets`。
- 742 MB 的主要组成：WebEngineCore 194 MB、WebEngine resources 101 MB、其他 Qt 模块/插件/QML/翻译/metatypes 约 282 MB、numpy 41 MB、PIL 12 MB、词语库 13 MB。
- 临时对照构建（去掉 `--collect-all PySide6`、`--exclude-module numpy`、保留 winrt/data/icon）得到 143.4 MB，smoke exit 0；关键插件（qwindows、qmodernwindowsstyle、qico、qsvgicon）和 assets/data 完整。
- 源码和测试无业务引用；构建脚本仅保留排除参数；numpy 是由 `PIL.Image` 函数内部的可选 `import numpy` 被 PyInstaller 静态分析带入。
- 应用通过函数内动态 import 使用 `winrt.windows.ui.input.inking` 等模块，因此保留 `--collect-all winrt`（仅 1.1 MB）。

## Goals / Non-Goals

**Goals:**

- 用默认 PySide6 hooks 只收集实际使用的 Qt 模块、平台/样式/图片插件。
- 排除未使用的 numpy，并从项目依赖中移除。
- 保持 onedir/windowed、图标、assets、字库数据和 WinRT 识别完整。
- 产物从约 742 MB 降到约 143 MB，并通过 smoke 与核心功能检查。
- 构建脚本、README 和验证记录同步。

**Non-Goals:**

- 不改应用 UI、查询、生词本、字库或识别逻辑。
- 不做第二层裁剪：`opengl32sw`、虚拟键盘/QtQuick/Qml、QtPdf、translations、PIL AVIF、QtNetwork/OpenSSL。
- 不改用 onefile、UPX 或安装器。
- 不改变 onedir 目录结构和分发方式。

## Decisions

### 1. 移除 `--collect-all PySide6`，依赖默认 hooks

- PyInstaller 的 `hook-PySide6.QtCore/QtGui/QtWidgets` 会根据 import 收集 Qt DLL、平台插件、Windows 样式、图片/图标插件和对应翻译。
- 备选方案：
  - 保留 collect-all，再用 `--exclude-module` 排除模块：无法去掉已收集的 DLL/resources。
  - 自定义 PySide6 hook：可控但维护成本高；本次先用官方 hooks。
  - onefile + 压缩：启动解压慢，且不适合 100+ MB 的 Qt 应用。

### 2. 排除 numpy 并移除依赖

- 构建加 `--exclude-module numpy`，防止 PIL 的可选导入再次带入。
- `pyproject.toml` 删除 `numpy>=1.26,<2`，同步 `uv.lock`。
- 应用只使用 PIL 的 PNG 创建/绘制/裁剪/编码路径；`Image.fromarray` 等 numpy 路径未被调用。
- 备选：保留依赖但仅构建排除；会继续在开发/CI 安装 41 MB 无用包，故一并移除。

### 3. 保留 winrt、data、assets 和图标参数

- `--collect-all winrt`：1.1 MB，且 WinRT 在函数内动态 import；保留最稳妥。
- `--collect-data mobian`：字库数据 + assets；现有行为不变。
- `--icon` / `--add-data` / `--specpath build` / 退出码检查：保持上一变更的加固。

### 4. 构建形态不变

- 继续 `--onedir --windowed`；不引入 onefile/UPX。
- 体积目标约 143 MB；允许少量浮动（名称、图标、翻译差异）。

### 5. 验证策略

- 构建后检查：总大小、无 `numpy`/`Qt6WebEngineCore.dll`、assets 11 个、data 6 个、exe 图标、关键 Qt 插件。
- `MOBIAN_SMOKE_TEST=1` 临时 APPDATA 启动，退出 0。
- 手动/功能检查：手写查询、候选、词语卡、收藏、PNG 渲染、标题栏/任务栏图标。
- 全量 `pytest`、`ruff`、`mypy`、`git diff --check`、`openspec validate --all --strict`。

## Risks / Trade-offs

- **默认 hooks 漏插件** → 已确认 qwindows、Windows 样式、qico、qsvgicon 在对照包中；打包后做启动和手动功能检查；必要时补 `--hidden-import`/`--collect` 指定插件。
- **numpy 路径被 PIL 间接调用** → 业务代码无 numpy；重点验证 PNG 渲染、候选、收藏；若出现 ImportError，恢复依赖并只保留构建排除。
- **QtNetwork/QtQuick/QtPdf 仍被默认插件带入** → `platforminputcontexts` 的虚拟键盘插件把 Qt6VirtualKeyboard/Qt6Quick/Qml/Qt6Network 带进来，`imageformats/qpdf.dll` 带入 Qt6Pdf；不是 PySide6 初始化导入。第二层裁剪应针对这两个插件，裁剪后再评估 QtNetwork/OpenSSL。
- **未来新增 Qt 模块** → 默认 hooks 会按 import 收集；新增功能时重新检查打包，不恢复 collect-all。
- **体积测量波动** → 记录实际值（目标约 143 MB，原 742 MB），不把具体字节写死为验收条件。
- **第二层裁剪诱惑** → `opengl32sw`、虚拟键盘/QtQuick、QtPdf、翻译、AVIF 可再省约 50 MB，但需要自定义 hook/构建后清理和更完整的验证，另开变更。

## Migration Plan

1. 更新 `pyproject.toml` 移除 numpy，运行 `uv lock --offline`（或等效离线锁定）并同步环境。
2. 更新 `scripts/build.ps1`：移除 `--collect-all PySide6`，增加 `--exclude-module numpy`。
3. 构建，记录体积、插件、assets/data、exe 图标。
4. smoke + 手动功能检查。
5. 更新 README 构建段落。
6. 全量门禁与 OpenSpec 校验后提交。
7. 回滚：恢复 `--collect-all PySide6`、移除 `--exclude-module numpy`、恢复 numpy 依赖和 lock。

## Open Questions

无。第二层裁剪明确留作后续独立变更。
