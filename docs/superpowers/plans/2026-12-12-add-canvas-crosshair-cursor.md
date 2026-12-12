# Add Canvas Crosshair Cursor Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** Show a system crosshair cursor over the handwriting canvas so the drawing surface is obvious and the precise start point is visible.

**Architecture:** Set `Qt.CursorShape.CrossCursor` on the `Canvas` widget in `Canvas.__init__`. Qt handles hover/leave cursor restoration per widget, so no enter/leave overrides or global cursor state are needed. Add one cursor-shape test and keep the existing input behavior untouched.

**Tech Stack:** PySide6, pytest + pytest-qt, ruff, mypy, OpenSpec.

---

## File Structure

- Modify: `src/mobian/ui/canvas.py`
  - Add the crosshair cursor assignment in `Canvas.__init__`.
- Modify: `tests/ui/test_canvas.py`
  - Add `test_canvas_uses_crosshair_cursor`.
- No other production or test files should change.

Baseline: `main` at the commit that adds this plan; 537 tests currently pass. The plan commit will be the execution base.

---

### Task 1: Canvas Crosshair Cursor

**Files:**
- Modify: `src/mobian/ui/canvas.py`
- Modify: `tests/ui/test_canvas.py`

- [ ] **Step 1: Add the failing cursor test**

Add this test near the existing canvas tests:

```python
def test_canvas_uses_crosshair_cursor(qtbot):
    canvas = Canvas()
    qtbot.addWidget(canvas)
    assert canvas.cursor().shape() == Qt.CursorShape.CrossCursor
```

`tests/ui/test_canvas.py` already imports `Qt`, so no import change is needed.

- [ ] **Step 2: Run the test and confirm it fails**

```powershell
uv run --no-sync pytest tests/ui/test_canvas.py::test_canvas_uses_crosshair_cursor -o addopts="" -q
```

Expected: FAIL because the default canvas cursor is `Qt.CursorShape.ArrowCursor`.

- [ ] **Step 3: Set the cursor in `Canvas.__init__`**

In `src/mobian/ui/canvas.py`, add the cursor assignment next to the existing focus/style setup:

```python
        self.setFocusPolicy(Qt.FocusPolicy.StrongFocus)
        self.setCursor(Qt.CursorShape.CrossCursor)
        self.setStyleSheet("background: white;")
```

No `enterEvent`/`leaveEvent` overrides, custom assets, or global cursor state are needed.

- [ ] **Step 4: Run the focused test and confirm it passes**

```powershell
uv run --no-sync pytest tests/ui/test_canvas.py::test_canvas_uses_crosshair_cursor -o addopts="" -q
```

Expected: `1 passed`.

- [ ] **Step 5: Run the full canvas test file**

```powershell
uv run --no-sync pytest tests/ui/test_canvas.py -o addopts="" -q
```

Expected: all canvas tests pass.

- [ ] **Step 6: Commit the cursor change**

```powershell
git add src/mobian/ui/canvas.py tests/ui/test_canvas.py
git commit -m "feat: use crosshair cursor on canvas"
```

---

### Task 2: Full Gate and Visual Verification

**Files:**
- No production changes expected.

- [ ] **Step 1: Run the full gate**

```powershell
uv run --no-sync pytest -o addopts="" -q
uv run --no-sync ruff check .
uv run --no-sync mypy src
git diff --check
openspec validate --all --strict
```

Expected:

- pytest: all tests pass (538 tests, assuming the new cursor test is the only added test)
- ruff: `All checks passed!`
- mypy: `Success: no issues found`
- `git diff --check`: no output
- OpenSpec: 9 passed, 0 failed

- [ ] **Step 2: Visually verify cursor behavior**

Launch the app from source:

```powershell
uv run --no-sync python -m mobian
```

Confirm:

- The pointer becomes a crosshair when it enters the white canvas.
- The crosshair remains while holding the mouse button and drawing a stroke.
- The crosshair remains while recognition is running.
- Moving over the buttons, candidate panel, result panel, and “点我定制” link restores their normal cursors.
- Moving the pointer out of the canvas restores the surrounding widget/system cursor.

The unit test locks the cursor shape; the manual check confirms hover/leave behavior.

- [ ] **Step 3: Build and smoke-test the packaged exe**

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

- [ ] **Step 4: No additional commit**

Task 1 contains the only code/test change. If Task 2 reveals no issue, do not create an empty commit.

---

## Workflow Follow-up

- Tick tasks 1.1–2.3 in `openspec/changes/add-canvas-crosshair-cursor/tasks.md` after verification.
- Commit the ticked task list with `docs: mark canvas crosshair cursor verified`.
- Archive `add-canvas-crosshair-cursor` after review and manual verification.
- Rebuild the repository that the desktop shortcut points to after the final code is merged, so the shortcut launches the new cursor version.

---

## Plan Self-Review

- **Spec coverage:** Task 1 covers the cursor assignment and cursor-shape test; Task 2 covers the full gate, hover/leave/manual behavior, and packaged exe.
- **No placeholders:** Every code-changing step contains the complete test or implementation code, and every command includes an expected result.
- **Type/name consistency:** `Canvas`, `Qt.CursorShape.CrossCursor`, and `test_canvas_uses_crosshair_cursor` match the existing codebase and test file.
- **Scope check:** Only `canvas.py` and `test_canvas.py` change; no input, stroke, undo, query, recognition, or packaging behavior is modified.
