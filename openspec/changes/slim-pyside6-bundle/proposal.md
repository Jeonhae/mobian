# Proposal

## Why

当前 onedir 产物约 742 MB，主要来自构建脚本里的 `--collect-all PySide6`。应用只使用 QtCore、QtGui、QtWidgets，但该参数把 WebEngine、QML/Quick/3D、Designer、Multimedia、PDF、全部翻译、QML 类型信息等一起收进了包。另有无业务代码引用的 numpy（41 MB）被 PIL 的可选导入带进来。

一次临时对照构建已验证：去掉 `--collect-all PySide6` 并排除 numpy 后，产物从 741.9 MB 降到 143.4 MB（约 -80.7%），smoke 退出 0，资产、数据、关键 Qt 插件完整。体积直接影响下载、更新和安装体验，值得现在修正。

## What Changes

- 从 `scripts/build.ps1` 移除 `--collect-all PySide6`，改由 PyInstaller 的 PySide6 hooks 只收集实际导入的 Qt 模块、平台/样式/图片插件。
- 增加 `--exclude-module numpy`，并从 `pyproject.toml`/`uv.lock` 移除 numpy（源码和测试无业务引用；构建脚本仅保留排除参数）。
- 保留 `--collect-all winrt`（仅约 1.1 MB，动态导入需要）、`--collect-data mobian`、图标与 assets 参数、onedir/windowed 形态。
- 构建后验证：产物约 143 MB、无 numpy/WebEngine、assets/data 完整、exe 图标正确、smoke 退出 0，并手动检查手写查询、候选、词语卡、收藏和 PNG 渲染。
- README 构建段落说明新的体积预期、仍保留的 Qt 模块和第二层裁剪范围。
- 本次不处理 `opengl32sw`、虚拟键盘/QtQuick、QtPdf、translations、PIL AVIF 等第二层裁剪；这些留作后续独立优化。

## Capabilities

### New Capabilities

无。此变更只调整打包策略，不改变任何用户可见行为或规格契约。

### Modified Capabilities

无。

## Impact

- `scripts/build.ps1`：移除 `--collect-all PySide6`，增加 `--exclude-module numpy`。
- `pyproject.toml`、`uv.lock`：移除未使用的 numpy 依赖。
- `README.md`：更新构建产物体积与验证说明。
- 无 `src/` 行为变更、无 API/数据格式变更。
- 构建产物从约 742 MB 降到约 143 MB；回滚只需恢复构建参数和依赖。
