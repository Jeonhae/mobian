# Add Fixed Candidate Slots Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** Make the candidate panel always show three fixed candidate slots plus manual input, with status-bar messages and a stable height across idle, recognizing, ready, empty, and failed states.

**Architecture:** Extend `TextCandidateGroupWidget` with three permanent slots and keep `CandidatePanel` on one persistent group. Move all state text to `MainWindow`'s status bar, enable manual input in idle/ready/empty/failed states, and keep the panel height fixed inside the existing 80–260 px bounds.

**Tech Stack:** PySide6, pytest + pytest-qt, ruff, mypy, PyInstaller.

---

## File Structure

- Modify: `src/mobian/ui/candidate_panel.py` — fixed slots, persistent group, fixed height, no placeholder label.
- Modify: `src/mobian/ui/main_window.py` — status-bar text, manual-input enablement, failure/component messages.
- Rewrite: `tests/ui/test_candidate_panel.py` — fixed-slot and state tests.
- Modify: `tests/ui/test_main_window.py` — update old placeholder assertions and add status tests.
- Modify: `tests/integration/test_candidate_panel_lifecycle.py` — fixed height/lifecycle tests.
- Modify: `tests/ui/test_handwriting_setup_flow.py` — missing-component fallback expects idle/manual input, not READY.
- Modify: `openspec/changes/add-fixed-candidate-slots/tasks.md` — tick after verification.

Baseline: `main` at `e567166`, 528 tests. This plan will update existing tests, not necessarily add to the 528 count.

---

### Task 1: Fixed Slots and Persistent Candidate Panel

**Files:**
- Modify: `src/mobian/ui/candidate_panel.py`
- Rewrite: `tests/ui/test_candidate_panel.py`

- [ ] **Step 1: Write the new failing candidate-panel tests**

Replace `tests/ui/test_candidate_panel.py` with:

```python
from PySide6.QtWidgets import QApplication

from mobian.core.models import TextCandidate
from mobian.ui.candidate_panel import (
    EMPTY_SLOT_TEXT,
    EMPTY_SLOT_TOOLTIP,
    MAX_HEIGHT,
    MIN_HEIGHT,
    CandidatePanel,
    CandidatePanelState,
)


def _slot_texts(panel):
    return [slot.text() for slot in panel.candidate_slots]


def test_startup_has_three_empty_slots_and_manual_input(qtbot):
    panel = CandidatePanel()
    qtbot.addWidget(panel)
    panel.show()
    assert panel.state is CandidatePanelState.IDLE
    assert _slot_texts(panel) == [EMPTY_SLOT_TEXT] * 3
    assert all(not slot.isEnabled() for slot in panel.candidate_slots)
    assert all(slot.toolTip() == EMPTY_SLOT_TOOLTIP for slot in panel.candidate_slots)
    assert panel.manual_input is not None
    assert panel.manual_input.isEnabled()
    assert panel.manual_button is not None
    assert panel.manual_button.isEnabled()
    assert panel.text_group is None


def test_clear_restores_three_empty_slots_and_manual_input(qtbot):
    panel = CandidatePanel()
    qtbot.addWidget(panel)
    panel.set_text_candidates([TextCandidate("甲")])
    panel.manual_input.setText("乙")
    panel.clear()
    assert panel.state is CandidatePanelState.IDLE
    assert _slot_texts(panel) == [EMPTY_SLOT_TEXT] * 3
    assert all(not slot.isEnabled() for slot in panel.candidate_slots)
    assert panel.manual_input.text() == ""
    assert panel.manual_input.isEnabled()


def test_recognizing_disables_slots_and_manual_input(qtbot):
    panel = CandidatePanel()
    qtbot.addWidget(panel)
    panel.set_state(CandidatePanelState.RECOGNIZING)
    assert panel.state is CandidatePanelState.RECOGNIZING
    assert all(not slot.isEnabled() for slot in panel.candidate_slots)
    assert not panel.manual_input.isEnabled()
    assert not panel.manual_button.isEnabled()


def test_ready_fills_slots_and_keeps_empty_slots(qtbot):
    panel = CandidatePanel()
    qtbot.addWidget(panel)
    panel.set_text_candidates([TextCandidate("四川"), TextCandidate("罒川")])
    assert panel.state is CandidatePanelState.READY
    assert _slot_texts(panel) == ["四川", "罒川", EMPTY_SLOT_TEXT]
    assert panel.candidate_buttons == panel.candidate_slots[:2]
    assert panel.manual_input.isEnabled()


def test_more_than_three_candidates_uses_three_slots(qtbot):
    panel = CandidatePanel()
    qtbot.addWidget(panel)
    panel.set_text_candidates(
        [
            TextCandidate("甲"),
            TextCandidate("乙"),
            TextCandidate("丙"),
            TextCandidate("丁"),
        ]
    )
    assert _slot_texts(panel) == ["甲", "乙", "丙"]
    assert len(panel.candidate_buttons) == 3


def test_empty_candidates_keep_three_slots_and_manual_input(qtbot):
    panel = CandidatePanel()
    qtbot.addWidget(panel)
    panel.set_text_candidates([])
    assert panel.state is CandidatePanelState.READY
    assert _slot_texts(panel) == [EMPTY_SLOT_TEXT] * 3
    assert panel.manual_input.isEnabled()


def test_failed_keeps_three_slots_and_enables_manual_input(qtbot):
    panel = CandidatePanel()
    qtbot.addWidget(panel)
    panel.set_state(CandidatePanelState.FAILED)
    assert panel.state is CandidatePanelState.FAILED
    assert _slot_texts(panel) == [EMPTY_SLOT_TEXT] * 3
    assert panel.manual_input.isEnabled()
    assert panel.manual_button.isEnabled()


def test_empty_slot_click_does_not_emit_candidate(qtbot):
    panel = CandidatePanel()
    qtbot.addWidget(panel)
    with qtbot.assertNotEmitted(panel.textCandidateSelected):
        panel.candidate_slots[0].click()


def test_real_slot_click_emits_candidate(qtbot):
    panel = CandidatePanel()
    qtbot.addWidget(panel)
    panel.set_text_candidates([TextCandidate("四川"), TextCandidate("罒川")])
    with qtbot.waitSignal(panel.textCandidateSelected, timeout=1000) as blocker:
        panel.candidate_slots[1].click()
    assert blocker.args == ["罒川"]


def test_manual_input_emits_whole_text(qtbot):
    panel = CandidatePanel()
    qtbot.addWidget(panel)
    panel.manual_input.setText(" 重庆 ")
    with qtbot.waitSignal(panel.textManualSubmitted, timeout=1000) as blocker:
        panel.manual_button.click()
    assert blocker.args == ["重庆"]


def test_empty_manual_input_does_not_emit(qtbot):
    panel = CandidatePanel()
    qtbot.addWidget(panel)
    panel.manual_input.setText("   ")
    with qtbot.assertNotEmitted(panel.textManualSubmitted):
        panel.manual_button.click()


def test_panel_height_is_stable_across_states(qtbot):
    panel = CandidatePanel()
    qtbot.addWidget(panel)
    panel.show()
    heights = []
    for state in (
        CandidatePanelState.IDLE,
        CandidatePanelState.RECOGNIZING,
        CandidatePanelState.FAILED,
    ):
        panel.set_state(state)
        QApplication.processEvents()
        heights.append(panel.sizeHint().height())
    panel.set_text_candidates([TextCandidate("甲")])
    QApplication.processEvents()
    heights.append(panel.sizeHint().height())
    panel.set_text_candidates([TextCandidate("甲"), TextCandidate("乙"), TextCandidate("丙")])
    QApplication.processEvents()
    heights.append(panel.sizeHint().height())
    assert len(set(heights)) == 1
    assert MIN_HEIGHT <= heights[0] <= MAX_HEIGHT


def test_panel_has_no_placeholder_or_model_controls(qtbot):
    panel = CandidatePanel()
    qtbot.addWidget(panel)
    assert not hasattr(panel, "placeholder")
    assert not hasattr(panel, "placeholder_text")
    assert not hasattr(panel, "model_button")
    assert not hasattr(panel, "modelRequested")


def test_setting_ready_directly_is_rejected(qtbot):
    panel = CandidatePanel()
    qtbot.addWidget(panel)
    try:
        panel.set_state(CandidatePanelState.READY)
    except ValueError:
        pass
    else:
        raise AssertionError("set_state(READY) must be rejected")
    assert panel.state is CandidatePanelState.IDLE
```

- [ ] **Step 2: Run the tests and confirm they fail**

```powershell
uv run --no-sync pytest tests/ui/test_candidate_panel.py -q
```

Expected: FAIL because `EMPTY_SLOT_TEXT`, `candidate_slots`, and the persistent-group API do not exist; `set_state` still accepts a message.

- [ ] **Step 3: Replace the candidate panel implementation**

Replace `src/mobian/ui/candidate_panel.py` with:

```python
from enum import Enum

from PySide6.QtCore import QSize, Signal
from PySide6.QtWidgets import (
    QFrame,
    QHBoxLayout,
    QLabel,
    QLineEdit,
    QPushButton,
    QScrollArea,
    QSizePolicy,
    QStyle,
    QVBoxLayout,
    QWidget,
)

from mobian.core.models import TextCandidate

MAX_CANDIDATES = 3
MAX_HEIGHT = 260
MIN_HEIGHT = 80
FAILED_PLACEHOLDER = "识别失败，请重写"
EMPTY_SLOT_TEXT = "空槽"
EMPTY_SLOT_TOOLTIP = "暂无候选"


class CandidatePanelState(Enum):
    IDLE = "idle"
    RECOGNIZING = "recognizing"
    READY = "ready"
    FAILED = "failed"


class TextCandidateGroupWidget(QWidget):
    candidateSelected = Signal(str)
    manualSubmitted = Signal(str)

    def __init__(self, parent: QWidget | None = None) -> None:
        super().__init__(parent)
        self._busy = False
        self._candidate_texts: list[str] = []
        self.candidate_slots: list[QPushButton] = []
        self.candidate_buttons: list[QPushButton] = []
        self.manual_inputs: list[QLineEdit] = []

        layout = QVBoxLayout(self)
        layout.setContentsMargins(0, 0, 0, 0)

        self._candidates_layout = QVBoxLayout()
        layout.addLayout(self._candidates_layout)
        for index in range(MAX_CANDIDATES):
            slot = QPushButton(EMPTY_SLOT_TEXT)
            slot.setEnabled(False)
            slot.setToolTip(EMPTY_SLOT_TOOLTIP)
            slot.clicked.connect(
                lambda _checked=False, i=index: self._select_slot(i)
            )
            self._candidates_layout.addWidget(slot)
            self.candidate_slots.append(slot)

        manual_row = QHBoxLayout()
        manual_row.addWidget(QLabel("都不是，手动输入一个字或词："))
        self.manual_input = QLineEdit()
        self.manual_input.setPlaceholderText("输入一个字或词")
        self.manual_input.returnPressed.connect(self._submit_manual)
        self.manual_inputs.append(self.manual_input)
        self.manual_button = QPushButton("查询")
        self.manual_button.clicked.connect(self._submit_manual)
        manual_row.addWidget(self.manual_input)
        manual_row.addWidget(self.manual_button)
        layout.addLayout(manual_row)

        self.set_candidates(())

    def set_candidates(self, candidates: tuple[TextCandidate, ...]) -> None:
        self._candidate_texts = [
            candidate.text for candidate in candidates[:MAX_CANDIDATES]
        ]
        self.candidate_buttons = []
        for index, slot in enumerate(self.candidate_slots):
            if index < len(self._candidate_texts):
                text = self._candidate_texts[index]
                slot.setText(text)
                slot.setToolTip(text)
                slot.setEnabled(not self._busy)
                self.candidate_buttons.append(slot)
            else:
                slot.setText(EMPTY_SLOT_TEXT)
                slot.setToolTip(EMPTY_SLOT_TOOLTIP)
                slot.setEnabled(False)

    def set_busy(self, busy: bool) -> None:
        self._busy = busy
        for index, slot in enumerate(self.candidate_slots):
            slot.setEnabled(
                not busy and index < len(self._candidate_texts)
            )
        self.manual_input.setEnabled(not busy)
        self.manual_button.setEnabled(not busy)

    def clear(self) -> None:
        self.set_candidates(())
        self.manual_input.clear()

    def _select_slot(self, index: int) -> None:
        if index < len(self._candidate_texts):
            self.candidateSelected.emit(self._candidate_texts[index])

    def _submit_manual(self) -> None:
        text = self.manual_input.text().strip()
        if text:
            self.manualSubmitted.emit(text)


class CandidatePanel(QWidget):
    textCandidateSelected = Signal(str)
    textManualSubmitted = Signal(str)

    def __init__(self, parent: QWidget | None = None) -> None:
        super().__init__(parent)
        self._busy = False
        self._state = CandidatePanelState.IDLE

        layout = QVBoxLayout(self)
        self._header = QLabel("识别候选")
        layout.addWidget(self._header)

        self._scroll = QScrollArea()
        self._scroll.setWidgetResizable(True)
        self._scroll.setFrameShape(QFrame.Shape.NoFrame)
        self._scroll.setMaximumHeight(MAX_HEIGHT)
        self._scroll.setSizePolicy(
            QSizePolicy.Policy.Preferred,
            QSizePolicy.Policy.Maximum,
        )

        self._groups_container = QWidget()
        self._groups_layout = QVBoxLayout(self._groups_container)
        self._text_group = TextCandidateGroupWidget()
        self._text_group.candidateSelected.connect(self.textCandidateSelected)
        self._text_group.manualSubmitted.connect(self.textManualSubmitted)
        self._groups_layout.addWidget(self._text_group)
        self._groups_layout.addStretch(1)
        self._scroll.setWidget(self._groups_container)
        layout.addWidget(self._scroll)

        self.setMinimumHeight(MIN_HEIGHT)
        self.setMaximumHeight(MAX_HEIGHT)
        self.set_state(CandidatePanelState.IDLE)

    @property
    def state(self) -> CandidatePanelState:
        return self._state

    @property
    def text_group(self) -> TextCandidateGroupWidget | None:
        if self._state is CandidatePanelState.READY:
            return self._text_group
        return None

    @property
    def candidate_slots(self) -> list[QPushButton]:
        return self._text_group.candidate_slots

    @property
    def candidate_buttons(self) -> list[QPushButton]:
        if self._state is CandidatePanelState.READY:
            return self._text_group.candidate_buttons
        return []

    @property
    def manual_inputs(self) -> list[QLineEdit]:
        return self._text_group.manual_inputs

    @property
    def manual_input(self) -> QLineEdit:
        return self._text_group.manual_input

    @property
    def manual_button(self) -> QPushButton:
        return self._text_group.manual_button

    def set_text_candidates(
        self,
        candidates: list[TextCandidate],
    ) -> None:
        self._state = CandidatePanelState.READY
        self._busy = False
        self._text_group.set_busy(False)
        self._text_group.set_candidates(tuple(candidates))
        self._text_group.manual_input.clear()
        self._refresh_geometry()

    def set_state(self, state: CandidatePanelState) -> None:
        if state is CandidatePanelState.READY or not isinstance(
            state, CandidatePanelState
        ):
            raise ValueError(f"Unsupported candidate panel state: {state!r}")
        self._state = state
        self._busy = state is CandidatePanelState.RECOGNIZING
        self._text_group.set_candidates(())
        self._text_group.set_busy(self._busy)
        self._text_group.manual_input.clear()
        self._refresh_geometry()

    def set_busy(self, busy: bool) -> None:
        self._busy = busy
        self._text_group.set_busy(busy)

    def clear(self) -> None:
        self.set_state(CandidatePanelState.IDLE)
        self._text_group.manual_input.clear()

    def sizeHint(self) -> QSize:
        hint = super().sizeHint()
        content_height = min(
            self._content_height(), self._max_content_height()
        )
        height = (
            self._header.sizeHint().height()
            + content_height
            + self._chrome_height()
        )
        return QSize(
            hint.width(), max(MIN_HEIGHT, min(MAX_HEIGHT, height))
        )

    def _chrome_height(self) -> int:
        layout = self.layout()
        if layout is None:
            return 0
        margins = layout.contentsMargins()
        spacing = layout.spacing()
        if spacing < 0:
            spacing = self.style().pixelMetric(
                QStyle.PixelMetric.PM_LayoutVerticalSpacing,
                None,
                self,
            )
        return margins.top() + margins.bottom() + spacing

    def _max_content_height(self) -> int:
        return max(
            0,
            MAX_HEIGHT
            - self._header.sizeHint().height()
            - self._chrome_height(),
        )

    def _content_height(self) -> int:
        margins = self._groups_layout.contentsMargins()
        spacing = self._groups_layout.spacing()
        if spacing < 0:
            spacing = self.style().pixelMetric(
                QStyle.PixelMetric.PM_LayoutVerticalSpacing,
                None,
                self,
            )
        return max(
            0,
            margins.top()
            + margins.bottom()
            + spacing
            + self._text_group.sizeHint().height(),
        )

    def _refresh_geometry(self) -> None:
        self._scroll.setFixedHeight(
            min(self._content_height(), self._max_content_height())
        )
        self._scroll.show()
        self.updateGeometry()
```

- [ ] **Step 4: Run the focused tests**

```powershell
uv run --no-sync pytest tests/ui/test_candidate_panel.py -q
```

Expected: all tests in the rewritten file pass.

- [ ] **Step 5: Commit**

```powershell
git add src/mobian/ui/candidate_panel.py tests/ui/test_candidate_panel.py
git commit -m "feat: add fixed candidate slots"
```

---

### Task 2: MainWindow Status and Manual Input

**Files:**
- Modify: `src/mobian/ui/main_window.py`
- Modify: `tests/ui/test_main_window.py`
- Modify: `tests/ui/test_handwriting_setup_flow.py`

- [ ] **Step 1: Update the production text and helper**

In `src/mobian/ui/main_window.py`, replace the warning constants and add the idle/manual constants:

```python
IDLE_STATUS_TEXT = "请手写或输入一个字或词进行查询"
MANUAL_INPUT_HINT = "请手动输入一个字或词"
HANDWRITING_MISSING_WARNING = (
    "未安装中文手写组件；请手动输入一个字或词，或点击状态栏的“安装手写组件”"
)
WINDOWS_INK_UNAVAILABLE_WARNING = (
    "Windows Ink 不可用，请检查系统后重启；请手动输入一个字或词"
)
```

Add this helper near `_with_favorite_warning`:

```python
    def _with_manual_hint(self, message: str | None) -> str:
        if not message:
            return MANUAL_INPUT_HINT
        if "手动输入" in message:
            return message
        return f"{message}；{MANUAL_INPUT_HINT}"
```

- [ ] **Step 2: Replace startup/clear/query/failure status handling**

In `MainWindow.__init__`, replace:

```python
        self.statusBar().showMessage("准备就绪")
```

with:

```python
        self.statusBar().showMessage(IDLE_STATUS_TEXT)
```

In `_on_clear`, replace:

```python
        self.statusBar().showMessage("准备就绪")
```

with:

```python
        self.statusBar().showMessage(
            self._local_recognizer_warning or IDLE_STATUS_TEXT
        )
```

In `_on_query`, replace the fallback block:

```python
        if self._handwriting_unavailable:
            warning = self._local_recognizer_warning or HANDWRITING_MISSING_WARNING
            self._reset_multi_result()
            self._favorite_warning = None
            self._query_png = None
            self._query_strokes = None
            self.query_button.setEnabled(True)
            self.candidate_panel.set_text_candidates([], warning=warning)
            self.statusBar().showMessage(warning)
            return
```

with:

```python
        if self._handwriting_unavailable:
            warning = self._local_recognizer_warning or HANDWRITING_MISSING_WARNING
            self._reset_multi_result()
            self._favorite_warning = None
            self._query_png = None
            self._query_strokes = None
            self.query_button.setEnabled(True)
            self.candidate_panel.set_state(CandidatePanelState.IDLE)
            self.statusBar().showMessage(warning)
            return
```

In `_on_query`, replace the recognizing call:

```python
        self.candidate_panel.set_state(CandidatePanelState.RECOGNIZING)
```

with the same call (no message) and keep:

```python
        self.statusBar().showMessage("识别中…")
```

In `_on_recognition_failed`, replace:

```python
        self.candidate_panel.set_state(
            CandidatePanelState.FAILED, message or None
        )
        self._reset_multi_result()
        self.statusBar().showMessage(display_message)
```

with:

```python
        self.candidate_panel.set_state(CandidatePanelState.FAILED)
        self._reset_multi_result()
        self.statusBar().showMessage(self._with_manual_hint(display_message))
```

- [ ] **Step 3: Update the MainWindow tests**

In `tests/ui/test_main_window.py`:

- Remove `IDLE_PLACEHOLDER` from the import.
- Replace `test_candidate_panel_visible_idle_at_startup` with:

```python
def test_candidate_panel_visible_idle_at_startup(qtbot):
    window = make_window(qtbot)

    panel = window.candidate_panel
    assert panel.isVisible()
    assert panel.state is CandidatePanelState.IDLE
    assert [slot.text() for slot in panel.candidate_slots] == ["空槽", "空槽", "空槽"]
    assert all(not slot.isEnabled() for slot in panel.candidate_slots)
    assert panel.manual_input is not None
    assert panel.manual_input.isEnabled()
    assert (
        window.statusBar().currentMessage()
        == "请手写或输入一个字或词进行查询"
    )
```

- Replace `test_clear_keeps_candidate_panel_visible_and_idle` with:

```python
def test_clear_keeps_candidate_panel_visible_and_idle(qtbot):
    window = make_window(qtbot, FakeTextService())
    draw_stroke(qtbot, window.canvas)
    window.query_button.click()
    qtbot.waitUntil(
        lambda: window.candidate_panel.state is CandidatePanelState.READY,
        timeout=2000,
    )

    window._on_clear()

    panel = window.candidate_panel
    assert panel.isVisible()
    assert panel.state is CandidatePanelState.IDLE
    assert [slot.text() for slot in panel.candidate_slots] == ["空槽", "空槽", "空槽"]
    assert panel.manual_input.isEnabled()
    assert window.statusBar().currentMessage() == "请手写或输入一个字或词进行查询"
```

- Replace `test_query_keeps_candidate_panel_visible_while_recognizing`'s assertions with:

```python
    assert window.candidate_panel.isVisible()
    assert window.candidate_panel.state is CandidatePanelState.RECOGNIZING
    assert window.statusBar().currentMessage() == "识别中…"
    assert not window.candidate_panel.manual_input.isEnabled()
    assert all(
        not slot.isEnabled() for slot in window.candidate_panel.candidate_slots
    )
```

- Replace `test_recognition_failure_keeps_candidate_panel_visible_and_failed`'s assertions with:

```python
    assert window.candidate_panel.isVisible()
    assert window.candidate_panel.state is CandidatePanelState.FAILED
    assert window.candidate_panel.manual_input.isEnabled()
    assert "没有识别到字" in window.statusBar().currentMessage()
    assert "请手动输入一个字或词" in window.statusBar().currentMessage()
    assert window.query_button.isEnabled()
```

- Replace `test_recognition_failure_with_empty_message_uses_default_placeholder`'s assertions with:

```python
    assert window.candidate_panel.state is CandidatePanelState.FAILED
    assert window.candidate_panel.manual_input.isEnabled()
    assert (
        window.statusBar().currentMessage()
        == "识别失败，请重写；请手动输入一个字或词"
    )
```

- In `test_clear_cancels_active_recognition_and_group_workers`, replace the idle placeholder assertion with slot/manual assertions and replace the old “准备就绪” status assertion with:

```python
    assert window.candidate_panel.state is CandidatePanelState.IDLE
    assert [slot.text() for slot in window.candidate_panel.candidate_slots] == [
        "空槽",
        "空槽",
        "空槽",
    ]
    assert window.candidate_panel.manual_input.isEnabled()
    assert window.statusBar().currentMessage() == "请手写或输入一个字或词进行查询"
```

- In `test_unified_ink_failure_has_no_modal`, replace the final manual-input assertion with:

```python
    assert "Windows Ink 识别失败" in window.statusBar().currentMessage()
    assert "请手动输入一个字或词" in window.statusBar().currentMessage()
    assert window.candidate_panel.manual_input.isEnabled()
```

- In `test_empty_canvas_shows_message_and_does_not_query`, keep the empty-canvas assertion and add:

```python
    assert window.candidate_panel.state is CandidatePanelState.IDLE
    assert window.candidate_panel.manual_input.isEnabled()
```

- In `tests/ui/test_handwriting_setup_flow.py`, change:

```python
    assert window.candidate_panel.state is CandidatePanelState.READY
```

to:

```python
    assert window.candidate_panel.state is CandidatePanelState.IDLE
```

- [ ] **Step 4: Run the focused MainWindow tests**

```powershell
uv run --no-sync pytest tests/ui/test_candidate_panel.py tests/ui/test_main_window.py tests/ui/test_handwriting_setup_flow.py -q
```

Expected: all focused tests pass. If an old test still waits for `text_group is not None`, it remains valid because `text_group` is READY-only in the new API.

- [ ] **Step 5: Commit**

```powershell
git add src/mobian/ui/main_window.py tests/ui/test_main_window.py tests/ui/test_handwriting_setup_flow.py
git commit -m "feat: show candidate slots and manual input at startup"
```

---

### Task 3: Integration Tests, Full Gate, and Build

**Files:**
- Modify: `tests/integration/test_candidate_panel_lifecycle.py`
- Modify: `tests/integration/test_end_to_end.py` only if a wait/assertion fails against the final API.
- Modify: `openspec/changes/add-fixed-candidate-slots/tasks.md` after verification.

- [ ] **Step 1: Update the candidate-panel lifecycle expectations**

In `tests/integration/test_candidate_panel_lifecycle.py`:

- Remove imports `FAILED_PLACEHOLDER`, `IDLE_PLACEHOLDER`, `RECOGNIZING_PLACEHOLDER`; keep `MAX_HEIGHT` and add `MIN_HEIGHT`.
- At startup assert:

```python
    assert window.candidate_panel.state is CandidatePanelState.IDLE
    assert [slot.text() for slot in window.candidate_panel.candidate_slots] == [
        "空槽",
        "空槽",
        "空槽",
    ]
    assert window.candidate_panel.manual_input.isEnabled()
    assert (
        window.statusBar().currentMessage()
        == "请手写或输入一个字或词进行查询"
    )
```

- During recognizing assert:

```python
    assert window.candidate_panel.state is CandidatePanelState.RECOGNIZING
    assert window.statusBar().currentMessage() == "识别中…"
    assert not window.candidate_panel.manual_input.isEnabled()
```

- After failure assert:

```python
    assert window.candidate_panel.state is CandidatePanelState.FAILED
    assert window.candidate_panel.manual_input.isEnabled()
    assert "请手动输入一个字或词" in window.statusBar().currentMessage()
```

- After clear assert:

```python
    assert window.candidate_panel.state is CandidatePanelState.IDLE
    assert window.candidate_panel.manual_input.isEnabled()
    assert window.statusBar().currentMessage() == "请手写或输入一个字或词进行查询"
```

- Replace `test_candidate_panel_content_height_caps_and_scrolls` with a fixed-height assertion:

```python
def test_candidate_panel_height_is_fixed(qtbot, tmp_path: Path):
    window = _make_window(qtbot, IdleLookupService(), tmp_path)
    panel = window.candidate_panel
    panel.set_text_candidates([TextCandidate("甲", 1.0)])
    QApplication.processEvents()
    one_height = panel.sizeHint().height()
    panel.set_text_candidates(
        [
            TextCandidate("甲", 1.0),
            TextCandidate("乙", 1.0),
            TextCandidate("丙", 1.0),
        ]
    )
    QApplication.processEvents()
    assert panel.sizeHint().height() == one_height
    assert MIN_HEIGHT <= one_height <= MAX_HEIGHT
```

- Replace `test_canvas_compresses_while_candidates_expand` with:

```python
def test_canvas_height_stable_with_fixed_candidate_panel(qtbot, tmp_path: Path):
    window = _make_window(qtbot, IdleLookupService(), tmp_path)
    assert window.canvas.minimumHeight() == 400
    before = window.canvas.height()
    window.candidate_panel.set_text_candidates(
        [
            TextCandidate("甲", 1.0),
            TextCandidate("乙", 1.0),
            TextCandidate("丙", 1.0),
        ]
    )
    QApplication.processEvents()
    assert window.canvas.height() == before
    assert window.canvas.height() >= 400
```

- Replace `test_candidate_panel_height_caps_at_260` with:

```python
def test_candidate_panel_height_below_max(qtbot, tmp_path: Path):
    window = _make_window(qtbot, IdleLookupService(), tmp_path)
    panel = window.candidate_panel
    panel.set_text_candidates(
        [
            TextCandidate("甲", 1.0),
            TextCandidate("乙", 1.0),
            TextCandidate("丙", 1.0),
        ]
    )
    QApplication.processEvents()
    assert panel.sizeHint().height() <= MAX_HEIGHT
    assert panel.height() <= MAX_HEIGHT
```

- [ ] **Step 2: Run the full test suite**

```powershell
uv run --no-sync pytest -o addopts="" -q
```

Expected: all tests pass. Update any remaining old assertions that still refer to `placeholder`, `manual_inputs == []` in idle/recognizing/failed, or `text_group is None` in READY, using the new fixed-slot semantics. Do not weaken assertions to silence failures; replace them with equivalent slot/status assertions.

- [ ] **Step 3: Run lint, types, whitespace, and spec validation**

```powershell
uv run --no-sync ruff check .
uv run --no-sync mypy src
git diff --check
openspec validate --all --strict
```

Expected: clean; OpenSpec 9/9.

- [ ] **Step 4: Build and manually verify**

```powershell
Get-Process mobian -ErrorAction SilentlyContinue | Stop-Process -Force
$env:UV_OFFLINE = "1"
powershell -ExecutionPolicy Bypass -File scripts/build.ps1
"build_exit=$LASTEXITCODE"
$p = Start-Process -FilePath ".\dist\mobian\mobian.exe" -PassThru
"pid=$($p.Id)"
```

Manual checks:

1. Startup shows three `空槽` slots and an enabled manual input; status bar shows the idle text.
2. Clear returns to the same state.
3. Handwriting recognition fills up to three slots and keeps empty slots.
4. Recognition failure keeps three slots and manual input enabled; status bar appends the manual hint.
5. Manual input submits a query without drawing.

- [ ] **Step 5: Commit the integration updates**

```powershell
git add tests/integration/test_candidate_panel_lifecycle.py
git commit -m "test: cover fixed candidate slot layout"
```

- [ ] **Step 6: Tick OpenSpec tasks and commit**

After verification, tick the boxes in `openspec/changes/add-fixed-candidate-slots/tasks.md`, then:

```powershell
git add openspec/changes/add-fixed-candidate-slots/tasks.md
git commit -m "docs: mark fixed candidate slots verified"
```

---

## Plan Self-Review

- **Spec coverage:** fixed three slots (Task 1), startup/clear/recognizing/ready/empty/failure/manual input (Tasks 1–2), status bar text and warning priority (Task 2), fixed height and canvas regression (Task 3), full gate/build (Task 3).
- **No placeholders:** every production step includes code; each test update has exact assertions or a specific replacement instruction.
- **Type/name consistency:** `candidate_slots`, `candidate_buttons`, `EMPTY_SLOT_TEXT`, `EMPTY_SLOT_TOOLTIP`, `IDLE_STATUS_TEXT`, `MANUAL_INPUT_HINT`, `_with_manual_hint`, and `CandidatePanelState` are used consistently.

## Workflow follow-up

- Archive `add-fixed-candidate-slots` after implementation and manual verification.
- Update the main `character-lookup` and `handwriting-input` specs through archive.
- Push the final commits to GitHub and Gitee after review.
