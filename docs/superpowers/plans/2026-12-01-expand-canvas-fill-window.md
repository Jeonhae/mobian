# Expand Canvas to Fill Window Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** Let the handwriting canvas fill the window's leftover height while keeping a 400 px minimum, and render the query PNG from the ink bounding box so window shrinking never drops strokes.

**Architecture:** Layout: replace the fixed 400 px canvas plus trailing stretch with `setMinimumHeight(400)` and an `Expanding` vertical policy; the canvas becomes the only widget that absorbs extra height. Rendering: `Canvas.render_png()` computes the stroke bounding box and calls `render_strokes()` with a new `origin` offset; Windows Ink recognition remains stroke-based and untouched.

**Tech Stack:** Python 3.12, PySide6, Pillow, pytest + pytest-qt, ruff, mypy.

**Design:** `docs/superpowers/specs/2026-12-01-expand-canvas-fill-window-design.md`

**OpenSpec change:** `openspec/changes/expand-canvas-fill-window/`

**Execution note:** Run on a feature worktree/branch (superpowers:using-git-worktrees). After each task, tick the matching items in `openspec/changes/expand-canvas-fill-window/tasks.md` and include that file in the task commit.

---

## File Structure

Modify:

- `src/mobian/infra/image_renderer.py` — add `origin` offset to `render_strokes`.
- `src/mobian/ui/canvas.py` — render the query PNG from the stroke bounding box.
- `src/mobian/ui/main_window.py` — canvas minimum height + `Expanding`, remove trailing stretch.
- `tests/infra/test_image_renderer.py` — origin translation test.
- `tests/ui/test_canvas.py` — bbox size, single point, shrink, empty tests.
- `tests/ui/test_main_window.py` — replace three fixed-height tests with layout invariants.
- `tests/integration/test_candidate_panel_lifecycle.py` — replace the fixed-canvas lifecycle assertion with the new compress-but-not-below-400 contract.
- `README.md` — replace the fixed-height description.
- `openspec/changes/expand-canvas-fill-window/tasks.md` — tick completed items.

No new modules, dependencies, or data formats.

---

## Task 1: Add Origin Offset to `render_strokes`

**Files:**
- Modify: `src/mobian/infra/image_renderer.py`
- Modify: `tests/infra/test_image_renderer.py`

- [x] **Step 1: Write the failing test**

In `tests/infra/test_image_renderer.py`, add `ImageOps` to the Pillow import and append this helper and test:

```python
from PIL import Image, ImageOps
```

```python
def _ink_bbox(png: bytes):
    image = Image.open(io.BytesIO(png)).convert("L")
    return ImageOps.invert(image).getbbox()


def test_render_strokes_origin_shifts_ink():
    strokes = [
        [[(10.0, 10.0, 1.0)]],
        [[(10.0, 10.0, 1.0), (40.0, 40.0, 1.0)]],
    ]

    for stroke in strokes:
        default_box = _ink_bbox(render_strokes(stroke, (100, 100)))
        shifted_box = _ink_bbox(render_strokes(stroke, (100, 100), origin=(10.0, 10.0)))

        assert default_box is not None
        assert shifted_box is not None
        for default, shifted in zip(default_box, shifted_box, strict=True):
            assert abs(shifted - (default - 20)) <= 2
```

- [x] **Step 2: Run the test to verify it fails**

Run:

```powershell
uv run pytest tests/infra/test_image_renderer.py::test_render_strokes_origin_shifts_ink -q
```

Expected: FAIL with `TypeError: render_strokes() got an unexpected keyword argument 'origin'`.

- [x] **Step 3: Implement the origin offset**

Replace `render_strokes` in `src/mobian/infra/image_renderer.py` with:

```python
def render_strokes(
    strokes: list[Stroke],
    size: tuple[int, int],
    *,
    scale: float = DEFAULT_SCALE,
    padding: int = DEFAULT_PADDING,
    origin: tuple[float, float] = (0.0, 0.0),
) -> bytes:
    width = round(size[0] * scale) + 2 * padding
    height = round(size[1] * scale) + 2 * padding
    image = Image.new("RGB", (width, height), "white")
    draw = ImageDraw.Draw(image)
    origin_x, origin_y = origin
    for stroke in strokes:
        if not stroke:
            continue
        if len(stroke) == 1:
            x, y, pressure = stroke[0]
            radius = _stroke_width(pressure, scale) / 2
            cx = (x - origin_x) * scale + padding
            cy = (y - origin_y) * scale + padding
            draw.ellipse(
                [cx - radius, cy - radius, cx + radius, cy + radius],
                fill="black",
            )
            continue
        points = [
            ((x - origin_x) * scale + padding, (y - origin_y) * scale + padding)
            for x, y, _ in stroke
        ]
        draw.line(
            points,
            fill="black",
            width=_stroke_width(stroke[-1][2], scale),
            joint="curve",
        )
    buffer = io.BytesIO()
    image.save(buffer, format="PNG")
    return buffer.getvalue()
```

- [x] **Step 4: Run the renderer tests to verify they pass**

Run:

```powershell
uv run pytest tests/infra/test_image_renderer.py -q
```

Expected: `4 passed` (the three existing tests plus the new one).

- [x] **Step 5: Commit**

```powershell
git add src/mobian/infra/image_renderer.py tests/infra/test_image_renderer.py openspec/changes/expand-canvas-fill-window/tasks.md
git commit -m "feat: add origin offset to stroke rendering"
```

---

## Task 2: Render the Query PNG from the Ink Bounding Box

**Files:**
- Modify: `src/mobian/ui/canvas.py`
- Modify: `tests/ui/test_canvas.py`

- [x] **Step 1: Write the failing tests**

At the top of `tests/ui/test_canvas.py`, add module-level imports:

```python
import io

from PIL import Image, ImageOps
```

Remove the now-redundant local `import io` and `from PIL import Image` inside `test_render_png_is_decodable`.

Append these helpers and tests at the end of `tests/ui/test_canvas.py`:

```python
def _png_size(png: bytes) -> tuple[int, int]:
    return Image.open(io.BytesIO(png)).size


def _ink_bbox(png: bytes):
    image = Image.open(io.BytesIO(png)).convert("L")
    return ImageOps.invert(image).getbbox()


def test_render_png_empty_canvas_returns_empty(qtbot):
    canvas = Canvas()
    qtbot.addWidget(canvas)

    assert canvas.render_png() == b""


def test_render_png_uses_ink_bbox_size(qtbot):
    canvas = Canvas()
    qtbot.addWidget(canvas)
    canvas.resize(400, 400)
    canvas.begin_stroke(50, 60, 1.0)
    canvas.extend_stroke(150, 160, 1.0)
    canvas.end_stroke()

    png = canvas.render_png()

    assert _png_size(png) == (100 * 2 + 2 * 24, 100 * 2 + 2 * 24)


def test_render_png_single_point_uses_minimum_size(qtbot):
    canvas = Canvas()
    qtbot.addWidget(canvas)
    canvas.begin_stroke(10, 20, 1.0)
    canvas.end_stroke()

    png = canvas.render_png()

    assert _png_size(png) == (1 * 2 + 2 * 24, 1 * 2 + 2 * 24)
    assert _ink_bbox(png) is not None


def test_render_png_keeps_full_ink_after_canvas_shrinks(qtbot):
    canvas = Canvas()
    qtbot.addWidget(canvas)
    canvas.resize(400, 400)
    canvas.begin_stroke(50, 60, 1.0)
    canvas.extend_stroke(150, 380, 1.0)
    canvas.end_stroke()
    before = canvas.render_png()

    canvas.resize(200, 200)
    after = canvas.render_png()

    assert _png_size(after) == _png_size(before) == (100 * 2 + 2 * 24, 320 * 2 + 2 * 24)
    after_box = _ink_bbox(after)
    assert after_box is not None
    left, top, right, bottom = after_box
    assert right - left >= 100 * 2
    assert bottom - top >= 320 * 2
    assert before == after
```

- [x] **Step 2: Run the tests to verify they fail**

Run:

```powershell
uv run pytest tests/ui/test_canvas.py -q
```

Expected: FAIL on `test_render_png_uses_ink_bbox_size` (actual size `848 x 848` instead of `248 x 248`) and on `test_render_png_single_point_uses_minimum_size` (actual size follows the 400 px canvas instead of `50 x 50`). `test_render_png_empty_canvas_returns_empty` already passes and must keep passing.

- [x] **Step 3: Implement bounding-box rendering**

In `src/mobian/ui/canvas.py`, add `import math` at the top, then replace `render_png` with:

```python
    def render_png(self) -> bytes:
        if not self._strokes:
            return b""
        xs = [point[0] for stroke in self._strokes for point in stroke]
        ys = [point[1] for stroke in self._strokes for point in stroke]
        if not xs:
            return b""
        left = math.floor(min(xs))
        top = math.floor(min(ys))
        right = math.ceil(max(xs))
        bottom = math.ceil(max(ys))
        size = (max(1, right - left), max(1, bottom - top))
        return render_strokes(
            self._strokes,
            size,
            origin=(float(left), float(top)),
        )
```

- [x] **Step 4: Run the canvas tests to verify they pass**

Run:

```powershell
uv run pytest tests/ui/test_canvas.py -q
```

Expected: `9 passed` (four existing tests, four Task 2 tests, plus the fractional test added during review).

- [x] **Step 5: Type-check and lint**

Run:

```powershell
uv run ruff check src/mobian/ui/canvas.py src/mobian/infra/image_renderer.py tests/ui/test_canvas.py
uv run mypy src
```

Expected: `All checks passed!` and `Success: no issues found in 30 source files`.

- [x] **Step 6: Commit**

```powershell
git add src/mobian/ui/canvas.py tests/ui/test_canvas.py openspec/changes/expand-canvas-fill-window/tasks.md
git commit -m "feat: render query PNG from ink bounds"
```

---

## Task 3: Let the Canvas Fill Remaining Window Height

**Files:**
- Modify: `src/mobian/ui/main_window.py`
- Modify: `tests/ui/test_main_window.py`
- Modify: `tests/integration/test_candidate_panel_lifecycle.py`

- [x] **Step 1: Write the failing layout tests**

In `tests/ui/test_main_window.py`, update the QtWidgets import:

```python
from PySide6.QtWidgets import (
    QApplication,
    QMessageBox,
    QPushButton,
    QSizePolicy,
)
```

Replace the three tests `test_canvas_has_fixed_height`, `test_canvas_height_stays_400_after_window_resize`, and `test_expanding_text_candidates_keep_canvas_height` (currently lines 261-306) with:

```python
def test_canvas_has_minimum_height_and_expands(qtbot):
    window = make_window(qtbot)

    assert window.canvas.minimumHeight() == 400
    assert window.canvas.maximumHeight() > 400
    assert (
        window.canvas.sizePolicy().verticalPolicy()
        == QSizePolicy.Policy.Expanding
    )
    assert (
        window.canvas.sizePolicy().horizontalPolicy()
        == QSizePolicy.Policy.Expanding
    )
    assert window.canvas.height() >= 400


def test_canvas_grows_with_window_and_never_below_minimum(qtbot):
    window = make_window(qtbot)

    window.resize(900, 760)
    QApplication.processEvents()
    small = window.canvas.height()

    window.resize(900, 800)
    QApplication.processEvents()
    assert window.canvas.height() > small

    window.resize(900, 760)
    QApplication.processEvents()
    assert window.canvas.height() >= 400


def test_expanding_text_candidates_may_compress_canvas_but_keep_minimum(qtbot):
    window = make_window(qtbot)
    QApplication.processEvents()
    before = window.canvas.height()

    window.candidate_panel.set_text_candidates(
        [
            TextCandidate("一" * 40),
            TextCandidate("二" * 40),
            TextCandidate("三" * 40),
        ]
    )
    QApplication.processEvents()

    panel = window.candidate_panel
    assert panel.text_group is not None
    assert panel.height() <= MAX_HEIGHT
    assert window.canvas.height() < before
    assert window.canvas.height() >= 400

    window.resize(900, 760)
    QApplication.processEvents()
    assert window.canvas.height() >= 400
    assert panel.height() <= MAX_HEIGHT


def test_left_layout_has_no_trailing_stretch(qtbot):
    window = make_window(qtbot)
    central = window.centralWidget()
    assert central is not None
    central_layout = central.layout()
    assert central_layout is not None
    left = central_layout.itemAt(0).widget()
    assert left is not None
    left_layout = left.layout()
    assert left_layout is not None
    assert all(
        left_layout.itemAt(i).spacerItem() is None
        for i in range(left_layout.count())
    )
```

Then in `tests/integration/test_candidate_panel_lifecycle.py`, replace the whole `test_canvas_stays_fixed_while_candidates_expand` function with:

```python
def test_canvas_compresses_while_candidates_expand(qtbot, tmp_path: Path):
    window = _make_window(qtbot, IdleLookupService(), tmp_path)
    assert window.canvas.minimumHeight() == 400
    assert window.canvas.maximumHeight() > 400
    assert window.minimumHeight() == 760

    before = window.canvas.height()
    window.candidate_panel.set_text_candidates([], warning="很长的提示" * 200)
    QApplication.processEvents()

    assert window.candidate_panel.sizeHint().height() == MAX_HEIGHT
    assert window.canvas.height() < before
    assert window.canvas.height() >= 400
```

Preserve the existing `warning="很长的提示" * 200` argument byte-for-byte; the file is UTF-8 and the console may mangle the Chinese string.

- [x] **Step 2: Run the tests to verify they fail**

Run:

```powershell
uv run --no-sync pytest tests/ui/test_main_window.py tests/integration/test_candidate_panel_lifecycle.py -q
```

Expected: FAIL on `test_canvas_has_minimum_height_and_expands` (`maximumHeight() > 400` is false, policy is `Fixed`), `test_canvas_grows_with_window_and_never_below_minimum` (height stays 400), and `test_left_layout_has_no_trailing_stretch` (a spacer exists). The rewritten `tests/integration/test_candidate_panel_lifecycle.py::test_canvas_compresses_while_candidates_expand` also fails pre-change: it asserts `maximumHeight() > 400`, which the fixed canvas violates.

- [x] **Step 3: Implement the layout change**

In `src/mobian/ui/main_window.py`, replace lines 94-99:

```python
        self.canvas = Canvas()
        self.canvas.setFixedHeight(400)
        canvas_policy = self.canvas.sizePolicy()
        canvas_policy.setVerticalPolicy(QSizePolicy.Policy.Fixed)
        canvas_policy.setHorizontalPolicy(QSizePolicy.Policy.Expanding)
        self.canvas.setSizePolicy(canvas_policy)
```

with:

```python
        self.canvas = Canvas()
        self.canvas.setMinimumHeight(400)
        canvas_policy = self.canvas.sizePolicy()
        canvas_policy.setVerticalPolicy(QSizePolicy.Policy.Expanding)
        canvas_policy.setHorizontalPolicy(QSizePolicy.Policy.Expanding)
        self.canvas.setSizePolicy(canvas_policy)
```

Then remove the trailing stretch at line 134:

```python
        left_layout.addWidget(self.candidate_panel)
        left_layout.addStretch(1)
```

becomes:

```python
        left_layout.addWidget(self.candidate_panel)
```

Leave `setMinimumHeight(760)` and `resize(900, 800)` unchanged.

- [x] **Step 4: Run the window tests to verify they pass**

Run:

```powershell
uv run pytest tests/ui/test_main_window.py -q
```

Expected: all tests pass.

- [x] **Step 5: Run the full UI and integration suites**

Run:

```powershell
uv run --no-sync pytest tests/ui tests/integration -q
```

Expected: all tests pass.

- [x] **Step 6: Commit**

```powershell
git add src/mobian/ui/main_window.py tests/ui/test_main_window.py tests/integration/test_candidate_panel_lifecycle.py openspec/changes/expand-canvas-fill-window/tasks.md docs/superpowers/plans/2026-12-01-expand-canvas-fill-window.md
git commit -m "feat: let canvas fill remaining window height"
```

---

## Task 4: Update Documentation and Verify the Whole Change

**Files:**
- Modify: `README.md`
- Modify: `openspec/changes/expand-canvas-fill-window/tasks.md`

- [x] **Step 1: Update the README layout paragraph**

Replace line 15 of `README.md` with:

```markdown
候选面板始终可见：启动和清空后显示“写一个字或词，显示本地候选”，查询时显示“识别中…”，识别失败时显示失败占位。整个候选面板（含标题）高度随内容自适应，最高 260px，超出后在面板内滚动。画布最小高度 400px，窗口增高时画布填满剩余空间；候选面板展开可占用画布高度，但画布不低于 400px。窗口最小高度 760px，默认窗口 900×800。窗口缩小或候选面板展开时，画布外的旧笔迹（常见于底部）可能暂时不可见，但查询仍使用完整笔迹。重新查询会清空旧候选并取消未完成的识别。
```

- [x] **Step 2: Run the full quality gate**

Run:

```powershell
uv run pytest -q
uv run ruff check .
uv run mypy src
git diff --check
```

Expected: all tests pass, `All checks passed!`, `Success: no issues found in 30 source files`, and no whitespace errors.

- [x] **Step 3: Validate the OpenSpec change**

Run:

```powershell
openspec validate --all --strict
```

Expected: 6 specs plus the `expand-canvas-fill-window` change all pass.

- [x] **Step 4: Commit the documentation**

```powershell
git add README.md openspec/changes/expand-canvas-fill-window/tasks.md
git commit -m "docs: describe expandable canvas layout"
```

- [x] **Step 5: Rebuild the executable and run the startup smoke**

Run:

```powershell
powershell -ExecutionPolicy Bypass -File scripts/build.ps1
```

Then:

```powershell
$smoke = Join-Path $env:TEMP ("mobian-expand-" + [guid]::NewGuid().ToString("N"))
New-Item -ItemType Directory -Path $smoke | Out-Null
$oldAppData = $env:APPDATA
$oldSmoke = $env:MOBIAN_SMOKE_TEST
$env:APPDATA = $smoke
$env:MOBIAN_SMOKE_TEST = "1"
$p = Start-Process -FilePath ".\dist\mobian\mobian.exe" -Wait -PassThru
"smoke_exit=$($p.ExitCode)"
"bytes=" + (Get-Item "dist\mobian\mobian.exe").Length
$env:APPDATA = $oldAppData
$env:MOBIAN_SMOKE_TEST = $oldSmoke
Remove-Item -LiteralPath "mobian.spec" -ErrorAction SilentlyContinue
```

Expected: `smoke_exit=0`, a `dist\mobian\mobian.exe` size, and no leftover `mobian.spec`.

- [x] **Step 6: Report the result**

Report the test counts, gate results, exe size, and smoke exit code. State explicitly that the manual tablet handwriting flow was not exercised.

---

## Workflow Follow-up

- Manually verify on a tablet: growing the window enlarges the canvas, three candidates never push the canvas below 400 px, shrinking the window then querying still recognizes the full handwriting.
- After manual verification, archive the OpenSpec change and sync the main `handwriting-input` spec.

## Self-Review

- Spec coverage: layout (Task 3), bbox rendering (Tasks 1-2), recognition unchanged (no code change; Task 2 proves the PNG keeps full ink), tests (Tasks 1-3), README and gates (Task 4).
- Placeholder scan: no TBD/TODO; every code step contains runnable code.
- Type consistency: `origin: tuple[float, float]`, `render_strokes(..., origin=...)`, and the `_png_size`/`_ink_bbox` helpers are used consistently across tasks.
