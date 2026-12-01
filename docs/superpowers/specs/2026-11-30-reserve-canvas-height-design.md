# Reserve Canvas Height Design

**Date:** 2026-11-30

**Status:** Approved for planning

**Superseded by:** `2026-12-01-expand-canvas-fill-window-design.md`

## Context

候选面板位于画布下方，会随内容扩展到约 300 px。画布没有固定高度，左侧 `QVBoxLayout` 会在候选面板展开时压缩画布。

画布上的 `strokes` 坐标不会随画布缩放。画布变矮后，已有笔迹被截断；下一次查询还可能因为笔画坐标超出新画布范围而触发多字切分失败。

OpenSpec change: `openspec/changes/reserve-canvas-height/`.

## Goals

- 画布固定约 400 px 高度。
- 候选面板展开/收起不改变画布高度。
- 候选面板最大约 260 px，超出内容在面板内部滚动。
- 主窗口最小高度约 760 px，默认 900 x 800。
- 保持候选面板状态、识别、查询、收藏和 TSV 行为不变。

## Non-Goals

- 不缩放/裁剪已有笔迹。
- 不实现画布滚动或 sticky 候选面板。
- 不改变候选内容和结果区布局。
- 不改识别算法或数据。

## Architecture

```text
MainWindow
  left:
    Canvas (fixed height 400)
    mode row
    CandidatePanel (auto height, max 260)
    stretch

  right:
    ResultPanel (unchanged)
```

## Decisions

### 1. 画布固定高度

`Canvas` 设置：

```python
self.canvas.setFixedHeight(400)
self.canvas.setSizePolicy(
    QSizePolicy.Policy.Expanding,
    QSizePolicy.Policy.Fixed,
)
```

- 高度固定，宽度随左侧列扩展。
- 候选面板展开不会触发画布 resize。
- 已有笔迹坐标始终留在可见画布范围内。

### 2. 窗口尺寸

```python
self.setMinimumHeight(760)
self.resize(900, 800)
```

- 400 画布 + 模式行 + 260 候选上限 + 布局边距，最小 760。
- 默认窗口略高，保证候选面板和画布同时可见。

### 3. 候选面板上限 260

`CandidatePanel.MAX_HEIGHT` 从 300 调整为 260，并同步：

- `setMaximumHeight(260)`
- 内容可用高度计算
- 现有内部滚动行为

候选面板仍保持 IDLE/RECOGNIZING/READY/FAILED 状态和自动高度，只是上限变为 260。

### 4. 左侧底部 stretch

左侧布局：

```python
left_layout.addWidget(self.canvas)       # fixed 400
left_layout.addLayout(mode_row)
left_layout.addWidget(self.candidate_panel)
left_layout.addStretch(1)
```

多余垂直空间由 stretch 吸收，不拉伸画布或候选面板。

### 5. 保持行为

- 候选面板仍始终可见。
- 词语卡/逐字结果区仍使用单一滚动区域。
- 识别、查询、收藏、TSV 不变。
- 窗口宽度变化只影响宽度，不影响固定画布高度。

## Risks / Trade-offs

- **大窗口底部留白** → 固定画布的取舍，接受。
- **小窗口空间不足** → 最小高度 760 防止破坏布局。
- **固定 400 px 在小屏上过大** → 需要后续按 DPI/窗口调整；本变更先固定。
- **候选面板 260 内容更早滚动** → 用户需要滚动候选，但画布稳定。
- **旧笔迹仍可能被用户写出画布** → 画布本身不会因布局变化再缩小。

## Testing

```text
- 启动后 canvas height == 400
- 候选面板 READY/多组时 canvas height 仍为 400
- 窗口 resize 后 canvas height 仍为 400
- 主窗口 minimumHeight == 760，默认高 800
- 候选面板最大高度 260，多组时内部滚动
- 左侧 stretch 存在，候选面板不被拉伸
- 单字/多字/词语/结果区现有测试无回归
```

## Migration Plan

1. 设置画布固定高度和窗口尺寸。
2. 调整候选面板 MAX_HEIGHT=260。
3. 左侧布局加 stretch。
4. 更新尺寸/布局测试。
5. 回滚：恢复画布可伸缩和候选面板 300。

## Open Questions

无。
