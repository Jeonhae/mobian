# 本地识别渐进展示 Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** 让单字手写识别先展示 Windows Ink 本地候选，再在后台用 VLM 补充；自动补充严格 15 秒超时，支持取消和补充期间选择本地候选。

**Architecture:** 把 `LookupService` 拆成本地阶段和模型阶段；`RecognitionWorker` 用 `localCandidatesReady`/`modelStarted`/`candidatesReady` 报告进度；`MainWindow` 立即显示本地候选并维护 pending 状态；`CandidatePanel` 在 pending 时提供取消入口。合并规则、来源标注、多字流程保持不变。

**Tech Stack:** Python 3.10、PySide6、pytest、pytest-qt、Windows Ink（WinRT）、现有 OpenAI 兼容视觉模型。

**Spec:** `docs/superpowers/specs/2026-11-24-responsive-local-recognition-design.md`

## Global Constraints

- Windows 10/11；PySide6；Python 3.10；目标机需安装中文手写语言包。
- 自动模型补充超时固定为 **15 秒**；手动“模型再找找”超时 **60 秒**。
- 取消是逻辑取消：停止等待并丢弃结果，不强制中断底层 HTTP。
- 保留候选合并规则：本地优先、按字去重、最多 3 个、模型有效时至少 1 个模型席位。
- 多字模式不调用 Windows Ink；单字配置门禁不绕过。
- 不新增运行时依赖。
- 所有测试先失败再实现；每个任务完成后运行对应测试并提交。

## Review Focus

1. 用户先点本地候选、模型随后返回时，晚到结果不得覆盖释义流程或候选状态。
2. 本地无候选且模型超时/取消时，查询按钮、手动输入和取消入口必须恢复。
3. 本地有候选但模型超时/失败时，本地候选不能被清空。
4. 本地唯一候选不得启动模型；多字不得启动本地识别。
5. 本地阶段 warning（Windows Ink 不可用）经过模型成功/失败后仍要保留。

## File Structure

- `src/mobian/services/lookup_service.py`：本地/模型两阶段 API、timeout、warning 合并。
- `src/mobian/infra/llm_client.py`：`recognize_image` 单次 timeout。
- `src/mobian/ui/worker.py`：渐进信号和两阶段执行。
- `src/mobian/ui/candidate_panel.py`：模型 pending 状态和取消文案。
- `src/mobian/ui/main_window.py`：本地候选先显示、pending 状态、选择/取消并发处理。
- `tests/services/test_lookup_service.py`：服务层 TDD。
- `tests/infra/test_llm_client.py`：HTTP timeout 传递。
- `tests/ui/test_main_window.py`：worker 和主窗口行为。
- `tests/ui/test_candidate_panel.py`：候选面板 pending 状态。
- `tests/integration/test_end_to_end.py`：两阶段集成。
- `README.md`：用户可见行为说明。

---

### Task 1: 服务层两阶段 API 与 warning 合并

**Files:**
- Modify: `src/mobian/services/lookup_service.py`
- Test: `tests/services/test_lookup_service.py`

**Interfaces:**
- `LookupService.__init__(..., auto_model_timeout: float = 15.0, manual_model_timeout: float = 60.0)`
- `recognize_local(strokes: Sequence[Stroke] | None) -> RecognitionResult`
- `recognize_with_model(png: bytes, existing_candidates: list[Candidate], *, timeout: float | None = None, warning: str | None = None) -> RecognitionResult`
- 保留 `recognize_single(png, strokes=None) -> RecognitionResult` 的既有异常行为。

- [ ] **Step 1: 写失败测试**

在 `tests/services/test_lookup_service.py` 的 `FakeClient` 中把 `recognize_image` 改为接受并记录 timeout：

```python
def recognize_image(self, png, timeout=None):
    self.recognize_seen.append(png)
    self.recognize_timeouts.append(timeout)
    return '{"candidates":[{"char":"甲","confidence":0.9},{"char":"乙","confidence":0.1}]}'
```

初始化 `self.recognize_timeouts = []`。所有在测试中重写 `recognize_image` 的 fake 也必须接受 `timeout=None`，否则 `recognize_with_model` 传入 timeout 时会 TypeError。追加测试：

```python
def test_recognize_local_returns_candidates_without_model():
    local = FakeLocal([local_candidate("甲"), local_candidate("乙")])
    client = FakeClient()
    service = LookupService(client, local_recognizer=local, prepare=lambda p: p)
    result = service.recognize_local([[(1.0, 1.0, 0.5)]])
    assert [c.char for c in result.candidates] == ["甲", "乙"]
    assert client.recognize_seen == []


def test_recognize_local_warns_without_model_when_unavailable():
    local = FakeLocal(error=LocalRecognizerUnavailable("未安装中文手写语言包"))
    client = FakeClient()
    service = LookupService(client, local_recognizer=local, prepare=lambda p: p)
    result = service.recognize_local([[(1.0, 1.0, 0.5)]])
    assert result.candidates == []
    assert result.warning == "未安装中文手写语言包"
    assert client.recognize_seen == []


def test_recognize_with_model_forwards_timeout():
    service = LookupService(
        FakeClient(), auto_model_timeout=15.0, prepare=lambda p: p
    )
    service.recognize_with_model(
        b"png", [local_candidate("甲")], timeout=15.0
    )
    assert service.client.recognize_timeouts == [15.0]


def test_recognize_with_model_timeout_keeps_existing_and_warning():
    existing = [local_candidate("甲")]

    class TimeoutClient(FakeClient):
        def recognize_image(self, png, timeout=None):
            raise UserFacingError("请求超时")

    service = LookupService(TimeoutClient(), prepare=lambda p: p)
    result = service.recognize_with_model(b"png", existing, timeout=15.0)
    assert [c.char for c in result.candidates] == ["甲"]
    assert result.warning


def test_recognize_with_model_failure_without_existing_returns_warning():
    class TimeoutClient(FakeClient):
        def recognize_image(self, png, timeout=None):
            raise UserFacingError("请求超时")

    service = LookupService(TimeoutClient(), prepare=lambda p: p)
    result = service.recognize_with_model(b"png", [], timeout=15.0)
    assert result.candidates == []
    assert result.warning


def test_recognize_with_model_preserves_local_warning():
    service = LookupService(FakeClient(), prepare=lambda p: p)
    result = service.recognize_with_model(
        b"png", [local_candidate("甲")], warning="本地识别不可用"
    )
    assert "本地识别不可用" in result.warning
```

- [ ] **Step 2: 运行确认失败**

Run: `uv run pytest tests/services/test_lookup_service.py -q`
Expected: FAIL，`recognize_local` 不存在或 timeout 不被接受。

- [ ] **Step 3: 实现**

在 `lookup_service.py` 增加模块常量：

```python
AUTO_MODEL_TIMEOUT = 15.0
MANUAL_MODEL_TIMEOUT = 60.0
```

构造函数保存 `auto_model_timeout` 和 `manual_model_timeout`。实现：

```python
def recognize_local(
    self, strokes: Sequence[Stroke] | None
) -> RecognitionResult:
    started = time.perf_counter()
    candidates, warning = self._local_recognize(strokes)
    log_timing(
        "local_recognize",
        (time.perf_counter() - started) * 1000,
        candidates=len(candidates),
        warned=bool(warning),
    )
    return RecognitionResult(candidates, warning=warning)
```

`_model_recognize` 增加 `timeout` 参数，并把 `timeout` 传给 `client.recognize_image`。`recognize_with_model` 改为接受 `timeout`/`warning`；模型失败时返回 `RecognitionResult(existing_candidates, warning=...)`，没有 existing 时返回空候选 + warning，不再抛出模型错误。用简单的 `_combine_warnings` 保留本地 warning 和模型 warning（相同文本不重复）。

`recognize_single` 改用 `recognize_local()`，但保留其现有行为：本地唯一候选直接返回；本地无候选且模型失败时仍抛 `UserFacingError`。

- [ ] **Step 4: 运行确认通过**

Run: `uv run pytest tests/services/test_lookup_service.py -q`
Expected: PASS。

- [ ] **Step 5: 提交**

```bash
git add src/mobian/services/lookup_service.py tests/services/test_lookup_service.py
git commit -m "feat: split local and model recognition stages"
```

---

### Task 2: LLMClient 单次识别 timeout

**Files:**
- Modify: `src/mobian/infra/llm_client.py`
- Test: `tests/infra/test_llm_client.py`

**Interfaces:**
- `LLMClient.recognize_image(png: bytes, *, timeout: float | None = None) -> str`

- [ ] **Step 1: 写失败测试**

在 `tests/infra/test_llm_client.py` 追加：

```python
def test_recognize_image_uses_given_timeout():
    seen = {}

    def handler(request):
        seen["timeout"] = request.extensions["timeout"]
        return httpx.Response(200, json={"choices": [{"message": {"content": "{}"}}]})

    make_client(handler).recognize_image(PNG, timeout=15.0)
    assert seen["timeout"]["read"] == 15.0
```

- [ ] **Step 2: 运行确认失败**

Run: `uv run pytest tests/infra/test_llm_client.py -q -k recognize_image`
Expected: FAIL，`recognize_image()` 不接受 timeout。

- [ ] **Step 3: 实现**

把 `recognize_image` 签名改为 `def recognize_image(self, png: bytes, *, timeout: float | None = None) -> str:`，在 `_post(...)` 调用中传 `timeout=timeout`。不改变现有默认调用行为。

- [ ] **Step 4: 运行确认通过**

Run: `uv run pytest tests/infra/test_llm_client.py -q -k recognize_image`
Expected: PASS。

- [ ] **Step 5: 提交**

```bash
git add src/mobian/infra/llm_client.py tests/infra/test_llm_client.py
git commit -m "feat: allow per-request recognition timeout"
```

---

### Task 3: RecognitionWorker 渐进信号

**Files:**
- Modify: `src/mobian/ui/worker.py`
- Test: `tests/ui/test_main_window.py`

**Interfaces:**
- `RecognitionWorker.localCandidatesReady = Signal(object)`
- `RecognitionWorker.modelStarted = Signal()`
- 初始查询使用 `service.recognize_local()`；本地唯一候选后直接发最终结果。
- 本地多/空候选使用 `service.recognize_with_model(..., timeout=service.auto_model_timeout, warning=local.warning)`。
- `existing_candidates` 非空时使用 `service.manual_model_timeout`。

- [ ] **Step 1: 写失败测试并更新旧 fake**

更新 `FakeRecognition` 和 worker 测试 fake，使它们实现 `recognize_local`/`recognize_with_model`；旧 `recognize_single` 测试 fake 可以保留但不能作为新 worker 路径。追加：

```python
def test_recognition_worker_emits_local_before_model(qtbot):
    gate = threading.Event()

    class Service:
        auto_model_timeout = 15.0
        manual_model_timeout = 60.0

        def recognize_local(self, strokes):
            return RecognitionResult([
                Candidate("甲", 1.0, source="local"),
                Candidate("乙", 0.6, source="local"),
            ])

        def recognize_with_model(self, png, existing, *, timeout=None, warning=None):
            gate.wait(2)
            return RecognitionResult(existing)

    worker = RecognitionWorker(Service(), b"png", strokes=[[(1.0, 1.0, 0.5)]])
    order = []
    worker.localCandidatesReady.connect(lambda r: order.append("local"))
    worker.modelStarted.connect(lambda: order.append("model"))
    worker.candidatesReady.connect(lambda r: order.append("final"))
    worker.start()
    qtbot.waitUntil(lambda: "model" in order, timeout=2000)
    assert order[:2] == ["local", "model"]
    gate.set()
    qtbot.waitUntil(lambda: "final" in order, timeout=2000)


def test_recognition_worker_unique_local_skips_model(qtbot):
    class Service:
        auto_model_timeout = 15.0
        manual_model_timeout = 60.0

        def recognize_local(self, strokes):
            return RecognitionResult([Candidate("甲", 1.0, source="local")])

        def recognize_with_model(self, *args, **kwargs):
            raise AssertionError("unique local must not call model")

    worker = RecognitionWorker(Service(), b"png")
    model_started = []
    worker.modelStarted.connect(lambda: model_started.append(True))
    with qtbot.waitSignal(worker.finished, timeout=2000):
        worker.start()
    assert model_started == []


def test_recognition_worker_existing_candidates_uses_manual_timeout(qtbot):
    seen = []

    class Service:
        auto_model_timeout = 15.0
        manual_model_timeout = 60.0

        def recognize_with_model(self, png, existing, *, timeout=None, warning=None):
            seen.append(timeout)
            return RecognitionResult(existing)

    existing = [Candidate("甲", 1.0, source="local")]
    worker = RecognitionWorker(Service(), b"png", existing_candidates=existing)
    with qtbot.waitSignal(worker.finished, timeout=2000):
        worker.start()
    assert seen == [60.0]
```

再增加取消测试：本地候选已发出后调用 `worker.cancel()`，释放模型 gate，断言没有最终 `candidatesReady`，但 `finished` 仍发出。

- [ ] **Step 2: 运行确认失败**

Run: `uv run pytest tests/ui/test_main_window.py -q -k recognition_worker`
Expected: FAIL，缺少新信号或仍调用 `recognize_single`。

- [ ] **Step 3: 实现**

增加两个信号，并重写 `_run`：

```python
local = self.service.recognize_local(self.strokes)
if not self._cancelled:
    self.localCandidatesReady.emit(local)
if self._cancelled:
    return
if len(local.candidates) == 1:
    self.candidatesReady.emit(local)
    return
if not self._cancelled:
    self.modelStarted.emit()
result = self.service.recognize_with_model(
    self.png,
    local.candidates,
    timeout=self.service.auto_model_timeout,
    warning=local.warning,
)
if not self._cancelled:
    self.candidatesReady.emit(result)
```

`existing_candidates` 非空时代码路径：发 `modelStarted`，调用 `recognize_with_model(..., timeout=self.service.manual_model_timeout)`，发最终结果。保留 `failed`/`finished`、计时和取消检查；`finally` 始终发 `finished`。

- [ ] **Step 4: 运行确认通过**

Run: `uv run pytest tests/ui/test_main_window.py -q -k recognition_worker`
Expected: PASS。

- [ ] **Step 5: 提交**

```bash
git add src/mobian/ui/worker.py tests/ui/test_main_window.py
git commit -m "feat: stream local recognition results"
```

---

### Task 4: CandidatePanel pending 与取消入口

**Files:**
- Modify: `src/mobian/ui/candidate_panel.py`
- Test: `tests/ui/test_candidate_panel.py`

**Interfaces:**
- `CandidatePanel.set_model_pending(pending: bool) -> None`
- pending 时 `model_button.text() == "取消模型补充"`，点击仍发 `modelRequested`。
- pending 时非 busy 的候选按钮保持可点击；`set_busy(True)` 仍禁用所有控件。

- [ ] **Step 1: 写失败测试**

```python
def test_model_pending_changes_button_and_keeps_candidates_enabled(qtbot):
    panel = CandidatePanel()
    qtbot.addWidget(panel)
    panel.set_candidates([Candidate("龘", 1.0, source="local")])
    panel.set_model_pending(True)
    assert panel.model_button.text() == "取消模型补充"
    assert panel.candidate_buttons[0].isEnabled()
    with qtbot.waitSignal(panel.modelRequested, timeout=1000):
        panel.model_button.click()


def test_model_pending_false_restores_button(qtbot):
    panel = CandidatePanel()
    qtbot.addWidget(panel)
    panel.set_model_pending(True)
    panel.set_model_pending(False)
    assert panel.model_button.text() == "模型再找找"
```

- [ ] **Step 2: 运行确认失败**

Run: `uv run pytest tests/ui/test_candidate_panel.py -q`
Expected: FAIL，`set_model_pending` 不存在。

- [ ] **Step 3: 实现**

增加 `_model_pending` 状态和 `set_model_pending`：pending 时把按钮文字改为“取消模型补充”，tooltip 改为“停止等待后台模型结果”；否则恢复“模型再找找”和原 tooltip。`set_busy` 继续统一控制 enabled；不要在 `set_model_pending` 中强制启用 busy 控件。

- [ ] **Step 4: 运行确认通过**

Run: `uv run pytest tests/ui/test_candidate_panel.py -q`
Expected: PASS。

- [ ] **Step 5: 提交**

```bash
git add src/mobian/ui/candidate_panel.py tests/ui/test_candidate_panel.py
git commit -m "feat: add model supplement pending state"
```

---

### Task 5: MainWindow 本地候选先显示

**Files:**
- Modify: `src/mobian/ui/main_window.py`
- Test: `tests/ui/test_main_window.py`

**Interfaces:**
- `MainWindow._model_pending: bool`
- 连接 `RecognitionWorker.localCandidatesReady` 和 `modelStarted`。
- 本地候选展示后 `candidate_panel.set_busy(False)`；pending 状态由 `_on_model_started` 设置。

- [ ] **Step 1: 写失败测试并更新 FakeLookup**

把 `FakeLookup` 的识别入口改为：

```python
def recognize_local(self, strokes):
    self.recognize_strokes = strokes
    return RecognitionResult([
        Candidate("龘", 1.0, source="local"),
        Candidate("龖", 0.6, source="local"),
    ])

def recognize_with_model(self, png, existing_candidates, *, timeout=None, warning=None):
    self.model_retry_called = True
    self.model_retry_existing = existing_candidates
    return RecognitionResult(existing_candidates)
```

保留 `recognize_single` 仅给仍直接调用它的旧测试；新增测试：

```python
def test_local_candidates_visible_while_model_pending(qtbot):
    gate = threading.Event()

    class SlowLookup(FakeLookup):
        def recognize_with_model(self, png, existing, *, timeout=None, warning=None):
            self.model_retry_called = True
            gate.wait(2)
            return RecognitionResult(existing)

    lookup = SlowLookup()
    window = make_window(qtbot, lookup)
    draw_stroke(qtbot, window.canvas)
    window.query_button.click()
    qtbot.waitUntil(
        lambda: len(window.candidate_panel.candidate_buttons) == 2,
        timeout=2000,
    )
    assert "模型补充中" in window.statusBar().currentMessage()
    assert window.candidate_panel.candidate_buttons[0].isEnabled()
    gate.set()
    qtbot.waitUntil(lambda: window._worker is None, timeout=2000)


def test_local_empty_shows_model_pending_status(qtbot):
    gate = threading.Event()

    class EmptyLookup(FakeLookup):
        def recognize_local(self, strokes):
            return RecognitionResult([])

        def recognize_with_model(self, png, existing, *, timeout=None, warning=None):
            gate.wait(2)
            return RecognitionResult([])

    window = make_window(qtbot, EmptyLookup())
    draw_stroke(qtbot, window.canvas)
    window.query_button.click()
    qtbot.waitUntil(
        lambda: "模型识别中" in window.statusBar().currentMessage(),
        timeout=2000,
    )
    assert window.candidate_panel.isVisible()
    gate.set()
    qtbot.waitUntil(lambda: window._worker is None, timeout=2000)
```

- [ ] **Step 2: 运行确认失败**

Run: `uv run pytest tests/ui/test_main_window.py -q -k "local_candidates or local_empty"`
Expected: FAIL，worker 仍走 `recognize_single`，没有本地阶段信号。

- [ ] **Step 3: 实现**

在 `_launch_recognition` 连接新信号：

```python
worker.localCandidatesReady.connect(
    lambda result, w=worker: self._on_local_candidates(w, result)
)
worker.modelStarted.connect(
    lambda w=worker: self._on_model_started(w)
)
```

实现 `_on_local_candidates`：stale 守卫；`_candidates = list(result.candidates)`；清空 `_items`/结果面板；`set_candidates`；显示面板；`set_busy(False)`；有候选时状态“本地候选已显示，等待模型补充…”，无候选时“本地无候选，模型识别中…”，有 warning 时先显示 warning。

实现 `_on_model_started`：`_model_pending=True`；`candidate_panel.set_model_pending(True)`；状态按是否有候选显示“本地候选已显示，模型补充中（最长 15 秒）”或“模型识别中（最长 15 秒）”。

最终 `_on_candidates` 设置 `_model_pending=False`、`candidate_panel.set_model_pending(False)`，再按现有 warning/候选数量更新状态。

- [ ] **Step 4: 运行确认通过**

Run: `uv run pytest tests/ui/test_main_window.py -q -k "local_candidates or local_empty"`
Expected: PASS。

- [ ] **Step 5: 提交**

```bash
git add src/mobian/ui/main_window.py tests/ui/test_main_window.py
git commit -m "feat: show local candidates before model"
```

---

### Task 6: 补充期间的候选选择、取消与超时

**Files:**
- Modify: `src/mobian/ui/main_window.py`
- Test: `tests/ui/test_main_window.py`

**Interfaces:**
- `MainWindow._cancel_model_supplement() -> None`
- pending 时 `_on_model_requested` 取消；非 pending 时保持现有手动补找。
- pending 时 `_on_candidate_selected` 取消/忽略当前补充，再启动释义查询。
- `_on_finished` 清理 `_model_pending` 和面板 pending 状态。

- [ ] **Step 1: 写失败测试**

使用带 gate 的 `SlowLookup`；在本地候选出现、模型未返回时：

```python
def test_candidate_selected_during_pending_cancels_model(qtbot):
    gate = threading.Event()

    class SlowLookup(FakeLookup):
        def recognize_with_model(self, png, existing, *, timeout=None, warning=None):
            gate.wait(2)
            return RecognitionResult(existing)

    lookup = SlowLookup()
    window = make_window(qtbot, lookup)
    draw_stroke(qtbot, window.canvas)
    window.query_button.click()
    qtbot.waitUntil(
        lambda: len(window.candidate_panel.candidate_buttons) == 2,
        timeout=2000,
    )
    window.candidate_panel.candidate_buttons[0].click()
    qtbot.waitUntil(lambda: lookup.confirmed_chars == ["龘"], timeout=2000)
    gate.set()
    qtbot.waitUntil(lambda: window._worker is None, timeout=2000)
    assert lookup.confirmed_chars == ["龘"]
```

追加：

- `test_cancel_model_supplement_restores_query`：pending 时点击 `model_button`，断言状态包含“已取消模型补充”、查询按钮启用、候选仍在。
- `test_model_timeout_warning_keeps_local`：`recognize_with_model` 返回 `RecognitionResult(existing, warning="模型补充超时")`，等待最终状态包含“超时”，候选仍为本地候选。
- `test_cancel_without_local_keeps_manual_input`：本地空候选 pending 时取消，候选面板仍可见、手动输入可用。

- [ ] **Step 2: 运行确认失败**

Run: `uv run pytest tests/ui/test_main_window.py -q -k "pending or cancel_model or timeout_warning"`
Expected: FAIL，选候选仍提示“请等待当前查询完成”，模型按钮仍执行补找。

- [ ] **Step 3: 实现**

增加 `_cancel_model_supplement`：若当前 worker 是 `RecognitionWorker` 则 `cancel()`；清空 `_worker` 和 `_model_pending`；恢复 panel pending/busy、查询按钮；状态“已取消模型补充”。

`_on_model_requested` 开头处理 pending：调用取消并返回；否则维持现有手动补找和配置门禁。

`_on_candidate_selected` 开头：若 `_model_pending` 且当前 worker 是识别 worker，调用取消并继续启动 `LookupWorker`；否则保留“请等待当前查询完成”的防并发逻辑。最终 `_on_finished` 和 `_on_candidates` 都清理 `_model_pending`/panel pending。

- [ ] **Step 4: 运行确认通过**

Run: `uv run pytest tests/ui/test_main_window.py -q`
Expected: PASS。

- [ ] **Step 5: 提交**

```bash
git add src/mobian/ui/main_window.py tests/ui/test_main_window.py
git commit -m "feat: cancel model supplement on selection"
```

---

### Task 7: 集成、文档与完整门禁

**Files:**
- Modify: `tests/integration/test_end_to_end.py`
- Modify: `README.md`
- Verify: full project

**Interfaces:**
- 不新增生产接口；验证 Task 1–6 的组合行为。

- [ ] **Step 1: 增加集成测试**

在 `tests/integration/test_end_to_end.py` 增加一个 fake 本地识别器 + 阻塞模型客户端的测试：

```python
def test_local_stage_returns_before_model_is_called():
    calls = []

    class BlockingClient:
        def recognize_image(self, png, *, timeout=None):
            calls.append(timeout)
            raise AssertionError("local stage must not call the model")

        def lookup_text(self, char):
            raise AssertionError("not used")

    local = FakeLocal([Candidate("甲", 1.0, source="local"),
                       Candidate("乙", 0.6, source="local")])
    service = LookupService(
        BlockingClient(), prepare=lambda p: p, local_recognizer=local
    )
    result = service.recognize_local([[(1.0, 1.0, 0.5)]])
    assert [c.char for c in result.candidates] == ["甲", "乙"]
    assert calls == []
```

再增加模型超时测试：fake client 抛 `UserFacingError("请求超时")`，`recognize_with_model(..., timeout=15.0)` 返回现有本地候选 + warning。

- [ ] **Step 2: 更新 README**

说明：

- 本地候选先显示，模型在后台补充。
- 自动补充最多 15 秒；超时保留本地候选。
- 补充期间可直接点本地候选，选择即取消补充。
- “模型再找找”是 60 秒手动补找。
- 多字模式不变。

- [ ] **Step 3: 运行完整门禁**

Run:

```powershell
uv run pytest
uv run ruff check .
uv run mypy src
```

Expected: 全部通过，`mypy` 输出 `Success: no issues found`。

- [ ] **Step 4: 构建并手工 smoke**

Run: `powershell -ExecutionPolicy Bypass -File scripts/build.ps1`
Expected: 生成 `dist/mobian/mobian.exe`。

启动 exe，写一个字并查询：

- 本地候选应在模型返回前出现。
- 状态栏显示模型补充中。
- 点本地候选应立即进入释义查询，后续不覆盖。
- 点“取消模型补充”应恢复查询按钮，候选保留。
- 记录实际观察结果。

- [ ] **Step 5: 提交**

```bash
git add tests/integration/test_end_to_end.py README.md
git commit -m "docs: document progressive local recognition"
```

## Workflow follow-up

- 评审通过后归档 `responsive-local-recognition`，确认 `openspec/specs/character-lookup/spec.md` 包含渐进展示、15 秒超时和取消要求。
