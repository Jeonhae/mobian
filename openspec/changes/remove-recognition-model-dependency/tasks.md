# Tasks

## 1. 识别服务本地化

- [x] 1.1 在 `core/errors.py` 增加 `LocalMultiRecognitionError`，固定提示为“多字本地识别失败，可手动使用模型识别”；用单元测试验证消息和类型。
- [x] 1.2 修改 `LookupService.lookup_multi`：本地计划为空、切分失败、任一字组为空或识别异常时抛 `LocalMultiRecognitionError`，不再调用 `_lookup_multi_vlm`；保持 `TooManySegmentsError` 行为；用服务测试验证 VLM 客户端未被调用。
- [x] 1.3 新增 `LookupService.lookup_multi_with_model(png)` 作为显式手动整图模型入口，复用现有 VLM 分段/查询逻辑并标明模型来源；用测试验证只有显式调用才请求模型。
- [x] 1.4 修改 `LookupService.recognize_single` 为本地-only；删除 `lookup_single` 及其在 `LookupWorker` 默认单字路径中的调用；修改 `_on_retry`，仅 `confirmed_char` 存在时走 `lookup_confirmed`，否则提示重新书写/手动输入而不调用模型；更新服务/集成测试。

## 2. 单字 Worker 去自动模型

- [x] 2.1 修改 `RecognitionWorker._run` 非 `existing_candidates` 路径：只生成并发出 `localCandidatesReady` 后结束，不再自动 `modelStarted`/`_model_with_deadline`；保留 `existing_candidates` 手动 60 秒路径。
- [x] 2.2 清理 `AUTO_MODEL_TIMEOUT`、自动超时分支和对应测试；验证本地唯一/多候选/空候选都不会调用模型，手动模型仍按 60 秒超时和取消执行。
- [x] 2.3 调整 `MainWindow._on_local_candidates` 状态文案：本地候选显示“请选择或点击模型再找找”，本地空候选显示“可手动输入或点击模型再找找”，不再出现“等待模型补充/模型识别中”的自动状态。

## 3. 多字失败与手动模型入口

- [x] 3.1 多字查询分支保存 `_query_png`，并维护 `_multi_failed_png`、模型按钮可用状态；新查询、清空或成功结果时重置这些状态。
- [x] 3.2 在查询按钮旁增加“模型识别”按钮：始终显示、默认禁用；多字本地失败且模型已配置时启用；未配置时禁用并显示配置提示。
- [x] 3.3 `_on_failed` 识别 `LocalMultiRecognitionError`：不弹模态错误框，状态栏显示本地失败并启用按钮；其他错误保持现有失败提示；用 UI 测试验证多字失败状态和按钮切换。
- [x] 3.4 实现按钮点击：使用保存的整图调用 `lookup_multi_with_model`，运行中禁用按钮；成功后展示模型结果并清理失败状态，失败时显示可读错误；用 UI/集成测试验证只有点击才请求 VLM。

## 4. 模型按钮可用性与启动

- [x] 4.1 `CandidatePanel` 增加 `set_model_available(bool)`，并让 `set_busy` 同时考虑可用性；未配置时“模型再找找”可见但禁用，配置后按现有候选交互启用。
- [x] 4.2 `MainWindow` 在启动、设置保存后、候选展示时同步单字/多字模型按钮状态；用 UI 测试验证未配置禁用、配置后启用、运行中禁用。
- [x] 4.3 移除 `_on_query` 的模型配置门禁；未配置模型时本地单字/多字查询可继续；调整 `app.py` 启动提示，只有本地 Ink 不可用等情况提示能力受限，不因模型未配置阻止使用。

## 5. 回归、文档与门禁

- [x] 5.1 更新 `tests/services`、`tests/ui`、`tests/integration` 中旧的自动 VLM/配置门禁断言；增加未配置模型下本地单字、多字、手动模型按钮和多字失败的回归测试。
- [x] 5.2 更新 README：识别默认本地、模型为可选增强、单字/多字模型按钮行为、未配置模型仍可使用；记录多字手动模型入口和 60 秒手动超时。
- [x] 5.3 跑全量 `pytest`、`ruff check .`、`mypy src`；构建 exe，验证未配置模型可启动/本地查询，配置后可手动使用模型，且多字失败不会自动 VLM。

## Workflow follow-up

- 完成实现和评审后运行 `/opsx-apply` 的归档流程；归档前确认已完成的字库变更已同步。
- 本变更不改变本地字库释义；模型仅作为识别增强保留。
