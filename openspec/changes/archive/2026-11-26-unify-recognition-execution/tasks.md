# Tasks

## 1. 识别计划与分组执行模型

- [ ] 1.1 新增 `RecognitionMode`、`RecognitionGroup`、`RecognitionPlan`、`GroupCandidates`；为单字/多字计划写测试（单字 1 组、多字分组、auto_select 策略）
- [ ] 1.2 实现 `LookupService.build_recognition_plan()` 和 `recognize_plan()`；验证每组候选顺序、source PNG 和 warning；运行 `uv run pytest tests/services -q` 通过
- [ ] 1.3 验证空 strokes/本地不可用/分组失败的计划语义，保持现有回退边界；运行服务测试通过

## 2. 多字路径接入计划

- [ ] 2.1 改写 `LookupService.lookup_multi` 使用 `build_recognition_plan(MULTI)` + `recognize_plan`，保留自动首候选、整批回退和 source/warning
- [ ] 2.2 跑现有单字/多字/权威字库回归测试，确认用户可见行为不变；运行 `uv run pytest tests/services tests/integration -q` 通过
- [ ] 2.3 补充多字计划测试：两个组顺序、多候选 warning、任一组空候选整批 VLM、Ink 不可用回退

## 3. 单字 Worker 接入计划

- [ ] 3.1 改写 `RecognitionWorker` 单字路径使用 `build_recognition_plan(SINGLE)` + `recognize_plan`，保留本地候选、模型补充、15 秒 deadline、取消和最终信号顺序
- [ ] 3.2 保持 `lookup_confirmed` 使用同一 group/source PNG；运行 `uv run pytest tests/ui/test_main_window.py -q` 通过
- [ ] 3.3 跑单字唯一/多候选/本地不可用/模型超时/取消回归测试

## 4. Worker/MainWindow 策略收口

- [ ] 4.1 精简 `LookupWorker`/`MainWindow` 的模式分支，只保留模式→计划/worker 适配；不改变候选面板、多字结果卡片和错误处理
- [ ] 4.2 验证单字候选确认、多字自动首候选、多字整体回退和按字重查不回归；运行 `uv run pytest tests/ui -q` 通过
- [ ] 4.3 运行 `uv run pytest`、`uv run ruff check .`、`uv run mypy src`，全部通过

## 5. 集成与打包验证

- [ ] 5.1 增加集成测试：同一计划接口分别驱动单字确认和多字自动首候选，断言识别/释义结果与重构前一致
- [ ] 5.2 构建 exe，手工验证单字候选确认、多字批量结果、单字模型补充/取消和多字 VLM 回退；记录结果
- [ ] 5.3 更新 README/设计说明：内部统一执行模型，用户仍选择单字/多字，行为不变

## Workflow follow-up

- 该变更声明 `skip_specs: true`（纯重构，无行为契约变化）；评审通过后归档并确认主 specs 未发生非预期变更。
