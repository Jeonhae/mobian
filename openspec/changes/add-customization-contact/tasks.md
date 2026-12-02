# Tasks

## 1. QR asset and customization dialog

- [x] 1.1 Add failing tests for the local QR asset (exists and is readable), dialog message/alignment, QR maximum size, and missing-image fallback; run `uv run --no-sync pytest tests/ui/test_customization.py -q` and confirm the new tests fail for the missing implementation.
- [x] 1.2 Copy `D:\myCode\pomozen\src\pomozen\ui\resources\images\myQR.jpg` to `src/mobian/assets/myQR.jpg`, implement `src/mobian/ui/customization.py` with a modal `CustomizationDialog`, and run the focused tests until they pass.
- [x] 1.3 Verify the dialog uses the bundled asset path through `assets_dir()` and does not read the Pomozen checkout or desktop at runtime; confirm with a test that a missing asset shows `二维码图片缺失` without raising.

## 2. Main window entry and README

- [x] 2.1 Add failing UI tests for the `点我定制` link text, top position above both canvas and tabs, modal open on activation, and unchanged tab/query state; update `test_left_layout_has_no_trailing_stretch` to locate the left panel via `window.canvas.parentWidget()`; run the focused tests and confirm they fail before implementation.
- [x] 2.2 Add the top header row and rich-text link to `MainWindow`, connect activation to `_show_customization_dialog`, and run `uv run --no-sync pytest tests/ui/test_customization.py tests/ui/test_main_window.py -q` until green.
- [x] 2.3 Update `README.md` with the feature bullet and a `联系与定制` section containing the local QR image and the local-only privacy note; verify the referenced `src/mobian/assets/myQR.jpg` path exists and the Markdown renders the image.

## 3. Integration verification

- [x] 3.1 Run `uv run --no-sync pytest`, `uv run --no-sync ruff check .`, `uv run --no-sync mypy src`, `git diff --check`, and `openspec validate --all --strict`; verify the full suite, lint, types, whitespace, and spec validation all pass.
- [x] 3.2 Rebuild with `powershell -ExecutionPolicy Bypass -File scripts/build.ps1` and verify `dist/mobian/_internal/mobian/assets/myQR.jpg` exists; launch the exe, click `点我定制`, and confirm the dialog and QR render without network access.
- [x] 3.3 Manually confirm the link is at the top-left of the content area, the dialog is modal and closable, the QR remains scannable, and closing it leaves the canvas and selected tab unchanged.

## Workflow follow-up

- Archive the change after implementation and manual verification are complete.
- Update the main `customization-contact` spec Purpose if archive leaves a placeholder.
- Push the final commit to GitHub and Gitee.
