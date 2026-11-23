# Tasks

## 1. 候选数据模型与校验

- [ ] 1.1 为 `Candidate`/`RecognitionResult` 和 `parse_candidates` 写失败测试：代码围栏/前后缀、按字去重、多码位丢弃、超过 3 个截断、置信度夹到 0..1、无有效候选报 `ModelOutputError`；验证 `uv run pytest tests/core/test_validation.py -q` 出现预期失败
- [ ] 1.2 在 `core/models.py` 与 `core/validation.py` 实现候选模型和 `parse_candidates`；验证 `uv run pytest tests/core/test_validation.py -q` 通过

## 2. 识别与文本提示词

- [ ] 2.1 为 `LLMClient.recognize_image` 写失败测试：请求包含图片 data URL 和候选识别提示词；为 `lookup_text` 写测试，确认使用文本专用提示词而不是“识别图中的字”；验证 `uv run pytest tests/infra/test_llm_client.py -q` 先失败
- [ ] 2.2 实现识别专用提示词、`recognize_image` 和文本专用提示词，复用现有 `_post`/错误映射；验证 `uv run pytest tests/infra/test_llm_client.py -q` 通过

## 3. 识别服务

- [ ] 3.1 为 `LookupService.recognize_single` 写失败测试：先 `prepare_for_model`，再调用识别请求，返回候选列表；验证 `uv run pytest tests/services/test_lookup_service.py -q` 先失败
- [ ] 3.2 实现 `recognize_single`，接入候选解析与错误映射；验证 `uv run pytest tests/services/test_lookup_service.py -q` 通过

## 4. 本地生词本按字读取

- [ ] 4.1 为 `NotebookService.find_complete_row` 写失败测试：完整行返回行、缺拼音/缺现代义项返回 `None`、不存在返回 `None`、生词本格式错误抛 `LocalCacheUnavailable`；验证 `uv run pytest tests/services/test_notebook_service.py -q` 先失败
- [ ] 4.2 实现 `find_complete_row`，复用 TSV 读取并只把 `字`/`拼音`/`现代义项` 齐全的行当命中；验证 `uv run pytest tests/services/test_notebook_service.py -q` 通过

## 5. 确认后本地优先查询

- [ ] 5.1 为 `LookupItem` 的 `row`/`source`/`confirmed_char`/`warning`/`display_row` 和 `LookupService.lookup_confirmed` 写失败测试：本地命中不调用模型且来源为 local、本地不完整走文本模型、本地不可读时 warning 并回退模型、文本不支持回退图片提示、模型结果来源为 model；验证 `uv run pytest tests/services/test_lookup_service.py -q` 先失败
- [ ] 5.2 扩展 `LookupItem` 与 `LookupService`（注入 `local_lookup`，实现 `lookup_confirmed`、warning、confirmed_char）；验证 `uv run pytest tests/services/test_lookup_service.py -q` 通过

## 6. 候选 UI 与来源展示

- [ ] 6.1 新建 `CandidatePanel` 测试：展示字/置信度/说明、点击候选发出字、手动输入发出规范化字、busy 时禁用；验证先失败
- [ ] 6.2 实现 `CandidatePanel`；验证 `uv run pytest tests/ui/test_candidate_panel.py -q` 通过
- [ ] 6.3 为 `ResultPanel` 写测试：本地行可展示、单字来源标签正确、多字不显示来源、编辑/保存仍可用；验证先失败
- [ ] 6.4 让 `ResultCard` 使用 `display_row()` 并显示来源；验证 `uv run pytest tests/ui/test_result_panel.py -q` 通过

## 7. 两阶段主窗口

- [ ] 7.1 为 `RecognitionWorker` 写失败测试：成功发出候选、异常发出 failed、结束发出 finished；验证先失败
- [ ] 7.2 实现 `RecognitionWorker`，复用现有线程/取消/计时模式；验证 `uv run pytest tests/ui/test_main_window.py -q` 中 worker 测试通过
- [ ] 7.3 为 `MainWindow` 写失败测试：单字查询先显示候选且不调用释义、点选候选后才查询、本地命中直接显示且来源正确、Stage 2 失败重试复用已确认字、按字重查强制模型、失败保留候选、多字仍走原流程；验证先失败
- [ ] 7.4 接入 `CandidatePanel`、两阶段 worker、手动输入、来源和 `lookup_confirmed`；验证 `uv run pytest tests/ui/test_main_window.py -q` 通过

## 8. 文档、集成与质量门禁

- [ ] 8.1 更新 `README.md` 的单字使用流程：候选确认、手动输入、本地来源/模型来源；验证文档步骤与界面一致
- [ ] 8.2 增加端到端测试：假 HTTP 服务先识别、再选候选；本地命中时不再发第二次请求，本地未命中时发文本请求；断言请求次数和来源；验证该测试通过
- [ ] 8.3 运行完整门禁 `uv run pytest`、`uv run ruff check .`、`uv run mypy src`，验证全部无错误

## Workflow follow-up

- 评审通过后归档该变更，并确认 `openspec/specs/character-lookup/spec.md` 与 `openspec/specs/handwriting-input/spec.md` 已包含两阶段行为。

