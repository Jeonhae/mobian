# Tasks

## 1. Fixed candidate slots

- [x] 1.1 Add failing unit tests for `TextCandidateGroupWidget`: exactly three `candidate_slots`; empty slots are disabled, show `空槽`, and have tooltip `暂无候选`; one to three candidates fill the first slots and leave the rest empty; `candidate_buttons` contains only actual candidates; run `uv run --no-sync pytest tests/ui/test_candidate_panel.py -q` and confirm the new tests fail.
- [x] 1.2 Implement the fixed slots in `TextCandidateGroupWidget`, keeping `candidate_buttons` as the actual-candidate subset and preventing empty slots from emitting selections; run the focused tests until they pass.

## 2. Candidate panel states and fixed height

- [x] 2.1 Add failing tests for `CandidatePanel`: startup and clear show three empty slots and an enabled manual input; recognizing shows disabled slots/manual; ready fills candidates; empty candidates and failure keep three slots and enable manual input; panel height is stable across states; run the focused tests and confirm failure.
- [x] 2.2 Refactor `CandidatePanel` to keep one persistent `TextCandidateGroupWidget`, remove the placeholder label, make `set_state()` update slots/manual availability without owning status text, and keep height stable under `MAX_HEIGHT`; run `tests/ui/test_candidate_panel.py` until green.

## 3. MainWindow status and failure behavior

- [x] 3.1 Add failing MainWindow tests for: startup/clear status bar `请手写或输入一个字或词进行查询`; recognizing status; empty-candidate status; failure status `<原因>；请手动输入一个字或词`; missing-component status `未安装中文手写组件；请手动输入一个字或词，或点击状态栏的“安装手写组件”`; warning precedence over idle text; manual input submission still queries; run the focused tests and confirm failure.
- [x] 3.2 Update `MainWindow` to set the new idle/warning/failure status messages, enable manual input in FAILED, and remove reliance on candidate-panel placeholder text; run `tests/ui/test_main_window.py` and the new tests until green.

## 4. Integration and packaging verification

- [x] 4.1 Update `tests/integration/test_candidate_panel_lifecycle.py` and any layout tests for the fixed panel height; verify the 760 px window keeps the canvas at least 400 px and the panel remains within 260 px.
- [x] 4.2 Run `uv run --no-sync pytest -o addopts="" -q`, `uv run --no-sync ruff check .`, `uv run --no-sync mypy src`, `git diff --check`, and `openspec validate --all --strict`; verify all pass.
- [ ] 4.3 Rebuild the exe and launch it; manually confirm startup/clear show three `空槽` slots with manual input, recognition fills up to three slots, and failure/manual input works.

## Workflow follow-up

- Archive the change after implementation and manual verification.
- Update `openspec/specs/character-lookup/spec.md` and `openspec/specs/handwriting-input/spec.md` through archive.
- Push the final commits to GitHub and Gitee after review.
