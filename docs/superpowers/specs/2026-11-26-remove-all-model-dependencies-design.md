# 完全移除大模型依赖设计

日期：2026-11-26
状态：待确认
相关变更：`openspec/changes/remove-all-model-dependencies/`

## Intent

程序已经有 Windows Ink 本地识别、本地多源字库和 TSV 生词本。模型只剩可选手动识别和设置页，但模型代码、网络依赖、密钥存储和规格仍增加安装、配置与安全成本。本次把程序变成完全本地查询工具。

## Goals

- 删除所有模型识别入口、模型状态和模型网络调用。
- 删除 Base URL、模型名、API Key 和连接测试；设置页只保留生词本路径。
- 删除 `LLMClient`、`SecretStore`、`httpx`、`keyring` 及相关测试。
- 删除模型 JSON 校验、候选合并、`prepare_for_model` 和 VLM 多字回退。
- 旧 config 模型字段和 Windows 凭据管理器旧 Key 提供一次性启动清理。
- 保持本地识别、本地字库、TSV 和结果卡收藏星标行为。

## Non-Goals

- 不改变本地字库解析、优先级、TSV 列或收藏星标。
- 不改变 Windows Ink 算法或多字本地切分算法。
- 不引入本地小型模型。
- 不删除其他应用或不同用户名的凭据。
- 不迁移已有 TSV 或字库数据。

## Constraints

- Windows 10/11，PySide6，Python 3.10。
- 清理必须校验凭据 `UserName == "api-key"`，且不读取/记录 Key 值。
- 清理失败不阻塞启动；取消后下次启动继续询问。
- 设置页仍保留生词本路径。
- 旧配置中未知字段不得影响启动。

## Approaches

1. **保留模型但关闭默认入口**：用户仍可手动使用模型，设置和依赖继续存在。不符合“去除所有大模型”。
2. **完全删除模型并保留本地能力（选用）**：删除代码、设置、依赖和规格；保留本地识别、字库、TSV、收藏。范围最大但结果最干净。
3. **引入本地小模型替代**：仍需要模型/权重/推理依赖，超出目标，且对生僻字收益不明。

选择 2。

## Design

### 1. 删除模型基础设施

- 删除 `infra/llm_client.py`、`infra/secret_store.py` 及测试。
- `pyproject.toml` 移除 `httpx`、`keyring`，更新 `uv.lock`。
- `core/errors.py` 删除 HTTP/鉴权/配额映射和密钥脱敏；保留本地错误包装。
- `core/validation.py` 保留本地字符校验（`normalize_char` 等），删除模型 JSON 输出解析。
- `image_renderer.prepare_for_model` 删除；保留 `render_strokes`、本地切分和 source PNG。

### 2. 本地-only 识别与 Worker

`LookupService` 删除 `client`、`recognize_with_model`、`_model_recognize`、`lookup_multi_with_model`、`_lookup_multi_vlm`、`lookup_segments`、`prepare` 及模型超时参数。

保留 `recognize_local`、`build_recognition_plan`、`recognize_plan`、本地 `lookup_multi`、`lookup_confirmed`、本地字库/生词本。

- 多字本地失败、空组或切分过碎直接报本地错误；不提供模型继续。
- `LookupWorker` 删除 `segments`/VLM 分支。
- `RecognitionWorker` 删除 `existing_candidates`、`modelStarted`、`_model_with_deadline` 和模型超时/取消。
- 单字只发本地候选；空候选手动输入；多候选等待用户选择。

### 3. UI 与设置

- `CandidatePanel` 删除模型按钮、pending、available 状态；保留本地候选/手动输入/错误。
- `MainWindow` 删除单字/多字模型按钮、模型状态和 `_sync_model_availability`；多字失败只显示本地错误。
- 设置页删除 Base URL、模型名、API Key、连接测试，只保留生词本路径和保存/取消。
- `ConfigStore`/`SettingsService` 只保留 notebook path；不读取模型字段。
- `app.py` 不创建 LLM client；启动提示只围绕本地能力。

### 4. 旧模型配置与 API Key 清理

启动时检测：

```text
旧 config.json 含 base_url/model
Windows Credential Manager 含 mobian / api-key
  -> 有 -> 弹确认
       -> 确认：删除 config 模型字段 + 删除旧 Key -> 继续启动
       -> 取消：保留旧数据 -> 继续启动 -> 下次启动再问
  -> 无 -> 正常启动
```

- config 清理读取原始 JSON，只删除 `base_url`/`model`，保留 `notebook_path` 及其他未知字段；原子写回。
- Key 清理使用 `ctypes` 调 `CredReadW`/`CredDeleteW`，检查 target `mobian` 和 `api-key@mobian` 的 `UserName == "api-key"` 后删除。
- 不读取、不记录 Key 值；删除失败显示 warning，不阻塞主窗口。
- `MOBIAN_SMOKE_TEST`/测试环境跳过交互提示，并允许注入 fake credential cleaner。
- 已有 Key 不在 migration 之外被访问。

### 5. 规格与文档

- 删除 `model-connection` 能力及其要求；归档后确认主 specs 不再要求模型设置。
- `character-lookup` 改为本地识别、本地字库、本地重查和本地失败处理。
- `local-handwriting-recognition` 删除模型补充/回退。
- `handwriting-input` 删除模型图片裁剪/缩放；保留本地 source PNG 和内容区域切分。
- README 删除模型配置、网络、API Key 说明，记录清理行为和本地限制。

## Testing

- 本地单字唯一/多候选/空候选不调用模型。
- 多字本地成功/失败无 VLM；切分过碎直接错误。
- 设置页只有生词本路径；旧 config 字段被清理，notebook path 保留。
- 旧 Key：确认删除、取消保留并下次提示、缺失 no-op、失败 warning、不记录 Key。
- `rg` 无生产模型调用/`httpx`/`keyring`/`LLMClient`/`SecretStore` 引用。
- 全量 pytest、ruff、mypy；exe 启动和本地查询 smoke。

## Risks / Trade-offs

- 本地识别失败没有模型兜底 → 用户需重写或手动输入；多字失败直接报错。
- 删除系统凭据不可逆 → 专用确认框 + 用户名匹配 + 失败不阻塞。
- 旧配置清理写坏 → 原始 JSON 原子写回，仅删两个键。
- `model-connection` 归档后可能留下空 capability → 归档后检查并删除空 spec 或记录历史说明。
- 依赖清理不彻底 → 全量测试、import 检查和 `uv.lock` 验证。
- 本地切分 over-segmentation → 直接错误，README 说明重画/单字模式。

## Migration Plan

1. 删除模型基础设施和依赖，简化错误/校验。
2. 增加启动清理检测、确认、config/credential 清理。
3. 简化 `LookupService`、Worker、多字本地路径。
4. 删除 MainWindow/CandidatePanel/SettingsDialog 模型 UI。
5. 更新规格、测试、README；更新锁文件。
6. 跑全量门禁和 exe smoke，归档后检查空 capability。

回滚：恢复模型模块、设置字段、按钮和依赖；本地数据/TSV/收藏不受影响。

## Open Questions

无阻塞问题。旧 Key 清理采用确认后删除、取消后下次再问。
