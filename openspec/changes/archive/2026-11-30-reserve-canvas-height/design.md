# Design

## Context

候选面板在画布下方，会随内容扩展到约 300 px。画布没有固定高度，`QVBoxLayout` 会在面板展开时压缩画布。画布上的 strokes 坐标不会随画布缩小而缩放，因此文字被截断，后续多字切分还可能把笔画判为画布外。

## Goals / Non-Goals

**Goals:**

- 画布保持固定约 400 px 高度。
- 候选面板展开/收起不改变画布高度。
- 候选面板最大约 260 px，超出内容在面板内部滚动。
- 窗口最小高度约 760 px，默认 900 x 800。

**Non-Goals:**

- 不改变识别、切分、候选内容或结果区。
- 不实现滚动同步、画布缩放或笔迹归一化。
- 不改变候选面板始终可见/自动高度的行为，只调整上限。

## Decisions

### 1. 画布固定高度

`MainWindow` 创建画布后设置：

```python
self.canvas.setFixedHeight(400)
self.canvas.setSizePolicy(
    QSizePolicy.Policy.Expanding,
    QSizePolicy.Policy.Fixed,
)
```

这样候选面板扩展时，画布高度不变；宽度仍可随窗口扩展。

### 2. 窗口尺寸

```python
self.setMinimumHeight(760)
self.resize(900, 800)
```

- 400 画布 + 约 40 模式行 + 260 候选上限 + 布局边距，最小 760。
- 窗口更高时，左侧底部保留空白；画布保持 400。

### 3. 候选面板上限 260

`CandidatePanel.MAX_HEIGHT` 从 300 调整为 260，并同步其 `setMaximumHeight`/内容高度计算。候选内容超过 260 时走现有内部滚动。

候选面板仍保留：

- IDLE/RECOGNIZING/READY/FAILED 状态
- 只读词语/结果区域行为
- 自动高度，但上限 260

### 4. 布局顺序

左侧：

```text
Canvas (fixed 400)
模式行
CandidatePanel (auto, max 260)
stretch
```

底部 stretch 吸收窗口多余高度，避免候选面板被拉高。

## Risks / Trade-offs

- **大窗口下底部留白** → 固定画布的取舍；可接受。
- **窗口过小** → 最小高度 760 防止画布/候选被压坏。
- **候选内容多** → 面板 260 内部滚动；不会再挤占画布。
- **旧笔迹** → 画布不再缩小，已有笔迹坐标仍可见/可提交。

## Migration Plan

1. 设置画布固定高度和窗口最小/默认尺寸。
2. 调整候选面板最大高度到 260。
3. 左侧布局加底部 stretch。
4. 更新尺寸/布局测试。
5. 回滚：恢复 `canvas` 可伸缩和候选面板 300。

## Open Questions

无。
