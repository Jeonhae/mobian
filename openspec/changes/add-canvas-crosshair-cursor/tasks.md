# Tasks

## 1. Canvas Cursor

- [x] 1.1 Add `test_canvas_uses_crosshair_cursor` in `tests/ui/test_canvas.py`, asserting `canvas.cursor().shape() == Qt.CursorShape.CrossCursor`; run `uv run --no-sync pytest tests/ui/test_canvas.py -o addopts="" -q` and confirm it fails with the default arrow cursor.
- [x] 1.2 Set `self.setCursor(Qt.CursorShape.CrossCursor)` in `Canvas.__init__` in `src/mobian/ui/canvas.py`; run the canvas test file and confirm all tests pass.

## 2. Verification

- [x] 2.1 Run `uv run --no-sync pytest -o addopts="" -q`, `uv run --no-sync ruff check .`, `uv run --no-sync mypy src`, `git diff --check`, and `openspec validate --all --strict`; verify all pass.
- [x] 2.2 Launch or render the app and confirm the crosshair appears only over the canvas, disappears when the mouse leaves, and remains while drawing/recognizing; verify buttons and links keep their normal cursors.
- [x] 2.3 Build and smoke-test the packaged exe, then confirm the crosshair in the packaged app.

## Workflow Follow-up

- Archive `add-canvas-crosshair-cursor` after review and manual verification.
- Rebuild the repository that the desktop shortcut points to after merge if the packaged exe is refreshed.
