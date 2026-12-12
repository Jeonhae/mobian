# Add Canvas Crosshair Cursor Design

**Date:** 2026-12-12

**Status:** Proposed

**OpenSpec change:** `openspec/changes/add-canvas-crosshair-cursor/`

## Context

`Canvas` currently sets focus policy and a white background but no cursor, so mouse hover uses the default arrow. Other widgets set cursors only where semantics require it; for example, the customization link uses `PointingHandCursor`.

The canvas uses a fixed 3 px pen and has no adjustable brush size or brush preview. See `openspec/changes/add-canvas-crosshair-cursor/proposal.md` - Why for the motivation. This is a visual affordance change with no spec-level behavior delta; the OpenSpec change uses `skip_specs: true`.

## Goals / Non-Goals

**Goals:**

- Show a precise drawing cursor over the canvas.
- Use a system cursor so size, DPI, and high-contrast behavior follow the OS.
- Restore other widgets’ cursors automatically when the mouse leaves the canvas.
- Keep the implementation and test surface minimal.

**Non-Goals:**

- No custom pen/pen-tip bitmap cursor.
- No brush-size circle or size preview.
- No cursor change while drawing or while recognition is running.
- No change to mouse/tablet input handling, stroke data, undo, querying, recognition, candidate behavior, or packaging.

## Decisions

### 1. Use `Qt.CursorShape.CrossCursor`

The canvas will use the system crosshair cursor. Its center gives a precise start point, it is the common convention for annotation, whiteboard, screenshot, PDF markup, and drawing tools, and it needs no image asset, hotspot, or DPI variant.

Alternatives considered:

- **Custom pen/pen-tip cursor**: visually closer to handwriting, but requires an asset, hotspot coordinates, DPI handling, and contrast checks on the white canvas. Not justified for the current fixed pen.
- **Brush-size circle**: useful when brush size is adjustable; misleading with a fixed 3 px pen.
- **Pointing hand**: implies a clickable object, not a drawing surface.
- **Default arrow**: neutral but gives no “draw here” affordance.

### 2. Set the cursor on the Canvas widget itself

Set `self.setCursor(Qt.CursorShape.CrossCursor)` in `Canvas.__init__`. Qt applies the widget cursor while the pointer is over that widget and restores the appropriate cursor for other widgets automatically. No `enterEvent`/`leaveEvent` overrides or global cursor state are needed.

### 3. Keep the crosshair throughout drawing and recognition

The cursor remains a crosshair while a stroke is being drawn and while recognition is running. A busy cursor would incorrectly imply the canvas is unavailable; the canvas remains interactive, including undo. Hiding the cursor while drawing would be harmful for mouse users.

### 4. No custom cursor asset

No `.cur`/`.png` asset, `QCursor` hotspot, or theme-specific cursor is introduced. This keeps packaging unchanged and lets Windows handle accessibility settings.

## State Behavior

```text
mouse enters canvas       -> CrossCursor
mouse hovers canvas       -> CrossCursor
mouse holds and draws     -> CrossCursor
recognition is running    -> CrossCursor
mouse leaves canvas       -> other widget/system cursor
mouse over buttons/links  -> each widget's own cursor
```

## Testing

- Add `test_canvas_uses_crosshair_cursor` in `tests/ui/test_canvas.py`:
  ```python
  def test_canvas_uses_crosshair_cursor(qtbot):
      canvas = Canvas()
      qtbot.addWidget(canvas)
      assert canvas.cursor().shape() == Qt.CursorShape.CrossCursor
  ```
- Run the canvas test file, then the full gate:
  ```powershell
  uv run --no-sync pytest tests/ui/test_canvas.py -o addopts="" -q
  uv run --no-sync pytest -o addopts="" -q
  uv run --no-sync ruff check .
  uv run --no-sync mypy src
  git diff --check
  openspec validate --all --strict
  ```
- Launch or render the app and confirm the crosshair appears only over the canvas, remains while drawing/recognizing, and that buttons/links keep their normal cursors.

## Risks / Trade-offs

- **[Crosshair could feel less “handwriting-like” than a pen]** -> It is the standard precise-drawing affordance and is reversible; a custom pen cursor can be a later design change if desired.
- **[Pen/tablet hover may show the same cursor or the OS pen cursor]** -> Qt/Windows owns pen cursor presentation; no additional behavior is introduced.
- **[Cursor contrast on the white canvas]** -> The system cursor follows the OS theme and accessibility settings; no hard-coded color.
- **[Cursor may be set on a child widget later]** -> Keep the setting on `Canvas` itself; child widgets are not part of the drawing surface.

## Migration Plan

No data, configuration, or API migration. Rollback is removing the single cursor assignment in `Canvas.__init__`.

## Open Questions

None.
