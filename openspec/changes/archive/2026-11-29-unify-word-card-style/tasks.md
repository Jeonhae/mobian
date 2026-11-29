# Tasks

## 1. 共享卡片布局与背景

- [x] 1.1 在 `result_panel.py` 增加共享卡片布局 helper，统一 margins/spacing；让 `ResultCard` 和 `WordResultCard` 使用它；用现有 UI 测试验证逐字卡无回归。
- [x] 1.2 让词语卡背景与逐字卡一致：不新增全局 stylesheet，使用同一 `QGroupBox`/palette；用 offscreen 测试验证两卡背景属性一致。
- [x] 1.3 调整 `DefinitionView`：只读、无边框、透明背景，保留内部滚动和高度上限；用长释义测试验证不撑高卡片。

## 2. 词语卡标签结构

- [x] 2.1 词语卡改为“词语 / 拼音 / 释义 / 来源”标签 + 值；用 UI 测试验证标签文本、值和顺序。
- [x] 2.2 保持 READY/WAITING/PENDING/NOT_FOUND/ERROR 状态和只读/无收藏；用测试验证状态切换不出现编辑/收藏入口。
- [x] 2.3 更新 `tests/ui/test_result_panel.py` 覆盖布局、标签、背景、长释义和状态。

## 3. 集成、文档与门禁

- [x] 3.1 运行全量 `uv run pytest -q`、`uv run ruff check .`、`uv run mypy src`；用测试确认逐字卡和词语卡同时显示时无回归。
- [x] 3.2 更新 README（如需要）说明词语卡与逐字卡使用同一卡片样式；用文档检查确认无过度承诺。
- [x] 3.3 构建 exe 并做启动 smoke，记录实际执行范围；不声称未运行的交互验证。
- [x] 3.4 运行 `openspec validate unify-word-card-style --strict`。

## Workflow follow-up

- 评审通过后归档 `unify-word-card-style` 并同步 `word-lookup` 主规格。
- 本变更不改变词语数据、查询、收藏、TSV 或逐字卡行为。
