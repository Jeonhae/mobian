# 分组候选面板设计

日期：2026-11-26
状态：待确认
相关变更：`openspec/changes/add-grouped-candidate-panel/`

## Intent

把单字候选面板扩展成单字/多字共用的分组候选面板。单字 1 组、多字 N 组；两种模式都先显示候选，自动查询每组第一个候选，结果按组流式填入，并允许用户逐组切换候选或手动输入。

当前多字直接隐藏候选面板并采用首候选；结果卡还有“修正识读字 / 按字重查”，与分组候选面板的每组手动输入重复。本次统一候选确认和修正入口。

## Goals

- 画布下方统一显示分组候选面板。
- 单字 1 组无编号；多字 N 组显示“第 N 字”。
- 每组最多 3 个本地候选、一份手动输入。
- 单字/多字自动查询每组第 1 个候选。
- 首候选未命中不自动尝试 2/3。
- 候选先显示，结果按 group index 流式填入。
- 用户切换/手动输入后该组进入“更新中”，旧结果不覆盖新选择。
- 空组（单字/多字）显示手动输入和同编号等待占位卡。
- 结果卡移除字符修正/按字重查；保留事实、收藏、失败重试。

## Non-Goals

- 不改变 Windows Ink、切分、字库优先级、TSV 或收藏。
- 不重新引入模型。
- 不自动尝试候选 2/3。
- 不合并 worker/结果卡为单一巨型组件。
- 不改变多字自动首候选的服务规则，只保留候选供修改。

## Constraints

- 本地-only，无网络/模型。
- 候选组和结果卡按 group index 绑定，不按字匹配。
- 每个 group 的 source PNG 必须保留。
- 自动首查只走本地 `lookup_confirmed`。
- 结果返回顺序不要求严格完成顺序，但展示位置必须按 group index。

## Approaches

1. **分组候选面板（选用）**：单字和多字共用 `GroupedCandidatePanel`；组数据复用 `GroupCandidates`；自动首查和结果更新按 group index。单字只是 1 组特例。
2. **独立多字候选区 + 单字旧面板**：两套 UI/状态，重复多，难以保证行为一致。
3. **等待用户确认后查询**：不符合自动首查要求。
4. **只保留最终结果，不显示候选**：无法切换候选/手动修正。

选择 1。

## Design

### 1. 分组候选数据

复用：

```text
RecognitionPlan(mode, groups, auto_select)
GroupCandidates(group, candidates, warning)
RecognitionGroup(strokes, source_png)
```

UI 层新增或使用 group index：

```text
GroupViewState
  index
  group
  candidates[]
  manual_text
  phase = pending | updating | ready | empty | error
```

单字：groups 长度为 1，index 固定 0，不显示编号。
多字：groups 顺序即“第 1 字..第 N 字”。

### 2. 分组候选面板

`CandidatePanel` 泛化为 `GroupedCandidatePanel`：

```text
group 0: [候选1][候选2][候选3]  [手动输入____][查字]
group 1: ...
```

- 可垂直滚动。
- 每组最多 3 个候选、一份手动输入。
- 空组显示“无本地候选”和手动输入。
- 选择/提交信号携带 `(group_index, char)`。
- 单字不在组前显示编号；多字显示“第 N 字”。

### 3. 自动首查与流式结果

```text
本地 plan/recognize 完成
  -> 立即显示所有候选组
  -> 每组有候选：启动本地 lookup_confirmed(candidate[0], source_png)
  -> 结果按 group index 填入
  -> 空组显示等待占位
```

- 单字/多字同一套自动首查策略。
- 首候选未命中：正常收下本地未收录结果，不自动试 2/3。
- 结果可逐个完成；结果区位置始终按 group index。
- 自动查询不取消其他组。

### 4. 每组交互与 stale 保护

- 用户切换第 N 组候选或提交手动输入：
  - 该组立即变 `updating`，旧结果卡替换成“更新中”占位；
  - 使用该组 `source_png` 发起 `lookup_confirmed`；
  - 新结果返回后替换该组占位。
- 该组旧自动查询结果晚到：用 group 的 generation/token 丢弃，不覆盖用户新选择。
- 其他组的自动查询/结果不变。
- 手动输入和候选共用一个组，不创建额外字。

### 5. 结果区状态

结果区按 group index 保留位置：

```text
第 1 字  [结果/更新中/等待手动输入]
第 2 字  [结果/...]
```

- `pending`：自动首查未完成。
- `updating`：用户刚切换/手动输入。
- `ready`：正常结果卡。
- `empty`：无本地候选，等待手动输入。
- `error`：该组查询失败，保留重试能力。

占位/等待卡不显示收藏星标，也不显示字符修正/按字重查。正常结果卡保留字库事实、收藏和失败重试。

### 6. 结果卡简化为只读结果

- 删除 `ResultCard.char_input` 和“按字重查”。
- 删除 `ResultPanel.request_relookup`、`MainWindow._on_relookup`。
- 字符修正统一走分组候选面板。
- 结果卡仍保留事实区、来源、收藏星标、失败重试。

### 7. Worker/Service 边界

- 单字和多字通过 plan/recognize 得到 `GroupCandidates[]`。
- Worker 先发候选组，再按组发自动首查结果；或由多个单组查询 worker 共享 group index 结果。
- 多字不再由 `lookup_multi` 直接丢弃候选后返回结果列表。
- 自动首查结果和用户改选结果都带 group index。
- group index 是 UI 绑定的唯一键，字只用于显示/查询。

## Risks / Trade-offs

- 单字自动首查改变原等待确认行为 → 规格同步。
- 多组流式结果/更新中状态增加状态管理 → 用 group state + generation token 控制。
- 多字候选面板高度 → 滚动区域。
- 空组不再整批失败 → 用户必须补字；占位卡保持编号对齐。
- 结果卡移除重查 → 用户必须通过候选面板修正。
- 按字匹配会串重复字 → 强制按 group index。
- 旧 auto 结果晚到 → generation/token 丢弃；测试覆盖。

## Migration Plan

1. 泛化候选面板为分组面板。
2. 让单字/多字流程提供 `GroupCandidates[]`。
3. 增加自动首查、结果流式、组 pending/empty/update 状态。
4. 结果区按 group index 显示占位/结果。
5. 删除结果卡字符修正/重查。
6. 更新规格、测试、README，跑门禁和 exe smoke。

回滚：恢复单字等待确认、多字隐藏候选、结果卡重查；不影响字库/TSV/收藏数据。

## Open Questions

无阻塞问题。自动首查只尝试第 1 个候选；用户切换后旧自动结果丢弃。
