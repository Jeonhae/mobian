# Proposal

## Why

程序已经具备 Windows Ink 本地识别、本地字库和 TSV 生词本；模型只剩可选手动识别和三处设置。继续保留模型代码、网络依赖和密钥存储会增加安装、配置和安全成本，但不再承担必需的查询能力。

目标是把程序变成完全本地查询工具：没有模型按钮、没有模型设置、没有网络请求、没有 API Key。

## What Changes

- 删除单字“模型再找找”和多字“模型识别”按钮及全部模型状态。
- 单字只使用 Windows Ink 本地候选；空候选手动输入。
- 多字只使用本地逐字识别；本地失败显示错误。切分过碎直接报错，不再提供依赖 VLM 的“继续逐字查询”。
- 设置页只保留“生词本路径”；删除 Base URL、模型名、API Key 和连接测试。
- 删除 `LLMClient`、`SecretStore`、模型响应 JSON 校验、模型候选合并、`prepare_for_model` 和所有模型网络错误映射。
- 从运行依赖移除 `httpx` 和 `keyring`。
- 删除 `model-connection` 能力及相关规格。
- 首次启动检测旧模型配置和 Windows 凭据管理器中的旧 API Key；用户确认后清理，取消则下次启动再次询问。
- 旧配置中的 `base_url`/`model` 被删除并保留 `notebook_path`；旧 Key 通过 Windows Credential Manager API 清理，不重新引入 keyring。
- **BREAKING**：删除全部模型识别入口和模型设置；不再支持 VLM 兜底。

## Capabilities

### New Capabilities

无。

### Modified Capabilities

- `character-lookup`: 删除模型识别、模型候选合并和手动模型补充要求；保留本地识别、手动输入、本地候选确认和本地重查。
- `local-handwriting-recognition`: 删除模型补充/回退表述，本地失败只报告错误。
- `handwriting-input`: 删除为视觉模型准备图片的裁剪/缩放要求；保留画布、笔迹、多字分组和本地 source PNG。
- `model-connection`: 删除整个能力及其所有要求。

## Impact

- 代码：`app.py`、`main_window.py`、`worker.py`、`candidate_panel.py`、`lookup_service.py`、`settings_dialog.py`、`settings_service.py`、`config_store.py`、`core/errors.py`、`core/validation.py`、`image_renderer.py`。
- 删除文件：`infra/llm_client.py`、`infra/secret_store.py` 及对应测试。
- 依赖：移除 `httpx`、`keyring`；更新 `uv.lock`。
- UI：设置页只留生词本路径；移除所有模型按钮/状态/连接测试。
- 规格：移除 `model-connection`；清理 character/local/handwriting 中模型相关要求。
- 迁移：新增旧模型配置/API Key 检测与清理流程；失败只提示，不阻塞启动。
- 兼容性：旧配置文件中的模型字段被清理；TSV、字库数据、本地识别和已有生词本不迁移。
