# Tasks

## 1. 删除模型基础设施与设置依赖

- [x] 1.1 删除 `infra/llm_client.py`、`infra/secret_store.py` 及对应测试；验证没有源码引用 `LLMClient`/`SecretStore`。
- [x] 1.2 从 `pyproject.toml` 移除 `httpx`、`keyring` 并更新 `uv.lock`；验证依赖树不再包含两者。
- [x] 1.3 简化 `core/errors.py`、`core/validation.py`：删除模型 JSON 解析、HTTP/鉴权映射和密钥脱敏；保留 `normalize_char` 等本地输入校验；用单元测试验证本地错误和字符校验。
- [x] 1.4 简化 `ConfigStore`/`SettingsService`：只保留 notebook path，删除 base_url/model/keyring/client/connection test；验证旧配置中的模型字段可被清理、notebook path 仍生效。
- [x] 1.5 简化 `SettingsDialog`：删除 Base URL、模型名、API Key、连接测试，只保留生词本路径；用 UI 测试验证保存路径。
- [x] 1.6 新增启动清理迁移：检测旧 config 模型字段和 Windows Credential Manager 旧 Key；弹确认；确认后清理，取消后下次启动再问；config 原子写回，Key 通过 ctypes 的 CredReadW/CredDeleteW 且匹配 UserName 后删除；测试成功、取消、缺失、删除失败、无 Key 值日志。
- [x] 1.7 清理迁移测试：旧 config 只保留 notebook path；`mobian`/`api-key@mobian` 仅删除 `api-key` 用户凭据；取消不修改；失败不阻塞启动。

## 2. 识别服务与 Worker 本地化

- [x] 2.1 删除 `LookupService` 的 `client`、`recognize_with_model`、`_model_recognize`、`lookup_multi_with_model`、`_lookup_multi_vlm`、`lookup_segments`、`prepare` 和模型超时参数；验证服务构造和本地调用。
- [x] 2.2 修改 `lookup_multi`：本地失败、空组、切分过碎直接抛本地错误，不提供模型继续；删除 `LookupWorker` 的 segments/VLM 分支；用服务/集成测试验证无模型调用。
- [x] 2.3 修改 `RecognitionWorker`：删除 `existing_candidates` 模型路径、`modelStarted`、`_model_with_deadline` 和模型超时；只保留本地 plan/候选；更新 Worker 测试。
- [x] 2.4 删除 `prepare_for_model` 和模型图片准备测试；保留 `render_strokes`、本地切分、source PNG 生成；验证多字 source PNG 仍正确。

## 3. UI 去模型化

- [x] 3.1 `CandidatePanel` 删除模型按钮、模型 pending/available 状态；保留本地候选、手动输入和错误提示；用 UI 测试验证。
- [x] 3.2 `MainWindow` 删除单字/多字模型按钮、模型状态、确认逻辑、`_sync_model_availability` 和相关状态清理；多字本地失败只显示本地错误。
- [x] 3.3 `app.py` 删除 LLM client/config 构造和模型启动提示；保留本地 Windows Ink 不可用提示和本地服务构造。
- [x] 3.4 更新 MainWindow/app 测试，覆盖无模型按钮、无模型设置、多字失败本地错误、设置页仅路径。

## 4. 规格、测试与文档

- [x] 4.1 删除 `model-connection` 规格；主规格在归档前有意保留基线并通过本变更的 delta 表达修改，主规格最终验证移到归档流程，不在本任务声称已验证。
- [x] 4.2 更新 `character-lookup`、`local-handwriting-recognition`、`handwriting-input` 的测试与规格，确认没有模型识别/回退/图片准备要求；`openspec validate --strict` 通过。
- [x] 4.3 更新 README：完全本地运行、无需 API Key、设置仅生词本路径、多字失败直接报错、首次启动清理旧模型配置/Key。
- [x] 4.4 清理模型测试/fixture；验证 `rg` 不再有生产模型调用或 `model-connection` 依赖。

## 5. 门禁与打包

- [x] 5.1 跑全量 `pytest`、`ruff check .`、`mypy src`；验证所有模型相关 import 已清理。
- [x] 5.2 构建 exe，验证无模型设置仍能启动、本地单字/多字查询、设置页仅生词本路径；不声称未运行的交互。
- [x] 5.3 更新构建/使用文档并记录 exe 验证结果；确认 `.gitignore`/生成物未意外提交。

## Workflow follow-up

- 评审通过后归档 `remove-all-model-dependencies`；归档时确认主 specs 不再包含模型能力，并记录多个 active change 的归档顺序。
- 首次启动清理旧模型配置/API Key；用户取消时下次启动继续询问。
