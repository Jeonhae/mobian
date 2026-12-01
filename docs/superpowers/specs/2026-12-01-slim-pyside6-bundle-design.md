# Slim PySide6 Bundle Design

**Date:** 2026-12-01

**Status:** Approved for planning

**OpenSpec change:** `openspec/changes/slim-pyside6-bundle/`

## Context

当前 onedir 产物约 741.9 MB。根因是 `scripts/build.ps1` 中的 `--collect-all PySide6`：应用只 import `PySide6.QtCore/QtGui/QtWidgets`，但该参数把整个 PySide6 包收进了构建，包括 WebEngine、QML/Quick/3D、Designer、Multimedia、PDF、全部翻译、QML 类型信息等。

体积构成（实测）：

```text
741.9 MB
  PySide6                 646.7
    Qt6WebEngineCore.dll  194.1
    resources             101.4
    translations           15.7
    qml                    20.2
    plugins                18.5
    metatypes              14.4
    其余 Qt DLL/.pyd      282.4
  numpy                    41.4
  mobian 数据              15.1
  PIL                      12.4
  python/shiboken/winrt    26.3
```

另有一个未被业务代码引用的 numpy：`pyproject.toml` 仍声明它，PIL 的可选 `import numpy` 让 PyInstaller 静态分析把它带进了包。源码和测试无业务引用，构建脚本仅保留排除参数。

一次临时对照构建（去掉 `--collect-all PySide6`、`--exclude-module numpy`，保留 winrt/data/icon）得到：

```text
143.4 MB
smoke exit 0
numpy: 无
Qt6WebEngineCore.dll: 无
assets: 11 个
data: 6 个
关键插件: qwindows / qmodernwindowsstyle / qico / qsvgicon 都在
```

本次只落这一步；第二层裁剪另开变更。

## Goals / Non-Goals

**Goals:**

- 移除 `--collect-all PySide6`，由 PyInstaller 的 PySide6 hooks 按实际 import 收集 Qt 模块、平台/样式/图片插件。
- 排除 numpy，并从 `pyproject.toml`/`uv.lock` 移除未使用的依赖。
- 保持 onedir/windowed、图标/assets、字库数据和 WinRT 识别完整。
- 构建产物从约 742 MB 降到约 143 MB，并通过 smoke 与核心功能检查。
- 按用户选择 A 更新 README 的构建段落。

**Non-Goals:**

- 不改 `src/mobian/**`、`tests/**` 或任何用户可见行为。
- 不做第二层裁剪：`opengl32sw`、虚拟键盘/QtQuick/Qml、QtPdf、translations、PIL AVIF、QtNetwork/OpenSSL。
- 不改用 onefile、UPX 或安装器。
- 不改变 onedir 目录结构与分发方式。

## Decisions

### 1. 移除 `--collect-all PySide6`，依赖默认 hooks

PyInstaller 的 `hook-PySide6.QtCore/QtGui/QtWidgets` 会根据 import 收集 Qt DLL、Windows 平台插件、样式、图片/图标插件和对应翻译。应用只导入 QtCore/QtGui/QtWidgets，因此不需要 WebEngine/QML/3D/Designer/Multimedia/PDF。

备选方案：

- 保留 collect-all 再用 `--exclude-module` 排除：已收集的 DLL/resources 不会被去掉。
- 自定义 PySide6 hook：可控但维护成本高，留作第二层优化。
- onefile + 压缩：启动解压慢，不适合 100+ MB 的 Qt 应用。

### 2. 保留 winrt、data、assets 和构建加固

- `--collect-all winrt`：仅约 1.1 MB，且 WinRT 模块在函数内动态 import；保留最稳妥。
- `--collect-data mobian`：字库数据 + assets 不变。
- `--icon`、`--add-data`、`--specpath build`、`Push-Location`、`--frozen`、退出码检查：保持上一变更的加固。

### 3. 排除 numpy 并移除依赖

- `scripts/build.ps1` 增加 `--exclude-module numpy`，防止 PIL 的可选导入再次带入。
- `pyproject.toml` 删除 `numpy>=1.26,<2`，更新 `uv.lock` 并同步环境。
- 应用只使用 PIL 的 PNG 创建/绘制/裁剪/编码路径；`Image.fromarray` 等 numpy 路径未被调用。
- 备选：保留依赖但仅构建排除；会继续在开发/CI 安装 41 MB 无用包，故一并移除。

### 4. 构建形态不变

- 继续 `--onedir --windowed`；不引入 onefile/UPX。
- 目标约 143 MB，允许少量浮动（名称、图标、翻译差异）；验收记录实际值，不写死字节。

### 5. 验证与文档

- 构建后检查：总大小、无 `numpy`/`Qt6WebEngineCore.dll`、assets 11 个、data 6 个、关键插件、exe 图标。
- smoke：临时 APPDATA + `MOBIAN_SMOKE_TEST=1`，退出 0。
- 手动功能检查：手写单字/词语查询、候选、词语卡、逐字查看、收藏、PNG 渲染、标题栏/任务栏图标。
- 全量 `pytest`、`ruff`、`mypy`、`git diff --check`、`openspec validate --all --strict`。
- README 只更新“构建独立 exe”段落：默认 hooks、约 143 MB、无 numpy/WebEngine、仍为 onedir。

## Risks / Trade-offs

- **默认 hooks 漏插件** → 已确认 qwindows、Windows 样式、qico、qsvgicon 在对照包中；构建后做启动和手动功能检查；必要时补 `--hidden-import`/`--collect` 指定插件。
- **numpy 路径被 PIL 间接调用** → 业务代码无 numpy；重点验证 PNG 渲染、候选、收藏；若出现 ImportError，恢复依赖并只保留构建排除。
- **QtNetwork/QtQuick/QtPdf 仍被默认插件带入** → `platforminputcontexts` 的虚拟键盘插件把 Qt6VirtualKeyboard/Qt6Quick/Qml/Qt6Network 带进来，`imageformats/qpdf.dll` 带入 Qt6Pdf；不是 PySide6 初始化导入。第二层裁剪应针对这两个插件，裁剪后再评估 QtNetwork/OpenSSL。
- **未来新增 Qt 模块** → 默认 hooks 按 import 收集；新增功能时重新检查打包，不恢复 collect-all。
- **体积测量波动** → 记录实际值（目标约 143 MB，原 742 MB），不把具体字节写死。
- **第二层裁剪诱惑** → `opengl32sw`、虚拟键盘/QtQuick、QtPdf、translations、AVIF 可再省约 50 MB，但需要自定义 hook/构建后清理和更完整验证，另开变更。

## Migration Plan

1. 更新 `pyproject.toml` 移除 numpy，运行 `uv lock --offline`（优先离线，必要时使用现有缓存）并同步环境。
2. 更新 `scripts/build.ps1`：移除 `--collect-all PySide6`，增加 `--exclude-module numpy`。
3. 构建，记录体积、插件、assets/data、exe 图标。
4. smoke + 手动功能检查。
5. 更新 README 构建段落。
6. 全量门禁与 OpenSpec 校验后提交。
7. 回滚：恢复 `--collect-all PySide6`、移除 `--exclude-module numpy`、恢复 numpy 依赖和 lock。

## Open Questions

无。第二层裁剪明确留作后续独立变更。
