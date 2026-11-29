# Proposal

## Why

多字结果区目前有两个滚动区域：词语卡独立在结果滚动区上方，词语释义内部还有一个滚动条。用户在词语卡和逐字卡之间滚动时操作分裂，视觉上也不像同一份结果列表。

## What Changes

- 把词语卡移入逐字结果卡所在的同一个 `QScrollArea`，词语卡位于逐字卡上方。
- 移除词语卡释义视图的内部滚动条和高度上限；长释义由外层结果区滚动承载。
- 词语卡与逐字卡共享一个滚动条，词语卡随内容一起滚动，不再固定悬浮。
- 词卡隐藏时，逐字卡仍从顶部开始；group index 绑定不变。
- 不改变词语查询、逐字查询、收藏或 TSV。

## Capabilities

### New Capabilities

无。

### Modified Capabilities

- `word-lookup`: 词语卡与逐字卡共享同一个结果滚动区域，词语释义不再内部滚动。

## Impact

- `src/mobian/ui/result_panel.py`：结果容器布局、词语卡位置、释义控件。
- `tests/ui/test_result_panel.py`、`tests/integration/test_end_to_end.py`：滚动区域、顺序和长释义测试。
- 不涉及数据、识别、查询、收藏或 TSV。
