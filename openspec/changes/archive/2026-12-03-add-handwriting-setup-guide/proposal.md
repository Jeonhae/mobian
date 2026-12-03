# Proposal

## Why

mobian 的手写识别依赖 Windows 中文手写 Feature-on-Demand（FOD）。当前缺少该组件时，应用只在状态栏显示一条警告，用户点击“查询”后得到泛化的“本地识别失败”，也没有真正可用的整体手动输入入口。用户不知道缺什么、去哪里安装，核心手写功能因此不可用。

微软的 FOD CAB 受 Windows 授权、版本和架构约束，不能随公共应用重新分发。应用可以做的是检测缺失、引导用户打开 Windows 设置安装，并在安装后重新检测。

## What Changes

- 区分“缺少中文手写组件”和“Windows Ink 本身不可用”，不再统一吞成泛化错误。
- 缺少中文手写组件时，启动后显示一次模态安装引导：
  - 说明需要安装 Windows 中文手写组件；
  - 提供“打开语言设置”“重新检测”“稍后”三个操作；
  - “打开语言设置”使用 `ms-settings:regionlanguage`；
  - “重新检测”成功后更新识别器和查询服务，无需重启；
  - “稍后”后本次会话不再弹出，状态栏保留提示。
- 缺少组件时，点击“查询”不再进入 FAILED 占位，而是显示空的候选面板和整体手动输入，保证用户仍可输入一个字或词。
- `MOBIAN_SMOKE_TEST=1` 时跳过启动引导，避免 smoke 流程被模态框阻塞。
- README 更新 Windows 10/11 的安装步骤、应用内引导说明和“仍可手动输入”的行为。
- 不把微软语言包/FOD 的 CAB 或 ISO 放入安装包，不新增网络请求或管理员权限。

## Capabilities

### New Capabilities

<!-- 无。 -->

### Modified Capabilities

- `local-handwriting-recognition`: 缺少中文手写组件时增加安装引导、重新检测和可用的手动输入回退；Windows Ink 不可用与手写组件缺失分开提示。

## Impact

- `src/mobian/infra/windows_ink.py`: 为“未安装中文手写识别语言包”增加可区分的异常类型。
- `src/mobian/app.py`: 保留识别器初始化失败原因，决定是否展示安装引导，并跳过 smoke 弹窗。
- `src/mobian/ui/handwriting_setup.py`: 新增安装引导对话框。
- `src/mobian/ui/main_window.py`: 接入引导、重新检测、状态提示和缺组件时的手动输入回退。
- `tests/infra/test_windows_ink.py`、`tests/ui/test_main_window.py`、`tests/test_app.py`、新增 UI 测试: 覆盖识别器异常、引导、重检和手动输入。
- `README.md`: 更新安装说明和缺组件行为。
- 不修改构建参数，不新增依赖，不打包微软 CAB/FOD。
