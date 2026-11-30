# Design

## Context

多字模式已经使用整幅 Windows Ink 识别，并且 `_on_text_candidates_ready` 已有 1 个字的分支；单字模式仍然保留独立的 `GroupRecognitionWorker`、`RecognitionMode.SINGLE`、单字 `recognize()`、横向候选组件和分组结果状态。两套路径在识别、查询、收藏和 TSV 上重复，只在候选形态、手动输入和失败提示上有差异。

本设计把单字模式的行为迁移到统一流程，然后删除单字专用路径。行为契约见 `specs/`，动机见 `proposal.md`。

## Goals / Non-Goals

**Goals:**

- 只保留一条手写查询路径：整幅文本识别。
- 候选面板统一为纵向整体文本候选和一份整体手动输入。
- 按可见字符数路由 0/1/2+ 个字符。
- 保留单字多候选提示、收藏、TSV 和重试。
- 保留 2+ 字的词语卡和“逐字查看”。
- 删除单字专用模式、worker、模型、测试和规格分支。

**Non-Goals:**

- 不改变 Windows Ink 识别算法或本地字库/词语库数据。
- 不改变 TSV 格式、收藏语义或网络/模型策略。
- 不为 2+ 字新增“候选过多/选择候选”警告。
- 不提供单字修正输入；逐字卡仍只读（本地生词本行编辑沿用现有行为）。

## Decisions

### 1. 统一使用 `TextRecognitionWorker`

`_on_query` 始终创建 `TextRecognitionWorker`，调用 `LookupService.recognize_text`。删除：

```text
mode_single / mode_multi
_on_mode_toggled
QueryMode / RecognitionMode
GroupRecognitionWorker
RecognitionWorker
LookupWorker
LookupService.build_recognition_plan / recognize_plan / recognize_single / recognize_local
WindowsInkRecognizer.recognize()
Candidate / RecognitionResult（确认无其他引用后）
RecognitionGroup / RecognitionPlan / GroupCandidates
```

保留 `TextRecognitionWorker`、`GroupLookupWorker`、`WordLookupWorker`。

### 2. 按可见字符数路由

使用现有 `visible_chars(text)` 作为可见字符判断（保留重复字；`fallback_chars` 只用于逐字查看的去重）：

```text
0 个可见字符 -> 状态栏“没有可查询的文字”
1 个可见字符 -> GroupLookupWorker -> 单字结果卡
2+ 个可见字符 -> WordLookupWorker -> 词语卡
```

原因：`四，` 不应因为标点被当成词语；`四川，` 仍按完整词查询。`visible_chars` 跳过空白和 Unicode 标点但保留重复位置，`fallback_chars` 在其基础上再去重供“逐字查看”使用。

替代方案：

- 原始 `len(text)`：实现简单，但 `四，` 会误走词语卡。
- 只按汉字数量：会排除字母/数字，和现有手动输入能力不一致。

### 3. 候选面板统一为整体文本候选

`CandidatePanel` 只保留 `TextCandidateGroupWidget`：

- 纵向排列，最多 3 个整体文本候选。
- 一份整体手动输入，placeholder 为“输入一个字或词”。
- 空候选时显示“无本地候选，请手动输入”。
- 最高约 260px，超出内部滚动。
- 删除 `CandidateGroupWidget`、`set_groups`、`set_candidates`、`groupSelected`、`candidateSelected`、`manualSubmitted`、`group_widgets`。

### 4. 单字多候选只在状态栏提示

当选中的文本只有 1 个可见字符，且整体候选数量 > 1：

- 状态栏显示“本地识别有多个候选，已采用第一个，可点击其他候选或手动输入”。
- 结果卡不附加该警告。
- 用户选择其他候选或提交手动输入后清除提示。
- 2+ 个可见字符不新增候选警告。

现有 `MULTI_CANDIDATE_WARNING` 可改名为 `MULTIPLE_CANDIDATES_WARNING`，只用于统一流程。

### 5. 失败统一为 FAILED + 状态栏

识别失败时：

```text
候选面板 FAILED 占位
状态栏显示原因
画布保留
不显示手动输入
不弹模态框
```

本地查询失败仍由单字卡/词语卡显示错误和重试入口。统一后删除 `_on_recognition_failed` 中按模式分支和 `_show_failure` 的识别失败路径。

### 6. 结果面板保留单字卡，但去掉模式/编号

`ResultPanel` 仍需要 `GroupResultView`、`GroupStatus` 和 `ResultCard` 来显示 1 字结果和逐字回退卡。删除 `RecognitionMode` 参数和 `_numbered` 逻辑，单字卡统一不显示“第 N 字”标题。词语卡和“逐字查看”保持不变。

### 7. 规格与文档同步

归档时更新主规格 purpose 和 README：

- `handwriting-input` purpose 不再说“单字或多字模式”。
- `local-handwriting-recognition` purpose 不再说“为单字查询”。
- `word-lookup` purpose 不再说“多字手写结果/各组选中的字”。
- README 删除单字/多字模式说明，改为统一手写查询。

## Risks / Trade-offs

- **大范围删除测试和代码** → 按任务分阶段删除；先迁移行为测试，再删除旧路径，避免覆盖率空洞。
- **单字多候选提示丢失** → 在统一流程中新增状态栏提示测试，选择候选后清除。
- **候选形态变化** → 单字从横向候选变为纵向整体候选；接受统一 UI，保留最多 3 个候选。
- **单字模式失败模态框消失** → 改为状态栏提示；失败占位仍可见，画布保留。
- **1 字输入混入多字候选** → 照常显示整体候选；选中 2+ 可见字符的候选按词语处理。
- **0 可见字符** → 提示没有可查询文字，不发起查询。
- **主规格 purpose 过期** → 归档时同步更新，不依赖 delta 修改 purpose。
- **`Candidate`/`RecognitionResult` 可能还有测试引用** → 删除前用 `rg` 确认；只删除无生产/测试引用的模型。

## Migration Plan

1. 迁移单字行为测试到统一流程：1 字结果、多候选状态栏提示、手动输入、收藏、TSV、重试。
2. 让 `_on_query` 始终使用 `TextRecognitionWorker`，按可见字符数路由。
3. 把候选面板改为 text-only，删除分组候选组件和模式单选。
4. 统一失败处理为 FAILED + 状态栏。
5. 删除单字专用 worker、service 方法、`RecognitionMode`、分组模型、单字 `recognize()` 和相关测试。
6. 更新 README、主规格 purpose 和归档任务。
7. 全量测试、ruff、mypy、diff-check；重建 exe 并做 startup smoke。

回滚策略：revert 本 change；多字流程和单字流程在合并前都可用。

## Open Questions

无。0/1/2+ 路由、1 字多候选提示、失败行为和候选形态已确认。
