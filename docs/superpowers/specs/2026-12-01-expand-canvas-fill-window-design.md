# Expand Canvas to Fill Window Design

**Date:** 2026-12-01

**Status:** Approved for planning

**Supersedes:** `2026-11-30-reserve-canvas-height-design.md`（固定 400 px 与底部留白的取舍）

**OpenSpec change:** `openspec/changes/expand-canvas-fill-window/`

## Context

左侧布局目前是“固定 400 px 画布 + 底部 stretch”。窗口高于内容时，多出的高度全部变成画布下方的空白，既不能书写也不承载信息。`2026-11-30-reserve-canvas-height` 当时故意接受这块留白，理由是：画布缩小会裁掉笔迹，而旧的多字切分依赖完整画布。

这个理由已经消失：多字切分和视觉模型链路在 `unify-handwriting-modes` 中删除，Windows Ink 识别直接使用笔迹序列，不再依赖渲染图片。因此可以改为画布吸收剩余高度，并只在渲染边界保证 PNG 完整。

现状要点：

```text
main_window.py:
  canvas.setFixedHeight(400)
  canvas policy = (Expanding, Fixed)
  left_layout.addStretch(1)

canvas.py:
  render_png() -> render_strokes(strokes, (width, height))
```

`render_strokes` 已有 `scale=2.0`、`padding=24`；窗口缩小后，超出当前控件范围的笔迹会在 PNG 中被裁掉。

## Goals

- 删除画布下方的无意义空白；窗口增高时画布获得全部多余高度。
- 画布最小高度约 400 px；候选面板展开可占用画布高度，但不低于下限。
- 窗口缩小后提交查询，PNG 仍包含全部笔迹。
- 识别输入保持不变：仍提交完整笔迹序列。

## Non-Goals

- 不加滚动、平移、缩放或缩放手势。
- 不在窗口尺寸变化时重绘或缩放已有笔迹坐标。
- 不改变候选面板、结果面板、词语卡或识别 API。
- 不改变主窗口最小高度 760 px 和默认尺寸 900 x 800。
- 不恢复旧的多字切分或图片识别链路。

## Architecture

```text
MainWindow
  left (QVBoxLayout)
    Canvas          min 400, vertical Expanding
    button row
    CandidatePanel  auto height, MIN 80, MAX 260, internal scroll
  right
    tabs (unchanged)

window: minimumHeight 760, default 900x800
```

```text
Canvas.render_png()
  empty -> b""
  bbox  = floor(min_x), floor(min_y), ceil(max_x), ceil(max_y)
  size  = max(1, width), max(1, height)
  render_strokes(strokes, size, origin=(left, top))
        -> output round(size * scale) + 2 * padding
```

## Decisions

### 1. 画布使用“最小高度 + Expanding”，删除底部 stretch

- `setFixedHeight(400)` → `setMinimumHeight(400)`，垂直策略 `Fixed` → `Expanding`。
- 删除 `left_layout.addStretch(1)`，画布成为左侧唯一吸收剩余高度的控件。
- 按钮行和候选面板因此固定到窗口底部，画布在上方扩大。这是“画布吸收剩余空间”的必然结果，已确认接受。
- 备选方案：
  - 保持固定 400、压缩窗口：右侧结果区变矮，窗口拉高后空白仍会出现。
  - 画布放入 `QScrollArea`：最接近 InkCanvas + ScrollViewer 的标准做法，但对一次性查询面板交互过重。

### 2. PNG 按笔迹包围盒渲染

- `Canvas.render_png()` 计算全部笔迹点的包围盒，向下取整、向上取整，零宽高取 1。
- `render_strokes` 增加 `origin: tuple[float, float] = (0.0, 0.0)`，绘制前对每个点减去 origin；默认值保证现有调用和测试不变。
- 保留 `scale=2.0`、`padding=24`。padding 在输出像素上，足以覆盖最大约 8 px 的笔画宽度。
- 识别仍使用笔迹序列，包围盒只影响 PNG。当前 PNG 的两个用途是空画布判断和 `LookupItem.source_png` 透传；后者暂无下游消费者。
- 备选方案：
  - 先渲染整幅、再按像素 bbox 裁剪：对笔画宽度天然安全，但多一次整幅渲染、扫描和编码，并重新引入像素/笔迹两套坐标。旧设计需要像素 bbox 是为了和切分共享阈值，切分已删除，理由不再成立。
  - 不裁剪：改动最小，但缩窗后 `source_png` 仍缺笔迹，与“完整快照”的目标不符。

### 3. 不设最小输出尺寸

- 极小笔迹会生成很小的 PNG；识别不使用 PNG，因此不设下限。
- 若将来 PNG 成为识别输入或需要展示，再单独评估最小尺寸。

### 4. 显示裁剪可接受

- 缩窗后画布外的旧笔迹不可见，但 `strokes` 完整保留，查询和 PNG 都不受影响。
- 重新拉高窗口即可看到旧笔迹；不增加滚动或自动缩放。

## Testing

- 渲染器：默认 `origin` 行为不变；偏移后墨迹相对位置一致；单点可渲染。
- 画布：空画布返回 `b""`；PNG 可解码；缩窗后输出尺寸等于包围盒 × 2 + padding，且包围盒内笔迹未被裁掉。
- 主窗口：画布最小 400；窗口增高时画布增高；缩窗后不低于 400；候选面板展开压缩画布但不低于 400；左侧布局末尾没有 stretch。
- 断言使用相对关系（增高、不低于 400），不写死依赖 DPI 的像素值。
- 全量 `pytest`、`ruff`、`mypy`、`git diff --check`；重建 exe 并做 startup smoke。

## Risks / Trade-offs

- **显示裁剪**：缩窗或候选面板展开后，画布下方的旧笔迹不可见 → 已接受；数据与查询完整，重新拉高窗口即可查看。
- **极端拖拽产生超大 PNG**：鼠标/笔拖出画布很远时，包围盒可能非常大，渲染会占用较多内存和时间；识别仍使用笔迹，不受影响。后续可加尺寸上限。
- **`source_png` 尺寸随笔迹变化** → 当前无下游消费者；保留 padding，并在测试中固定包围盒语义。
- **候选面板展开压缩画布** → 与旧规格“高度不变”相反；新 delta 改为“可让出高度但不低于 400”，由测试锁定。
- **高 DPI / 多屏切换触发 resize** → 笔迹坐标不变，仅显示可能裁剪。
- **自动化测试只能验证布局与渲染** → 真实数位板书写需手动验证后再归档。

## Migration Plan

- 无数据迁移。
- 回滚：恢复固定高度、stretch 和 `render_strokes` 调用。
- 发布前运行全量测试、ruff、mypy，并做启动 smoke。

## Open Questions

无。包围盒最小输出尺寸已明确不做，待未来出现 PNG 消费方时再评估。
