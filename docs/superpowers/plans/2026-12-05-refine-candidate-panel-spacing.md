# Refine Candidate Panel Spacing Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** Add a visible paragraph gap of about 20 px between the third candidate slot and the manual input row, without changing slot spacing, behavior, or fixed-height guarantees.

**Architecture:** Wrap the manual input row in a transparent `QWidget` section with a 20 px top margin. Set the group's top-level layout spacing to 0 and the candidate layout spacing to 6 so the final visible gap is exactly 20 px. Add a geometry test that measures the rendered gap; keep the existing fixed-height and 760 px integration tests as guardrails.

**Tech Stack:** PySide6, pytest + pytest-qt, ruff, mypy, OpenSpec.

---

## File Structure

- Modify: `src/mobian/ui/candidate_panel.py`
  - `TextCandidateGroupWidget.__init__` owns the three slots and the manual row. It will get an explicit top-level spacing of 0, an explicit candidate spacing of 6, and a transparent manual section with a 20 px top margin.
- Modify: `tests/ui/test_candidate_panel.py`
  - Add a geometry test that measures slot-to-slot spacing and the third-slot-to-manual-input gap after the panel is shown.
- No other production or test files should change. The OpenSpec change already exists at `openspec/changes/refine-candidate-panel-spacing/` and uses `skip_specs: true`.

Baseline: `main` at the design commit `873e2fc`; 522 tests currently pass. The plan commit will be the execution base.

---

### Task 1: Add the Manual Section and Geometry Test

**Files:**
- Modify: `src/mobian/ui/candidate_panel.py`
- Modify: `tests/ui/test_candidate_panel.py`

- [ ] **Step 1: Add the failing geometry test**

At the top of `tests/ui/test_candidate_panel.py`, add `QPoint` to the Qt imports:

```python
from PySide6.QtCore import QPoint
from PySide6.QtWidgets import QApplication
```

Add this helper and test near the other layout/height tests:

```python
def _widget_vertical_gap(panel, upper, lower):
    upper_bottom = upper.mapTo(panel, QPoint(0, upper.height())).y()
    lower_top = lower.mapTo(panel, QPoint(0, 0)).y()
    return lower_top - upper_bottom


def test_candidate_slots_stay_tight_and_manual_section_has_paragraph_gap(qtbot):
    panel = CandidatePanel()
    qtbot.addWidget(panel)
    panel.show()
    QApplication.processEvents()
    QApplication.processEvents()

    slot_gap = _widget_vertical_gap(
        panel,
        panel.candidate_slots[0],
        panel.candidate_slots[1],
    )
    manual_gap = _widget_vertical_gap(
        panel,
        panel.candidate_slots[2],
        panel.manual_input,
    )

    assert slot_gap == 6
    assert 20 <= manual_gap <= 24
```

- [ ] **Step 2: Run the test and confirm it fails for the expected reason**

Run:

```powershell
uv run --no-sync pytest tests/ui/test_candidate_panel.py::test_candidate_slots_stay_tight_and_manual_section_has_paragraph_gap -o addopts="" -q
```

Expected: `FAIL` with `assert 20 <= 6 <= 24` because the current manual row uses the same 6 px layout spacing as the slots.

- [ ] **Step 3: Replace `TextCandidateGroupWidget.__init__` with the manual-section layout**

Replace the existing method with:

```python
    def __init__(self, parent: QWidget | None = None) -> None:
        super().__init__(parent)
        self._busy = False
        self._candidate_texts: list[str] = []
        self.candidate_slots: list[QPushButton] = []
        self.candidate_buttons: list[QPushButton] = []

        layout = QVBoxLayout(self)
        layout.setContentsMargins(0, 0, 0, 0)
        layout.setSpacing(0)

        self._candidates_layout = QVBoxLayout()
        self._candidates_layout.setSpacing(6)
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

        manual_section = QWidget()
        manual_row = QHBoxLayout(manual_section)
        manual_row.setContentsMargins(0, 20, 0, 0)
        manual_row.addWidget(QLabel("都不是，手动输入一个字或词："))
        self.manual_input = QLineEdit()
        self.manual_input.setPlaceholderText("输入一个字或词")
        self.manual_input.returnPressed.connect(self._submit_manual)
        self.manual_button = QPushButton("查询")
        self.manual_button.clicked.connect(self._submit_manual)
        manual_row.addWidget(self.manual_input)
        manual_row.addWidget(self.manual_button)
        layout.addWidget(manual_section)

        self.set_candidates(())
```

- [ ] **Step 4: Run the focused geometry test and confirm it passes**

Run:

```powershell
uv run --no-sync pytest tests/ui/test_candidate_panel.py::test_candidate_slots_stay_tight_and_manual_section_has_paragraph_gap -o addopts="" -q
```

Expected: `1 passed`.

- [ ] **Step 5: Run the full candidate-panel test file**

Run:

```powershell
uv run --no-sync pytest tests/ui/test_candidate_panel.py -o addopts="" -q
```

Expected: all candidate-panel tests pass, including the existing fixed-height test.

- [ ] **Step 6: Commit the layout and test**

```powershell
git add src/mobian/ui/candidate_panel.py tests/ui/test_candidate_panel.py
git commit -m "feat: add paragraph gap before manual input"
```

---

### Task 2: Integration, Gate, and Visual Verification

**Files:**
- No production changes expected.
- Modify: `docs/superpowers/specs/2026-12-05-refine-candidate-panel-spacing-design.md` and
  `openspec/changes/refine-candidate-panel-spacing/design.md` only if the final gap is tuned to 20 px.

- [ ] **Step 1: Run the focused UI and integration tests**

Run:

```powershell
uv run --no-sync pytest tests/ui/test_candidate_panel.py tests/ui/test_main_window.py tests/integration/test_candidate_panel_lifecycle.py -o addopts="" -q
```

Expected: all tests pass, including the 760 px canvas >= 400 px and panel <= 260 px checks.

- [ ] **Step 2: Run the full gate**

Run:

```powershell
uv run --no-sync pytest -o addopts="" -q
uv run --no-sync ruff check .
uv run --no-sync mypy src
git diff --check
openspec validate --all --strict
```

Expected:

- pytest: all tests pass (523 tests, assuming the new geometry test is the only added test)
- ruff: `All checks passed!`
- mypy: `Success: no issues found` and the existing source-file count
- `git diff --check`: no output
- OpenSpec: 9 passed, 0 failed

- [ ] **Step 3: Visually verify the gap at 100% scaling**

Launch the app from source:

```powershell
uv run --no-sync python -m mobian
```

Inspect the candidate panel:

- The three `空槽` buttons remain tightly grouped with 6 px gaps.
- The manual input row starts visibly lower; the gap reads as a paragraph break rather than a fourth slot.
- Clear the canvas; the same gap and panel height remain.
- If recognition is available, confirm READY candidates keep the same gap and the panel height does not jump.
- Trigger a failure or use the existing failure test state; confirm the gap and height remain stable.

Expected: the manual row reads as a separate section. If 20 px is still too subtle, continue to Step 4; otherwise skip Step 4.

- [ ] **Step 4: Tune to 24 px only if the visual check requires it**

If the 20 px gap is too subtle, change the manual section top margin from 20 to 24:

```python
manual_row.setContentsMargins(0, 24, 0, 0)
```

The geometry test already accepts 20–24 px, so it remains valid. Update the final value in:

- `docs/superpowers/specs/2026-12-05-refine-candidate-panel-spacing-design.md`
- `openspec/changes/refine-candidate-panel-spacing/design.md`

Then rerun:

```powershell
uv run --no-sync pytest tests/ui/test_candidate_panel.py tests/integration/test_candidate_panel_lifecycle.py -o addopts="" -q
uv run --no-sync pytest -o addopts="" -q
```

Expected: all pass.

- [ ] **Step 5: Commit any visual tuning or documentation changes**

If Step 4 changed files:

```powershell
git add src/mobian/ui/candidate_panel.py docs/superpowers/specs/2026-12-05-refine-candidate-panel-spacing-design.md openspec/changes/refine-candidate-panel-spacing/design.md
git commit -m "fix: tune manual input section spacing"
```

If Step 4 was not needed, do not create an empty commit.

---

## Workflow Follow-up

- Tick the tracked tasks in `openspec/changes/refine-candidate-panel-spacing/tasks.md` after the implementation and visual verification pass.
- If the gap is tuned beyond 20 px, update both design documents as described in Task 2 Step 4.
- Archive `refine-candidate-panel-spacing` after review and manual verification.
- Rebuild the packaged exe only if the implementation task changes runtime behavior; this change is visual-only, but the final manual check should use the rebuilt executable if one is produced.

---

## Plan Self-Review

- **Spec coverage:** Task 1 covers the 6 px slot spacing, 20 px target gap, geometry test, and manual-section structure. Task 2 covers fixed-height, 760 px/canvas, full gate, and visual verification.
- **No placeholders:** Every code-changing step contains the complete test or method code, and every command includes an expected result.
- **Type/name consistency:** `_widget_vertical_gap`, `manual_section`, `manual_row`, `candidate_slots`, and `manual_input` match the existing codebase and the test file.
- **Scope check:** Only `candidate_panel.py` and `test_candidate_panel.py` change in the normal path. Documentation changes are conditional on any further tuning beyond 20 px.
