# 完全移除大模型依赖 Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** 把程序变成完全本地的手写查询工具，删除全部模型识别、模型设置、网络依赖和密钥存储，并清理旧模型数据。

**Architecture:** Windows Ink 本地识别 → 本地字库 → TSV 生词本。服务、Worker、UI 删除所有模型分支；设置页只保留生词本路径；首次启动检测并清理旧 config/API Key；删除 LLMClient/SecretStore/httpx/keyring。

**Tech Stack:** Python 3.10、PySide6、pytest、Windows Ink、Windows Credential Manager（ctypes）。

**Spec:** `docs/superpowers/specs/2026-11-26-remove-all-model-dependencies-design.md`

## Global Constraints

- 删除所有模型识别、模型按钮、模型超时/取消、VLM 回退。
- 单字只展示本地候选；空候选手动输入。
- 多字只本地识别；本地失败/切分过碎直接错误，不提供模型继续。
- 设置页只保留生词本路径；删除 Base URL、模型名、API Key、连接测试。
- 旧 config 模型字段和 Windows 凭据管理器旧 Key 按确认清理；取消后下次再问。
- 凭据清理只删 `mobian`/`api-key`，校验 `UserName == "api-key"`，不读取/记录 Key 值。
- 不删除其他应用/用户凭据，不阻塞启动。
- 保留本地字库、TSV、source PNG 和收藏星标。
- 全量测试、ruff、mypy 必须通过。

## Review Focus

1. 单字/多字任何路径都不能再隐式或手动调用模型。
2. 多字本地失败和切分过碎是否直接本地报错，没有“继续模型识别”。
3. 设置页是否只剩生词本路径，旧模型字段不会让启动失败。
4. 旧 config/Key 清理是否只在确认后执行，取消后下次仍提示，失败不阻塞。
5. 凭据清理是否只匹配 `mobian`/`api-key`，不会误删其他凭据或记录 Key。
6. 本地识别、字库、TSV、收藏星标是否保持不变。

---

### Task 1: 服务与 Worker 本地-only

**Files:**
- Modify: `src/mobian/services/lookup_service.py`
- Modify: `src/mobian/ui/worker.py`
- Modify: `src/mobian/infra/image_renderer.py`
- Test: `tests/services/test_lookup_service.py`
- Test: `tests/ui/test_main_window.py`

**Interfaces:**
- `LookupService` no longer accepts `client`.
- Remove `recognize_with_model`, `_model_recognize`, `lookup_multi_with_model`, `_lookup_multi_vlm`, `lookup_segments`, `prepare`, model timeout params.
- `RecognitionWorker` removes `existing_candidates`, `modelStarted`, `_model_with_deadline`.
- `LookupWorker` removes `segments`/VLM branch.
- `prepare_for_model` removed; `render_strokes`/local segmentation remain.

- [ ] **Step 1: 写失败测试**

```python
def test_lookup_service_constructs_without_model_client():
    service = LookupService(local_recognizer=FakeLocal([local_candidate("甲")]))
    assert service is not None


def test_multi_local_failure_is_local_error():
    service = LookupService(local_recognizer=FakeLocal([]))
    with pytest.raises(LocalMultiRecognitionError):
        service.lookup_multi(b"png", [[(1, 1, .5)]], (200, 100))
```

```python
def test_recognition_worker_has_no_model_signal(qtbot):
    worker = RecognitionWorker(PlanService([Candidate("甲", 1.0)]), b"png", strokes=[[(1, 1, .5)]])
    assert not hasattr(worker, "modelStarted")
```

- [ ] **Step 2: 运行确认失败**

Run: `uv run pytest tests/services/test_lookup_service.py tests/ui/test_main_window.py -q`
Expected: FAIL，旧模型接口/信号仍存在或构造签名不符。

- [ ] **Step 3: 实现本地-only 服务和 Worker**

- `LookupService` 删除模型方法/参数；本地多字失败直接抛本地错误。
- 保留本地 `build_recognition_plan`/`recognize_plan`。
- `RecognitionWorker` 只走 plan/local；`LookupWorker` 只支持 job/multi。
- 删除 `prepare_for_model` 和模型图片准备调用。
- 更新所有 fake、测试和调用点。

- [ ] **Step 4: 运行确认通过**

Run: `uv run pytest tests/services/test_lookup_service.py tests/ui/test_main_window.py -q`
Expected: PASS。

- [ ] **Step 5: 提交**

```bash
git add src/mobian/services/lookup_service.py src/mobian/ui/worker.py src/mobian/infra/image_renderer.py tests/services/test_lookup_service.py tests/ui/test_main_window.py
git commit -m "refactor: remove model recognition paths"
```

---

### Task 2: UI 与设置去模型化

**Files:**
- Modify: `src/mobian/ui/candidate_panel.py`
- Modify: `src/mobian/ui/main_window.py`
- Modify: `src/mobian/ui/settings_dialog.py`
- Modify: `src/mobian/services/settings_service.py`
- Modify: `src/mobian/infra/config_store.py`
- Modify: `src/mobian/app.py`
- Test: `tests/ui/test_main_window.py`
- Test: `tests/ui/test_settings_dialog.py`
- Test: `tests/test_app.py`

**Interfaces:**
- `CandidatePanel` removes model button/signals/pending.
- `MainWindow` removes model buttons/status and settings model UI.
- `Settings`/`AppConfig` only notebook_path.
- `SettingsService` no keyring/client/connection test.
- `app.py` no LLM client/config.

- [ ] **Step 1: 写失败测试**

```python
def test_settings_dialog_only_has_notebook_path(qtbot):
    dialog = SettingsDialog(FakeSettingsService())
    assert not hasattr(dialog, "base_url")
    assert not hasattr(dialog, "model")
    assert not hasattr(dialog, "api_key")
```

```python
def test_main_window_has_no_model_buttons(qtbot):
    window = make_window(qtbot)
    assert not hasattr(window, "model_fallback_button")
    assert not hasattr(window.candidate_panel, "model_button")
```

- [ ] **Step 2: 运行确认失败**

Run: `uv run pytest tests/ui tests/test_app.py -q`
Expected: FAIL，模型控件/字段仍存在。

- [ ] **Step 3: 实现 UI/设置简化**

- 删除 CandidatePanel 模型控件和 pending/available。
- 删除 MainWindow 模型按钮、模型状态、模型确认和 `_sync_model_availability`。
- SettingsDialog 只保留生词本路径和保存/取消。
- SettingsService/ConfigStore 只处理 notebook_path。
- app.py 删除 LLMConfig/LLMClient 构造；保留本地服务构造和本地错误提示。

- [ ] **Step 4: 运行确认通过**

Run: `uv run pytest tests/ui tests/test_app.py -q`
Expected: PASS。

- [ ] **Step 5: 提交**

```bash
git add src/mobian/ui/candidate_panel.py src/mobian/ui/main_window.py src/mobian/ui/settings_dialog.py src/mobian/services/settings_service.py src/mobian/infra/config_store.py src/mobian/app.py tests/ui tests/test_app.py
git commit -m "feat: remove model UI and settings"
```

---

### Task 3: 旧配置与旧 API Key 清理

**Files:**
- Create: `src/mobian/infra/legacy_cleanup.py`
- Modify: `src/mobian/app.py`
- Test: `tests/infra/test_legacy_cleanup.py`
- Test: `tests/test_app.py`

**Interfaces:**
- `has_legacy_config(path) -> bool`.
- `clean_legacy_config(path) -> None` removes only `base_url`/`model`, preserves `notebook_path` and unknown fields, atomic.
- `LegacyCredentialCleaner` (ctypes implementation plus injectable delete/read funcs) deletes `mobian`/`api-key@mobian` only when username is `api-key`; never returns/logs secret.
- `cleanup_legacy_model_data(...)` returns warnings/result; no-op when nothing exists.

- [ ] **Step 1: 写失败测试**

```python
def test_clean_legacy_config_preserves_notebook_path(tmp_path):
    path = tmp_path / "config.json"
    path.write_text('{"base_url":"u","model":"m","api_key":"k","notebook_path":"n"}', encoding="utf-8")
    clean_legacy_config(path)
    assert json.loads(path.read_text()) == {"notebook_path": "n"}
```

```python
def test_legacy_key_cleaner_only_deletes_mobian_api_key():
    backend = FakeCredentialBackend({"mobian": "api-key", "other": "user"})
    cleaner = LegacyCredentialCleaner(backend=backend)
    cleaner.delete_legacy_api_key()
    assert backend.deleted == ["mobian"]
```

- [ ] **Step 2: 运行确认失败**

Run: `uv run pytest tests/infra/test_legacy_cleanup.py tests/test_app.py -q`
Expected: FAIL，清理 API 不存在。

- [ ] **Step 3: 实现清理迁移**

- config：读取原始 JSON；无模型字段则 no-op；删除 `base_url`/`model`；保留其他键；临时文件 + `os.replace`。
- 凭据：`CredReadW` 检查 target 及 UserName；只删除匹配 `api-key`；`CredDeleteW`；缺失 no-op；失败返回 warning。
- 启动：`QApplication` 后检测旧配置/Key；有则 `QMessageBox.question` 确认；确认清理；取消保留；每次启动重新检测。
- `MOBIAN_SMOKE_TEST` 跳过交互并允许 fake cleaner。
- 不读取/记录 Key 值。

- [ ] **Step 4: 运行确认通过**

Run: `uv run pytest tests/infra/test_legacy_cleanup.py tests/test_app.py -q`
Expected: PASS；测试覆盖确认、取消、缺失、失败、用户名不匹配。

- [ ] **Step 5: 提交**

```bash
git add src/mobian/infra/legacy_cleanup.py src/mobian/app.py tests/infra/test_legacy_cleanup.py tests/test_app.py
git commit -m "feat: clean legacy model configuration"
```

---

### Task 4: 删除模型模块、依赖和文档

**Files:**
- Delete: `src/mobian/infra/llm_client.py`
- Delete: `src/mobian/infra/secret_store.py`
- Delete: model-specific tests
- Modify: `pyproject.toml`
- Modify: `uv.lock`
- Modify: `core/errors.py`
- Modify: `core/validation.py`
- Modify: `README.md`
- Modify: OpenSpec specs/artifacts

- [ ] **Step 1: 删除模型模块和依赖**

删除 LLMClient/SecretStore 及测试；`pyproject.toml` 移除 `httpx`/`keyring`；运行 `uv lock`/`uv sync` 更新锁文件。验证 `rg` 无生产引用。

- [ ] **Step 2: 清理错误/校验**

删除 HTTP/API 错误映射、密钥脱敏、模型 JSON 输出解析；保留本地字符校验。用单元测试验证本地错误和字符校验。

- [ ] **Step 3: 更新文档和规格**

README 只描述本地识别、本地字库、TSV、设置路径和旧模型清理；删除模型配置/连接测试/网络说明。确认 `model-connection` 能力移除和主 specs 无模型要求。

- [ ] **Step 4: 运行局部门禁**

```powershell
uv run pytest
uv run ruff check .
uv run mypy src
```

Expected: PASS。

- [ ] **Step 5: 提交**

```bash
git add -A
git commit -m "refactor: remove all model dependencies"
```

---

### Task 5: 打包与最终 smoke

**Files:**
- Verify: full project / exe

- [ ] **Step 1: 构建 exe**

按 README 构建；确认不再收集 httpx/keyring/模型模块。

- [ ] **Step 2: smoke**

验证：

- 无模型设置也能启动；
- 单字本地候选和手动输入；
- 多字本地成功/失败；
- 设置页只有生词本路径；
- 首次启动旧模型配置/Key 确认清理；
- 不声称未实际运行的交互。

- [ ] **Step 3: 最终提交**

```bash
git add README.md
git commit -m "docs: document local-only application"
```

## Workflow follow-up

- 评审通过后归档 `remove-all-model-dependencies`。
- 归档后检查 `model-connection` 是否留下空 capability；如是，删除空 spec 或记录历史说明。
- 旧系统凭据清理已包含；其他应用凭据不受影响。
