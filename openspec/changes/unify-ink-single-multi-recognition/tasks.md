# Tasks

## 1. 笔迹分组与逐字源图

- [ ] 1.1 为 `segment_strokes(strokes, canvas_size)` 写失败测试：横向分开的字按顺序分组、字内多笔保持顺序、每组有非空 source PNG；运行相关测试先失败
- [ ] 1.2 在 `image_renderer` 抽取列范围逻辑并实现 `StrokeSegment`/`segment_strokes`；按 stroke 与范围的最大横向重叠分组，裁剪 source PNG；运行 `uv run pytest tests/infra -q` 通过
- [ ] 1.3 测试分组失败/超限/无法归属时返回可识别错误；验证不会把错误字组交给识别器

## 2. 多字本地识别编排

- [ ] 2.1 为 `LookupService.lookup_multi(png, strokes, canvas_size)` 写测试：每组本地唯一候选走 `lookup_confirmed`、不调用 VLM；多候选采用首个并 warning；按顺序返回
- [ ] 2.2 实现本地优先路径：`segment_strokes` → 每组 `local_recognizer.recognize` → 首个候选 → `lookup_confirmed(char, source_png=segment.png)`
- [ ] 2.3 测试 Ink 不可用、分组失败、字组空候选、识别异常时整体回退 VLM；验证不混合本地/模型结果
- [ ] 2.4 保留 VLM 回退的顺序和错误处理；运行 `uv run pytest tests/services -q` 通过

## 3. Worker 与 MainWindow 接线

- [ ] 3.1 为多字查询传 strokes/canvas_size 写失败测试：MainWindow 多字分支把画布笔迹和尺寸传给 worker/service
- [ ] 3.2 扩展 `LookupWorker` 参数和 multi 调用；更新 MainWindow 多字查询；单字路径不变
- [ ] 3.3 验证多字结果按顺序显示、每字保留 `confirmed_char`/source_png、warning 可显示；运行 `uv run pytest tests/ui/test_main_window.py -q` 通过

## 4. 多字结果交互与回退验证

- [ ] 4.1 写测试验证多字本地结果使用单字的本地生词本/权威字库/模型来源和事实/解释卡片
- [ ] 4.2 写测试验证“按字重查”使用该字组 source_png 和修正字，其他字结果不变
- [ ] 4.3 写测试验证 VLM 回退结果不标为本地识别、显示回退 warning、保留画布；运行 UI/service 测试通过

## 5. 集成、文档与门禁

- [ ] 5.1 增加集成测试：fake 多字笔迹分组 + fake Windows Ink 首选候选 + 权威字库，断言不调用 VLM 且结果按顺序
- [ ] 5.2 更新 README：多字优先 Windows Ink、自动首候选、warning/按字重查、VLM 回退条件
- [ ] 5.3 构建 exe，手工验证多字书写走本地识别；Ink 不可用/失败时回退 VLM；记录结果
- [ ] 5.4 运行完整门禁 `uv run pytest`、`uv run ruff check .`、`uv run mypy src`，确认通过

## Workflow follow-up

- 评审通过后归档该变更，并确认 `handwriting-input`、`local-handwriting-recognition`、`character-lookup` 主 specs 已包含多字 Windows Ink、自动首候选和 VLM 回退要求。
