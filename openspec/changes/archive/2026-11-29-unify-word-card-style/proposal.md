# Proposal

## Why

词语卡和单字结果卡目前使用不同的内部布局和子控件样式：词语卡只有裸值、释义是带编辑框外观的只读文本框，背景和间距也与单字卡不一致。用户在同一个结果区看到两张视觉语言不同的卡片。

## What Changes

- 词语卡改为与单字卡相同的“标签 + 值”结构：词语、拼音、释义、来源。
- 词语卡与单字卡共享 `QGroupBox` 外壳、margins、spacing 和字体/背景设置。
- 词语释义使用只读、无边框、透明背景的视图，保留长内容内部滚动。
- 词语卡仍置顶、只读、不可收藏、不写入 TSV。
- 不改变词语查询、逐字结果或数据逻辑。

## Capabilities

### New Capabilities

无。

### Modified Capabilities

- `word-lookup`: 增加词语卡与逐字结果卡视觉统一、标签布局和背景一致要求。

## Impact

- `src/mobian/ui/result_panel.py`：共享卡片布局/样式、词语卡标签与释义视图。
- `tests/ui/test_result_panel.py`：词语卡结构、标签、背景/样式和长释义回归测试。
- README 可能补一句样式统一说明。
- 不涉及词语数据、查询、收藏或 TSV。
