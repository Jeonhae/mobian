# Tasks

## 1. 服务层两阶段识别

- [ ] 1.1 为 `LookupService.recognize_local()` 写失败测试：本地唯一/多候选/空候选/本地不可用时只返回本地结果，不触发模型；运行 `uv run pytest tests/services/test_lookup_service.py -q` 确认先失败
- [ ] 1.2 实现 `recognize_local()`，并让本地阶段记录 `local_recognize` 计时；运行服务测试确认通过
- [ ] 1.3 为 `recognize_with_model(..., timeout=..., warning=...)` 写测试：超时/失败返回现有候选 + warning，成功时保留模型席位和本地 warning；运行服务测试确认先失败
- [ ] 1.4 实现模型阶段 timeout/warning 合并，并让 `LLMClient.recognize_image()` 支持传入 timeout；运行 `uv run pytest tests/services/test_lookup_service.py tests/infra/test_llm_client.py -q` 确认通过
- [ ] 1.5 保持 `recognize_single()` 兼容行为，运行 `uv run pytest tests/services/test_lookup_service.py -q` 确认旧用例不回归

## 2. Worker 渐进信号

- [ ] 2.1 为 `RecognitionWorker` 写信号顺序测试：本地候选先于 `modelStarted`/最终结果；本地唯一候选不发 `modelStarted`；手动补找不跑本地阶段；运行 `uv run pytest tests/ui/test_main_window.py -q -k recognition_worker` 确认先失败
- [ ] 2.2 实现 `localCandidatesReady`、`modelStarted` 和两阶段 `_run`，保留取消、计时与异常映射；运行 worker 测试确认通过
- [ ] 2.3 增加取消/超时测试：取消后不再发最终结果，模型超时仍发带 warning 的最终结果；运行对应测试确认通过

## 3. CandidatePanel pending 与取消入口

- [ ] 3.1 为 `CandidatePanel` 写失败测试：pending 时按钮文字为“取消模型补充”、点击仍发 `modelRequested`、候选按钮保持可用；运行 `uv run pytest tests/ui/test_candidate_panel.py -q` 确认先失败
- [ ] 3.2 实现 `set_model_pending()` 并保持 busy/来源标签行为；运行候选面板测试确认通过

## 4. MainWindow 渐进展示与并发处理

- [ ] 4.1 为本地候选先显示写失败测试：慢模型未返回时候选已出现、状态为“模型补充中”、查询按钮仍禁用；运行 `uv run pytest tests/ui/test_main_window.py -q` 确认先失败
- [ ] 4.2 实现 `_on_local_candidates()`、`_on_model_started()` 和最终候选更新，保留 stale worker 守卫；运行主窗口测试确认通过
- [ ] 4.3 为“补充期间点选本地候选”写测试：取消/忽略补充后启动释义查询，晚到结果不覆盖；实现并通过
- [ ] 4.4 为“取消模型补充”和“超时 warning”写测试：恢复查询按钮、保留本地候选、状态提示可重试；实现并通过
- [ ] 4.5 验证多字模式仍不请求本地识别、配置门禁不被绕过；运行 `uv run pytest tests/ui/test_main_window.py tests/test_app.py -q` 确认通过

## 5. 集成与文档

- [ ] 5.1 增加渐进识别集成测试：本地候选先返回、慢模型后合并、超时保留本地候选；运行 `uv run pytest tests/integration -q` 确认通过
- [ ] 5.2 更新 README 说明“本地候选先显示、模型后台补充、15 秒超时、取消和手动模型补找”；核对界面文案与 README 一致
- [ ] 5.3 运行完整门禁 `uv run pytest`、`uv run ruff check .`、`uv run mypy src`，确认全部通过
- [ ] 5.4 构建并启动 exe，做一次本地候选先显示、模型补充中可取消的手工 smoke；记录结果

## Workflow follow-up

- 评审通过后归档该变更，并确认 `openspec/specs/character-lookup/spec.md` 已包含渐进展示、超时和取消要求。
