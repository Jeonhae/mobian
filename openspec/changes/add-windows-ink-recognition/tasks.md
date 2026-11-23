# Tasks

## 1. 候选来源与合并

- [ ] 1.1 为 `Candidate.source`、`RecognitionResult.warning` 和 `merge_candidates` 写失败测试：本地优先、按字去重、同字保留本地、最多 3 个、模型有候选时至少保留 1 个模型席位；验证 `uv run pytest tests/core -q` 先失败
- [ ] 1.2 扩展模型并实现 `merge_candidates`；验证 `uv run pytest tests/core -q` 通过

## 2. Windows Ink 适配器

- [ ] 2.1 在 `pyproject.toml` 加入 Windows-only WinRT 依赖，新增 `LocalHandwritingRecognizer` 协议、`LocalRecognizerUnavailable`、`LocalRecognitionError` 和 `WindowsInkRecognizer` 骨架；验证 `uv run python -c "from mobian.infra.windows_ink import WindowsInkRecognizer"` 成功（非 Windows 可跳过并报告）
- [ ] 2.2 实现笔迹序列到 `InkStroke` 的转换、中文识别器选择、`RecognizeAsync` 调用与“唯一/多候选”歧义标记；用注入的 fake 识别器验证候选 `source="local"` 和空结果；在装有中文手写语言包的 Windows 上手工 smoke 一次
- [ ] 2.3 实现不可用/异常映射：无语言包、无中文识别器、调用失败分别抛 `LocalRecognizerUnavailable`/`LocalRecognitionError`；验证对应单元测试通过

## 3. 本地优先识别服务

- [ ] 3.1 为 `LookupService.recognize_single(png, strokes)` 写失败测试：本地唯一候选不调用模型、多候选/无候选调用模型并合并、本地不可用回退模型并带 warning、VLM 失败但本地有候选时保留本地；验证 `uv run pytest tests/services/test_lookup_service.py -q` 先失败
- [ ] 3.2 实现 `local_recognizer` 注入与本地优先编排；验证测试通过
- [ ] 3.3 为 `recognize_with_model(png, existing_candidates)` 写失败测试：强制模型、与既有候选合并、模型失败保留既有候选；实现并通过
- [ ] 3.4 验证无 strokes/无本地识别器时行为与现有 VLM-only 流程一致（既有测试不回归）

## 4. Worker 与候选 UI

- [ ] 4.1 为 `RecognitionWorker` 增加 `strokes`/`existing_candidates` 的失败测试：初始查询传 stroke，手动补找走 `recognize_with_model`；验证 `uv run pytest tests/ui/test_main_window.py -q -k worker` 先失败
- [ ] 4.2 实现 worker 参数与调用分支；验证 worker 测试通过
- [ ] 4.3 为 `CandidatePanel` 写失败测试：候选显示“本地识别/模型识别”、“模型再找找”按钮发出 `modelRequested`、busy 禁用；验证先失败
- [ ] 4.4 实现来源标签与补找按钮；验证 `uv run pytest tests/ui/test_candidate_panel.py -q` 通过

## 5. 主窗口与应用接入

- [ ] 5.1 为 `MainWindow` 写失败测试：单字查询把 strokes 传给 worker、候选来源标签显示、点击“模型再找找”合并候选、warning 显示到状态栏、多字仍不调用本地识别；验证先失败
- [ ] 5.2 接入 strokes/候选缓存/补找/来源/ warning，并保持多字流程不变；验证 `uv run pytest tests/ui/test_main_window.py -q` 通过
- [ ] 5.3 在 `app.main` 与 `MainWindow._rebuild_lookup` 构造并注入 `WindowsInkRecognizer`（不可用时传 None + 提示）；验证应用冒烟/测试通过

## 6. 文档、集成与门禁

- [ ] 6.1 更新 `README.md`：Windows 中文手写语言包前提、本地识别/模型识别来源、模型再找找、VLM-only 回退；验证文档步骤与界面一致
- [ ] 6.2 增加服务级集成测试：fake 本地识别器唯一候选不发模型请求；多候选时本地+模型合并；本地不可用时模型-only + warning；验证测试通过
- [ ] 6.3 更新 PyInstaller 构建（收集 WinRT 模块）并验证打包后的 exe 在安装中文手写语言包的 Windows 上启动、单字查询可走本地识别
- [ ] 6.4 运行完整门禁 `uv run pytest`、`uv run ruff check .`、`uv run mypy src`，验证全部无错误

## Workflow follow-up

- 评审通过后归档该变更，并确认 `openspec/specs/local-handwriting-recognition/spec.md` 与 `openspec/specs/character-lookup/spec.md` 已包含本地优先/模型兜底要求。
