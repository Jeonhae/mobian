# Design

## Context

`Canvas` already stores completed strokes in `_strokes`, draws them in `paintEvent`, and emits `strokesChanged` when a stroke ends or the canvas is cleared. `MainWindow` currently has `查询 / 清空 / 设置` in one button row, and `_on_clear` already knows how to cancel recognition/group/word workers and reset candidates, results, query snapshots, and status.

See `proposal.md` - Why for the motivation. The behavior contract for undo is in `specs/handwriting-input/spec.md`.

## Goals / Non-Goals

**Goals:**

- Remove the most recently completed stroke on each undo.
- Keep earlier strokes unchanged; allow repeated undo until empty.
- Keep the undo button synchronized with canvas content.
- Invalidate old candidates/results and cancel in-flight work when undoing.
- Reuse the existing canvas signal and MainWindow reset/cancel paths.

**Non-Goals:**

- No redo.
- No Ctrl+Z shortcut.
- No change to stroke capture, pressure handling, rendering, query routing, recognition, candidate limits, or result-card behavior.
- No undo history beyond the existing `_strokes` list.

## Decisions

### Decision 1: Canvas owns stroke removal

Add a `Canvas.undo_last_stroke() -> bool` method that pops the last completed stroke, calls `update()`, emits `strokesChanged`, and returns whether a stroke was removed. If the canvas is empty, it returns `False` without emitting.

The canvas already owns stroke storage and redraw. Removing a stroke from outside would expose and mutate `_strokes` through the public list; a method keeps the invariant and lets tests exercise the behavior directly. A full command/undo-stack pattern is unnecessary because there is no redo and strokes are append-only.

### Decision 2: MainWindow owns button placement and orchestration

Add `self.undo_button = QPushButton("撤销")` and place it immediately before `query_button` in the button row:

```text
[撤销] [查询] [清空] [设置]
```

Connect `canvas.strokesChanged` to a small `_sync_undo_button()` helper that sets the button enabled state to `not self.canvas.is_empty()`. The button is independent of recognition state: it stays enabled whenever strokes exist, including while recognizing or after results are shown.

### Decision 3: Undo always invalidates in-flight work and old results

`_on_undo()` will mirror the relevant parts of `_on_clear()`:

1. If the canvas is empty, return.
2. Cancel recognition/group/word workers.
3. Reset multi-result state and favorite warning.
4. Clear the candidate panel, result cards, word card, and query snapshots.
5. Remove the last stroke via `canvas.undo_last_stroke()`.
6. Re-enable the query button and restore the “已撤销上一笔” / warning-aware status message.

This means undo is always available when strokes exist, even during recognition. Cancelling first prevents stale worker signals from repopulating results for ink that no longer exists. The existing query tokens and cancellation helpers already protect against late signals.

### Decision 4: Only completed strokes are undoable

`undo_last_stroke()` operates on `_strokes`, not the in-progress `_current` stroke. A button click normally follows a mouse/tablet release, so this matches the user action. An active stroke is left untouched rather than being silently discarded.

### Decision 5: No keyboard shortcut

Only the button is in scope. `QLineEdit` in the manual-input row keeps its normal Ctrl+Z text-editing behavior, avoiding focus-dependent ambiguity between text undo and canvas undo.

### Decision 6: Undo status feedback with warning priority

After a successful undo, show `已撤销上一笔` when there is no missing-component/dictionary warning; otherwise preserve the existing warning. Implement a `_undo_status_message()` helper: if `_idle_status_message()` equals `IDLE_STATUS_TEXT`, return `已撤销上一笔`; otherwise return the warning-aware message. Do not add a timer; the message remains until the next user action.

## Risks / Trade-offs

- **[Undo during recognition leaves stale worker signals]** -> Cancel workers and increment tokens before removing the stroke; rely on the existing stale-result guards.
- **[Old results remain visible after canvas changes]** -> Reuse the `_on_clear` reset path in `_on_undo` and cover it with a test that draws, queries, then undoes.
- **[Button state drifts from canvas content]** -> Drive it only from `strokesChanged`, and set the initial disabled state after constructing the canvas.
- **[Pop from the public strokes list violates invariants]** -> Keep removal inside `Canvas.undo_last_stroke()`.
- **[User expects redo or Ctrl+Z]** -> Explicit non-goals; document them in the design and keep the UI focused.

## Migration Plan

No data, configuration, or API migration. Rollback is removing the undo button and the canvas method; existing clear/query behavior is unchanged.

## Open Questions

None.
