# Proposal

## Why

候选面板目前在启动、查询、清空和识别失败时被隐藏，出候选时才出现。用户在书写前后看不到稳定的候选区域，模式切换后也可能保留与当前模式不一致的旧候选。面板高度也没有按内容自适应。

## What Changes

- 候选面板始终显示，不再通过 `setVisible(False)` 隐藏。
- 启动/清空/模式切换显示“书写后显示本地候选”占位，不显示手动输入行。
- 识别中显示“识别中…”，识别失败显示可读失败提示。
- 候选返回后按组显示；面板高度随内容增长，最高约 300 px，超过后内部滚动。
- 单字/多字模式切换时清空旧候选，回到占位状态。
- 候选、手动输入和结果逻辑保持不变。

## Capabilities

### New Capabilities

无。

### Modified Capabilities

- `character-lookup`: 增加候选面板常驻、候选区状态、内容自适应高度和模式切换重置要求。

## Impact

- `src/mobian/ui/candidate_panel.py`：面板状态、占位、内容高度计算。
- `src/mobian/ui/main_window.py`：移除隐藏调用，查询/清空/失败/模式切换状态编排。
- `tests/ui/test_candidate_panel.py`、`tests/ui/test_main_window.py`：可见性、状态和高度回归测试。
- 不改变识别、逐字/词语查询、候选内容、收藏或 TSV。
