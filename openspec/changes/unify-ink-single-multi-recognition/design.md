# Design

## Context

当前单字通过 `WindowsInkRecognizer.recognize(strokes)` 获得本地候选；多字 `LookupService.lookup_multi(png)` 用 `segment_png` 切图后把每个字块交给 VLM 的 `lookup_image`。两套识别路径不同，多字无法复用单字的 Windows Ink、候选提示、字库事实/解释来源和 source PNG。

本次变更让多字按笔迹分组后复用同一个 `WindowsInkRecognizer`，自动采用每组首个候选，再把识别字交给现有 `lookup_confirmed`。

## Goals

- 单字/多字识别都优先使用 Windows Ink。
- 多字按横向空隙生成有序笔迹组和 source PNG。
- 多字自动采用首个候选；多候选 warning；通过“按字重查”修正。
- 多字结果沿用本地生词本/权威字库/模型解释和来源标签。
- Ink 不可用、分组失败、空候选或识别异常时回退 VLM 多字。
- 单字候选确认、合并、超时、TSV 保存不变。

## Non-Goals

- 不实现整行文本识别后按字符串拆字。
- 不增加多字逐字候选确认面板。
- 不改变 VLM 多字回退的图片切分/释义实现（只增加来源提示）。
- 不改单字候选流程、超时和权威字库规则。
- 不引入第三方手写识别 SDK。

## Decisions

### 1. 笔迹分组

新增 `Segment`/`StrokeSegment` 数据结构：

```python
@dataclass(frozen=True)
class StrokeSegment:
    strokes: tuple[Stroke, ...]
    png: bytes
```

新增 `segment_strokes(strokes, canvas_size, max_segments=12)`：

1. 用现有 `render_strokes` 规则渲染墨迹图（相同 scale/padding）。
2. 复用 `segment_png` 的列投影逻辑得到 x 范围。
3. 把每个 stroke 按与范围的最大横向重叠分配到字组；无重叠或无法归属的 stroke 抛 `StrokeSegmentationError`。
4. 按 x 顺序生成 `StrokeSegment`，并裁剪对应 source PNG。
5. `StrokeSegmentationError`（无范围/无法归属等）由多字流程捕获后整批回退 VLM；分组数超过 `max_segments` 则报告 `TooManySegmentsError`（提示段数过多），不回退 VLM。

不直接按整行字符串切字，因为 Windows Ink 的 `InkRecognitionResult` 只提供整行文本/边框，没有可靠每字边界。

### 2. 多字本地识别

`LookupService` 增加：

```python
def lookup_multi(
    self,
    png: bytes,
    strokes: Sequence[Stroke] | None = None,
    canvas_size: tuple[int, int] | None = None,
) -> list[LookupItem]
```

本地优先路径：

```text
strokes + canvas_size
  -> segment_strokes
  -> for each segment:
       candidates = local_recognizer.recognize(segment.strokes, max_candidates=3)
       if not candidates: raise MultiRecognitionFallback
       char = candidates[0].char
       warning = (multiple candidates ? ... : None)
       item = lookup_confirmed(char, source_png=segment.png)
       append item with warning
  -> return items in order
```

- 本地可用但没有 strokes/canvas_size：回退 VLM。
- 任一字组空候选、识别异常、分组不可靠：不返回部分本地结果，整体回退 VLM，避免混合来源误导。
- 多候选只 warning，不阻塞；采用首个，符合已确认的 UX。

### 3. VLM 回退

保留现有：

```text
png -> segment_png -> prepare_for_model -> VLM lookup_image per segment
```

回退结果：

- 不清空画布；
- 状态 warning 提示“多字本地识别不可用/失败，已改用模型识别”；
- 结果来源不作为本地识别；可将 VLM 多字结果标为 `model-unverified` 或保留既有无来源展示，由实现统一。

VLM 回退仍按原顺序返回；不做本地/VLM 混合。

### 4. Worker 与 UI

多字查询需要把笔迹和画布尺寸从 MainWindow 传到 service：

- `LookupWorker` 增加 `strokes`、`canvas_size` 参数；multi 分支调用 `lookup_multi(png, strokes, canvas_size)`。
- MainWindow multi 分支传入 `list(self.canvas.strokes)` 和 `(canvas.width(), canvas.height())`。
- 单字 `RecognitionWorker` 不变。

UI 保持“多字一次查询直接出结果”：

- 每字一张结果卡片；
- 多候选时状态栏显示首个候选警告；
- result card 的 `confirmed_char`/source_png 支持“按字重查”；
- 继续使用权威事实/解释分离卡片。

### 5. 失败语义

| 情况 | 行为 |
|---|---|
| 本地唯一候选 | 用该字查释义 |
| 本地多候选 | 采用首个，warning，可重查 |
| 某组空候选 | 整个多字回退 VLM |
| 分组失败（无重叠/无法归属等） | 整批回退 VLM |
| 分组数超过上限 | 报告 `TooManySegmentsError`，提示段数过多，不回退 VLM |
| Windows Ink 不可用 | 整个多字回退 VLM |
| VLM 回退也失败 | 保留笔迹，显示可读错误 |
| 单字 | 现有候选确认不变 |

## Risks / Trade-offs

- 横向分组可能把过近的字合并或把字内空白拆开；用失败回退避免硬用错误结果。
- 自动首候选没有用户确认，可能选错；warning + 按字重查降低风险。
- 多字逐字调用 `lookup_confirmed` 可能触发多个模型解释请求；字库命中时无需模型。
- 多字每字 Ink 少整行上下文，准确率可能不同于整行识别；先保持每字/源图语义，后续可评估整行混合。
- VLM 回退与本地结果不混合，避免来源和顺序混乱。
- 笔画按 x 重叠归属对跨字连笔不友好；这是回退边界。

## Migration Plan

1. 扩展渲染器：列范围抽取 + `segment_strokes`/source PNG + 测试。
2. 扩展 `LookupService.lookup_multi` 本地优先和回退。
3. 扩展 `LookupWorker`/MainWindow 传递 strokes/canvas size。
4. 增加多字 warning/来源/重查测试。
5. 文档、集成和打包 smoke。

## Open Questions

无阻塞问题。当前采用“按横向空隙分组 + 自动首候选”，不做整行文本对齐或逐字候选确认。
