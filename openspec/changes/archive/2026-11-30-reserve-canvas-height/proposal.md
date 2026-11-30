# Proposal

## Why

候选面板展开后会把画布压矮。画布上的旧笔迹坐标不会随画布缩放，文字会被截断，后续多字切分还可能因为笔画落到新画布外而失败。

## What Changes

- 画布固定高度 400 px，不随候选面板展开/收起改变。
- 主窗口最小高度 760 px，默认窗口改为 900 x 800。
- 候选面板最大高度从约 300 px 调整为 260 px，超过时在面板内部滚动。
- 候选面板仍始终可见、自动高度；只是不能挤占画布。
- 不改变识别、切分、候选、词语、收藏或 TSV 行为。

## Capabilities

### New Capabilities

无。

### Modified Capabilities

- `handwriting-input`: 增加画布固定书写高度和窗口最小尺寸要求，避免候选面板展开导致画布缩小/笔迹截断。
- `character-lookup`: 候选面板高度上限调整为约 260 px，内容超出时内部滚动。

## Impact

- `src/mobian/ui/main_window.py`：画布固定高度、窗口默认/最小尺寸、布局。
- `src/mobian/ui/candidate_panel.py`：最大高度 260。
- `tests/ui/test_candidate_panel.py`、`tests/ui/test_main_window.py`：尺寸和布局回归。
- 不涉及识别、查询、数据、收藏或 TSV。
