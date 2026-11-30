# Reserve Canvas Height Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** 固定手写画布高度，避免候选面板展开挤压画布并截断旧笔迹。

**Architecture:** `MainWindow` 将 `Canvas` 设为 400 px 固定高度、设置窗口最小/默认尺寸，并在左侧布局底部加 stretch；`CandidatePanel.MAX_HEIGHT` 从 300 调整为 260，候选内容超出时内部滚动。

**Tech Stack:** Python 3.12, PySide6, pytest, ruff, mypy

---

## File Structure

```text
Modify:
  src/mobian/ui/main_window.py
  src/mobian/ui/candidate_panel.py
  tests/ui/test_main_window.py
  tests/ui/test_candidate_panel.py
  README.md (if needed)
```

## Task 1: Fixed Canvas and Window Size

**Files:**
- Modify: `src/mobian/ui/main_window.py`
- Test: `tests/ui/test_main_window.py`

- [ ] **Step 1: Write failing layout tests**

Add to `tests/ui/test_main_window.py`:

```python
def test_canvas_has_fixed_height(qtbot):
    window = make_window(qtbot)
    assert window.canvas.height() == 400
    assert window.canvas.minimumHeight() == 400
    assert window.canvas.maximumHeight() == 400


def test_window_minimum_and_default_height(qtbot):
    window = make_window(qtbot)
    assert window.minimumHeight() == 760
    assert window.height() == 800


def test_candidate_panel_does_not_change_canvas_height(qtbot):
    window = make_window(qtbot)
    height = window.canvas.height()
    window.candidate_panel.set_groups(
        [
            group("甲", ["甲"]),
            group("乙", ["乙"]),
            group("丙", ["丙"]),
        ],
        RecognitionMode.MULTI,
    )
    assert window.canvas.height() == height
```

Use existing `group()` helper from the test module if present; otherwise add one matching the existing `tests/ui/test_candidate_panel.py` helper.

- [ ] **Step 2: Run and confirm failure**

```powershell
uv run pytest tests/ui/test_main_window.py -q -k "fixed_height or minimum_and_default or does_not_change_canvas"
```

Expected: FAIL because canvas and window sizes are not set.

- [ ] **Step 3: Set canvas and window geometry**

In `MainWindow.__init__`:

```python
self.setWindowTitle("mobian 生僻字查询")
self.setMinimumHeight(760)
self.resize(900, 800)
```

After creating `self.canvas`:

```python
from PySide6.QtWidgets import QSizePolicy  # add to imports
self.canvas.setFixedHeight(400)
self.canvas.setSizePolicy(
    QSizePolicy.Policy.Expanding,
    QSizePolicy.Policy.Fixed,
)
```

Change left layout:

```python
left_layout.addWidget(self.canvas)
left_layout.addLayout(mode_row)
left_layout.addWidget(self.candidate_panel)
left_layout.addStretch(1)
```

- [ ] **Step 4: Run focused tests**

```powershell
uv run pytest tests/ui/test_main_window.py -q
```

Expected: PASS, excluding existing tests that intentionally resize the window smaller (update only if they assume old default).

- [ ] **Step 5: Commit**

```powershell
git add src/mobian/ui/main_window.py tests/ui/test_main_window.py
git commit -m "feat: reserve fixed canvas height"
```

## Task 2: Candidate Panel Max Height 260

**Files:**
- Modify: `src/mobian/ui/candidate_panel.py`
- Test: `tests/ui/test_candidate_panel.py`

- [ ] **Step 1: Write failing cap test**

Add/update:

```python
def test_candidate_panel_max_height_is_260(qtbot):
    panel = CandidatePanel()
    qtbot.addWidget(panel)
    assert MAX_HEIGHT == 260
    panel.set_groups(
        [group(chr(0x4E00 + i), [chr(0x4E00 + i)]) for i in range(10)],
        RecognitionMode.MULTI,
    )
    assert panel.sizeHint().height() <= 260
    assert panel.height() <= 260
    assert panel._scroll.verticalScrollBar().maximum() > 0
```

- [ ] **Step 2: Run and confirm failure**

```powershell
uv run pytest tests/ui/test_candidate_panel.py -q -k "max_height_is_260"
```

Expected: FAIL because `MAX_HEIGHT` is 300.

- [ ] **Step 3: Change cap**

```python
MAX_HEIGHT = 260
```

Keep `MIN_HEIGHT=80`, internal scroll, `setMaximumHeight`, `_max_content_height`, and height calculation consistent. Do not change state/labels.

- [ ] **Step 4: Run focused/full tests**

```powershell
uv run pytest tests/ui/test_candidate_panel.py tests/ui/test_main_window.py -q
```

Expected: PASS.

- [ ] **Step 5: Commit**

```powershell
git add src/mobian/ui/candidate_panel.py tests/ui/test_candidate_panel.py
git commit -m "feat: cap candidate panel at 260px"
```

## Task 3: Docs, Gates, and Exe

**Files:**
- Modify: `README.md` (if needed)
- Verify: full project/exe

- [ ] **Step 1: Update README**

If README mentions candidate max height or canvas behavior, update it to:

```text
画布固定 400px；候选面板最高 260px，超出内部滚动。
```

- [ ] **Step 2: Run full gates**

```powershell
uv run pytest -q
uv run ruff check .
uv run mypy src
git diff --check
```

- [ ] **Step 3: Build and smoke**

```powershell
powershell -ExecutionPolicy Bypass -File scripts/build.ps1
```

Launch with temp APPDATA and `MOBIAN_SMOKE_TEST=1`; expect exit 0. Record startup smoke only; do not claim interactive GUI. Remove `mobian.spec`.

- [ ] **Step 4: Commit docs if changed**

```powershell
git add README.md
git commit -m "docs: document fixed canvas height"
```

## Workflow Follow-up

- Run `openspec validate reserve-canvas-height --strict`.
- Archive and sync `handwriting-input`/`character-lookup` after review.
