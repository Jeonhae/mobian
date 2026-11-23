# Windows Ink + VLM 识别 Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** 单字查询先用 Windows Ink 对笔迹序列做本地识别，唯一候选直接展示；无候选/多候选时用现有 VLM 合并兜底；候选标注来源并支持“模型再找找”。

**Architecture:** 新增 Windows Ink 适配器与候选合并；`LookupService` 编排本地/模型；`RecognitionWorker` 传 strokes/normal；`CandidatePanel` 显示来源并请求模型；多字路径不变。

**Tech Stack:** Python 3.10、PySide6、Windows Ink (WinRT)、现有 httpx VLM、pytest/pytest-qt。

**Spec:** `docs/superpowers/specs/2026-11-20-add-windows-ink-recognition-design.md` 与 `openspec/changes/add-windows-ink-recognition/`

## Global Constraints

- Windows 10/11；PySide6；Python 3.10；需要中文手写识别语言包。
- Windows Ink 使用 WinRT `Windows.UI.Input.Inking`，新增 Windows-only 投影依赖。
- 笔迹序列包含 `(x, y, pressure)` 和笔画顺序；本地识别不只看 PNG。
- Windows Ink 无数值置信度：唯一候选=明确，多个=歧义，空=无。
- 单字查询仍要求 VLM 已配置；Windows Ink 不替代配置门禁。
- 合并候选：本地优先、按字去重、最多 3 个；模型有有效候选时至少保留 1 个模型席位（本地最多 2 席）。
- 多字不调用 Windows Ink；TSV/释义/保存规则不变。

## Review Focus

1. Windows Ink 适配器把笔迹序列正确转成候选，含唯一/多候选歧义信号 — Task 2。
2. 本地唯一候选不调 VLM；多/无候选调 VLM 并保留模型席位 — Task 3。
3. 本地不可用/失败回退 VLM，warning 可见；VLM 失败保留本地候选 — Task 3/6。
4. “模型再找找”强制合并且不清空已有候选 — Task 4/5/6。
5. 多字仍 VLM-only；单字配置门禁不被绕过 — Task 6。

---

### Task 1: 候选来源、Warning 与合并

**Files:**
- Modify: `src/mobian/core/models.py`
- Create: `src/mobian/core/recognition.py`
- Test: `tests/core/test_recognition.py`

**Interfaces:**
- `Candidate.source: str = "model"`（`"local"`/`"model"`）
- `RecognitionResult.warning: str | None = None`
- `merge_candidates(local: list[Candidate], model: list[Candidate], limit: int = 3) -> list[Candidate]`

- [ ] **Step 1: 写失败测试**

```python
from mobian.core.models import Candidate
from mobian.core.recognition import merge_candidates


def c(char, source="model", confidence=0.5):
    return Candidate(char, confidence, "", source)


def test_merge_reserves_one_model_seat():
    local = [c("甲", "local"), c("乙", "local"), c("丙", "local")]
    model = [c("丁"), c("戊")]
    merged = merge_candidates(local, model)
    assert [x.char for x in merged] == ["甲", "乙", "丁"]
    assert [x.source for x in merged] == ["local", "local", "model"]


def test_merge_local_only_and_model_only():
    assert [x.char for x in merge_candidates([c("甲", "local")], [])] == ["甲"]
    assert [x.char for x in merge_candidates([], [c("甲"), c("乙")])] == ["甲", "乙"]


def test_merge_one_local_and_two_model():
    merged = merge_candidates([c("甲", "local")], [c("乙"), c("丙")])
    assert [x.char for x in merged] == ["甲", "乙", "丙"]


def test_merge_prefers_local_on_duplicate():
    merged = merge_candidates([c("甲", "local")], [c("甲"), c("乙")])
    assert merged[0].source == "local"
    assert [x.char for x in merged] == ["甲", "乙"]
```

- [ ] **Step 2: 运行确认失败**

Run: `uv run pytest tests/core/test_recognition.py -q`
Expected: FAIL（`Candidate.source`/`RecognitionResult.warning`/`merge_candidates` 不存在）

- [ ] **Step 3: 实现**

- `models.py`：`Candidate.source` 默认 `"model"`；`RecognitionResult.warning` 默认 `None`。
- `core/recognition.py`：按本地→模型顺序合并；按字去重，同字保留本地；模型非空时本地最多占 2 席，模型至少 1 席；截断 `limit`。

- [ ] **Step 4: 运行确认通过**

Run: `uv run pytest tests/core/test_recognition.py -q`
Expected: 全部 passed

- [ ] **Step 5: 提交**

```powershell
git add src/mobian/core/models.py src/mobian/core/recognition.py tests/core/test_recognition.py
git commit -m "feat: merge local and model recognition candidates"
```

---

### Task 2: Windows Ink 适配器与依赖

**Files:**
- Modify: `pyproject.toml`
- Create: `src/mobian/infra/windows_ink.py`
- Test: `tests/infra/test_windows_ink.py`

**Interfaces:**
- `LocalHandwritingRecognizer` Protocol：`recognize(strokes, *, max_candidates=3) -> list[Candidate]`
- `LocalRecognizerUnavailable(UserFacingError)`、`LocalRecognitionError(UserFacingError)`
- `WindowsInkRecognizer`：实现上述接口
- 测试 helper：`_candidates_from_texts(texts: Sequence[str], max_candidates: int = 3) -> list[Candidate]`

- [ ] **Step 1: 写失败测试**

```python
from mobian.infra.windows_ink import _candidates_from_texts


def test_single_text_is_unambiguous_local_candidate():
    result = _candidates_from_texts(["龘"])
    assert [(c.char, c.source) for c in result] == [("龘", "local")]
    assert result[0].confidence == 1.0


def test_multiple_texts_are_ambiguous_local_candidates():
    result = _candidates_from_texts(["龘", "龖"])
    assert [c.char for c in result] == ["龘", "龖"]
    assert result[0].confidence == 0.6


def test_invalid_and_duplicate_texts_are_dropped():
    assert _candidates_from_texts(["甲乙", "龘", "龘"]) == [
        c for c in _candidates_from_texts(["龘"])
    ]
```

- [ ] **Step 2: 运行确认失败**

Run: `uv run pytest tests/infra/test_windows_ink.py -q`
Expected: FAIL（模块/依赖不存在）

- [ ] **Step 3: 实现**

- `pyproject.toml` 增加 Windows-only WinRT 投影依赖（`winrt-runtime`、`winrt-Windows.UI.Input.Inking`、`winrt-Windows.Foundation`、`winrt-Windows.Foundation.Collections`，版本以可安装的投影为准）；`uv sync` 成功。
- `windows_ink.py`：延迟导入 WinRT；`WindowsInkRecognizer.__init__` 检测中文识别器，不可用抛 `LocalRecognizerUnavailable`；`recognize` 用 `InkStrokeBuilder` 构造笔迹，`RecognizeAsync` 取文本候选；异常/超时 → `LocalRecognitionError`。
- `_candidates_from_texts`：过滤多码位/重复，`max_candidates=3`；唯一候选 confidence=1.0，多候选=0.6，空=[]；`source="local"`。
- 不把本地内部歧义值当概率显示。

- [ ] **Step 4: 运行确认通过**

Run: `uv run pytest tests/infra/test_windows_ink.py -q`
Expected: 全部 passed；在装有中文手写语言包的 Windows 上手工 smoke 一次

- [ ] **Step 5: 提交**

```powershell
git add pyproject.toml src/mobian/infra/windows_ink.py tests/infra/test_windows_ink.py
git commit -m "feat: add Windows Ink recognizer"
```

---

### Task 3: LookupService 本地优先编排

**Files:**
- Modify: `src/mobian/services/lookup_service.py`
- Test: `tests/services/test_lookup_service.py`

**Interfaces:**
- `LookupService(..., local_recognizer: LocalHandwritingRecognizer | None = None)`
- `recognize_single(png: bytes, strokes: Sequence[Stroke] | None = None) -> RecognitionResult`
- `recognize_with_model(png: bytes, existing_candidates: list[Candidate]) -> RecognitionResult`

- [ ] **Step 1: 写失败测试**

使用 fake 本地识别器：

```python
class FakeLocal:
    def __init__(self, candidates):
        self.candidates = candidates
        self.calls = 0

    def recognize(self, strokes, *, max_candidates=3):
        self.calls += 1
        return list(self.candidates)


def test_unique_local_candidate_skips_model():
    local = FakeLocal([Candidate("龘", 1.0, source="local")])
    client = FakeClient()
    service = LookupService(client, local_recognizer=local)
    result = service.recognize_single(b"png", [[(1.0, 1.0, 0.5)]])
    assert [c.char for c in result.candidates] == ["龘"]
    assert client.recognize_seen == []
```

追加覆盖：

- 本地多候选 → 调 VLM，结果本地 2 + 模型 1（保留模型席位）。
- 本地空 → 调 VLM。
- 本地抛 `LocalRecognizerUnavailable` → 调 VLM，`result.warning` 非空。
- VLM 抛错但本地有候选 → 返回本地 + warning。
- VLM 抛错且本地无候选 → 抛 `UserFacingError`。
- 不传 strokes/无 local_recognizer → 与现有 VLM-only 行为一致。
- `recognize_with_model(png, existing)`：强制 VLM，合并；VLM 失败返回 existing + warning。

- [ ] **Step 2: 运行确认失败**

Run: `uv run pytest tests/services/test_lookup_service.py -q`
Expected: FAIL（构造参数/方法不存在）

- [ ] **Step 3: 实现**

- 构造函数保存 `local_recognizer`。
- `recognize_single`：本地唯一候选直接返回；多/无候选走 VLM 并合并；本地不可用/异常转 warning；VLM 失败时本地有候选则返回本地+warning，否则抛。
- `recognize_with_model`：VLM 合并 existing；失败保留 existing+warning。
- 无 strokes/local 时行为不变。

- [ ] **Step 4: 运行确认通过**

Run: `uv run pytest tests/services/test_lookup_service.py -q`
Expected: 全部 passed

- [ ] **Step 5: 提交**

```powershell
git add src/mobian/services/lookup_service.py tests/services/test_lookup_service.py
git commit -m "feat: prefer local handwriting recognition"
```

---

### Task 4: RecognitionWorker 传笔迹与补找

**Files:**
- Modify: `src/mobian/ui/worker.py`
- Test: `tests/ui/test_main_window.py`

**Interfaces:**
- `RecognitionWorker(service, png, strokes=None, existing_candidates=None)`
- 初始调用 `recognize_single(png, strokes)`；`existing_candidates` 非空时调用 `recognize_with_model(png, existing_candidates)`。

- [ ] **Step 1: 写失败测试**

先更新现有 fake 的 `recognize_single(self, png, strokes=None)`，避免 worker 传 strokes 时 TypeError。

```python
def test_recognition_worker_passes_strokes(qtbot):
    class FakeService:
        def __init__(self):
            self.calls = []

        def recognize_single(self, png, strokes=None):
            self.calls.append(("single", png, strokes))
            return RecognitionResult([Candidate("龘", 1.0, source="local")])

    service = FakeService()
    worker = RecognitionWorker(service, b"png", strokes=[[(1.0, 1.0, 0.5)]])
    with qtbot.waitSignal(worker.finished, timeout=2000):
        worker.start()
    assert service.calls[0][2] == [[(1.0, 1.0, 0.5)]]
```

追加：`existing_candidates` 时调用 `recognize_with_model`，不调用 `recognize_single`。

- [ ] **Step 2: 运行确认失败**

Run: `uv run pytest tests/ui/test_main_window.py -q -k recognition_worker`
Expected: FAIL（语法/参数不支持）

- [ ] **Step 3: 实现**

扩展 worker 参数与 `_run` 分支；保留现有信号、取消、计时和异常映射。

- [ ] **Step 4: 运行确认通过**

Run: `uv run pytest tests/ui/test_main_window.py -q -k recognition_worker`
Expected: 全部 passed

- [ ] **Step 5: 提交**

```powershell
git add src/mobian/ui/worker.py tests/ui/test_main_window.py
git commit -m "feat: pass strokes through recognition worker"
```

---

### Task 5: CandidatePanel 来源与“模型再找找”

**Files:**
- Modify: `src/mobian/ui/candidate_panel.py`
- Test: `tests/ui/test_candidate_panel.py`

**Interfaces:**
- 候选按钮显示字 + 来源：本地 `"{char} · 本地识别"`；模型 `"{char} {confidence:.0%} · 模型识别"`。
- `modelRequested = Signal()`；`model_button = QPushButton("模型再找找")`。
- busy 时禁用 model 按钮；现有 candidate/manual 行为不变。

- [ ] **Step 1: 写失败测试**

更新现有候选按钮文本断言（旧断言只含字+百分比）；本地候选现在显示“本地识别”。

```python
def test_candidate_shows_source_and_model_button(qtbot):
    panel = CandidatePanel()
    qtbot.addWidget(panel)
    panel.set_candidates([
        Candidate("龘", 1.0, source="local"),
        Candidate("龖", 0.6, source="model"),
    ])
    assert "本地识别" in panel.candidate_buttons[0].text()
    assert "模型识别" in panel.candidate_buttons[1].text()
    with qtbot.waitSignal(panel.modelRequested, timeout=1000):
        panel.model_button.click()
```

追加：busy 时 model 按钮禁用。

- [ ] **Step 2: 运行确认失败**

Run: `uv run pytest tests/ui/test_candidate_panel.py -q`
Expected: FAIL（来源/按钮不存在）

- [ ] **Step 3: 实现**

来源标签与按钮文本；新增 model 按钮/信号；`set_busy` 同时禁用 model 按钮；现有 clear/click/manual 不变。

- [ ] **Step 4: 运行确认通过**

Run: `uv run pytest tests/ui/test_candidate_panel.py -q`
Expected: 全部 passed

- [ ] **Step 5: 提交**

```powershell
git add src/mobian/ui/candidate_panel.py tests/ui/test_candidate_panel.py
git commit -m "feat: show candidate source and model retry"
```

---

### Task 6: MainWindow 与应用注入

**Files:**
- Modify: `src/mobian/ui/main_window.py`
- Modify: `src/mobian/app.py`
- Test: `tests/ui/test_main_window.py`
- Test: `tests/test_app.py`

**Interfaces:**
- 单字查询传 `canvas.strokes`；保存 `_query_strokes`、`_candidates`。
- `candidate_panel.modelRequested` → 用当前 png + existing candidates 启动 `RecognitionWorker`。
- warning 显示到状态栏；多字不调用 Windows Ink。
- `MainWindow` 保存/重建 `local_recognizer`；`app.main` 构造并注入；不可用时提示并传 None。

- [ ] **Step 1: 写失败测试**

更新测试 fakes 的 `recognize_single` 接受 `strokes=None`；新增：

```python
def test_single_query_passes_strokes(qtbot):
    lookup = FakeLookup()
    window = make_window(qtbot, lookup)
    draw_stroke(qtbot, window.canvas)
    window.query_button.click()
    qtbot.waitUntil(lambda: lookup.recognize_strokes is not None, timeout=2000)
    assert lookup.recognize_strokes


def test_model_retry_uses_existing_candidates(qtbot):
    lookup = FakeLookup()
    window = make_window(qtbot, lookup)
    draw_stroke(qtbot, window.canvas)
    window.query_button.click()
    qtbot.waitUntil(lambda: len(window.candidate_panel.candidate_buttons) > 0, timeout=2000)
    window.candidate_panel.model_button.click()
    qtbot.waitUntil(lambda: lookup.model_retry_called, timeout=2000)
```

追加：候选来源标签、warning 状态、多字不调用本地识别、配置门禁不被绕过。

- [ ] **Step 2: 运行确认失败**

Run: `uv run pytest tests/ui/test_main_window.py tests/test_app.py -q`
Expected: FAIL（strokes/补找/注入未接入）

- [ ] **Step 3: 实现**

- 单字 `_on_query` 取 `strokes = self.canvas.strokes`，传给 worker；保存 `_query_strokes`/`_candidates`。
- `_on_model_requested`：无 worker/无 png 时忽略；启动 `RecognitionWorker(..., existing_candidates=self._candidates)`；busy/结果更新。
- warning 显示状态栏；候选选择/释义流程不变。
- 多字隐藏候选面板，不传 strokes。
- `app.main` 构造 `WindowsInkRecognizer`，异常时 None + 状态提示；`LookupService(..., local_recognizer=recognizer)`；`MainWindow` 保存 recognizer 供 `_rebuild_lookup` 使用。

- [ ] **Step 4: 运行确认通过**

Run: `uv run pytest tests/ui/test_main_window.py tests/test_app.py -q`
Expected: 全部 passed

- [ ] **Step 5: 提交**

```powershell
git add src/mobian/ui/main_window.py src/mobian/app.py tests/ui/test_main_window.py tests/test_app.py
git commit -m "feat: wire Windows Ink recognition flow"
```

---

### Task 7: 文档、打包、集成与门禁

**Files:**
- Modify: `README.md`
- Modify: `scripts/build.ps1`
- Test: `tests/integration/test_end_to_end.py`

- [ ] **Step 1: 更新 README**

说明 Windows 中文手写语言包前提、本地识别/模型识别来源、“模型再找找”、本地不可用时 VLM-only 回退、多字不变。

- [ ] **Step 2: 增加集成测试**

fake 本地识别器 + 假 HTTP VLM：

- 本地唯一候选：只识别、无 VLM 请求。
- 本地多候选：VLM 请求，合并结果保留模型席位。
- 本地不可用：VLM-only + warning。
Run: `uv run pytest tests/integration/test_end_to_end.py -q`
Expected: 全部 passed

- [ ] **Step 3: 更新打包**

`scripts/build.ps1` 收集 WinRT 模块；在安装中文手写语言包的 Windows 上构建并运行 exe，完成一次本地识别查询。

- [ ] **Step 4: 完整门禁**

Run: `uv run pytest`
Expected: 全部 passed

Run: `uv run ruff check .`
Expected: 无错误

Run: `uv run mypy src`
Expected: `Success: no issues found`

- [ ] **Step 5: 提交**

```powershell
git add README.md scripts/build.ps1 tests/integration/test_end_to_end.py
git commit -m "docs: document Windows Ink recognition"
```
