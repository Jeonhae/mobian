# Whole-Ink Multi Recognition Design

**Date:** 2026-11-30

**Status:** Approved for planning

**OpenSpec change:** `openspec/changes/whole-ink-multi-recognition/`

## Context

多字模式当前先调用 `segment_strokes`，按横向列投影切成 N 个逐字组，再逐组调用 Windows Ink。候选面板、结果卡、source PNG、收藏和词语卡都建立在这个分组模型上。

spike 结果（`docs/superpowers/specs/2026-11-30-ink-whole-vs-segmentation-report.md`）显示：12 个真实样本中，程序切分只有 2/12 得到预期字组数，而整幅 Windows Ink 把 12/12 的目标文本排在第 1 位；整幅结果覆盖全部 strokes、无重复，但每次画布只返回一个包含全部 strokes 的 result，没有逐字映射。

本地词语库对专名覆盖有限，例如“四川”“北京”未收录。因此多字结果不能只依赖词语卡，需要保留一个按整体文本拆字的回退入口。

OpenSpec 文档是本变更的行为基准；本文记录实现设计和模块边界。

## Goals

- 多字模式只调用一次 Windows Ink，识别整幅文本。
- 候选面板只展示整体文本候选，保留一份整体手动输入。
- 词语卡成为多字主结果；1 个字时直接显示单字结果。
- “逐字查看”作为常驻、默认折叠的回退，保留单字结果卡、收藏、TSV 和重试。
- 删除旧多字切分代码和测试。
- 单字模式完全不变。

## Non-Goals

- 不做单字修正；识别错了只能换整体候选或手动输入整个词。
- 不增加词语收藏或词语 TSV。
- 不扩展本地词语库。
- 不提供逐字裁剪的 source PNG。
- 不改变本地字库、TSV 格式或网络/模型策略。
- 不改变单字模式的识别、候选、结果和收藏。

## User Flow

```text
多字:
  书写 -> 查询
    -> 整幅 Windows Ink 一次识别
    -> 整体文本候选（最多 3 个）
    -> 自动采用 top-1
         +-- 1 个字 -> 单字结果卡
         +-- >= 2 个字 -> 词语卡
                            +-- [逐字查看] -> 只读单字卡
```

## Architecture

```text
Canvas
  strokes + whole-canvas PNG
        |
        v
TextRecognitionWorker
        |
        v
LookupService.recognize_text(strokes)
        |
        v
WindowsInkRecognizer.recognize_text
   one InkStrokeContainer
   one RecognizeAsync(ALL)
   -> TextCandidate[]  (max 3, deduped)
        |
        v
CandidatePanel.set_text_candidates
        |
        v
MainWindow selects top-1 -> _current_text
        |
        +-- len == 1 --> GroupLookupWorker --> single ResultCard
        |
        +-- len >= 2 --> WordLookupWorker --> WordResultCard
                              |
                              +-- [逐字查看] --> GroupLookupWorker x N
                                                   -> read-only ResultCards
```

模块边界：

- `core`：`TextCandidate`、整体候选去重、逐字回退拆字和保序去重。不依赖 UI。
- `infra`：`WindowsInkRecognizer.recognize_text` 只负责整幅 Ink 调用和文本候选提取；单字 `recognize()` 保持不变。
- `services`：`LookupService` 负责多字识别、词语查询和逐字回退查询；不直接操作 UI。
- `ui`：worker 负责线程边界；`CandidatePanel` 负责整体候选；`MainWindow` 负责状态编排；`ResultPanel` 负责词语卡和逐字卡。

## Decisions

### 1. 整幅文本候选模型

新增独立的文本候选类型，而不是复用 `Candidate.char`：

```text
TextCandidate:
  text: str
  confidence: float
  source: str = "local"
```

原因：`Candidate` 和 `normalize_char` 都把候选约束为单字；直接把整词塞进 `Candidate.char` 会破坏单字结果、收藏和校验的既有不变量。

`WindowsInkRecognizer.recognize_text(strokes, max_candidates=3)`：

- 把所有 strokes 放进一个 `InkStrokeContainer`，调用一次 `recognize_async(ALL)`。
- 从每个 `InkRecognitionResult.get_text_candidates()` 保留完整字符串，不做单字过滤。
- 去掉首尾空白；用 `normalize_word_key` 去重；规范化后为空的候选丢弃。
- 最多返回 3 个候选。
- 多个 `InkRecognitionResult` 时，按 result 顺序拼接各自 top-1 文本，形成一个整体文本并记录日志；拼接结果标记为歧义（confidence 0.6），当前单行画布预期只有一个 result。
- 不改变现有 `recognize()`；单字模式继续走单字候选路径。

### 2. 整体候选面板

`CandidatePanel` 增加整体文本候选模式，复用现有的滚动区、高度上限和状态机：

```text
CandidatePanel
  +-- 单字模式: CandidateGroupWidget (现有)
  +-- 多字模式: TextCandidateGroupWidget (新增)
        +-- 纵向整体候选按钮 (最多 3 个)
        +-- 整体手动输入 + 查词按钮
```

- 整体候选纵向排列，按钮占满面板宽度；文本过长时用 tooltip 提供完整内容。
- 自动采用第 1 个候选；点击其他候选触发重新查询。
- 手动输入按整体文本处理；输入 1 个字时走单字结果，2 个字及以上走词语查询。
- 空候选时仍显示手动输入和“无本地候选”提示。
- 面板继续最高 260px，超出内部滚动；画布高度不变。

### 3. 多字流程编排

新增 `TextRecognitionWorker`，发出 `textCandidatesReady`：

```text
_on_query
  -> render PNG (空画布校验/source PNG)
  -> TextRecognitionWorker
       -> LookupService.recognize_text(strokes)
  -> CandidatePanel.set_text_candidates(...)
  -> 自动采用 top-1
       -> len(text) == 1: GroupLookupWorker(char, whole_png)
       -> len(text) >= 2: WordLookupWorker(text)
```

`MainWindow` 增加：

- `_current_text: str | None`
- `_char_view_expanded: bool`
- `_char_view_loaded: bool`

多字主路径不再使用 `_group_generations` 来驱动逐字结果；这些数组仍用于单字模式和逐字回退。切换整体候选、提交手动输入或重新查询时，取消旧的词语/单字 worker，并清空逐字回退状态。

### 4. 词语卡与逐字回退

`WordResultCard` 增加“逐字查看”按钮和对应信号。按钮始终存在，默认折叠：

```text
词语卡
  [词语] [状态] [拼音] [释义] [来源]
  [逐字查看]
       |
       v
  单字结果卡 x N
```

- 词语查询中、未收录、失败显示当前识别文本；命中时显示字库词形。
- 词语命中、未收录、查询失败时都保留“逐字查看”入口。
- 展开时按当前整体文本拆字：跳过空白和标点，按首次出现顺序去重。
- 每个字用 `GroupLookupWorker` 查询本地字库，`source_png` 使用整幅画布。
- 逐字卡复用现有 `ResultCard`，因此收藏、TSV 保存和重试行为不变。
- 逐字卡不提供单字修正；字库事实只读，收藏和 TSV 行编辑行为与单字模式一致。
- 折叠时保留已加载结果；切换整体文本时清空并重新折叠。
- 多字文本只有 1 个字时，不显示词语卡，直接显示该字的 `ResultCard`。

拆字辅助函数放在 core 层，供 UI 和测试共用；它只负责过滤空白/标点、去重和保序，不涉及识别。

### 5. 删除旧切分路径

以下内容只服务于旧多字切分，随本变更删除：

- `image_renderer.segment_strokes`、`StrokeSegmentationResult`、内容 padding 和列投影阈值。
- `LookupService` 的多字 `build_recognition_plan` 分支、`lookup_multi`、`max_segments` 和 `stroke_segmenter` 依赖。
- `TooManySegmentsError` 及“切分过碎”处理。
- 切分相关测试、fixture 和 README 说明。

保留：

- 单字模式的 group-of-one、`CandidateGroupWidget`、`GroupRecognitionWorker`、`GroupLookupWorker`。
- `RecognitionMode.MULTI`，用于模式选择和词语行为。
- `ResultPanel` 的逐字结果卡，供单字模式和逐字回退使用。

### 6. 错误处理

```text
Ink 不可用 / 抛错
  -> 候选面板 FAILED 占位
  -> 保留画布
  -> 不显示手动输入

Ink 返回零个整体候选
  -> 候选面板 READY
  -> 显示整体手动输入 + “无本地候选”
  -> 不伪造词语卡或单字卡

词语查询中 / 未收录 / 失败
  -> 词语卡保留当前识别文本
  -> “逐字查看”始终存在

词语命中
  -> 词语卡显示字库词形
  -> “逐字查看”始终存在
  -> 未收录/失败不阻塞逐字回退

逐字查询失败
  -> 对应单字卡显示错误
  -> 保留重试入口
  -> source PNG 使用整幅画布

切换整体候选 / 手动输入
  -> 取消或丢弃旧词语、旧单字、旧逐字结果
  -> 逐字回退清空并重新折叠
```

### 7. 单字模式保持不变

单字模式继续使用现有 group-of-one 路径：

- 一组最多 3 个单字候选。
- 自动首查。
- 单字结果卡、收藏、TSV 和重试不变。
- 不显示词语卡。

## Risks / Trade-offs

- **词语库覆盖不足** → “逐字查看”回退；文档明确这是回退而不是词语库替代。
- **整幅识别返回多个 result** → 按顺序拼接 top-1、记录日志并标记为歧义（confidence 0.6）；当前单行画布预期只有一个 result。
- **删除切分代码 diff 较大** → 在同一 change 中删除代码、测试和规格，避免两套路径并存。
- **文本候选模型波及 UI/服务** → 使用独立 `TextCandidate`，单字路径不改类型；通过适配层接入候选面板。
- **逐字回退没有逐字裁剪图** → 使用整幅画布作为 source PNG；结果卡不展示 source PNG，收藏 TSV 也不存储图片。
- **长整体候选挤压面板** → 纵向按钮、最多 3 个、超出面板内部滚动，并用 tooltip 提供完整文本。
- **不做单字修正** → 识别错误时只能换整体候选或手动输入整个词；这是简化 UI 的明确取舍。
- **单字模式回归** → 保留现有单字测试，并新增多字/回退测试。

## Testing

```text
- TextCandidate 规范化、去重、空文本
- recognize_text 保留多字、最多 3 个、顺序、空候选、多 result 拼接
- 多字整幅识别服务入口和 1 字/多字路由
- 整体候选纵向列表、手动输入、空候选、260px 上限
- 词语卡命中显示字库词形；查询中/未收录/失败保留识别文本
- 词语命中/未收录/失败时“逐字查看”可用
- 逐字展开/折叠、跳标点、去重、收藏、TSV、重试
- 切换整体候选丢弃旧词语/旧单字/旧逐字结果
- 模式切换清空整体候选和逐字回退
- 单字模式现有测试无回归
- 旧切分代码和测试已删除
```

## Migration Plan

1. 增加 `TextCandidate`、`recognize_text` 及单元测试。
2. 增加整体候选面板和多字识别 worker。
3. 接入词语主流程、1 字直查和失败/空候选状态。
4. 增加“逐字查看”回退、收藏和重试。
5. 删除旧切分代码、测试和 README 说明。
6. 跑全量测试、ruff、mypy、diff-check；构建 exe 并做启动 smoke。

回滚策略：revert 本 change。单字模式不依赖整体文本路径，回滚后仍可单独使用。

## Open Questions

无。多个 Windows Ink result 已按“顺序拼接 top-1”处理；如果后续发现多行输入需要独立结果，再另建 change。
