# Design

## Context

当前识别路径仍把模型当作默认兜底：

- `_on_query` 在本地识别前要求 `settings_service.is_configured()`。
- 单字 `RecognitionWorker` 在本地候选非唯一时自动启动 15 秒 VLM 补充。
- 多字 `LookupService.lookup_multi` 在本地计划失败或任一字组为空时自动调用 `_lookup_multi_vlm`。
- `CandidatePanel.model_button` 总是可用，点击后才检查配置。
- `recognize_single` 仍有自动模型路径；`lookup_single` 是遗留整图模型路径。
- 多字没有手动模型按钮；多字失败走 `LookupWorker.failed`，当前由 `_on_failed` 弹模态错误框。

Windows Ink 和本地字库已经能独立完成识别与查询，因此默认路径可以完全不依赖模型；模型保留为用户明确触发的增强。

## Goals / Non-Goals

**Goals:**

- 未配置模型时仍可启动、本地单字识别、本地多字识别和本地查询。
- 单字只展示本地候选；无候选时显示手动输入。
- 多字本地失败显示可交互的本地失败状态，不自动 VLM。
- 模型按钮始终显示；未配置时禁用；单字/多字均只在用户点击后请求模型。
- 多字手动模型使用整幅图，并标明模型来源。
- 保持手动模型 60 秒超时、取消、候选合并和来源规则。

**Non-Goals:**

- 不改本地字库释义或 TSV 格式。
- 不删除模型设置、连接测试或 `LLMClient`。
- 不改变 Windows Ink 识别算法、多字切分算法或本地候选来源规则。
- 不新增自动模型降级或自动重试。
- 不把多字本地失败伪装成模型失败。

## Decisions

### 1. 查询入口不检查模型配置

`_on_query` 移除 `settings_service.is_configured()` 门禁。模型配置只决定模型增强入口是否可用：

```text
settings.is_configured()
  -> 单字“模型再找找”是否可点
  -> 多字“模型识别”是否可在失败后启用
  -> 设置页连接测试
```

启动时不再提示“请先配置模型”；如果 Windows Ink 不可用，才提示本地识别能力受限。

### 2. 单字 Worker 只做本地识别

`RecognitionWorker._run` 的非 `existing_candidates` 分支：

```text
local plan -> recognize_plan -> localCandidatesReady -> finished
```

- 不再自动 `modelStarted`，不再调用 `_model_with_deadline`。
- 唯一、多候选、空候选都只展示本地结果。
- 空候选由 `CandidatePanel` 的手动输入和已配置时的模型按钮处理。
- `existing_candidates` 路径继续作为手动模型补充，使用 60 秒 `manual_model_timeout`。
- 移除自动 15 秒常量/分支；保留取消、deadline、候选合并。

### 3. `recognize_single` 改为本地-only

`LookupService.recognize_single` 不再自动调用 `_model_recognize`；它只返回 `recognize_local` 的结果。手动模型继续走 `recognize_with_model`。

`lookup_single` 目前仍被 `MainWindow._on_retry` 和 `LookupWorker` 默认单字路径调用，不能视为死代码。实现时删除这条生产模型路径：

- `LookupWorker` 默认单字分支移除，单字只通过 `RecognitionWorker` 或已确认字的 `lookup_confirmed`。
- `_on_retry` 仅在 `confirmed_char` 存在时重查本地字库；没有确认字时提示重新书写或手动输入，不自动调用模型。
- `lookup_single` 从生产路径删除；如保留只作为不在默认流程中的显式 API 不满足目标，因此按删除处理。

### 4. 多字本地失败不自动 VLM

`lookup_multi` 的本地计划失败、切分失败、任一字组为空或识别异常：

```text
raise LocalMultiRecognitionError("多字本地识别失败，可手动使用模型识别")
```

`TooManySegmentsError` 保持现有分段确认行为，不转换为模型入口。

新增公开的手动方法：

```python
def lookup_multi_with_model(self, png: bytes) -> list[LookupItem]
```

它复用现有整图 VLM 分段和查询逻辑，结果标为 `model-unverified`，并显示“已使用模型识别”类 warning；不自动调用。

### 5. 多字按钮放在查询按钮旁

`MainWindow` 增加 `model_fallback_button = QPushButton("模型识别")`：

```text
始终可见
默认禁用
多字本地失败且模型已配置 -> 启用
本地成功/新查询/清空 -> 重新禁用
点击 -> 保存的整图 PNG 走 lookup_multi_with_model
```

- `_on_query` 多字分支保存 `_query_png = png` 和 `_multi_failed_png = None`。
- `_on_failed` 识别 `LocalMultiRecognitionError`：不弹模态错误框；状态栏显示失败，设置 `_multi_failed_png`，若模型已配置则启用按钮。
- 未配置模型时按钮显示但禁用，tooltip 提示配置模型。
- 点击模型按钮后禁用，运行中不允许并发的本地/模型查询。
- 手动模型失败显示可读错误，按钮重新可用或按失败状态处理。

### 6. 单字模型按钮显示但禁用

`CandidatePanel` 增加：

```python
def set_model_available(self, available: bool) -> None: ...
```

- `set_busy` 与可用性共同决定 `model_button.setEnabled`。
- 未配置模型：按钮可见、禁用，tooltip “请先在设置中配置模型”。
- 配置后：按现有候选交互启用。
- `MainWindow` 在启动、设置保存后、候选展示时更新可用性。

### 7. 模型状态清理与重置

新增/维护 UI 状态：

```text
_query_png              当前查询图，供手动模型使用
_multi_failed_png       多字本地失败后可重试的整图
model_fallback_ready    多字模型按钮是否因失败而可启用
```

`_on_query`、`canvas.clear`、`_on_settings` 重建 lookup 时重置或重新计算按钮状态；避免旧图被新画布复用。

## Risks / Trade-offs

- **禁用按钮仍占空间**：用户选择显示但禁用；用 tooltip 解释，避免纯本地用户误以为按钮可用。
- **多字失败提示不弹模态**：状态栏可能不够醒目；按钮本身承担下一步动作。
- **手动模型使用整图**：结果可能混合整行识别；来源必须明确标为模型识别，不能伪装成本地。
- **遗留模型方法**：`lookup_single`/`recognize_single` 若清理不彻底，会留下隐式入口；任务中逐项审计，`lookup_single` 已确认有生产调用，必须删除其默认路径。
- **配置中途变化**：设置保存后需要刷新按钮状态，避免按钮状态与 `is_configured` 不一致。
- **模型按钮与本地查询并发**：按钮运行中禁用，并使用现有 worker 单并发约束。
- **未配置模型 + 本地不可用**：单字仍可手动输入；多字只能报告本地失败，不能伪造结果。

## Migration Plan

1. 移除查询门禁和单字自动模型分支，更新 UI 状态文案。
2. 多字 `lookup_multi` 改为本地失败错误，新增手动整图方法。
3. 增加多字模型按钮和失败状态管理，调整 `_on_failed`。
4. 修复 CandidatePanel 模型按钮可用性；更新设置重建路径。
5. 审计并清理遗留单字模型入口。
6. 更新规格/测试/文档，跑全量测试和 exe smoke。

回滚：恢复 `_on_query` 配置门禁、单字自动补充和多字自动回退；保留本地按钮能力不会影响回滚后的默认行为。

## Open Questions

无阻塞问题。多字模型按钮使用“查询按钮旁、始终显示、失败后可启用”的已确认方案。
