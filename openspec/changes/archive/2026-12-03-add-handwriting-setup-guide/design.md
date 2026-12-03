# Design

## Context

mobian 通过 `WindowsInkRecognizer` 使用系统 Windows Ink 识别器，并在 `app.py` 启动时构造它。当前 `WindowsInkRecognizer` 在找不到中文识别器时抛出通用的 `LocalRecognizerUnavailable("未安装中文手写识别语言包")`，`app.py` 捕获后只保留 `None`，状态栏显示一条泛化警告；用户查询时进入 `FAILED` 占位，整体手动输入不可见。

Windows 中文手写组件是 Feature-on-Demand，不是可随 Python 应用分发的库。安装入口属于系统设置/Windows Update，应用只负责检测、引导和重新检测。

## Goals / Non-Goals

**Goals:**

- 区分“缺少中文手写组件”和“Windows Ink 本身不可用”。
- 缺少组件时，启动后显示一次可操作的安装引导。
- 支持打开 Windows 语言设置、重新检测、稍后处理。
- 重新检测成功后无需重启即可启用本地识别。
- 缺组件时仍可从候选面板手动输入一个字或词。
- smoke 测试不被模态引导阻塞。

**Non-Goals:**

- 不打包、复制或重新分发微软语言包/FOD 的 CAB/ISO。
- 不自动提权执行 DISM 或 `Add-WindowsCapability`。
- 不新增网络请求或第三方手写模型。
- 不改变正常识别成功时的候选、查询和生词本行为。

## Decisions

### 1. 用专门异常区分缺少中文手写组件

在 `src/mobian/infra/windows_ink.py` 增加：

```python
class ChineseHandwritingUnavailable(LocalRecognizerUnavailable):
    pass
```

`WindowsInkRecognizer.__init__` 找不到中文识别器时抛出 `ChineseHandwritingUnavailable("未安装中文手写识别语言包")`；WinRT 导入失败、容器初始化失败等继续抛 `LocalRecognizerUnavailable`。

这样 `app.py` 和 UI 不依赖错误文本匹配，测试也能稳定区分两类失败。替代方案是检查异常 message，但容易因文案变化误判。

### 2. 启动流程保留识别器状态

`app.py` 构造识别器时分别捕获：

```text
ChineseHandwritingUnavailable -> local_recognizer=None, handwriting_missing=True
LocalRecognizerUnavailable    -> local_recognizer=None, handwriting_missing=False
成功                          -> local_recognizer=...
```

把 `handwriting_missing`、一个可调用的识别器工厂（通常是 `WindowsInkRecognizer`）和已有的状态提示传给 `MainWindow`。主窗口据此决定是否显示安装引导，以及查询时显示哪种手动输入提示。

启动顺序：

```text
window.show()
  |
  +-- smoke test? -> 直接返回，不弹窗
  |
  +-- handwriting_missing? -> QTimer.singleShot(0, show_handwriting_setup)
  |
  +-- qt_app.exec()
```

用 `QTimer.singleShot(0, ...)` 避免主窗口尚未绘制就被模态框遮挡，也避免在 `MOBIAN_SMOKE_TEST=1` 时阻塞。

### 3. 独立的 HandwritingSetupDialog

新增 `src/mobian/ui/handwriting_setup.py`：

```text
HandwritingSetupDialog(QDialog)
  title: 安装中文手写组件
  message: 说明缺少 Windows 中文手写组件和安装步骤，并标注 Windows 10 与 11 的菜单差异
  buttons:
    [打开语言设置] -> settingsRequested
    [重新检测]     -> retryRequested
    [稍后]         -> laterRequested (默认按钮)
  error_label: 重新检测失败时显示可读原因
```

- 模态弹窗，内容居中、自动换行。
- “稍后”为默认按钮，避免按 Enter 意外打开 Windows 设置。
- “重新检测”期间禁用“重新检测”按钮并显示“检测中…”；保留“稍后”可关闭弹窗。检测在 UI 线程同步执行，按钮虽保持可点但在工厂返回前无法被处理；识别器构造预期很快，不宣称能中断卡死的构造函数。
- 打开设置由 `MainWindow` 处理：`QDesktopServices.openUrl(QUrl("ms-settings:regionlanguage"))`。
- “稍后”关闭弹窗，本次会话不再自动弹出；状态栏保留缺组件提示。
- “重新检测”失败时弹窗保持打开，显示异常 message，不崩溃。

选择独立模块而不是把逻辑塞进 `MainWindow`，是为了让按钮、错误状态和信号可以单独测试。

### 4. 重新检测更新现有识别链路

`MainWindow` 接收一个识别器工厂。点击“重新检测”时：

```text
factory()
  |
  +-- ChineseHandwritingUnavailable -> 弹窗内显示仍未安装
  +-- LocalRecognizerUnavailable     -> 弹窗内显示 Windows Ink 不可用
  +-- 成功 -> self.local_recognizer = recognizer
             self.lookup_service.local_recognizer = recognizer
             关闭弹窗
             状态栏提示“中文手写组件已就绪”
```

重检时若发现 Windows Ink 不可用，会退出缺组件状态并隐藏状态栏入口，同时把状态栏提示切换为 Windows Ink 不可用，避免继续提示用户安装语言组件或点击已隐藏的“安装手写组件”按钮。

不重建设置、不重载生词本、不切换页签。若后续发现 Windows Ink 需要重新创建更完整的服务，再单独设计。

### 5. 缺组件时显式提供手动输入

`MainWindow._on_query` 在渲染并确认画布非空后，如果 `_handwriting_unavailable` 为真：

```text
candidate_panel.set_text_candidates([], warning=缺组件提示)
statusBar 显示缺组件提示
return
```

候选面板因此进入 READY 状态，显示空的候选列表、缺组件提示和整体手动输入行；不启动识别 worker。手动提交继续走现有的 `_on_text_manual_submitted` 查询链路。

这同时修复当前 README 声称“保留手动输入”但实际 `FAILED` 状态没有输入入口的问题。Windows Ink 本身不可用时也使用同一手动输入回退，但提示文案不同。

### 6. 测试与文档

新增/修改：

- `tests/infra/test_windows_ink.py`: 中文识别器缺失抛 `ChineseHandwritingUnavailable`；其他初始化失败仍抛 `LocalRecognizerUnavailable`。
- `tests/ui/test_handwriting_setup.py`: 弹窗标题、步骤文案、三个按钮信号、错误状态、重检期间禁用。
- `tests/ui/test_main_window.py`: 启动引导只在缺组件时显示；打开设置调用正确 URI；重检成功更新识别器；重检失败保持弹窗；稍后不再弹；缺组件查询显示手动输入；Windows Ink 不可用不显示语言包引导。
- `tests/test_app.py`: 捕获缺组件状态、跳过 smoke 弹窗、正常识别器不显示引导。
- `README.md`: Windows 10/11 安装步骤、应用内引导说明、手动输入回退。

## Risks / Trade-offs

- **设置页无法打开或页面路径变化** → 使用长期稳定的 `ms-settings:regionlanguage`，并在弹窗中保留文字步骤；失败时不影响手动输入。
- **Windows 10 可能需要管理员权限** → 弹窗只打开设置，不自动提权；README 说明 Windows 10 与 Windows 11 的差异。
- **重新检测需要重启才生效** → 先在同一进程重新构造识别器；若仍失败，弹窗提示重启应用，不假装成功。
- **启动模态框打扰用户** → 只在缺组件时显示；点“稍后”后本次会话不再弹。
- **smoke 测试挂起** → `MOBIAN_SMOKE_TEST=1` 时完全不调度弹窗。
- **缺组件时查询仍启动 worker** → 在 `_on_query` 里提前返回，直接显示手动输入。
- **不打包微软 FOD 导致离线用户无法安装** → 明确这是系统组件；离线场景由用户自行提供官方 Languages and Optional Features ISO，应用不负责分发。

## Migration Plan

无数据或配置迁移。用户升级后首次启动如果缺少中文手写组件，会看到安装引导；已有组件时行为不变。回滚只需移除引导、异常子类、手动输入回退和 README 更新。

## Open Questions

无。安装入口使用系统设置，重新检测和手动输入回退的行为已明确。
