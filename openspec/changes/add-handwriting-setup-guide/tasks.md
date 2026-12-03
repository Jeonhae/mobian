# Tasks

## 1. Distinguish missing Chinese handwriting from Windows Ink failures

- [ ] 1.1 Add failing tests in `tests/infra/test_windows_ink.py` for a missing Chinese recognizer raising `ChineseHandwritingUnavailable` and other initialization failures continuing to raise `LocalRecognizerUnavailable`; run `uv run --no-sync pytest tests/infra/test_windows_ink.py -q` and confirm the new test fails.
- [ ] 1.2 Add the `ChineseHandwritingUnavailable` subclass and raise it only when no Chinese recognizer is present; run the focused tests until they pass.

## 2. Add the handwriting setup dialog

- [ ] 2.1 Add failing tests for `HandwritingSetupDialog` covering title, steps text, `打开语言设置` / `重新检测` / `稍后` signals, disabled retry during detection, and visible error text; run `uv run --no-sync pytest tests/ui/test_handwriting_setup.py -q` and confirm the tests fail for the missing dialog.
- [ ] 2.2 Implement `src/mobian/ui/handwriting_setup.py` with the modal dialog, button signals, busy state, and error label; run the focused tests until they pass.

## 3. Integrate guide, retry, and manual input in MainWindow

- [ ] 3.1 Add failing tests in `tests/ui/test_main_window.py` or `tests/ui/test_handwriting_setup.py` for: guide shown only when Chinese handwriting is missing; language settings opened via `ms-settings:regionlanguage`; retry success updates `local_recognizer` and `lookup_service` and closes the dialog; retry failure keeps it open with a message; `稍后` suppresses future automatic popups; missing-component query shows manual input instead of the generic failure; Windows Ink failure does not show the language guide.
- [ ] 3.2 Implement the MainWindow factory, status flags, `_show_handwriting_setup`, retry handler, and `_on_query` manual-input fallback; run `uv run --no-sync pytest tests/ui/test_handwriting_setup.py tests/ui/test_main_window.py -q` until green.

## 4. Wire startup state and document installation

- [ ] 4.1 Add failing `tests/test_app.py` coverage for passing `handwriting_missing` to the window, scheduling the guide only when Chinese handwriting is missing, and skipping the guide when `MOBIAN_SMOKE_TEST=1`; run the focused tests and confirm failure.
- [ ] 4.2 Update `src/mobian/app.py` to catch `ChineseHandwritingUnavailable`, retain the missing/misconfigured distinction, pass the recognizer factory and status to `MainWindow`, and schedule the guide after `window.show()`; run the focused tests until green.
- [ ] 4.3 Update `README.md` with Windows 10/11 installation steps, the in-app guide, manual-input fallback, and a note that the Microsoft FOD/CAB is not bundled; verify the documented `ms-settings:regionlanguage` path and that no CAB/ISO is added to the repo.

## 5. Full verification and packaging

- [ ] 5.1 Run `uv run --no-sync pytest -o addopts="" -q`, `uv run --no-sync ruff check .`, `uv run --no-sync mypy src`, `git diff --check`, and `openspec validate --all --strict`; verify all pass.
- [ ] 5.2 Build with `powershell -ExecutionPolicy Bypass -File scripts/build.ps1`; verify the exe starts, the normal handwriting path still works when the component is installed, and smoke with `MOBIAN_SMOKE_TEST=1` exits 0 without opening the guide.
- [ ] 5.3 Manually confirm that opening the guide does not itself require network or admin, and that “稍后” leaves manual input usable; record that the missing-component path was verified by automated tests unless the component is actually removed on a test machine.

## Workflow follow-up

- Archive the change after implementation and verification.
- Update the main `local-handwriting-recognition` spec if archive leaves stale wording.
- Push the final commits to GitHub and Gitee after review.
