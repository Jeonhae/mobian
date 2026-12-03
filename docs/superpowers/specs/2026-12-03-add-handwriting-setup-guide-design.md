# Add Handwriting Setup Guide Design

**Date:** 2026-12-03

**Status:** Implemented and verified

**OpenSpec change:** `openspec/changes/archive/2026-12-03-add-handwriting-setup-guide/`

## Context

mobian 的手写识别依赖 Windows Ink 的中文手写 Feature-on-Demand（FOD）。当前启动流程在 `WindowsInkRecognizer` 初始化失败时只保留 `local_recognizer=None`，状态栏显示一条泛化警告。用户点击“查询”后进入 `FAILED` 占位，整体手动输入不可见；README 声称“保留手动输入”，但实际行为并不一致。

Windows 中文手写组件不能随公共应用重新分发。正确边界是：应用只负责检测、打开系统设置、重新检测和保留手动输入，不打包微软 CAB/FOD，也不自动提权执行 DISM。

## Goals / Non-Goals

**Goals:**

- 区分“缺少中文手写组件”和“Windows Ink 本身不可用”。
- 缺少组件时，启动后显示一次安装引导。
- 提供打开语言设置、重新检测、稍后三个操作。
- “稍后”后状态栏保留可点击的“安装手写组件”入口。
- 重新检测成功后无需重启即可启用本地识别。
- 缺组件时查询仍显示整体手动输入。
- `MOBIAN_SMOKE_TEST=1` 不调度引导。

**Non-Goals:**

- 不打包、复制或重新分发微软语言包/FOD 的 CAB/ISO。
- 不自动提权执行 DISM 或 `Add-WindowsCapability`。
- 不新增网络请求、遥测或第三方手写模型。
- 不改变正常识别成功时的候选、查询、生词本和设置行为。
- 不处理企业 WSUS/组策略导致的安装失败，只在界面提示用户联系管理员。

## Decisions

### 1. 用专门异常区分缺少中文手写组件

在 `src/mobian/infra/windows_ink.py` 增加：

```python
class ChineseHandwritingUnavailable(LocalRecognizerUnavailable):
    pass
```

`WindowsInkRecognizer.__init__` 找不到中文识别器时抛 `ChineseHandwritingUnavailable`；WinRT 导入失败、容器初始化失败等继续抛 `LocalRecognizerUnavailable`。

这样 `app.py` 和 UI 不依赖错误文本匹配，测试也能稳定区分两类失败。

### 2. 启动流程保留识别器状态

`app.py` 构造识别器时分别捕获：

```text
ChineseHandwritingUnavailable -> local_recognizer=None, handwriting_missing=True
LocalRecognizerUnavailable    -> local_recognizer=None, handwriting_missing=False
成功                          -> local_recognizer=...
```

把 `handwriting_missing`、识别器工厂（通常是 `WindowsInkRecognizer`）和缺组件提示传给 `MainWindow`。主窗口据此显示状态栏入口和启动引导。

启动顺序：

```text
window.show()
  |
  +-- MOBIAN_SMOKE_TEST=1 -> 直接返回，不调度引导
  |
  +-- handwriting_missing -> QTimer.singleShot(0, show_handwriting_setup)
  |
  +-- qt_app.exec()
```

使用 `QTimer.singleShot(0, ...)`，避免主窗口尚未绘制就被模态框遮挡，也避免 smoke 测试挂起。

### 3. 状态栏入口

`MainWindow` 在缺组件时创建一个小的 `QPushButton("安装手写组件")`，通过 `QStatusBar.addPermanentWidget` 放在右侧。

- 点击按钮重新打开安装引导。
- “稍后”只关闭弹窗，按钮保留。
- 重新检测成功后隐藏按钮并清除缺组件提示。
- Windows Ink 本身不可用时只显示错误文字，不创建安装按钮。

状态栏消息仍保留简短提示，按钮提供可恢复的入口，避免用户“稍后”后只能重启。

### 4. 独立的 HandwritingSetupDialog

新增 `src/mobian/ui/handwriting_setup.py`：

```text
HandwritingSetupDialog(QDialog)
  title: 安装中文手写组件
  message: 手写识别需要 Windows 中文手写组件 + 三步安装说明
  buttons:
    [打开语言设置] -> settingsRequested
    [重新检测]     -> retryRequested
    [稍后]         -> laterRequested
  error_label: 失败时显示可读原因
```

- 模态弹窗，内容居中、自动换行。
- “重新检测”期间禁用“重新检测”按钮并显示“检测中…”；保留“稍后”可关闭弹窗，避免检测卡住时无法退出。
- 打开设置由 `MainWindow` 处理：`QDesktopServices.openUrl(QUrl("ms-settings:regionlanguage"))`。
- 打开失败时在弹窗内显示“无法打开 Windows 设置，请手动打开语言和区域”。
- 弹窗不直接执行系统安装，不请求管理员权限。

### 5. 重新检测更新现有识别链路

`MainWindow` 接收一个识别器工厂。点击“重新检测”时：

```text
factory()
  |
  +-- ChineseHandwritingUnavailable -> 弹窗显示仍未检测到中文手写组件
  +-- LocalRecognizerUnavailable     -> 弹窗显示 Windows Ink 不可用
  +-- 成功 -> self.local_recognizer = recognizer
             self.lookup_service.local_recognizer = recognizer
             self._handwriting_missing = False
             隐藏状态栏安装按钮
             关闭弹窗
             状态栏提示“中文手写组件已就绪”
```

不重建设置、不重载生词本、不切换页签。若后续发现 Windows Ink 需要更完整的服务重建，再单独设计。

### 6. 缺组件时显式提供手动输入

`MainWindow._on_query` 在渲染并确认画布非空后，如果 `local_recognizer is None`：

```text
candidate_panel.set_text_candidates([], warning=缺组件提示)
statusBar 显示缺组件提示
return
```

候选面板进入 READY 状态，显示空候选、缺组件提示和整体手动输入行；不启动识别 worker。手动提交继续走现有的 `_on_text_manual_submitted` 查询链路。

Windows Ink 本身不可用时也保留手动输入，但提示文案不同。这样 README 的“保留手动输入”与实际行为一致。

### 7. 测试与文档

新增/修改：

- `tests/infra/test_windows_ink.py`: 中文识别器缺失抛 `ChineseHandwritingUnavailable`；其他初始化失败仍抛 `LocalRecognizerUnavailable`。
- `tests/ui/test_handwriting_setup.py`: 弹窗标题、步骤文案、三个按钮信号、错误标签、重检期间禁用。
- `tests/ui/test_main_window.py` 或新增测试: 启动引导只在缺组件时显示；状态栏按钮可见、可重新打开；打开设置 URI 正确；重检成功更新识别器；重检失败保持弹窗；稍后后本次会话不自动弹；缺组件查询显示手动输入；Windows Ink 失败不显示语言包引导。
- `tests/test_app.py`: 缺组件状态传递、正常识别器不调度引导、smoke 跳过引导。
- `README.md`: Windows 10/11 安装步骤、应用内引导、状态栏入口、手动输入回退，以及不随应用分发微软 CAB/FOD。

## Risks / Trade-offs

- **设置页无法打开或页面路径变化** → 使用长期稳定的 `ms-settings:regionlanguage`，保留文字步骤；失败时显示提示，不影响手动输入。
- **Windows 10 可能需要管理员权限** → 弹窗只打开设置，不自动提权；README 说明 Windows 10/11 差异。
- **重新检测需要重启才生效** → 先在同一进程重新构造识别器；若仍失败，提示重启应用，不假装成功。
- **启动模态框打扰用户** → 只在缺组件时显示；点“稍后”后本次会话不再自动弹，状态栏入口保留。
- **smoke 测试挂起** → `MOBIAN_SMOKE_TEST=1` 时不调度弹窗。
- **状态栏按钮挤压窗口** → 使用短文案和扁平小按钮，只在缺组件时出现。
- **不打包微软 FOD 导致离线用户无法安装** → 明确这是系统组件；离线场景由用户提供官方 Languages and Optional Features ISO，应用不负责分发。

## Migration Plan

无数据或配置迁移。升级后首次启动如果缺少中文手写组件，会看到安装引导；已有组件时行为不变。回滚只需移除引导、异常子类、状态栏入口、手动输入回退和 README 更新。

## Open Questions

无。安装入口使用系统设置，重新检测、状态栏入口和手动输入回退的行为已明确。
