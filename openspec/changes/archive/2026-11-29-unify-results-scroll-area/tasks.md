# Tasks

## 1. 统一结果滚动容器

- [x] 1.1 重构 `ResultPanel`：将 `word_card` 从面板 `_layout` 移入 `_scroll` 的容器的 `_content_layout`，逐字卡保留在独立 `_cards_layout`；用 UI 测试验证词语卡和逐字卡在同一个滚动区域内。
- [x] 1.2 验证词语卡隐藏时逐字卡从顶部开始，group index/`item_at` 不变；用测试覆盖单字模式、空词卡和多字结果。
- [x] 1.3 验证结果区只有一个垂直滚动条，词语卡不再有独立滚动区；用滚动条/父子关系测试。

## 2. 词语释义去掉内部滚动

- [x] 2.1 将词语释义改为可选择的只读 `QLabel`（或等价无内部滚动控件），移除 `DefinitionView` 的内部滚动条和高度上限；用测试验证长释义按内容展开。
- [x] 2.2 用测试验证长释义由外层结果滚动承载，词语卡内部无 `verticalScrollBar`/滚动控件。
- [x] 2.3 更新受影响的词语卡样式/标签/状态测试，保持只读、无收藏。

## 3. 集成、文档与门禁

- [x] 3.1 增加集成/UI 测试：词语卡与逐字卡同一 scroll、词语卡隐藏、长释义、单词模式；用完整测试验证。
- [x] 3.2 更新 README（如需要）说明结果区只有一个滚动条、词语卡随结果滚动、释义不单独滚动。
- [x] 3.3 运行 `uv run pytest -q`、`uv run ruff check .`、`uv run mypy src`；构建 exe 并做启动 smoke，记录实际执行范围。
- [x] 3.4 运行 `openspec validate unify-results-scroll-area --strict`。

## Workflow follow-up

- 评审通过后归档 `unify-results-scroll-area` 并同步 `word-lookup` 主规格。
- 本变更不改变词语数据、查询、收藏或 TSV。
