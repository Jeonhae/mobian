# Tasks

## 1. Canvas Undo

- [x] 1.1 Add failing tests in `tests/ui/test_canvas.py` for `undo_last_stroke()`: removes only the last completed stroke, preserves earlier strokes, emits `strokesChanged`, and returns `False` without emitting on an empty canvas; run `uv run --no-sync pytest tests/ui/test_canvas.py -o addopts="" -q` and confirm the new tests fail because the method does not exist.
- [x] 1.2 Implement `Canvas.undo_last_stroke()` in `src/mobian/ui/canvas.py`; run `uv run --no-sync pytest tests/ui/test_canvas.py -o addopts="" -q` and confirm all canvas tests pass.

## 2. MainWindow Undo Button and Reset

- [x] 2.1 Add failing tests in `tests/ui/test_main_window.py` for: the button row order `撤销 / 查询 / 清空 / 设置`, undo disabled on startup, enabled after a completed stroke, repeated undo removes strokes until empty and disables the button, and status shows `已撤销上一笔`; run the focused tests and confirm they fail.
- [x] 2.2 Add failing tests for undo during recognition and undo after candidates/results exist: clicking undo cancels in-flight work, clears the candidate panel/result panel/query snapshots, re-enables the query button, and preserves missing-component/dictionary warnings over the undo message; run the focused tests and confirm they fail.
- [x] 2.3 Implement the undo button, `canvas.strokesChanged` synchronization, and `_on_undo()` orchestration in `src/mobian/ui/main_window.py`; run `uv run --no-sync pytest tests/ui/test_main_window.py -o addopts="" -q` and confirm all main-window tests pass.

## 3. Integration and Verification

- [x] 3.1 Add an integration test covering draw → query → undo → result reset → re-query using the remaining strokes; run `uv run --no-sync pytest tests/integration/test_candidate_panel_lifecycle.py -o addopts="" -q` and confirm it passes.
- [x] 3.2 Run `uv run --no-sync pytest -o addopts="" -q`, `uv run --no-sync ruff check .`, `uv run --no-sync mypy src`, `git diff --check`, and `openspec validate --all --strict`; verify all pass.
- [x] 3.3 Render or launch the app and manually confirm: undo sits left of query, repeated clicks remove strokes in reverse order, empty canvas disables undo, recognition in progress is cancelled by undo, old results disappear, the status shows `已撤销上一笔` without warnings, and warnings remain visible when present.

## Workflow Follow-up

- Archive `add-canvas-undo` after review and manual verification.
