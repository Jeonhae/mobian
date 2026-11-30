# Tasks

## 1. 固定画布与窗口尺寸

- [x] 1.1 在 `MainWindow` 设置画布固定高度约 400 px、垂直 Fixed/水平 Expanding；用 UI 测试验证窗口缩放/候选展开后画布高度不变。
- [x] 1.2 设置主窗口最小高度约 760 px、默认尺寸 900 x 800；用测试验证最小尺寸与默认布局。
- [x] 1.3 左侧布局在候选面板后加底部 stretch，避免多余高度拉伸候选面板；用几何测试验证候选面板不超过上限。

## 2. 候选面板上限调整

- [x] 2.1 将 `CandidatePanel.MAX_HEIGHT`/最大高度从 300 调整为 260，并同步内容高度计算；用测试验证多组内容在 260 上限内滚动。
- [x] 2.2 验证候选面板展开/收起不改变画布高度；用 UI 测试覆盖 IDLE、READY、多组候选。
- [x] 2.3 保持候选面板状态、空组、手动输入、只读结果行为不变；用现有和新增测试验证无回归。

## 3. 集成、文档与门禁

- [x] 3.1 增加/更新 UI/集成测试：固定画布、候选展开不缩小、窗口最小尺寸、候选内部滚动。
- [x] 3.2 更新 README（如需要）说明固定 400 px 画布、候选面板 260 px 上限和窗口最小高度。
- [x] 3.3 运行 `uv run pytest -q`、`uv run ruff check .`、`uv run mypy src`；构建 exe 并做启动 smoke，记录实际执行范围。
- [x] 3.4 运行 `openspec validate reserve-canvas-height --strict`。

## Workflow follow-up

- 评审通过后归档 `reserve-canvas-height` 并同步 `handwriting-input`/`character-lookup` 主规格。
- 本变更不改变识别、查询、数据、收藏或 TSV。
