# Design

## Context

`LookupService.recognize_single()` 目前把本地识别和模型补充串成一个阻塞调用：本地返回多个候选时，必须等 VLM 返回并合并后才产生最终 `RecognitionResult`。`RecognitionWorker` 只有一个 `candidatesReady` 信号，`MainWindow` 也只在最终结果到达后才显示候选。因此本地识别虽快，用户仍要等待 VLM。

现有约束：

- Windows Ink 通常返回 2–3 个候选，不能可靠地自动判定唯一正确字。
- 现有合并规则必须保留：本地优先、按字去重、最多 3 个、模型有效时至少 1 个模型席位。
- 多字查询、释义查询、TSV 保存和本地生词本优先不在本次改动范围内。
- 现有 `RecognitionWorker` 用后台线程执行识别；UI 线程只做渲染和状态更新。

## Goals / Non-Goals

**Goals:**

- 本地识别完成后立即把本地候选送到 UI，不等模型。
- 模型补充在后台运行，结果到达后合并更新；模型补充不阻塞候选选择。
- 自动模型补充有界超时；用户能取消；超时/取消后保留已有本地候选。
- 用户选择本地候选时，取消或忽略尚未返回的模型补充，继续释义查询。
- 保留现有唯一候选、合并、来源标注和多字行为。

**Non-Goals:**

- 不优化模型供应商本身的网络延迟，不替换 VLM，不引入本地大模型。
- 不改变候选合并算法和模型席位规则。
- 不改变多字切分/逐字查询。
- 不把自动模型补充改成完全手动（仍默认自动，只是非阻塞）。
- 不追求强制中断底层 TCP/HTTP 连接；取消是 UI 和结果层面的取消。

## Decisions

### 1. 两阶段识别：本地结果与模型补充分离

新增服务方法：

- `LookupService.recognize_local(strokes) -> RecognitionResult`：只运行本地识别，返回本地候选和本地 warning。
- `LookupService.recognize_with_model(png, existing_candidates, *, timeout, warning=None)`：只运行模型识别，并把结果与现有候选合并。

保留 `recognize_single(png, strokes)` 作为同步兼容入口，供现有调用方和测试使用；新 UI 路径改用两阶段方法。

```text
submit
  |
  | local recognize (10-60ms)
  v
local candidates ---------------------> UI immediately
  |
  | if unique: done, no model
  |
  +--> background model (max 15s) ----> merge/update UI
```

选择两阶段而不是“在 `recognize_single` 里加回调”，是因为：
- worker 的信号顺序更明确；
- 手动“模型再找找”可以直接复用 `recognize_with_model`；
- 本地阶段可以独立测试，不依赖 HTTP。

### 2. Worker 发出三类进度信号

`RecognitionWorker` 增加：

- `localCandidatesReady = Signal(object)`：本地阶段完成，携带 `RecognitionResult`。
- `modelStarted = Signal()`：即将进入模型补充，UI 可显示 pending 状态。
- 保留 `candidatesReady = Signal(object)`：最终结果（含合并或 warning）。

执行顺序：

1. 初始查询：运行本地识别，发出 `localCandidatesReady`。
2. 本地唯一候选：直接发出最终 `candidatesReady`，不发出 `modelStarted`。
3. 本地多候选或空候选：发出 `modelStarted`，后台调用 `recognize_with_model`，完成后发出最终 `candidatesReady`。
4. 手动补找（`existing_candidates` 非空）：跳过本地阶段，发出 `modelStarted` 和最终 `candidatesReady`。

`localCandidatesReady` 先于 `modelStarted`，保证 UI 先有机会显示本地候选，再显示“模型补充中”。

### 3. 超时与取消语义

- 自动模型补充超时：**15 秒**。15 秒内未完成时，保留已有本地候选并给出 warning；本地为空时提示超时并保留手动输入入口。
- 手动“模型再找找”：使用 **60 秒**（现有客户端默认超时），因为这是用户主动发起的较长等待。
- 取消：UI 立即清空 pending 状态、恢复查询按钮和候选交互，并丢弃之后返回的结果。后台线程可能仍会执行到 HTTP 超时，但其结果不再进入 UI。
- 取消实现为“逻辑取消”：`RecognitionWorker.cancel()` 设置标志，worker 不再发最终候选；不强制关闭共享 `httpx.Client` 的底层连接。

选择 15 秒是因为实测模型请求平均约 27 秒，继续阻塞本地候选收益很低；本地结果先可用，慢模型结果可通过手动补找获取。

### 4. UI 状态与候选交互

`CandidatePanel` 增加模型补充状态：

- `set_model_pending(True)`：模型按钮文字改为“取消模型补充”，保持可点击；候选按钮仍可点击。
- `set_model_pending(False)`：恢复“模型再找找”。
- `set_busy(True)` 仍用于本地阶段/释义查询等真正不可交互的阶段；本地候选展示后调用 `set_busy(False)`，但模型按钮由 pending 状态控制。

`MainWindow` 维护 `_model_pending`：

- `_on_local_candidates`：显示本地候选，清空旧结果；候选非空时立即启用候选按钮。
- `_on_model_started`：设置 pending，状态栏显示“本地候选已显示，模型补充中（最长 15 秒）”或“模型识别中（最长 15 秒）”。
- `_on_candidates`（最终）：取消 pending，按 warning 或候选数量更新状态，恢复模型按钮。
- `_on_model_requested`：pending 时执行取消；非 pending 时执行现有手动补找。
- `_on_candidate_selected`：若当前 worker 正在模型补充，先取消/忽略该 worker，再启动释义查询；否则维持现有“请等待当前查询完成”的防并发行为。

### 5. 本地候选为空时的展示

本地无候选但模型补充进行中时，候选面板保持可见，显示手动输入和“取消模型补充”；状态栏说明“模型识别中”。这样即使没有本地候选，用户也能取消模型等待。

### 6. 错误与 warning 合并

- `recognize_with_model` 在模型超时/失败时返回 `RecognitionResult(existing, warning=...)`，不因模型失败清空已有本地候选。
- 若本地阶段有 warning（例如 Windows Ink 不可用），最终结果保留该 warning；模型补充成功时也提示本地不可用。
- 后台补充失败不再弹阻塞式错误框；通过状态栏 warning 呈现，手动重试仍可给出明确错误。
- 保留 `recognize_single` 的现有异常行为，避免破坏已有 API/测试；新 worker 路径使用非阻塞的 `recognize_with_model`。

## Risks / Trade-offs

- **15 秒超时会丢弃大量慢模型结果** → 保留“模型再找找”60 秒手动重试；超时值集中为常量，后续可根据真实延迟调整。
- **逻辑取消不会立刻中止底层 HTTP** → 请求最多持续到 15/60 秒；结果被丢弃，不占用 UI。若未来需要真正中断，再引入异步 HTTP 或可取消传输层。
- **模型结果晚到可能覆盖用户正在看的候选** → 用户点选候选或取消时立即使当前补充 worker 失效；最终结果用 worker 身份/代数守卫，不覆盖已开始的释义查询。
- **候选合并后可能少一个本地候选** → 现有“模型至少 1 席”规则不变；仅在用户尚未选择时更新，且更新后仍标注来源。
- **本地无候选时显示空候选面板可能显得奇怪** → 面板同时提供“模型识别中”状态和取消入口，避免用户无处可点。
- **Qt 信号顺序和线程竞态** → 用 `qtbot.waitSignal`/`waitUntil` 测试“本地先于最终”和“取消后晚到结果被忽略”。

## Migration Plan

1. 先增加服务层本地阶段/模型阶段 API 和 timeout 参数，保持旧调用可用。
2. 再扩展 worker 信号与执行顺序，更新 worker 测试。
3. 再接入 CandidatePanel 的 pending 状态和 MainWindow 的 progressive 流程。
4. 最后补集成测试、状态文案和完整门禁；无数据迁移，可直接回滚到旧的一次性识别路径。

## Open Questions

无。默认值已确定：自动补充 15 秒，手动补找 60 秒；取消为逻辑取消。
