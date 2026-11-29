# Always-Visible Candidate Panel Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** 让候选面板始终可见，按空闲/识别中/候选/失败状态显示，并根据内容自动调整高度（最高约 300 px）。

**Architecture:** `CandidatePanel` 增加显式状态和占位 UI，使用内容驱动的 scroll 高度；`MainWindow` 不再隐藏面板，查询/失败/清空/模式切换驱动面板状态，模式切换取消进行中的识别。

**Tech Stack:** Python 3.12, PySide6, pytest, ruff, mypy

---

## File Structure

```text
Modify:
  src/mobian/ui/candidate_panel.py
  src/mobian/ui/main_window.py
  tests/ui/test_candidate_panel.py
  tests/ui/test_main_window.py
  README.md (if visible behavior needs a sentence)
```

## Task 1: CandidatePanel States and Placeholder

**Files:**
- Modify: `src/mobian/ui/candidate_panel.py`
- Test: `tests/ui/test_candidate_panel.py`

- [ ] **Step 1: Write failing state tests**

Add to `tests/ui/test_candidate_panel.py`:

```python
def test_candidate_panel_starts_idle_without_manual_input(qtbot):
    panel = CandidatePanel()
    qtbot.addWidget(panel)
    assert panel.state == CandidatePanelState.IDLE
    assert panel.group_count == 0
    assert panel.placeholder.text() == "书写后显示本地候选"
    assert panel.manual_inputs == []


def test_recognizing_and_failed_show_placeholder_without_groups(qtbot):
    panel = CandidatePanel()
    qtbot.addWidget(panel)
    panel.set_state(CandidatePanelState.RECOGNIZING)
    assert panel.placeholder.text() == "识别中…"
    assert panel.group_count == 0
    panel.set_state(CandidatePanelState.FAILED, message="识别失败：测试")
    assert panel.placeholder.text() == "识别失败：测试"
    assert panel.group_count == 0
    assert panel.manual_inputs == []


def test_ready_groups_show_manual_inputs(qtbot):
    panel = CandidatePanel()
    qtbot.addWidget(panel)
    panel.set_groups([group("甲", ["甲"])], RecognitionMode.SINGLE)
    assert panel.state == CandidatePanelState.READY
    assert panel.group_count == 1
    assert len(panel.manual_inputs) == 1
```

- [ ] **Step 2: Run tests and confirm failure**

```powershell
uv run pytest tests/ui/test_candidate_panel.py -q
```

Expected: FAIL because `CandidatePanelState`, `state`, `placeholder`, and `set_state` do not exist.

- [ ] **Step 3: Implement state/placeholder**

In `candidate_panel.py`:

```python
from enum import Enum

from PySide6.QtCore import QSize

IDLE_TEXT = "书写后显示本地候选"
RECOGNIZING_TEXT = "识别中…"
FAILED_TEXT = "识别失败，请重写或改用其他模式"


class CandidatePanelState(Enum):
    IDLE = "idle"
    RECOGNIZING = "recognizing"
    READY = "ready"
    FAILED = "failed"
```

In `CandidatePanel.__init__`:

```python
self.state = CandidatePanelState.IDLE
self._message = IDLE_TEXT

layout = QVBoxLayout(self)
self.header = QLabel("识别候选")
layout.addWidget(self.header)
self.placeholder = QLabel(IDLE_TEXT)
self.placeholder.setWordWrap(True)
layout.addWidget(self.placeholder)

self._scroll = QScrollArea()
...
layout.addWidget(self._scroll)
```

Remove `_show_default_group()` from initialization and clear groups initially. Because idle panels no longer have a default manual input, update existing manual-input tests (`test_manual_input_emits_normalized_char`, `test_empty_manual_input_does_not_emit`, `test_multi_code_point_manual_input_does_not_emit`, `test_successful_manual_input_clears_error`) to call `set_candidates([Candidate("甲", 1.0)])` or `set_groups(...)` before using `manual_input`/`manual_button`.

Add:

```python
def set_state(
    self,
    state: CandidatePanelState,
    message: str | None = None,
) -> None:
    if state == CandidatePanelState.READY:
        raise ValueError("READY 只能通过 set_groups 设置")
    self.state = state
    self._clear_groups()
    state_text = {
        CandidatePanelState.IDLE: IDLE_TEXT,
        CandidatePanelState.RECOGNIZING: RECOGNIZING_TEXT,
        CandidatePanelState.FAILED: FAILED_TEXT,
    }
    self.placeholder.setText(message if message is not None else state_text[state])
    self.placeholder.show()
    self._scroll.hide()
    self.updateGeometry()

def set_groups(self, groups, mode):
    self._clear_groups()
    for index, group in enumerate(groups):
        self._append_group(...)
    self._groups_layout.addStretch(1)
    self.state = CandidatePanelState.READY
    self.placeholder.hide()
    self._scroll.show()
    self._refresh_geometry()

def clear(self) -> None:
    self.set_state(CandidatePanelState.IDLE)
```

- [ ] **Step 4: Run candidate panel tests**

```powershell
uv run pytest tests/ui/test_candidate_panel.py -q
```

Expected: PASS.

- [ ] **Step 5: Commit**

```powershell
git add src/mobian/ui/candidate_panel.py tests/ui/test_candidate_panel.py
git commit -m "feat: add candidate panel states"
```

## Task 2: Content-Adaptive Height

**Files:**
- Modify: `src/mobian/ui/candidate_panel.py`
- Test: `tests/ui/test_candidate_panel.py`

- [ ] **Step 1: Write failing height tests**

```python
def test_panel_height_grows_with_groups(qtbot):
    panel = CandidatePanel()
    qtbot.addWidget(panel)
    panel.set_groups([group("甲", ["甲"])], RecognitionMode.MULTI)
    one = panel.sizeHint().height()
    panel.set_groups(
        [group("甲", ["甲"]), group("乙", ["乙"]), group("丙", ["丙"])],
        RecognitionMode.MULTI,
    )
    assert panel.sizeHint().height() > one


def test_panel_height_caps_and_scrolls(qtbot):
    panel = CandidatePanel()
    qtbot.addWidget(panel)
    groups = [
        group(chr(0x4E00 + i), [chr(0x4E00 + i)]) for i in range(10)
    ]
    panel.set_groups(groups, RecognitionMode.MULTI)
    assert panel._scroll.height() <= 300
    assert panel._scroll.verticalScrollBar().maximum() > 0
```

- [ ] **Step 2: Run and confirm failure**

```powershell
uv run pytest tests/ui/test_candidate_panel.py -q
```

Expected: FAIL because height is not content-driven.

- [ ] **Step 3: Implement height calculation**

Add:

```python
MAX_HEIGHT = 300
MIN_HEIGHT = 80
```

In `CandidatePanel.__init__`:

```python
self._scroll.setMaximumHeight(MAX_HEIGHT)
self._scroll.setSizePolicy(
    QSizePolicy.Policy.Preferred,
    QSizePolicy.Policy.Maximum,
)
```

Add:

```python
def _content_height(self) -> int:
    if self.state != CandidatePanelState.READY:
        return 0
    return self._groups_container.sizeHint().height()

def _refresh_geometry(self) -> None:
    if self.state != CandidatePanelState.READY:
        self._scroll.setFixedHeight(0)
        self.placeholder.show()
        self.updateGeometry()
        return
    content = max(0, self._content_height())
    self._scroll.setFixedHeight(min(content, MAX_HEIGHT))
    self.placeholder.hide()
    self._scroll.show()
    self.updateGeometry()

def sizeHint(self):
    hint = super().sizeHint()
    if self.state != CandidatePanelState.READY:
        height = self.header.sizeHint().height() + self.placeholder.sizeHint().height() + 24
    else:
        height = self.header.sizeHint().height() + self._scroll.height() + 24
    return QSize(hint.width(), max(MIN_HEIGHT, height))
```

Call `_refresh_geometry()` from `set_groups()` and `set_state()`. Do not call layout-changing code inside `resizeEvent`.

- [ ] **Step 4: Run tests**

```powershell
uv run pytest tests/ui/test_candidate_panel.py -q
```

Expected: PASS. If `_groups_container.sizeHint()` includes the stretch, adjust to `_groups_layout.sizeHint().height()`.

- [ ] **Step 5: Commit**

```powershell
git add src/mobian/ui/candidate_panel.py tests/ui/test_candidate_panel.py
git commit -m "feat: auto-size candidate panel"
```

## Task 3: MainWindow Always-Visible Lifecycle

**Files:**
- Modify: `src/mobian/ui/main_window.py`
- Test: `tests/ui/test_main_window.py`

- [ ] **Step 1: Write failing MainWindow tests**

Update existing assertions that expect hidden after clear:

```python
window._on_clear()
assert not window.candidate_panel.isHidden()
assert window.candidate_panel.state == CandidatePanelState.IDLE
assert window.candidate_panel.placeholder.text() == "书写后显示本地候选"
```

Add:

```python
def test_query_shows_recognizing_panel(qtbot):
    window = make_window(qtbot)
    window.candidate_panel.set_state(CandidatePanelState.IDLE)
    window._on_query()
    assert not window.candidate_panel.isHidden()
    assert window.candidate_panel.state == CandidatePanelState.RECOGNIZING


def test_mode_switch_cancels_and_resets_candidates(qtbot):
    window = make_window(qtbot)
    window.mode_multi.setChecked(True)
    window.candidate_panel.set_groups(
        [group("甲", ["甲"]), group("乙", ["乙"])],
        RecognitionMode.MULTI,
    )
    window.mode_single.setChecked(True)
    assert window.candidate_panel.state == CandidatePanelState.IDLE
    assert window.candidate_panel.group_count == 0
    assert not window.candidate_panel.isHidden()
```

For in-flight cancellation, use the existing gated recognition fake; switch mode while blocked and release; assert no groups appear and panel stays IDLE.

- [ ] **Step 2: Run tests and confirm failure**

```powershell
uv run pytest tests/ui/test_main_window.py -q
```

Expected: FAIL on hidden panel assertions/state.

- [ ] **Step 3: Wire MainWindow**

- Remove `self.candidate_panel.setVisible(False)` in `__init__`.
- Remove `setVisible(False)` in `_on_clear`, `_on_query`, `_on_recognition_failed`, and empty-groups handling.
- In `_on_query` after clearing: `self.candidate_panel.set_state(CandidatePanelState.RECOGNIZING)`.
- In `_on_groups_ready`: `set_groups(...)` (sets READY); for `not groups`, `set_state(FAILED, message="本地无候选，请重新书写")`.
- In `_on_recognition_failed`: `set_state(FAILED, message=getattr(error, "message", str(error)))`.
- In `_on_clear`: `candidate_panel.clear()`; panel remains visible.
- In `_on_mode_toggled`: call `_cancel_workers()`, `candidate_panel.clear()`, `set_busy(False)`, `query_button.setEnabled(True)`, `result_panel.clear_word()`; for multi, do not refresh old word.
- Ensure `_cancel_workers`/query token prevents old `groupsReady` from updating panel after mode switch.

- [ ] **Step 4: Run focused tests**

```powershell
uv run pytest tests/ui/test_main_window.py -q
```

Expected: PASS.

- [ ] **Step 5: Commit**

```powershell
git add src/mobian/ui/main_window.py tests/ui/test_main_window.py
git commit -m "feat: keep candidate panel visible"
```

## Task 4: Integration, Docs, and Gates

**Files:**
- Modify: `README.md` (if needed)
- Verify: full project/exe

- [ ] **Step 1: Update README if needed**

Add a short sentence that the candidate panel is always visible, with idle/recognizing/failed placeholders and content-driven height. Do not overpromise.

- [ ] **Step 2: Add/verify integration tests**

Ensure tests cover:

```text
startup visible + IDLE
query visible + RECOGNIZING
groups READY
failure FAILED visible
clear IDLE visible
mode switch cancels in-flight and resets
1 group vs multi group height; 10 groups scroll
```

- [ ] **Step 3: Run full gates**

```powershell
uv run pytest -q
uv run ruff check .
uv run mypy src
```

Expected: all pass.

- [ ] **Step 4: Build and smoke**

```powershell
powershell -ExecutionPolicy Bypass -File scripts/build.ps1
```

Launch the exe with a temporary APPDATA and `MOBIAN_SMOKE_TEST=1`; expect exit 0. Record that this is startup smoke, not interactive GUI verification. Remove generated `mobian.spec`.

- [ ] **Step 5: Commit docs if changed**

```powershell
git add README.md
git commit -m "docs: document always-visible candidate panel"
```

## Workflow Follow-up

- Run `openspec validate always-visible-candidate-panel --strict` before review/archive.
- Archive the change and sync `character-lookup` after review.
