# 本地识别渐进展示设计

日期：2026-11-24
状态：已确认
相关文档：`openspec/changes/responsive-local-recognition/`

## Intent

单字查询的 Windows Ink 本地识别通常只需 10–60ms，但当前实现要等 VLM 补充并合并后才显示候选。实测 VLM 图片请求约 2.5–38.8 秒，用户在这段时间看不到候选，也无法取消或先选择本地结果。

本次改动把本地结果和模型补充分成两个阶段：本地候选立即显示，模型在后台补充；自动模型补充严格限制在 15 秒内，超时就保留本地候选。目标是消除“手写识别很慢”的感知，同时保留现有模型兜底能力。

## Goals

- 本地识别完成后立即显示候选，不等待 VLM。
- 本地唯一候选直接完成；多候选或无候选时后台启动模型补充。
- 自动模型补充最多 15 秒；超时后保留本地候选并提示可手动重试。
- 用户可以先选本地候选；选择后取消或忽略尚未返回的模型补充。
- 提供取消模型补充的入口，取消后立即恢复查询状态。
- 保留现有候选合并、来源标注、模型席位和多字查询规则。
- 增加本地/模型阶段计时，便于后续定位耗时。

## Non-Goals

- 不优化模型供应商网络延迟，不替换 VLM，不引入本地大模型。
- 不改变合并算法：本地优先、按字去重、最多 3 个、模型至少 1 席。
- 不改变多字切分、逐字查询、释义、TSV 保存和本地生词本优先逻辑。
- 不把自动模型补充改成默认关闭；仍自动补充，只是不阻塞 UI。
- 不强制中断底层 HTTP/TCP 连接。

## Anti-Goals

- 本地已有候选时，界面仍空白等待模型。
- 模型超时或失败时清空本地候选。
- 用户已经选择候选后，晚到的模型结果覆盖当前释义流程。
- 多字查询误走 Windows Ink。
- 取消操作只是视觉隐藏，但随后仍更新候选或抢占 worker。

## Constraints

- Windows 10/11、PySide6、现有 Windows Ink 适配器和 OpenAI 兼容视觉模型。
- 现有 `RecognitionWorker` 在后台线程执行识别，Qt 信号回主线程。
- 自动模型补充超时：15 秒；手动“模型再找找”：60 秒。
- 取消采用逻辑取消：停止等待并丢弃结果；后台请求最多持续到自身超时。
- 不新增运行时依赖。

## Approaches

考虑过三种实现方式：

1. **一个 worker，两阶段信号（选用）**：服务层拆出 `recognize_local` 和 `recognize_with_model`，worker 依次发出 `localCandidatesReady`、`modelStarted`、最终 `candidatesReady`。分层清楚，服务层可独立测试，取消和 stale worker 易控制；代价是 MainWindow 增加 pending 状态。
2. **服务层回调**：`recognize_single` 接受本地候选回调，再同步等待模型。worker 信号少，但服务层承担 UI 进度语义，超时/取消/线程边界更难测试。
3. **MainWindow 直接编排**：窗口直接调用本地识别器，再启动模型 worker。服务层改动少，但绕过 `LookupService` 的 warning 和合并规则，测试与依赖注入会散到界面层。

选择方案 1；它与现有 OpenSpec 设计和任务拆分一致。

## Design

### 1. 服务层两阶段 API

`LookupService` 增加：

- `recognize_local(strokes) -> RecognitionResult`：只运行本地识别，返回本地候选和 warning；不调用模型。
- `recognize_with_model(png, existing_candidates, *, timeout, warning=None) -> RecognitionResult`：只运行模型识别，合并 existing；模型失败/超时时返回 existing + warning，不清空候选。
- 保留 `recognize_single(png, strokes)` 作为同步兼容入口；新 worker 路径不依赖它。
- 构造参数增加自动/手动模型超时默认值（15 秒 / 60 秒），测试可注入更短值。

`LLMClient.recognize_image(png, *, timeout=None)` 支持单次请求超时，底层复用现有 `_post` 的 timeout 参数。

### 2. Worker 信号顺序

`RecognitionWorker` 增加：

- `localCandidatesReady = Signal(object)`
- `modelStarted = Signal()`
- 保留 `candidatesReady = Signal(object)`、`failed`、`finished`

初始查询流程：

```text
local recognize
  |
  +--> localCandidatesReady(local result)
  |
  +--> if unique: candidatesReady(local result), no model
  |
  +--> if multiple or empty:
          modelStarted
          model call (max 15s)
          candidatesReady(final merged result)
```

手动补找（`existing_candidates` 非空）跳过本地阶段，直接 `modelStarted`，使用 60 秒超时。取消后不再发最终结果；`finished` 仍发出，MainWindow 通过 worker 身份守卫忽略旧信号。

### 3. UI 状态

`CandidatePanel` 增加 `set_model_pending(pending)`：

- pending 时模型按钮显示“取消模型补充”，保持可点击。
- 候选按钮在本地结果展示后立即启用。
- 非 pending 时恢复“模型再找找”。

`MainWindow` 增加 `_model_pending` 状态：

- `_on_local_candidates`：清空旧结果，显示本地候选；候选非空时启用候选按钮。
- `_on_model_started`：显示“本地候选已显示，模型补充中（最长 15 秒）”或“模型识别中（最长 15 秒）”。
- 最终 `_on_candidates`：结束 pending，按 warning/候选数量更新状态。
- 本地无候选时仍显示候选面板（空候选 + 手动输入 + 取消按钮），保证 15 秒内可取消。
- `_on_model_requested`：pending 时取消；否则执行现有手动补找。
- `_on_candidate_selected`：若当前正在模型补充，先取消/忽略该 worker，再启动释义查询；否则保留现有防并发提示。

### 4. 超时、失败与 warning

- 自动补充超过 15 秒：保留本地候选，状态栏提示“模型补充超时，可点模型再找找”。
- 本地无候选且模型超时：保留手动输入入口，不无限等待。
- 模型失败/超时不再弹阻塞式错误框；通过状态 warning 呈现。
- 本地阶段 warning（如 Windows Ink 不可用）在最终结果中保留。
- 合并仍使用现有 `merge_candidates`；来源和模型席位规则不变。

### 5. 计时

本地阶段记录 `local_recognize` 耗时；模型阶段记录现有 HTTP 和合并耗时。UI 不显示原始耗时，日志用于后续诊断。

## Risks / Trade-offs

- 15 秒上限意味着多数慢模型结果会被丢弃；用户需要手动补找。这是用户明确选择的速度优先策略。
- 逻辑取消不会中止底层 HTTP；请求可能继续到 15/60 秒，但结果被丢弃，不占用 UI。
- 本地候选先显示后，模型合并可能减少一个本地候选；仅在用户尚未选择时更新，并保留模型席位规则。
- Qt 信号顺序和 worker 竞态是主要测试风险；用 `qtbot.waitSignal`/`waitUntil` 覆盖“本地先于最终”“取消后晚到结果不覆盖”。
- 本地空候选时显示空候选面板可能不美观，但能提供取消入口；状态栏负责解释。

## Tests / Verification

- 服务层：本地阶段不调用模型；模型超时/失败保留 existing + warning；成功时保留本地 warning 和模型席位。
- Worker：信号顺序、唯一候选不启动模型、手动补找跳过本地、取消不发最终结果、超时发 warning。
- CandidatePanel：pending 文案、取消按钮、候选仍可点击、busy 行为不回归。
- MainWindow：本地候选先出现；补充期间选择候选会取消补充并开始释义；取消恢复查询；超时保留候选；多字和配置门禁不回归。
- 集成：本地先返回、慢模型后合并、超时保留本地候选。
- 完整门禁：`uv run pytest`、`uv run ruff check .`、`uv run mypy src`；构建 exe 做一次手工 smoke。

## Left to the Builder

- 具体方法签名和测试 fake 的组织。
- 状态文案的最终措辞。
- 15 秒/60 秒常量放置位置和是否暴露配置。
- 是否为候选面板空状态增加额外视觉提示；当前设计只要求状态栏 + 取消入口。
