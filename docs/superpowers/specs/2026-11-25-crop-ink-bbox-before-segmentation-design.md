# 多字切分前整体墨迹裁剪设计

日期：2026-11-25
状态：已确认
相关文档：`openspec/changes/crop-ink-bbox-before-segmentation/`

## Intent

当前 `segment_png` 和 `segment_strokes` 都在完整画布渲染图上做列投影：

```text
完整画布
  -> 列墨迹
  -> min_gap   = 2% * 完整图片宽度
  -> min_width = 2% * 完整图片宽度
  -> 字组
```

当画布很宽、左右空白很多或字写得很小时，阈值会相对整张画布过大，导致字组被合并、窄字块被过滤。多字本地切分和 VLM 回退都受影响。

本次变更先计算整体墨迹 bounding box，并在内容区域内做列切分，使阈值相对实际书写内容。

## Goals

- 切分前计算整体墨迹 bbox，并加固定 padding。
- 在内容区域裁剪图上做列投影和字组切分。
- `min_gap`/`min_width` 相对内容区域宽度，而不是完整画布。
- `segment_strokes` 的 stroke/source PNG 坐标保持一致。
- VLM 回退的 `segment_png` 也使用内容区域切分。
- 单字、Ink 识别、服务和 TSV 保存不变。

## Non-Goals

- 不改 Windows Ink 识别器或候选逻辑。
- 不改 `prepare_for_model` 的 1024/256 归一化规则。
- 不对单字路径增加额外裁剪。
- 不引入新的图像库或运行时依赖。
- 不做基于文字语义的智能切分；仍使用列投影。

## Anti-Goals

- 用完整画布宽度作为切分阈值。
- 内容 bbox 裁剪后让 stroke 与 source PNG 失去坐标对应。
- 把空墨迹裁剪成空白字组。
- 因裁剪改变单字/VLM 释义来源或 TSV。

## Constraints

- Windows 10/11，PySide6，Python 3.10。
- `CONTENT_PADDING = 16`（固定）。
- 渲染仍使用现有 `DEFAULT_SCALE=2.0`、`DEFAULT_PADDING=24`。
- 每个字组 source PNG 从内容区域裁剪，顺序不变。
- 空墨迹/无法归组保持现有空结果或 `StrokeSegmentationError`。

## Approaches

1. **统一渲染图像素 bbox（选用）**：本地和 VLM 都从完整渲染图/PNG 扫描墨迹像素得到 bbox，再裁剪内容区域。
2. **strokes 坐标 bbox 单独计算**：本地直接用 strokes 的 min/max，PNG 回退另算。少一次本地像素扫描，但两套坐标/阈值逻辑容易漂移。
3. **固定中心裁剪**：不根据墨迹，只取固定区域。实现简单，但不解决内容位置问题。

选择 1。它让本地多字和 VLM 回退共享同一 bbox 规则，source PNG 与 strokes 的坐标映射最容易验证。

## Design

### 1. 内容 bbox helper

在 `image_renderer` 增加：

```python
CONTENT_PADDING = 16

def _content_bbox(
    image: Image.Image,
    padding: int = CONTENT_PADDING,
) -> tuple[int, int, int, int] | None:
    ...
```

- 转灰度，阈值 `< 200` 找墨迹像素。
- 没有墨迹返回 `None`。
- 四边加 padding，并夹到图片边界。
- 返回 `(left, top, right, bottom)`。

### 2. `segment_png`

```text
PNG -> Image
  -> content_bbox?
      none -> SegmentationResult([], excessive=False)
      bbox -> crop
  -> _column_ranges(cropped)
  -> _crop_segment(cropped, start, end)
```

- `min_gap`/`min_width` 用 cropped 图片宽度。
- 源图从 cropped 内容区域生成，顺序不变。
- `prepare_for_model` 后续仍会按每个字块自身墨迹 bbox 裁剪/缩放。

### 3. `segment_strokes`

```text
strokes + canvas size
  -> render_strokes 完整渲染图
  -> content_bbox?
      none + empty strokes -> empty result
      none + nonempty -> StrokeSegmentationError
  -> crop 内容图
  -> _column_ranges(cropped)
  -> stroke x 映射:
       image_x = x * scale + padding - content_left
  -> 按与范围的横向重叠 (含 stroke 半宽) 分配
  -> 每组从 cropped 内容图裁剪 source PNG
```

- 内容 bbox 的 `content_left` 必须从 stroke 的 x 映射中减去。
- stroke 半宽仍参与范围重叠判断。
- 无法归组/范围没有 stroke 时抛 `StrokeSegmentationError`。
- 字组顺序、字内 stroke 顺序保持。

### 4. 空/异常语义

| 情况 | 行为 |
|---|---|
| PNG 无墨迹 | 空 `SegmentationResult` |
| strokes 为空 | 空 `StrokeSegmentationResult` |
| strokes 非空但无内容 bbox | `StrokeSegmentationError` |
| 内容裁剪后无列范围 | 现有空结果/错误规则 |
| 无法归属 stroke | `StrokeSegmentationError` |
| 单字 | 不走这些切分函数，不变 |

### 5. 测试

- `_content_bbox`: 多块墨迹联合框、padding、边缘夹取、空图 None。
- `segment_png`: 宽画布居中写字时阈值按内容宽度；字块顺序/source PNG；空墨迹不变。
- `segment_strokes`: content_left 映射；stroke/source PNG 不串字；宽画布小字；无归组错误。
- 服务：宽画布/小字多字本地路径仍产生正确字组；VLM 回退分段来自内容区域。
- 单字/Ink/TSV 回归。
- 打包 smoke：宽画布小字多字切分。

## Risks / Trade-offs

- **padding 过小**：可能裁到边缘；固定 16px，由边界测试锁定。
- **padding 过大**：在内容区域引入额外空白，但阈值只按内容宽度，影响有限。
- **坐标映射错误**：`content_left` 未减会导致 stroke 和 PNG 错位；用 PNG↔strokes 回归测试锁定。
- **VLM 源图尺寸变化**：`prepare_for_model` 仍负责最终缩放，因此下游视觉输入尺寸不变。
- **窄字/细笔画**：内容宽度降低后 min_width 变小，保留概率提高；极端细笔画仍可能回退。
- **性能**：多一次墨迹像素扫描，相对识别开销可忽略。

## Migration Plan

1. 增加内容 bbox helper 和 `segment_png` 内容裁剪。
2. 修改 `segment_strokes` 坐标映射/阈值/source PNG。
3. 增加宽画布小字、边界 padding、空墨迹、VLM 回退测试。
4. 更新 README/设计说明。
5. 完整门禁和打包 smoke。

## Open Questions

无阻塞问题。固定 `CONTENT_PADDING=16`；若真实数据需要更大边距，另开调整。
