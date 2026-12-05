# Tasks

## 1. Layout Regression Coverage

- [x] 1.1 Add a focused test in `tests/ui/test_candidate_panel.py` that asserts the candidate slot spacing stays at 6 px and the gap between the third slot and the manual input row becomes 20 px, using the chosen spacer or manual-row container geometry; run `uv run --no-sync pytest tests/ui/test_candidate_panel.py -q` and confirm it fails before the layout change.
- [x] 1.2 Keep a fixed-height assertion proving the panel size is identical across IDLE, RECOGNIZING, READY, and FAILED after the gap change; verify the focused candidate-panel tests cover it.

## 2. Candidate Panel Spacing

- [x] 2.1 Add a targeted 20 px gap between the third candidate slot and the manual input row while keeping slot-to-slot spacing at 6 px; do not use a blanket top-level `setSpacing` change. Verify the focused layout and fixed-height tests pass.
- [x] 2.2 Run `uv run --no-sync pytest tests/ui/test_candidate_panel.py tests/ui/test_main_window.py tests/integration/test_candidate_panel_lifecycle.py -o addopts="" -q` and confirm all pass, including the 760 px canvas >= 400 px and panel <= 260 px checks.

## 3. Integration and Visual Verification

- [x] 3.1 Run `uv run --no-sync pytest -o addopts="" -q`, `uv run --no-sync ruff check .`, `uv run --no-sync mypy src`, `git diff --check`, and `openspec validate --all --strict`; verify all pass.
- [x] 3.2 Render or launch the panel at 100% scaling and confirm the 20 px gap reads as a separate paragraph while slot spacing still looks tight; if 20 px is too subtle, adjust to 24 px, update `design.md`, and rerun the height and 760 px checks.
- [x] 3.3 Rebuild and launch the exe, then manually confirm idle, ready, failure, and clear states keep the same spacing and panel height.

## Workflow Follow-up

- Archive the change after review and manual verification.
