# Design

## Context

`segment_png` 和 `segment_strokes` 当前都直接对完整画布渲染图做列投影：

```text
full canvas image
  -> column ink
  -> min_gap  = 2% * full image width
  -> min_width = 2% * full image width
  -> ranges -> segments
```

宽画布、左右大留白或小字会让阈值相对整张画布过大，导致字组合并、窄字块被过滤。VLM 回退和本地多字笔迹分组都会受影响。

## Goals / Non-Goals

**Goals:**

- 切分前先计算整体墨迹 bbox，并加固定 padding。
- 在该内容区域内做列投影和切分。
- `min_gap`/`min_width` 相对内容区域宽度，而不是完整画布。
- source PNG 从内容区域裁剪，保持字组顺序和边界。
- VLM 回退的分段也使用同一内容裁剪逻辑。
- 单字、Ink 识别、服务和 TSV 不变。

**Non-Goals:**

- 不改变 Windows Ink 识别算法或候选。
- 不改变 `prepare_for_model` 的 1024/256 归一化规则。
- 不对单字图片做额外裁剪（单字现有路径不变）。
- 不引入新的图像库或外部依赖。

## Decisions

### 1. 统一内容 bbox 裁剪

在 `image_renderer` 增加共享 helper：

```python
CONTENT_PADDING = 16

def _content_bbox(image: Image.Image, padding: int = CONTENT_PADDING) -> tuple[int,int,int,int] | None:
    ...
```

- 将图片转灰度/阈值找墨迹像素。
- 没有任何墨迹返回 `None`。
- bbox 四边加 padding，并夹到图片边界。
- 返回 `(left, top, right, bottom)`。

`segment_png`：

```text
png -> image -> content bbox? -> crop -> _column_ranges(cropped)
  -> ranges relative to cropped image
  -> source segments cropped from content image
```

无墨迹时保持现有空分段行为。

`segment_strokes`：

1. `render_strokes(strokes, size)` 得到完整渲染图。
2. 计算内容 bbox 并裁剪。
3. 将 stroke 的 x 映射到内容图坐标：`x*scale+padding - content_left`。
4. 在内容图上 `_column_ranges`，阈值相对内容宽度。
5. 按最大横向重叠分配 stroke；无重叠报 `StrokeSegmentationError`。
6. 每组 source PNG 在内容图上裁剪。

### 2. 阈值语义

`_column_ranges` 继续接受 `min_gap_ratio`/`min_width_ratio`，但传入的图片是内容裁剪图。这样：

```text
content width = ink bbox width + 2 * CONTENT_PADDING
min_gap = ratio * content width
min_width = ratio * content width
```

不再随完整画布宽度增长。默认 ratio 保持不变。

### 3. VLM 回退

`segment_png` 也先内容裁剪，因此 VLM 多字回退的字块来自内容区域；每个字块后续仍由 `prepare_for_model` 做自身墨迹 bbox + 32 padding + 缩放。

### 4. 空/异常语义

- 空墨迹：返回空 `SegmentationResult`/`StrokeSegmentationResult`，保持调用方现有空结果/错误。
- 内容 bbox 无法计算：按空墨迹处理。
- 裁剪后无有效列范围：沿用现有空结果或 `StrokeSegmentationError` 规则。
- 不返回错位/空白字组。

## Risks / Trade-offs

- **padding 选择**：过小可能裁到边缘，过大可能包含邻近空白；采用固定 16px，并由单字/多字测试锁定。
- **坐标映射变化**：`segment_strokes` 必须减去 content_left，否则 strokes 与 source PNG 错位；用 PNG↔strokes 回归测试锁定。
- **VLM 回退图片变化**：内容裁剪后 `segment_png` 输出的源图尺寸可能变化，但 `prepare_for_model` 仍负责最终归一化。
- **窄字块**：内容宽度降低后 min_width 也降低，窄字更容易保留；仍可能被极端细笔画过滤，属于现有回退边界。
- **性能**：额外一次 bbox 扫描，成本很小。

## Migration Plan

1. 增加内容 bbox helper 与 `segment_png` 内容裁剪。
2. 修改 `segment_strokes` 坐标映射、阈值和 source PNG。
3. 增加宽画布小字、边界 padding、空墨迹、VLM 分段测试。
4. 运行现有多字/单字测试、完整门禁和打包 smoke。

## Open Questions

无阻塞问题。固定使用 `CONTENT_PADDING=16`；若实际数据表明需要更大边距，后续单独调整。
