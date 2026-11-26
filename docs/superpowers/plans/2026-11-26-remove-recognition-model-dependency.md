# 识别去模型依赖 Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** 让 Windows Ink 本地识别成为唯一默认识别路径，把 VLM 降级为用户显式点击的单字/多字增强。

**Architecture:** `RecognitionWorker` 单字只产出本地候选；`lookup_multi` 本地失败抛 `LocalMultiRecognitionError`，不自动 VLM；新增手动 `lookup_multi_with_model`。`MainWindow` 移除模型配置门禁，新增查询旁的“模型识别”按钮，`CandidatePanel` 的“模型再找找”未配置时显示但禁用。重试只重查已确认字。

**Tech Stack:** Python 3.10、PySide6、pytest、Windows Ink。

**Spec:** `docs/superpowers/specs/2026-11-26-remove-recognition-model-dependency-design.md`（行为契约见 `openspec/changes/remove-recognition-model-dependency/`）

## Global Constraints

- 未配置模型时仍可启动、本地单字识别、本地多字识别和本地查询。
- 单字不自动调用模型；多字本地失败不自动 VLM。
- 单字“模型再找找”和多字“模型识别”始终显示；未配置时禁用。
- 多字模型按钮放在查询按钮旁；只有多字本地失败且模型已配置时启用。
- 手动模型保留 60 秒超时、取消、候选合并和来源标注。
- 重试只重查已有确认字；没有确认字时不调用模型。
- 不改本地字库释义、TSV 格式、Windows Ink/切分算法。
- 所有测试、ruff、mypy 必须通过。

## Review Focus

1. 未配置模型时，单字查询、多字查询、启动都不能被模型门禁阻断。
2. 单字本地唯一/多候选/空候选都不得自动调用 `recognize_image`；手动路径仍按 60 秒。
3. 多字本地成功不调用 VLM；本地失败不自动 VLM，只有点击按钮才调用整图模型。
4. 模型按钮在未配置时可见但禁用；配置后单字可用，多字仅失败后可用；运行中禁用。
5. 重试没有确认字时不能偷偷调用模型；有确认字时只查本地。
6. 多字失败状态、清空/新查询/设置保存后的按钮状态不能残留旧图或旧失败状态。

---

### Task 1: 服务层本地-only 与显式多字模型

**Files:**
- Modify: `src/mobian/core/errors.py`
- Modify: `src/mobian/services/lookup_service.py`
- Test: `tests/services/test_lookup_service.py`
- Test: `tests/integration/test_end_to_end.py`

**Interfaces:**
- Add `LocalMultiRecognitionError(UserFacingError)` with message `"多字本地识别失败，可手动使用模型识别"`.
- Add `LookupService.lookup_multi_with_model(png: bytes) -> list[LookupItem]`.
- `LookupService.lookup_multi` raises `LocalMultiRecognitionError` on local plan/empty-group failure.
- `LookupService.recognize_single` returns only `recognize_local`.
- Remove `LookupService.lookup_single`, `AUTO_MODEL_TIMEOUT`, and `auto_model_timeout` constructor parameter.

- [ ] **Step 1: 写失败测试**

```python
def test_lookup_multi_local_failure_does_not_call_vlm():
    client = FakeClient()
    service = LookupService(client, local_recognizer=FakeLocal([]), prepare=lambda p: p)
    with pytest.raises(LocalMultiRecognitionError):
        service.lookup_multi(b"png", [[(1, 1, .5)]], (200, 100))
    assert client.recognize_seen == []
    assert client.seen == []
```

```python
def test_lookup_multi_with_model_is_explicit():
    client = FakeClient()
    service = LookupService(client, local_recognizer=FakeLocal([]), prepare=lambda p: p)
    items = service.lookup_multi_with_model(b"png")
    assert items
    assert client.seen
```

```python
def test_recognize_single_stays_local_even_when_ambiguous():
    client = FakeClient()
    service = LookupService(
        client, local_recognizer=FakeInk([[Candidate("甲", 1.0)], [Candidate("乙", .6)]]),
    )
    result = service.recognize_single(b"png", [[(1, 1, .5)]])
    assert [c.char for c in result.candidates] == ["甲", "乙"]
    assert client.recognize_seen == []
```

- [ ] **Step 2: 运行确认失败**

Run: `uv run pytest tests/services/test_lookup_service.py -q -k "multi_local_failure or multi_with_model or recognize_single_stays"`
Expected: FAIL，新错误/方法不存在或旧路径仍调用模型。

- [ ] **Step 3: 实现服务**

- `lookup_multi`：`plan is None` 或任一组无候选时抛 `LocalMultiRecognitionError`；保留 `TooManySegmentsError`。
- `lookup_multi_with_model` 调用现有整图 VLM 逻辑并返回 `model-unverified` items；警告文案改为“已使用模型识别”类。
- `recognize_single` 直接返回 `recognize_local`；删除 `lookup_single`。
- 删除 `AUTO_MODEL_TIMEOUT`/`auto_model_timeout`；保留 `MANUAL_MODEL_TIMEOUT`。
- 更新所有调用点和旧测试断言。

- [ ] **Step 4: 运行确认通过**

Run: `uv run pytest tests/services/test_lookup_service.py tests/integration/test_end_to_end.py -q`
Expected: PASS。

- [ ] **Step 5: 提交**

```bash
git add src/mobian/core/errors.py src/mobian/services/lookup_service.py tests/services/test_lookup_service.py tests/integration/test_end_to_end.py
git commit -m "refactor: make recognition local by default"
```

---

### Task 2: 单字 Worker 与 CandidatePanel 可用性

**Files:**
- Modify: `src/mobian/ui/worker.py`
- Modify: `src/mobian/ui/candidate_panel.py`
- Test: `tests/ui/test_main_window.py`

**Interfaces:**
- `RecognitionWorker._run` non-existing path emits `localCandidatesReady` and finishes; no `modelStarted`/auto model.
- `LookupWorker` default single-model branch is removed; single lookup only comes from `RecognitionWorker` or a job.
- `CandidatePanel.set_model_available(available: bool) -> None`; `set_busy` respects availability.
- `CandidatePanel.model_button` remains visible; unavailable -> disabled + tooltip.

- [ ] **Step 1: 写失败测试**

```python
def test_recognition_worker_local_multiple_never_starts_model(qtbot):
    service = PlanService([Candidate("甲", 1.0), Candidate("乙", .6)])
    worker = RecognitionWorker(service, b"png", strokes=[[(1, 1, .5)]])
    local, model = [], []
    worker.localCandidatesReady.connect(local.append)
    worker.modelStarted.connect(lambda: model.append(True))
    worker.start()
    assert worker.wait(2.0)
    assert local and local[0].candidates
    assert not model
    assert service.model_calls == 0
```

```python
def test_candidate_model_button_disabled_when_unavailable(qtbot):
    panel = CandidatePanel()
    panel.set_candidates([Candidate("甲", 1.0, source="local")])
    panel.set_model_available(False)
    assert panel.model_button.isVisible()
    assert not panel.model_button.isEnabled()
```

- [ ] **Step 2: 运行确认失败**

Run: `uv run pytest tests/ui/test_main_window.py -q -k "recognition_worker_local or model_button_disabled"`
Expected: FAIL。

- [ ] **Step 3: 实现 Worker/面板**

- `RecognitionWorker` 单字分支只走 plan/local，不调用 `modelStarted`/`_model_with_deadline`；`existing_candidates` 手动路径保持 60 秒。
- `LookupWorker` 删除默认单字 `lookup_single` 分支；保留 job 和 multi 路径。
- 删除自动超时分支和相关 fake 断言。
- `CandidatePanel` 增加 `_model_available` 和 `set_model_available`；`set_busy` 使用 `available and not busy`；tooltip 未配置时提示设置。
- `set_model_pending` 仍允许取消手动模型。

- [ ] **Step 4: 运行确认通过**

Run: `uv run pytest tests/ui/test_main_window.py -q`
Expected: PASS。

- [ ] **Step 5: 提交**

```bash
git add src/mobian/ui/worker.py src/mobian/ui/candidate_panel.py tests/ui/test_main_window.py
git commit -m "refactor: make single recognition local-only"
```

---

### Task 3: MainWindow 查询、多字失败与手动模型按钮

**Files:**
- Modify: `src/mobian/ui/main_window.py`
- Test: `tests/ui/test_main_window.py`
- Test: `tests/integration/test_end_to_end.py`

**Interfaces:**
- `_on_query` no model-config gate; saves `_query_png` for multi.
- Add `model_fallback_button` immediately after `query_button`; text “模型识别”; always visible, initially disabled.
- `_on_failed` handles `LocalMultiRecognitionError`: no modal; status message; `_multi_failed_png = _query_png`; enable button only if configured.
- `_on_retry`: only `confirmed_char` path; else status “无法重试，请重新书写或手动输入” and return.
- Multi model click calls `service.lookup_multi_with_model(_multi_failed_png)` through `LookupWorker`.

- [ ] **Step 1: 写失败测试**

```python
def test_query_without_model_config_still_runs_local(qtbot):
    window = make_window(configured=False, local_result=Candidate("甲", 1.0))
    window.canvas.begin_stroke(10, 10, .5)
    window.canvas.extend_stroke(20, 20, .5)
    window.canvas.end_stroke()
    window._on_query()
    wait_until(lambda: window.candidate_panel.isVisible())
    assert window._candidate_texts()
```

```python
def test_multi_local_failure_enables_model_button_only_when_configured(qtbot):
    window = make_window(configured=True, multi_error=LocalMultiRecognitionError())
    window._query_mode = "multi"
    window._query_png = b"png"
    window._multi_failed_png = None
    window._on_failed(LocalMultiRecognitionError())
    assert window._worker is None
    assert window.model_fallback_button.isEnabled()
    assert window._multi_failed_png == b"png"
```

```python
def test_retry_without_confirmed_char_does_not_start_worker(qtbot):
    window = make_window(...)
    window._items = [LookupItem(entry=None, error=UserFacingError("x"), source_png=b"png")]
    window._on_retry(0)
    assert window._worker is None
```

- [ ] **Step 2: 运行确认失败**

Run: `uv run pytest tests/ui/test_main_window.py tests/integration/test_end_to_end.py -q -k "without_model or multi_local_failure or retry_without"`
Expected: FAIL。

- [ ] **Step 3: 实现 MainWindow**

- 删除 `_on_query` 的 `is_configured` 拦截；多字分支设置 `_query_png=png`，重置 `_multi_failed_png`/按钮。
- 增加 `model_fallback_button` 到 mode row，初始禁用；模型配置状态由 `settings_service.is_configured()` 决定。
- `_on_local_candidates` 文案改为本地选择/手动输入；不再说自动等待模型。
- `_on_model_started` 简化为手动模型提示（60 秒）；移除自动 15 秒分支。
- `_on_failed` 对 `LocalMultiRecognitionError` 不弹框，设置失败状态；其他错误保持现有行为；`TooManySegmentsError` 保持。
- `_on_multi_model_requested` 校验配置和失败图；运行中禁用按钮，调用 `lookup_multi_with_model`；成功后清理失败状态。
- `_on_retry` 只处理 `confirmed_char`；无确认字直接提示，不创建 worker。
- 新查询、清空、成功结果和设置重建时更新/重置按钮状态。

- [ ] **Step 4: 运行确认通过**

Run: `uv run pytest tests/ui/test_main_window.py tests/integration/test_end_to_end.py -q`
Expected: PASS。

- [ ] **Step 5: 提交**

```bash
git add src/mobian/ui/main_window.py tests/ui/test_main_window.py tests/integration/test_end_to_end.py
git commit -m "feat: make model recognition optional"
```

---

### Task 4: 启动、设置与模型按钮同步

**Files:**
- Modify: `src/mobian/app.py`
- Modify: `src/mobian/ui/main_window.py`
- Test: `tests/test_app.py`
- Test: `tests/ui/test_main_window.py`

**Interfaces:**
- `app.py` no “请配置模型” startup warning; no config query gate.
- `MainWindow` syncs `CandidatePanel.set_model_available` and multi button state at startup, after settings rebuild, and after candidate display.
- Settings save refreshes model availability without requiring restart.

- [ ] **Step 1: 写失败测试**

```python
def test_app_starts_without_model_configuration(qtbot):
    window = make_app_window(configured=False)
    assert window.query_button.isEnabled()
    assert not window.candidate_panel.model_button.isEnabled()
    assert "请先在设置中配置模型端点" not in window.statusBar().currentMessage()
```

```python
def test_model_configuration_change_enables_buttons(qtbot):
    window = make_window(configured=False)
    window.settings_service.configured = True
    window._rebuild_lookup()
    assert window.candidate_panel.model_button.isEnabled()
    assert not window.model_fallback_button.isEnabled()  # no multi failure
```

- [ ] **Step 2: 运行确认失败**

Run: `uv run pytest tests/test_app.py tests/ui/test_main_window.py -q -k "without_model or configuration_change"`
Expected: FAIL。

- [ ] **Step 3: 实现启动/设置同步**

- `app.py` 只在 Windows Ink 不可用时增加能力提示；不因 `is_configured` 添加启动错误。
- `MainWindow` 初始化时设置 `candidate_panel.set_model_available(self.settings_service.is_configured())`，多字按钮按配置/失败状态初始化。
- `_rebuild_lookup` 后重新同步按钮；保留/重置 `_multi_failed_png` 按设计。
- `_on_local_candidates`/`_on_candidates`/`_on_finished` 更新可用性。

- [ ] **Step 4: 运行确认通过**

Run: `uv run pytest tests/test_app.py tests/ui/test_main_window.py -q`
Expected: PASS。

- [ ] **Step 5: 提交**

```bash
git add src/mobian/app.py src/mobian/ui/main_window.py tests/test_app.py tests/ui/test_main_window.py
git commit -m "feat: make model configuration optional"
```

---

### Task 5: 文档、集成门禁与 exe smoke

**Files:**
- Modify: `README.md`
- Test: `tests/integration/test_end_to_end.py`
- Verify: full project / exe

**Interfaces:**
- README documents local-only default, optional model buttons, no-config startup, multi failure behavior, 60s manual timeout, and retry behavior.
- Integration tests prove no automatic model calls and manual multi model path.

- [ ] **Step 1: 更新/补集成测试**

- 无模型配置时单字本地查询成功。
- 单字本地多候选/空候选不调用 `recognize_image`。
- 多字本地失败返回 `LocalMultiRecognitionError`，不调用 VLM。
- 多字手动模型按钮才调用 `lookup_multi_with_model`。
- 重试无确认字不调用模型；有确认字只查本地。

- [ ] **Step 2: 更新 README**

记录：

```text
识别默认本地；模型配置可选
单字“模型再找找”未配置禁用；配置后手动触发
多字“模型识别”在查询旁；仅失败且配置后启用
未配置模型可启动/本地查询；多字本地失败不会自动 VLM
手动模型 60 秒；重试只重查已确认字
```

- [ ] **Step 3: 全量门禁**

```powershell
uv run pytest
uv run ruff check .
uv run mypy src
```

- [ ] **Step 4: exe smoke**

构建 exe，验证：

- 未配置模型（或临时空配置）时启动、本地单字/多字查询可用；
- 单字本地候选不自动请求模型；
- 多字本地失败不自动 VLM；
- 配置模型后，单字/多字模型按钮可手动触发；
- 不声称真实 Ink/VLM 交互成功，除非实际运行。

- [ ] **Step 5: 提交**

```bash
git add README.md tests/integration/test_end_to_end.py
git commit -m "docs: document local-first recognition"
```

## Workflow follow-up

- 评审通过后归档 `remove-recognition-model-dependency`，并确认主 specs 已更新。
- 先归档/同步已完成的字库变更，避免多个未归档 change 同时修改 `character-lookup`。
