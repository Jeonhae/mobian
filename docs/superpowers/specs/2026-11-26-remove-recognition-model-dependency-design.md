# 识别去模型依赖设计

日期：2026-11-26
状态：待确认
相关变更：`openspec/changes/remove-recognition-model-dependency/`

## Intent

Windows Ink 和本地字库已经能独立完成识别与查询，但当前单字歧义、多字失败和查询入口仍把模型当默认兜底或前置条件。本次把模型降级为**显式可选增强**：未配置模型也能启动、识别和查询；模型只在用户点击按钮时调用。

## Goals

- 未配置模型时仍可启动、本地单字识别、本地多字识别和本地查询。
- 单字只展示本地候选；本地空候选时显示手动输入。
- 多字本地失败不自动 VLM；显示本地失败并提供可选模型识别。
- 单字/多字模型按钮始终显示；未配置时禁用。
- 多字模型按钮放在查询按钮旁，只有本地失败且模型已配置时启用。
- 手动模型补充保留 60 秒超时、取消、候选合并和来源标注。
- 重试只重查已确认字，不再保留隐式模型重试。

## Non-Goals

- 不改变本地字库释义、TSV 格式或本地字库优先级。
- 不删除设置页、模型连接测试或 `LLMClient`。
- 不改变 Windows Ink 算法、多字切分算法或本地候选来源规则。
- 不新增自动模型降级或自动重试。
- 不把多字本地失败伪装成模型失败。

## Constraints

- 现有 `LookupService` 仍可接收模型客户端，但本地路径不得调用它。
- 现有手动模型路径使用 `manual_model_timeout=60` 秒。
- 多字手动模型使用整幅查询 PNG，不能使用本地切分后的图片冒充整行。
- 已保存的 TSV、候选合并规则和来源标签不变。
- 模型按钮未配置时必须显示但禁用，不能完全隐藏。

## Approaches

1. **严格无模型**：移除模型按钮和模型客户端。最彻底，但用户无法选择性使用模型，超出“模型作为可选增强”的目标。
2. **本地优先 + 显式模型按钮（选用）**：默认完全本地；单字候选区保留“模型再找找”，多字查询旁新增“模型识别”；未配置时禁用，点击才调用。符合目标并保留渐进使用模型的能力。
3. **保留自动兜底但加开关**：增加全局开关控制自动模型。实现和状态更复杂，且仍保留自动调用路径，不符合“模型按钮作为可选增强”。

选择 2。

## Design

### 1. 查询入口与启动

`_on_query` 移除 `settings_service.is_configured()` 门禁。模型配置只影响：

```text
settings.is_configured()
  -> 单字“模型再找找”是否可用
  -> 多字“模型识别”按钮是否可在失败后启用
  -> 设置页连接测试
```

启动提示不再要求配置模型。Windows Ink 不可用时提示：

- 模型已配置：可手动输入或主动使用模型识别。
- 模型未配置：可手动输入；多字本地识别不可用。

### 2. 单字识别

`RecognitionWorker._run` 的非 `existing_candidates` 路径：

```text
build SINGLE plan
  -> recognize_plan
  -> localCandidatesReady
  -> finished
```

- 不自动 `modelStarted`，不调用 `_model_with_deadline`。
- 唯一/多候选/空候选都只展示本地候选。
- 空候选由 `CandidatePanel` 手动输入和模型按钮处理。
- `existing_candidates` 路径继续作为手动模型补充，使用 60 秒 `manual_model_timeout`。
- 删除 15 秒自动超时常量和分支；保留手动取消、deadline、候选合并。

`LookupService.recognize_single` 改为本地-only，只返回 `recognize_local`。手动模型继续用 `recognize_with_model`。

### 3. 多字识别与手动模型

`lookup_multi`：

```text
plan = build MULTI
if plan is None: raise LocalMultiRecognitionError
groups = recognize_plan(plan)
if any group empty: raise LocalMultiRecognitionError
else: lookup_confirmed for each top candidate
```

- 不调用 `_lookup_multi_vlm`。
- `TooManySegmentsError` 保留现有“是否继续逐字查询”行为。
- 新增 `LocalMultiRecognitionError(UserFacingError)`，消息“多字本地识别失败，可手动使用模型识别”。

新增显式方法：

```python
def lookup_multi_with_model(self, png: bytes) -> list[LookupItem]
```

复用现有整图 VLM 分段/查询；结果标为 `model-unverified`，并带“已使用模型识别”类 warning。它只在用户点击多字模型按钮时调用。

### 4. 多字模型按钮

`MainWindow` 在查询按钮旁新增：

```text
[单字] [多字] [查询] [模型识别] [清空] [设置]
```

- 始终显示，默认禁用。
- 多字本地失败且 `settings.is_configured()` 时启用。
- 新查询、清空、本地成功时重新禁用。
- 未配置模型时禁用，tooltip 提示配置。
- 点击后禁用按钮，使用保存的整幅 `_query_png` 调用 `lookup_multi_with_model`；运行中不允许并发查询。
- 模型失败显示可读错误；成功后展示模型结果并清空失败状态。

### 5. 多字失败处理

`MainWindow._on_failed` 识别 `LocalMultiRecognitionError`：

- 不弹模态错误框。
- 状态栏显示本地失败。
- 保存 `_multi_failed_png`。
- 若模型已配置，启用“模型识别”按钮；否则保持禁用。

其他错误保持现有错误处理；`TooManySegmentsError` 继续走分段确认。

### 6. 单字模型按钮

`CandidatePanel` 增加：

```python
def set_model_available(self, available: bool) -> None: ...
```

- `model_button` 始终可见。
- 未配置：禁用，tooltip “请先在设置中配置模型”。
- 配置后：按 `set_busy` 状态启用。
- `MainWindow` 在启动、设置保存、候选展示时同步状态。
- 手动模型运行中仍可取消，取消后保留本地候选。

### 7. 重试与遗留模型路径（选择 A）

- `lookup_single` 从生产路径移除。
- `LookupWorker` 的默认单字模型分支移除；单字只通过 `RecognitionWorker` 或已确认字的 `lookup_confirmed`。
- `_on_retry` 只有在 `confirmed_char` 存在时重查本地字库；没有确认字时显示“无法重试，请重新书写或手动输入”，不自动调用模型。
- `recognize_single` 本地-only；`lookup_segments` 仅由显式多字模型路径使用。

### 8. 状态清理

维护：

```text
_query_png           当前查询图
_multi_failed_png    多字本地失败后可手动模型识别的整图
model_fallback_ready 多字模型按钮是否因失败而可启用
```

`_on_query`、清空画布、设置重建 lookup 时重置或重新计算；避免旧图被新画布复用。

## Testing

- `LookupService.lookup_multi`：本地失败抛 `LocalMultiRecognitionError`，不调用模型；`lookup_multi_with_model` 才调用。
- `RecognitionWorker`：本地唯一/多候选/空候选均不调用模型；手动 existing candidates 仍 60 秒。
- `MainWindow`：无模型配置可查询；单字模型按钮禁用；多字失败状态启用/禁用按钮；点击才调用模型；重试无确认字不调用模型。
- `CandidatePanel`：未配置禁用、配置后按 busy 状态启用、运行中可取消。
- 启动/设置：无模型配置不阻止启动；设置保存后按钮状态刷新。
- 全量 pytest、ruff、mypy；exe 未配置模型本地 smoke，以及配置后手动模型 smoke。

## Risks / Trade-offs

- 禁用按钮占空间 -> tooltip 说明，保持可发现性。
- 多字失败不弹模态 -> 状态栏可能不够醒目，按钮承担下一步。
- 手动多字模型使用整图 -> 结果可能混合整行识别，必须标明模型来源。
- 重试限制 -> 无确认字的旧结果不能自动重试；用户需重新书写/手动输入。
- 遗留方法清理不彻底 -> 保留隐式模型入口；任务中审计所有调用点。
- 配置中途变化 -> 设置保存后重新同步按钮状态。

## Migration / Rollback

1. 移除查询门禁和单字自动模型分支，更新状态文案。
2. 多字本地失败改错误，新增手动整图方法。
3. 增加多字按钮和失败状态，调整 `_on_failed`。
4. 更新 CandidatePanel 可用性和设置重建。
5. 清理 `lookup_single`、LookupWorker 默认单字路径和模型重试。
6. 更新测试/文档，跑门禁和 exe smoke。

回滚：恢复查询门禁、单字自动补充和多字自动回退；本地按钮和手动方法可保留但不影响旧默认路径。

## Open Questions

无阻塞问题。重试行为已确认选 A：没有确认字时不自动调用模型。
