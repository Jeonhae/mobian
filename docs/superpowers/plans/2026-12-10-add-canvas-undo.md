# Add Canvas Undo Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** Add a “撤销” button that removes the most recently completed canvas stroke, cancels in-flight recognition, invalidates old results, and shows `已撤销上一笔` unless a component/dictionary warning takes priority.

**Architecture:** `Canvas` owns stroke storage and adds `undo_last_stroke()`. `MainWindow` adds the button left of Query, synchronizes its enabled state through the existing `strokesChanged` signal, and reuses the clear-path worker cancellation and result reset logic in `_on_undo()`.

**Tech Stack:** PySide6, pytest + pytest-qt, ruff, mypy, OpenSpec.

---

## File Structure

- Modify: `src/mobian/ui/canvas.py`
  - Add `Canvas.undo_last_stroke() -> bool`.
- Modify: `src/mobian/ui/main_window.py`
  - Add `UNDO_STATUS_TEXT`, `undo_button`, `_sync_undo_button()`, `_on_undo()`, and `_undo_status_message()`.
  - Place the button immediately before Query.
- Modify: `tests/ui/test_canvas.py`
  - Add undo behavior tests.
- Modify: `tests/ui/test_main_window.py`
  - Add button/state/status/result-reset/warning-priority tests.
- Modify: `tests/integration/test_candidate_panel_lifecycle.py`
  - Add draw → query → undo → reset → re-query coverage.
- Update after verification: `openspec/changes/add-canvas-undo/tasks.md`.

Baseline: `main` at the commit that adds this plan; current test count is 523. The plan commit will be the execution base.

---

### Task 1: Canvas Undo Primitive

**Files:**
- Modify: `src/mobian/ui/canvas.py`
- Modify: `tests/ui/test_canvas.py`

- [ ] **Step 1: Add failing canvas tests**

Add these helpers/tests near the existing clear tests in `tests/ui/test_canvas.py`:

```python
def _record_stroke(canvas, x1: float, y1: float, x2: float, y2: float) -> None:
    canvas.begin_stroke(x1, y1, 1.0)
    canvas.extend_stroke(x2, y2, 1.0)
    canvas.end_stroke()


def test_undo_last_stroke_removes_only_last_and_emits(qtbot):
    canvas = Canvas()
    qtbot.addWidget(canvas)
    _record_stroke(canvas, 1, 1, 2, 2)
    first_stroke = [tuple(point) for point in canvas.strokes[0]]
    _record_stroke(canvas, 3, 3, 4, 4)

    emitted: list[bool] = []
    canvas.strokesChanged.connect(lambda: emitted.append(True))

    assert canvas.undo_last_stroke() is True
    assert [
        [tuple(point) for point in stroke] for stroke in canvas.strokes
    ] == [first_stroke]
    assert emitted == [True]


def test_repeated_undo_empties_canvas_and_noops_when_empty(qtbot):
    canvas = Canvas()
    qtbot.addWidget(canvas)
    _record_stroke(canvas, 1, 1, 2, 2)
    _record_stroke(canvas, 3, 3, 4, 4)

    emitted: list[bool] = []
    canvas.strokesChanged.connect(lambda: emitted.append(True))

    assert canvas.undo_last_stroke() is True
    assert canvas.undo_last_stroke() is True
    assert canvas.is_empty()
    assert canvas.undo_last_stroke() is False
    assert emitted == [True, True]
```

- [ ] **Step 2: Run the canvas tests and confirm they fail**

```powershell
uv run --no-sync pytest tests/ui/test_canvas.py -o addopts="" -q
```

Expected: FAIL because `Canvas` has no `undo_last_stroke` attribute.

- [ ] **Step 3: Implement `Canvas.undo_last_stroke()`**

Add this method after `clear()` in `src/mobian/ui/canvas.py`:

```python
    def undo_last_stroke(self) -> bool:
        if not self._strokes:
            return False
        self._strokes.pop()
        self.update()
        self.strokesChanged.emit()
        return True
```

- [ ] **Step 4: Run the canvas tests and confirm they pass**

```powershell
uv run --no-sync pytest tests/ui/test_canvas.py -o addopts="" -q
```

Expected: all canvas tests pass.

- [ ] **Step 5: Commit the canvas primitive**

```powershell
git add src/mobian/ui/canvas.py tests/ui/test_canvas.py
git commit -m "feat: allow undoing the last canvas stroke"
```

---

### Task 2: MainWindow Undo Button and Reset

**Files:**
- Modify: `src/mobian/ui/main_window.py`
- Modify: `tests/ui/test_main_window.py`

- [ ] **Step 1: Add failing MainWindow tests**

Update the import at the top of `tests/ui/test_main_window.py`:

```python
from mobian.ui.main_window import (
    HANDWRITING_MISSING_WARNING,
    UNDO_STATUS_TEXT,
    MainWindow,
)
```

Add these tests near `test_candidate_panel_visible_idle_at_startup` and `test_clear_keeps_candidate_panel_visible_and_idle`:

```python
def test_undo_button_is_left_of_query_and_starts_disabled(qtbot):
    window = make_window(qtbot)
    QApplication.processEvents()

    assert window.undo_button.text() == "撤销"
    assert window.undo_button.x() < window.query_button.x()
    assert not window.undo_button.isEnabled()


def test_undo_removes_last_stroke_and_updates_button(qtbot):
    window = make_window(qtbot)
    draw_stroke(qtbot, window.canvas)
    assert window.undo_button.isEnabled()

    window.undo_button.click()

    assert window.canvas.is_empty()
    assert not window.undo_button.isEnabled()
    assert window.query_button.isEnabled()
    assert window.statusBar().currentMessage() == UNDO_STATUS_TEXT


def test_undo_removes_strokes_one_at_a_time(qtbot):
    window = make_window(qtbot)
    draw_stroke(qtbot, window.canvas)
    draw_stroke(qtbot, window.canvas)
    assert len(window.canvas.strokes) == 2

    window.undo_button.click()
    assert len(window.canvas.strokes) == 1
    assert window.undo_button.isEnabled()

    window.undo_button.click()
    assert window.canvas.is_empty()
    assert not window.undo_button.isEnabled()
```

Add this result-reset test near the existing query/candidate tests:

```python
def test_undo_after_query_clears_candidates_and_results(qtbot):
    window = make_window(qtbot, FakeTextService())
    draw_stroke(qtbot, window.canvas)
    window.query_button.click()
    qtbot.waitUntil(
        lambda: window.candidate_panel.state is CandidatePanelState.READY,
        timeout=2000,
    )
    qtbot.waitUntil(
        lambda: window.result_panel.item_at(0) is not None,
        timeout=2000,
    )

    window.undo_button.click()

    assert window.canvas.is_empty()
    assert window.candidate_panel.state is CandidatePanelState.IDLE
    assert window.result_panel.item_at(0) is None
    assert window._query_png is None
    assert window._query_strokes is None
    assert window.query_button.isEnabled()
    assert window.statusBar().currentMessage() == UNDO_STATUS_TEXT
```

Add this recognition-cancellation test after the `GatedTextService` class:

```python
def test_undo_cancels_active_recognition(qtbot):
    service = GatedTextService()
    window = make_window(qtbot, service)
    draw_stroke(qtbot, window.canvas)

    window.query_button.click()
    assert service.started.wait(1.0)

    window.undo_button.click()

    assert window._recognition_worker is None
    assert window.canvas.is_empty()
    assert window.query_button.isEnabled()
    assert not window.undo_button.isEnabled()
    assert window.statusBar().currentMessage() == UNDO_STATUS_TEXT

    service.release.set()
    qtbot.wait(50)
```

Add these warning-priority tests near the other warning/failure tests:

```python
def test_undo_preserves_missing_handwriting_warning(qtbot):
    window = make_window(
        qtbot,
        handwriting_missing=True,
        handwriting_unavailable=True,
    )
    draw_stroke(qtbot, window.canvas)

    window.undo_button.click()

    assert window.statusBar().currentMessage() == HANDWRITING_MISSING_WARNING


def test_undo_preserves_dictionary_warning(qtbot):
    window = make_window(
        qtbot,
        dictionary_warnings=["Unihan 字库不可用"],
    )
    draw_stroke(qtbot, window.canvas)

    window.undo_button.click()

    assert window.statusBar().currentMessage() == "Unihan 字库不可用"
```

- [ ] **Step 2: Run the focused MainWindow tests and confirm they fail**

```powershell
uv run --no-sync pytest tests/ui/test_main_window.py -o addopts="" -q
```

Expected: FAIL because `MainWindow` has no `undo_button`.

- [ ] **Step 3: Add the status constant and button wiring**

Add next to `IDLE_STATUS_TEXT` in `src/mobian/ui/main_window.py`:

```python
UNDO_STATUS_TEXT = "已撤销上一笔"
```

Replace the button creation/connection block in `MainWindow.__init__` with:

```python
        self.undo_button = QPushButton("撤销")
        self.query_button = QPushButton("查询")
        self.clear_button = QPushButton("清空")
        self.settings_button = QPushButton("设置")
        self.undo_button.clicked.connect(self._on_undo)
        self.query_button.clicked.connect(self._on_query)
        self.clear_button.clicked.connect(self._on_clear)
        self.settings_button.clicked.connect(self._open_settings)
        self.canvas.strokesChanged.connect(self._sync_undo_button)
        self._sync_undo_button()
```

Place `undo_button` first in the button row:

```python
        button_row = QHBoxLayout()
        button_row.addWidget(self.undo_button)
        button_row.addWidget(self.query_button)
        button_row.addWidget(self.clear_button)
        button_row.addWidget(self.settings_button)
```

- [ ] **Step 4: Add the button sync and undo orchestration**

Add these methods after `_on_clear()`:

```python
    def _sync_undo_button(self) -> None:
        self.undo_button.setEnabled(not self.canvas.is_empty())

    def _on_undo(self) -> None:
        if self.canvas.is_empty():
            return
        self._cancel_workers()
        self._reset_multi_result()
        self._favorite_warning = None
        self.candidate_panel.clear()
        self.result_panel.set_group_states([])
        self.result_panel.clear_word()
        self._query_png = None
        self._query_strokes = None
        self.canvas.undo_last_stroke()
        self.query_button.setEnabled(True)
        self.statusBar().showMessage(self._undo_status_message())
```

Add the status helper after `_idle_status_message()`:

```python
    def _undo_status_message(self) -> str:
        warning_status = self._idle_status_message()
        if warning_status == IDLE_STATUS_TEXT:
            return UNDO_STATUS_TEXT
        return warning_status
```

- [ ] **Step 5: Run the focused MainWindow tests and confirm they pass**

```powershell
uv run --no-sync pytest tests/ui/test_main_window.py -o addopts="" -q
```

Expected: all main-window tests pass.

- [ ] **Step 6: Commit the MainWindow behavior**

```powershell
git add src/mobian/ui/main_window.py tests/ui/test_main_window.py
git commit -m "feat: add canvas undo button and reset state"
```

---

### Task 3: Integration, Gate, and Visual Verification

**Files:**
- Modify: `tests/integration/test_candidate_panel_lifecycle.py`
- No production changes expected.

- [ ] **Step 1: Add the integration test**

First extend `GatedTextLookupService` in `tests/integration/test_candidate_panel_lifecycle.py` to record the strokes it receives:

```python
    def __init__(self):
        self.started = threading.Event()
        self.release = threading.Event()
        self.fail = False
        self.recognized_strokes: list[list[list[tuple[float, float, float]]]] = []

    def recognize_text(self, strokes):
        self.recognized_strokes.append(
            [[tuple(point) for point in stroke] for stroke in strokes]
        )
        self.started.set()
        if not self.release.wait(2.0):
            raise UserFacingError("识别超时")
        if self.fail:
            raise UserFacingError("")
        return TextRecognitionResult((TextCandidate("甲", 1.0),))
```

Then add this test near the other candidate-panel lifecycle tests:

```python
def test_undo_after_query_resets_results_and_allows_requery(
    qtbot, tmp_path: Path
):
    lookup = GatedTextLookupService()
    window = _make_window(qtbot, lookup, tmp_path)
    _draw_stroke(qtbot, window.canvas)
    _draw_stroke(qtbot, window.canvas)
    assert len(window.canvas.strokes) == 2

    window.query_button.click()
    assert lookup.started.wait(1.0)
    lookup.release.set()
    qtbot.waitUntil(
        lambda: window.candidate_panel.state is CandidatePanelState.READY,
        timeout=3000,
    )
    qtbot.waitUntil(
        lambda: window.result_panel.item_at(0) is not None,
        timeout=3000,
    )
    assert len(lookup.recognized_strokes[0]) == 2

    window.undo_button.click()

    assert len(window.canvas.strokes) == 1
    assert window.candidate_panel.state is CandidatePanelState.IDLE
    assert window.result_panel.item_at(0) is None
    assert window._query_png is None
    assert window._query_strokes is None
    assert window.query_button.isEnabled()
    assert window.statusBar().currentMessage() == "已撤销上一笔"

    lookup.started.clear()
    lookup.release.clear()
    window.query_button.click()
    assert lookup.started.wait(1.0)
    lookup.release.set()
    qtbot.waitUntil(
        lambda: window.candidate_panel.state is CandidatePanelState.READY,
        timeout=3000,
    )
    assert len(lookup.recognized_strokes[1]) == 1
```

- [ ] **Step 2: Run the focused integration test**

```powershell
uv run --no-sync pytest tests/integration/test_candidate_panel_lifecycle.py -o addopts="" -q
```

Expected: all integration tests pass.

- [ ] **Step 3: Run the full gate**

```powershell
uv run --no-sync pytest -o addopts="" -q
uv run --no-sync ruff check .
uv run --no-sync mypy src
git diff --check
openspec validate --all --strict
```

Expected:

- pytest: all tests pass (the new tests increase the count from 523)
- ruff: `All checks passed!`
- mypy: `Success: no issues found`
- `git diff --check`: no output
- OpenSpec: 9 passed, 0 failed

- [ ] **Step 4: Visually verify**

Launch the app from source:

```powershell
uv run --no-sync python -m mobian
```

Confirm:

- `撤销` sits immediately left of `查询`.
- Draw two strokes; undo removes them in reverse order.
- On an empty canvas, `撤销` is disabled.
- Start a query with a gated/fake slow service or short-lived real query; click undo while recognizing and confirm the query stops and results do not appear.
- After results exist, undo clears candidates and results.
- Without warnings, the status bar shows `已撤销上一笔`.
- With a missing-component or dictionary warning, the warning remains visible.

- [ ] **Step 5: Build and smoke-test the packaged exe**

```powershell
Get-Process mobian -ErrorAction SilentlyContinue | Stop-Process -Force
$env:UV_OFFLINE = "1"
powershell -ExecutionPolicy Bypass -File scripts/build.ps1
"build_exit=$LASTEXITCODE"
$env:MOBIAN_SMOKE_TEST = "1"
$p = Start-Process -FilePath ".\dist\mobian\mobian.exe" -PassThru -Wait
"smoke_exit=$($p.ExitCode)"
Remove-Item Env:MOBIAN_SMOKE_TEST
```

Expected: `build_exit=0`, `smoke_exit=0`. Do not commit `build/` or `dist/`.

- [ ] **Step 6: Commit the integration coverage**

```powershell
git add tests/integration/test_candidate_panel_lifecycle.py
git commit -m "test: cover canvas undo lifecycle"
```

---

## Workflow Follow-up

- Tick tasks 1.1–3.3 in `openspec/changes/add-canvas-undo/tasks.md` after verification.
- Commit the ticked task list with `docs: mark canvas undo verified`.
- Archive `add-canvas-undo` after review and manual verification.
- Rebuild the repository that the desktop shortcut points to (`D:\myCode\mobian`) after the final code is merged, so the shortcut launches the new binary.

---

## Plan Self-Review

- **Spec coverage:** Task 1 covers deletion, repeated undo, empty no-op, and signal emission. Task 2 covers button placement/state, result invalidation, recognition cancellation, status text, and warning priority. Task 3 covers integration, gate, packaging, and manual verification.
- **No placeholders:** Every code-changing step contains the complete test or implementation code, and every command includes an expected result.
- **Type/name consistency:** `undo_last_stroke`, `undo_button`, `_sync_undo_button`, `_on_undo`, `_undo_status_message`, `UNDO_STATUS_TEXT`, `strokesChanged`, and `canvas.is_empty()` match the existing codebase and the design.
- **Scope check:** Production changes are limited to `canvas.py` and `main_window.py`; tests and the OpenSpec task list are the only other files.
