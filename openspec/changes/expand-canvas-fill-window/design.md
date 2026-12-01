# Design

## Context

- 左侧布局当前为 `canvas.setFixedHeight(400)` + `QVBoxLayout.addStretch(1)`，多余高度全部落到 stretch。
- `Canvas.render_png()` 调用 `render_strokes(strokes, (width, height))`，输出尺寸跟着控件走；窗口缩小后，超出当前控件范围的笔迹在 PNG 中被裁掉。
- Windows Ink 的文本识别输入是笔迹序列（`_query_strokes`），不是 PNG。PNG 目前只用于空画布判断和 `LookupItem.source_png` 透传，后者尚无下游消费者。
- 现有 `handwriting-input` 规格要求画布固定 400 px，且候选面板展开时画布高度不变；这与“画布填满”直接冲突，已在本 change 的 delta 中改写。

## Goals / Non-Goals

**Goals:**

- 删除画布下方的无意义空白，窗口增高时画布获得全部多余高度。
- 保持画布最小高度约 400 px；候选面板展开可占用画布高度但不突破下限。
- 窗口缩小后提交查询，PNG 仍包含全部笔迹。
- 保持识别输入不变：仍提交完整笔迹序列。

**Non-Goals:**

- 不加滚动、平移、缩放或缩放手势。
- 不在窗口尺寸变化时重绘/缩放已有笔迹坐标。
- 不改变候选面板、结果面板、词语卡或识别 API。
- 不改变主窗口最小高度 760 px。

## Decisions

### 1. 画布使用“最小高度 + Expanding”，删除底部 stretch

- `setFixedHeight(400)` → `setMinimumHeight(400)`；垂直策略 `Fixed` → `Expanding`。
- 删除 `left_layout.addStretch(1)`，让画布成为左侧唯一吸收剩余高度的控件。
- 候选面板保持内容高度（`MIN_HEIGHT=80`、`MAX_HEIGHT=260`，超出内部滚动），窗口固定时它展开会压缩画布，但画布不低于 400。
- 备选方案：
  - 保持固定 400、压缩窗口高度：右侧结果区变矮，且窗口拉高后空白重现。
  - 画布放进 `QScrollArea`：最接近 InkCanvas + ScrollViewer 的标准做法，但对一次性查询面板来说交互过重。
  - 把空白塞给候选面板：视觉上仍是一块空框，不解决问题。

### 2. PNG 按笔迹包围盒渲染

- `Canvas.render_png()` 先计算全部笔迹点的包围盒，再把原点平移到包围盒左上角后渲染。
- `render_strokes` 增加可选 `origin: tuple[float, float] = (0.0, 0.0)` 参数，渲染时对每个点减去 origin；不传时行为与现在完全一致，现有调用和测试不受影响。选择扩展现有函数而不是新增并行函数，避免两套渲染路径。
- 输出尺寸 = `ceil(bbox_size * scale) + 2 * padding`，保留现有 `scale=2.0`、`padding=24`，避免笔画宽度被裁。
- 边界处理：
  - 无笔迹：仍返回 `b""`。
  - 单点或零宽/零高包围盒：宽高取 `max(1, ...)`，再走同一渲染路径。
  - 包围盒坐标向下取整、向上取整，避免半像素裁切。
- 不设最小输出尺寸：识别不依赖 PNG；若将来 PNG 成为识别输入，再单独评估。

### 3. 保持 `render_png()` 的契约

- 仍返回 `bytes`，空画布返回 `b""`；`_on_query` 的空画布判断和 `_query_png` 的保存逻辑不变。
- 查询时仍同时保存 `_query_strokes` 与 `_query_png`；窗口在查询过程中继续变化不会影响已提交的数据。

### 4. 测试策略

- 布局：窗口增高时画布增高；窗口缩到最小时画布不低于 400；候选面板展开时画布被压缩但不低于 400；左侧底部不再有空 stretch。
- 渲染：缩小窗口后 `render_png()` 仍包含原包围盒内的全部笔迹；单点、空画布、偏移渲染各有覆盖。
- 识别：验证提交给识别的仍是完整 `_query_strokes`，不因 PNG 裁剪变化。

## Risks / Trade-offs

- **显示裁剪**：缩窗后画布下方的旧笔迹不可见 → 已接受；数据与查询完整，用户可重新拉高窗口查看。README 说明这一点。
- **PNG 尺寸随笔迹变化**：`source_png` 的图片尺寸不再固定 → 当前无下游消费者；保留 padding 并在测试中固定预期，未来接入时按包围盒语义处理。
- **极小笔迹生成很小的 PNG**：单字约 40 px 时输出约 128 px → 识别用笔迹序列，不受影响；测试覆盖单点与极小包围盒。
- **候选面板展开压缩画布**：与旧规格“画布高度不变”相反 → 已在新 delta 中改为“可让出高度但不低于 400”，并用测试锁定。
- **高 DPI/多屏切换触发 resize**：笔迹坐标不变，包围盒渲染仍完整；仅显示可能裁剪。

## Migration Plan

- 无数据迁移。回滚时恢复固定高度与 stretch，并还原 `render_strokes` 调用即可。
- 发布前运行全量测试、ruff、mypy，并做启动 smoke；真实手写交互需在数位板环境另行验证。
