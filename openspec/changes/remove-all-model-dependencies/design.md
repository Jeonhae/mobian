# Design

## Context

程序已有 Windows Ink 本地识别、本地多源字库和 TSV 生词本。模型只剩单字/多字手动识别和设置页，但模型代码、网络依赖、密钥存储和相应规格仍覆盖较大范围。

当前模型触点：

- `LLMClient`/`LLMConfig`、`httpx`、`keyring`、`SecretStore`
- 单字“模型再找找”、多字“模型识别”、模型超时/取消/状态
- Base URL、模型名、API Key、连接测试
- 模型 JSON 校验、候选合并、`prepare_for_model`、VLM 多字回退
- `model-connection` 规格及 character/local/handwriting 中的模型要求

## Goals / Non-Goals

**Goals:**

- 删除所有模型识别、模型设置和模型网络依赖。
- 单字/多字完全依赖 Windows Ink 和本地字库。
- 设置页只保留生词本路径。
- 移除 `httpx`、`keyring` 和模型相关文件。
- 保持本地识别、字库、TSV 和收藏星标行为不变。

**Non-Goals:**

- 不改变本地词典解析、字库优先级或 TSV 列结构。
- 不改变 Windows Ink 识别算法。
- 不增加本地小型模型。
- 不删除其他应用或不同用户名的凭据；旧 Key 仅在用户确认后清理。
- 不改变结果卡收藏星标行为。

## Decisions

### 1. 删除模型基础设施

- 删除 `src/mobian/infra/llm_client.py` 和 `src/mobian/infra/secret_store.py`。
- 从 `pyproject.toml` 移除 `httpx`、`keyring`，并更新 `uv.lock`。
- `core/errors.py` 移除 HTTP/鉴权/配额映射和 `redact_secret`；保留本地可读错误包装。
- `core/validation.py` 保留 `normalize_char` 等本地输入校验；删除模型 JSON 输出解析/校验。
- `image_renderer.prepare_for_model` 删除；保留 `render_strokes`、本地切分和 source PNG 生成。

### 2. 本地-only 识别服务

`LookupService` 删除：

- `client` 构造参数
- `recognize_with_model`、`_model_recognize`
- `lookup_multi_with_model`、`_lookup_multi_vlm`、`lookup_segments`
- `prepare`/模型图片准备相关路径

保留：

- `recognize_local`、`build_recognition_plan`、`recognize_plan`
- `lookup_multi` 的本地分组/首候选流程
- `lookup_confirmed`、本地字库/生词本
- 本地 `TooManySegmentsError`

多字切分过碎或本地失败时直接抛本地错误；不再提供“继续模型识别”。`LookupWorker` 删除 `segments`/VLM 分支。

### 3. 单字 Worker 本地-only

`RecognitionWorker` 删除：

- `existing_candidates` 手动模型路径
- `modelStarted`、`_model_with_deadline`、模型超时/取消逻辑

只保留：

```text
build SINGLE plan
  -> recognize_plan
  -> localCandidatesReady
  -> finished
```

`CandidatePanel` 删除模型按钮、模型 pending、可用性状态；保留本地候选、手动输入、错误提示。

### 4. UI 与设置

- `MainWindow` 删除模型按钮、模型 pending/状态、模型确认和 `_sync_model_availability`。
- 多字本地失败只显示本地错误，不提供模型入口。
- 设置页删除 Base URL、模型名、API Key、连接测试；只保留生词本路径和保存/取消。
- `SettingsService` 删除 keyring/LLM 依赖，只读写 notebook path。
- `ConfigStore` 删除 `base_url`/`model` 字段；旧配置中的这些字段忽略。
- 旧凭据管理器 Key 不自动删除。

### 5. 规格清理

- 删除 `model-connection` 能力。
- `character-lookup` 替换为本地识别/本地字库/本地重试要求，删除模型候选合并、模型补充、模型按钮。
- `local-handwriting-recognition` 删除模型回退/补充表述。
- `handwriting-input` 删除模型图片裁剪/缩放要求；保留本地 source PNG 和内容区域切分。
- `authoritative-character-data` 不要求变更；其“不得用模型填充”约束随程序无模型自然满足。

### 6. 旧模型配置与 API Key 清理

启动时检测旧数据：

```text
旧 config.json 含 base_url/model
旧 Windows Credential Manager 含 mobian/API Key
  -> 有任一项则弹一次确认
       -> 清理：删除 config 模型字段 + 删除旧 Key -> 正常启动
       -> 取消：保留旧数据 -> 正常启动 -> 下次启动再次询问
```

- config 清理只删除 `base_url`/`model`，保留 `notebook_path`；原子写回。
- Key 清理使用 `ctypes` 调 Windows `CredReadW`/`CredDeleteW`，不重新引入 `keyring`。
- 只删除 target `mobian` 和 `api-key@mobian` 中 `UserName == "api-key"` 的凭据。
- 不读取或记录 API Key 值；清理失败只显示 warning，不阻塞启动，下次仍会检测。
- 旧 config 中模型字段被清理后，只有 notebook path 保留。
- 已有 TSV、字库文件、收藏状态不迁移。
- 删除模型测试、README 模型章节和构建说明。

## Risks / Trade-offs

- **本地识别失败无模型兜底** → 用户体验为重新书写/手动输入；多字失败直接报错。
- **旧 API Key 清理** → 用确认框和用户名匹配避免误删；清理失败提示并下次重试。
- **依赖清理不彻底** → 构建/测试可能仍引用 httpx/keyring；用全量测试和 import 检查确认。
- **规格删除范围大** → 用 `openspec validate --strict` 和归档后检查确保没有悬空模型要求。
- **图片准备移除** → 需确认本地多字 source PNG 仍由 `render_strokes/segment_strokes` 生成。
- **切分过碎** → 直接错误，不再有继续路径；需在 README/UI 说明。

## Migration Plan

1. 删除模型基础设施和依赖，简化错误/校验。
2. 增加旧 config/API Key 检测、确认和清理。
3. 简化 `LookupService`、Worker 和本地多字路径。
4. 删除 MainWindow/CandidatePanel/SettingsDialog 的模型 UI。
5. 更新规格、测试和 README。
6. 更新锁文件，跑全量测试和 exe smoke。

回滚：恢复模型模块、设置字段和模型按钮；本地数据/TSV 不受影响。

## Open Questions

无阻塞问题。多字切分过碎直接报错，不提供模型继续路径。
