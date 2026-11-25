# 单字/多字统一 Windows Ink 识别设计

日期：2026-11-25
状态：已确认
相关文档：`openspec/changes/unify-ink-single-multi-recognition/`

## Intent

当前单字识别走 Windows Ink，多字却走“渲染 PNG → 按列切图 → 逐块 VLM”。同一支笔有两套识别主路径，多字依赖模型、速度不稳定，也没有沿用单字的候选、字库事实/解释分离和来源能力。

本次变更让多字按笔迹分组后复用同一个 `WindowsInkRecognizer`；每组自动采用首个候选，然后走现有 `lookup_confirmed`。任一字组失败时，整批多字回退 VLM，保持来源一致。

## Goals

- 单字/多字识别都优先使用 Windows Ink。
- 多字按横向墨迹空隙分组，保留每字原始 strokes 和 source PNG。
- 每组自动采用首个候选；多候选时 warning；通过“按字重查”修正。
- 多字结果沿用本地生词本/权威字库/模型解释和事实/解释卡片。
- Ink 不可用、分组不可靠、任一字组空候选或识别异常时，整批回退 VLM。
- 单字候选确认、合并、超时和 TSV 保存不变。

## Non-Goals

- 不做整行文本识别后按字符串拆字。
- 不新增多字逐字候选确认面板。
- 不混合部分本地结果与部分模型结果。
- 不改变单字候选流程、权威字库规则、模型超时和 TSV 列。
- 不引入第三方手写识别 SDK。

## Anti-Goals

- 多字结果仍把 VLM 当主识别器。
- 一个字组失败后，保留其他本地结果再混入模型结果。
- 用不可靠的横向分组硬切，导致字/位置错乱。
- 把自动首候选失败静默当成确定结果。

## Constraints

- Windows 10/11，Windows Ink 中文识别包可用时优先本地；不可用时 VLM 回退。
- 单字和多字必须复用同一个 `WindowsInkRecognizer`。
- 多字结果仍为有序结果卡片，支持 source PNG 和按字重查。
- 不新增运行时依赖。
- 失败回退不得清空画布或伪造本地来源。
- 多字不要求用户逐字确认候选。

## Approaches

1. **复用图片列切分 + strokes 映射（选用）**：用 `render_strokes` 的同一套 scale/padding 渲染墨迹图，复用 `segment_png` 的列投影得到 x 范围，再把 strokes 按最大横向重叠分到字组。能复用已验证的切分并保留 source PNG；需要处理图片坐标映射。
2. **纯 strokes 投影切分**：按 stroke 的 x min/max 直接算空隙。坐标简单，但行为会偏离现有图片切分，字内横向空隙更容易误拆，source PNG 仍要另渲染。
3. **整行 Ink + 字符串拆字**：所有 strokes 交给 Ink 识别整行，再按字符切文本。简单，但 Windows Ink 没有可靠的每字边界，难以保留 source PNG 和逐字重查。

选择 1。它和现有渲染/切图流程一致，保留每字源图，失败时也能回到现有 VLM 路径。

## Design

### 1. 笔迹分组

新增：

```python
@dataclass(frozen=True)
class StrokeSegment:
    strokes: tuple[Stroke, ...]
    png: bytes

def segment_strokes(
    strokes: Sequence[Stroke],
    canvas_size: tuple[int, int],
    *,
    max_segments: int = 12,
) -> StrokeSegmentationResult:
    ...
```

流程：

1. 用与 `Canvas.render_png()` 相同的 `render_strokes(strokes, canvas_size)` 生成墨迹图。
2. 从列投影得到字符 x 范围（复用 `segment_png` 的内部列范围逻辑）。
3. 将每个 stroke 映射到图片坐标：`image_x = canvas_x * scale + padding`；按与范围的横向重叠最大者归属。
4. 无重叠或无法归属时抛 `StrokeSegmentationError`；按原 stroke 顺序加入组。
5. 每组用图片范围裁剪 source PNG；组顺序按 x。
6. 没有范围或无法归属时抛 `StrokeSegmentationError`，由多字流程整批回退 VLM；组数超过 `max_segments` 时报告 `TooManySegmentsError`，提示段数过多而不回退 VLM。

### 2. 多字服务编排

`LookupService.lookup_multi` 增加：

```python
def lookup_multi(
    self,
    png: bytes,
    strokes: Sequence[Stroke] | None = None,
    canvas_size: tuple[int, int] | None = None,
) -> list[LookupItem]:
    ...
```

本地路径：

```text
if local_recognizer and strokes and canvas_size:
    segments = segment_strokes(...)
    for segment in segments:
        candidates = local_recognizer.recognize(segment.strokes, max_candidates=3)
        if not candidates:
            fallback whole multi to VLM
        char = candidates[0].char
        warning = multiple ? "本地有多个候选，已采用第一个，可按字重查" : None
        item = lookup_confirmed(char, source_png=segment.png)
        attach warning
    return items in order
else:
    fallback VLM
```

- 本地唯一/多候选都继续。
- 任一字组空候选/异常/分组不可靠：放弃全部本地结果，整批回退 VLM。
- 多候选只 warning，不阻塞。
- 每个结果保留 `confirmed_char`、`source_png`，因此结果卡片和按字重查可用。

### 3. VLM 回退

保留现有：

```text
png -> segment_png -> prepare_for_model -> VLM lookup_image per segment
```

回退时：

- 设置状态 warning：“多字本地识别不可用/失败，已改用模型识别”；
- 回退结果不标为本地识别；来源可标为 `model-unverified`（与现有模型释义语义一致）；
- 按原顺序返回；
- 不混合本地成功结果和模型结果。

### 4. Worker/MainWindow

`LookupWorker` 增加 `strokes` 和 `canvas_size`：

- multi 分支调用 `service.lookup_multi(png, strokes, canvas_size)`。
- MainWindow 多字查询传入 `list(self.canvas.strokes)` 和 `(canvas.width(), canvas.height())`。
- 单字 `RecognitionWorker` 不变。

### 5. UI

- 多字仍“一次查询直接出结果”，不弹候选确认。
- 每字一张结果卡片，按横向位置从左到右。
- 多候选时状态栏显示 warning。
- 结果卡片使用 `lookup_confirmed` 的事实/解释分区、来源标签和修正字重查。
- VLM 回退结果明确显示模型来源/回退提示，不冒充本地识别。

## Risks / Trade-offs

- **横向分组错误**：字太近/字内空隙大可能分错；用不可靠时整批回退 VLM。
- **自动首候选错误**：没有逐字确认；用 warning 和按字重查降低成本。
- **整批回退**：一个字失败会放弃所有本地结果；这是已确认的一致性取舍。
- **多模型解释请求**：本地字库未命中时每字可能请求模型解释；字库命中时无需模型。
- **每字 Ink 缺少整行上下文**：准确率可能与整行识别不同；当前优先保证逐字 source/重查。
- **坐标映射**：`render_strokes` 的 scale/padding 必须与图片分段一致；用共享常量/函数测试锁定。
- **VLM 回退来源**：需要与现有 `model-unverified`/结果卡片语义对齐。

## Migration Plan

1. 扩展 `image_renderer`：共享列范围逻辑、`segment_strokes`、source PNG 测试。
2. 扩展 `LookupService.lookup_multi`：本地优先、整批回退。
3. 扩展 `LookupWorker`/MainWindow 传 strokes/canvas_size。
4. 增加多字 UI/warning/按字重查/回退测试。
5. README、集成和打包 smoke。

## Open Questions

无阻塞问题。当前固定为“横向笔迹分组 + 自动首候选 + 任一字失败整批 VLM 回退”。
