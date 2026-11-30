# Unify Handwriting Modes Design

**Date:** 2026-11-30

**Status:** Approved for planning

**OpenSpec change:** `openspec/changes/unify-handwriting-modes/`

## Context

多字模式已经使用整幅 Windows Ink 识别，并且 `_on_text_candidates_ready` 已有 1 个字的分支。单字模式仍保留独立的 `GroupRecognitionWorker`、`RecognitionMode.SINGLE`、单字 `recognize()`、横向候选组件和分组结果状态；这些路径在识别、查询、收藏和 TSV 上与多字模式重复。

当前两套模式只在候选形态、手动输入和失败提示上有差异，核心查询已经可以由整幅文本流程覆盖。

## Goals

- 只保留一条手写查询路径：整幅文本识别。
- 候选面板统一为整体文本候选和一份整体手动输入。
- 按可见字符数路由 0/1/2+ 个字符。
- 保留单字结果、多候选状态栏提示、收藏、TSV 和重试。
- 保留 2+ 字的词语卡和“逐字查看”。
- 删除单字模式专用代码、测试和规格分支。

## Non-Goals

- 不改变 Windows Ink 识别算法或本地字库/词语库数据。
- 不改变 TSV 格式、收藏语义或网络/模型策略。
- 不为 2+ 字新增候选警告。
- 不提供单字修正输入；逐字卡保持只读事实，本地生词本行编辑沿用现有行为。
- 不重命名用户可见的“识别候选”“词语结果”等现有术语。

## User Flow

```text
Canvas
  |
  v
TextRecognitionWorker
  |
  v
LookupService.recognize_text
  |
  v
WindowsInkRecognizer.recognize_text
  |
  v
整体文本候选（最多 3 个）
  |
  v
自动采用 top-1
  |
  v
visible = visible_chars(text)
  |
  +-- 0 个 --> 状态栏“没有可查询的文字”
  |             清空旧结果，保留手动输入
  |
  +-- 1 个 --> GroupLookupWorker(visible_chars[0], whole_png)
  |             单字结果卡
  |             多候选时状态栏提示优先
  |
  +-- 2+ 个 --> WordLookupWorker(raw text)
                词语卡
                +-- “逐字查看”只读单字卡
```

## Architecture

```text
MainWindow
  +-- Canvas
  +-- query / clear / settings buttons
  +-- CandidatePanel (text-only)
  +-- ResultPanel
        +-- WordResultCard
        +-- ResultCard x N (1 字 / 逐字回退)

TextRecognitionWorker -> LookupService.recognize_text
GroupLookupWorker     -> LookupService.lookup_confirmed
WordLookupWorker      -> WordDictionary.lookup
```

模块边界：

- `core`：`TextCandidate`、`unique_text_candidates`、`visible_chars`、`fallback_chars`。
- `infra`：`WindowsInkRecognizer.recognize_text`。
- `services`：`LookupService.recognize_text`、`lookup_confirmed`、`relookup_*`。
- `ui`：`TextRecognitionWorker`、`GroupLookupWorker`、`WordLookupWorker`、`CandidatePanel`、`ResultPanel`、`MainWindow`。

## Decisions

### 1. 统一使用整幅文本识别

`_on_query` 始终创建 `TextRecognitionWorker`，不再读取模式单选。删除：

```text
mode_single / mode_multi
_on_mode_toggled
_query_mode / RecognitionMode
GroupRecognitionWorker
RecognitionWorker
LookupWorker
LookupService.build_recognition_plan / recognize_plan / recognize_single / recognize_local
WindowsInkRecognizer.recognize()
```

保留 `TextRecognitionWorker`、`GroupLookupWorker`、`WordLookupWorker`。

### 2. 按可见字符数路由

使用 `visible_chars(text)` 计算可见字符（保留重复字），`fallback_chars` 只用于“逐字查看”的去重：

```text
0 个 -> 状态栏“没有可查询的文字”；清空旧结果；保留手动输入
1 个 -> GroupLookupWorker(visible_chars[0], whole_png)
2+ 个 -> WordLookupWorker(raw text)
```

- `四，` 的可见字符是 `["四"]`，查询 `四`，不是 `四，`。
- `四川，` 的可见字符是 `["四", "川"]`，词语查询使用原始文本；词语库内部规范化标点。
- `，，` 可见字符为空，不发起查询。
- 1 字输入如果 Windows Ink 返回 2+ 字候选，照常显示；选中 2+ 字候选按词语处理。

### 3. 候选面板只保留整体文本候选

`CandidatePanel` 删除 `CandidateGroupWidget`、`set_groups`、`set_candidates`、`groupSelected`、`candidateSelected`、`manualSubmitted`、`group_widgets`。保留 `TextCandidateGroupWidget`，并做以下调整：

- 面板标题保持“识别候选”。
- 删除文本组内部的“整体候选”标签，避免重复标题。
- 空闲占位改为“写一个字或词，显示本地候选”。
- 手动输入行：`都不是，手动输入一个字或词：` + `查询`。
- 空候选显示“无本地候选，请手动输入”。
- 纵向按钮，最多 3 个；最高 260px，内部滚动。
- `manual_input`、`manual_button`、`candidate_buttons` 直接指向文本组。

### 4. 1 字多候选只在状态栏提示

当选中文本只有 1 个可见字符，且整体候选数量 > 1：

- 状态栏显示多候选提示。
- 结果卡不附加该提示。
- 提示优先级高于“完成「四」”，直到用户选择其他候选或提交手动输入。
- 2+ 个可见字符不新增候选警告。

`MULTI_CANDIDATE_WARNING` 重命名为 `MULTIPLE_CANDIDATES_WARNING`，文案保持：
“本地识别有多个候选，已采用第一个，可点击其他候选或手动输入”。

### 5. 失败统一为 FAILED + 状态栏

识别失败时：

```text
候选面板 FAILED 占位
状态栏显示原因
画布保留
不显示手动输入
不弹模态框
```

`_on_recognition_failed` 不再按模式分支，也不再为识别失败调用 `_show_failure`。本地查询失败仍由单字卡/词语卡显示错误和重试入口。

### 6. 结果面板去掉模式/编号

`ResultPanel` 仍使用 `GroupResultView`、`GroupStatus`、`ResultCard` 显示 1 字结果和逐字回退卡。删除 `RecognitionMode` 参数和 `_numbered` 逻辑：

- 单字卡统一不显示“第 N 字”标题。
- 词语卡和“逐字查看”保持现有行为。
- `ResultPanel.set_group_states` 改为无模式参数；总是使用未编号的占位文案。

### 7. 删除单字专用模型和测试

在确认无引用后删除：

```text
RecognitionGroup / RecognitionPlan / GroupCandidates
Candidate / RecognitionResult（确认无生产/测试引用后删除；如仍有测试引用，先重写测试）
单字 recognize() / _candidates_from_texts
单字模式测试、分组候选测试、模式切换测试
```

`GroupLookupWorker` 仍使用 `LookupItem`，不依赖这些模型。

### 8. 文档与规格同步

归档时更新主规格 purpose：

- `handwriting-input`：不再说“单字或多字模式”。
- `local-handwriting-recognition`：不再说“为单字查询”。
- `word-lookup`：不再说“多字手写结果/各组选中的字”。

README 删除单字/多字模式说明，改为统一手写查询、可见字符路由、整体候选、失败行为和逐字回退。

## Risks / Trade-offs

- **大范围删除导致覆盖空洞** → 先迁移单字行为测试，再删除旧路径；每个任务带测试。
- **候选形态变化** → 单字从横向候选变为纵向整体候选；接受统一 UI。
- **多候选提示被完成状态覆盖** → 状态栏提示优先级高于完成文案，并增加测试。
- **1 字输入混入 2+ 字候选** → 照常显示；选中 2+ 字候选按词语处理。
- **0 可见字符** → 提示没有可查询文字，不发起查询。
- **失败模态框消失** → FAILED 占位 + 状态栏仍可见，画布保留。
- **主规格 purpose 过期** → 归档时同步更新，不依赖 delta 修改 purpose。
- **`Candidate`/`RecognitionResult` 可能还有测试引用** → 删除前 `rg` 确认，只删除无引用模型。

## Testing

```text
- 四 -> 单字结果
- 四， -> 单字结果，查询“四”
- 四川， -> 词语卡
- ，， -> 不查询，提示没有可查询文字
- 1 字多候选 -> 状态栏提示优先，选择候选后清除
- 候选切换丢弃旧词语/旧单字结果
- 识别失败 -> FAILED + 状态栏，无模态框
- 1 字和逐字回退的收藏、TSV、重试
- 词语卡命中/未收录/失败时“逐字查看”可用
- 单字模式测试删除后，统一流程仍有等价覆盖
- 全量 pytest / ruff / mypy / diff-check
```

## Migration Plan

1. 迁移单字行为测试到统一流程：1 字、带标点单字、多候选提示、手动输入、收藏、TSV、重试。
2. `_on_query` 始终使用 `TextRecognitionWorker`，按可见字符数路由。
3. 候选面板改为 text-only，删除分组候选组件和模式单选。
4. 统一失败处理为 FAILED + 状态栏。
5. 删除单字专用 worker、service 方法、`RecognitionMode`、分组模型、单字 `recognize()` 和相关测试。
6. 更新 README、主规格 purpose 和归档任务。
7. 全量测试、ruff、mypy、diff-check；重建 exe 并做 startup smoke。

回滚策略：revert 本 change；合并前单字/多字两套流程都可用。

## Open Questions

无。0/1/2+ 路由、1 字多候选提示、失败行为、候选形态和文案已确认。
