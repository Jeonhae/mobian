# Tasks

## 1. CandidatePanel 状态与占位

- [x] 1.1 在 `CandidatePanel` 增加 `IDLE / RECOGNIZING / READY / FAILED` 状态和对应占位文案；用 UI 测试验证启动为空闲占位、无手动输入行。
- [x] 1.2 实现 `set_state()`/`clear()` 的状态转换；用测试验证识别中显示“识别中…”，失败显示可读提示，就绪显示分组候选和手动输入。
- [x] 1.3 保持空候选组手动输入/“无本地候选”行为；用现有和新增测试验证空组不被隐藏。

## 2. 内容自适应高度

- [x] 2.1 让 CandidatePanel 根据当前状态/组内容计算 `sizeHint`，并在 `set_groups`/`clear`/状态切换后 `updateGeometry()`；用测试验证 1 组高度小于多组。
- [x] 2.2 设置约 300 px 最大高度，超过后内部滚动；用测试验证多组超过上限时 scroll bar 可用且画布区域不被无限挤压。
- [x] 2.3 更新 `tests/ui/test_candidate_panel.py` 覆盖空闲、识别中、失败、就绪、空组和高度行为。

## 3. MainWindow 常驻与模式切换

- [x] 3.1 移除启动、查询、清空、识别失败时的 `candidate_panel.setVisible(False)`；用 UI 测试验证启动即可见。
- [x] 3.2 查询时设置 RECOGNIZING，候选返回设置 READY，识别失败设置 FAILED；用 MainWindow 测试验证各状态和面板可见性。
- [x] 3.3 单字/多字切换时清空候选并回到 IDLE；用测试验证旧“第 N 字”分组不残留。
- [x] 3.4 清空画布时回到 IDLE 且面板保持可见；用测试验证旧候选/手动输入被清空。

## 4. 集成、文档与门禁

- [x] 4.1 增加端到端/UI 回归测试：启动可见、查询中占位、候选自适应、失败保留、模式切换重置；用完整测试验证。
- [x] 4.2 如用户可见行为需要说明，更新 README 的候选面板描述；用文档检查确认不承诺未实现的行为。
- [x] 4.3 运行全量 `uv run pytest -q`、`uv run ruff check .`、`uv run mypy src`；构建 exe 并做启动 smoke，记录实际执行范围。
- [x] 4.4 运行 `openspec validate always-visible-candidate-panel --strict`，确认 specs/tasks 一致。

## Workflow follow-up

- 评审通过后归档 `always-visible-candidate-panel` 并同步 `character-lookup` 主规格。
- 本变更不改变候选内容、识别、查询、收藏或 TSV。
