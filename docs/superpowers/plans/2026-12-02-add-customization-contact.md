# Add Customization Contact Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** Add a top-of-window `点我定制` link that opens a modal local QR dialog, with the QR asset packaged and documented in the README.

**Architecture:** Wrap the existing horizontal main layout in a thin vertical header row. Keep the QR dialog in a separate `mobian.ui.customization` module, with the asset loaded through the existing `assets_dir()` helper and the existing PyInstaller asset collection.

**Tech Stack:** PySide6, pytest + pytest-qt, Pillow, PyInstaller.

---

## File Structure

- Create: `src/mobian/assets/myQR.jpg` — copied from PomoZen; packaged with the app.
- Create: `src/mobian/ui/customization.py` — modal QR dialog and local asset path.
- Modify: `src/mobian/ui/main_window.py` — header row, rich-text link, dialog opener.
- Create: `tests/ui/test_customization.py` — dialog, asset, link, and state tests.
- Modify: `tests/ui/test_main_window.py` — locate the left panel through `canvas.parentWidget()` after the layout wrapper.
- Modify: `README.md` — feature bullet and `联系与定制` section.
- Modify: `openspec/changes/add-customization-contact/tasks.md` — tick tasks after verification.

Baseline: `main` at `29bce07` with 502 passing tests. Expected full suite after this plan: 509 passed (Task 1 adds 4 tests, Task 2 adds 3).

---

### Task 1: QR Asset and Customization Dialog

**Files:**
- Create: `src/mobian/assets/myQR.jpg`
- Create: `src/mobian/ui/customization.py`
- Create: `tests/ui/test_customization.py`

- [ ] **Step 1: Write the failing dialog and asset tests**

Create `tests/ui/test_customization.py` with:

```python
import hashlib

from PIL import Image
from PySide6.QtCore import Qt

import mobian.ui.customization as customization_module
from mobian.ui.customization import QR_MAX_SIZE, QR_PATH, CustomizationDialog

EXPECTED_QR_SHA256 = (
    "8e9e19d5f4db0cff04abe8a319d6a00fc1426825fca95399e7288f25378d9d93"
)


def test_qr_asset_exists_and_is_readable():
    assert QR_PATH.is_file()
    with Image.open(QR_PATH) as image:
        image.load()
        assert image.width > 0
        assert image.height > 0
        assert image.size == (570, 571)
    assert hashlib.sha256(QR_PATH.read_bytes()).hexdigest() == EXPECTED_QR_SHA256


def test_customization_dialog_centers_text_and_qr(qtbot):
    dialog = CustomizationDialog()
    qtbot.addWidget(dialog)

    assert dialog.windowTitle() == "个人定制"
    assert dialog.isModal()
    assert dialog.message_label.wordWrap()
    assert dialog.message_label.text() == "个人定制，请扫码联系，谢谢！"
    assert dialog.message_label.alignment() & Qt.AlignmentFlag.AlignHCenter
    assert dialog.qr_label.alignment() & Qt.AlignmentFlag.AlignHCenter

    pixmap = dialog.qr_label.pixmap()
    assert pixmap.isNull() is False
    assert max(pixmap.width(), pixmap.height()) <= QR_MAX_SIZE

    with Image.open(QR_PATH) as image:
        expected_ratio = image.width / image.height
    assert abs(pixmap.width() / pixmap.height() - expected_ratio) < 0.01


def test_customization_dialog_handles_missing_qr(qtbot, monkeypatch, tmp_path):
    monkeypatch.setattr(customization_module, "QR_PATH", tmp_path / "missing.jpg")

    dialog = CustomizationDialog()
    qtbot.addWidget(dialog)

    assert dialog.qr_label.text() == "二维码图片缺失"
    assert dialog.qr_label.pixmap().isNull()
    dialog.show()
    dialog.reject()
    assert not dialog.isVisible()


def test_customization_dialog_handles_corrupt_qr(qtbot, monkeypatch, tmp_path):
    broken = tmp_path / "broken.jpg"
    broken.write_bytes(b"not a jpeg")
    monkeypatch.setattr(customization_module, "QR_PATH", broken)

    dialog = CustomizationDialog()
    qtbot.addWidget(dialog)

    assert dialog.qr_label.text() == "二维码图片缺失"
    assert dialog.qr_label.pixmap().isNull()
```

- [ ] **Step 2: Run the tests to verify they fail**

Run:

```powershell
uv run --no-sync pytest tests/ui/test_customization.py -q
```

Expected: FAIL with `ModuleNotFoundError: No module named 'mobian.ui.customization'`.

- [ ] **Step 3: Copy the QR asset**

Run:

```powershell
Copy-Item -LiteralPath "D:\myCode\pomozen\src\pomozen\ui\resources\images\myQR.jpg" -Destination "src\mobian\assets\myQR.jpg" -Force
Get-Item src\mobian\assets\myQR.jpg | Select-Object Name,Length
```

Expected: `myQR.jpg` exists with length about 73,637 bytes.

- [ ] **Step 4: Implement the dialog**

Create `src/mobian/ui/customization.py` with:

```python
from __future__ import annotations

from pathlib import Path

from PySide6.QtCore import Qt
from PySide6.QtGui import QPixmap
from PySide6.QtWidgets import QDialog, QLabel, QVBoxLayout, QWidget

from mobian.ui.icons import assets_dir

QR_PATH: Path = assets_dir() / "myQR.jpg"
QR_MAX_SIZE = 300


class CustomizationDialog(QDialog):
    def __init__(self, parent: QWidget | None = None) -> None:
        super().__init__(parent)
        self.setWindowTitle("个人定制")
        self.setModal(True)

        self.message_label = QLabel("个人定制，请扫码联系，谢谢！", self)
        self.message_label.setObjectName("customizationMessage")
        self.message_label.setAlignment(Qt.AlignmentFlag.AlignCenter)
        self.message_label.setWordWrap(True)

        self.qr_label = QLabel(self)
        self.qr_label.setObjectName("customizationQr")
        self.qr_label.setAlignment(Qt.AlignmentFlag.AlignCenter)
        pixmap = QPixmap(str(QR_PATH))
        if pixmap.isNull():
            self.qr_label.setText("二维码图片缺失")
        else:
            self.qr_label.setPixmap(
                pixmap.scaled(
                    QR_MAX_SIZE,
                    QR_MAX_SIZE,
                    Qt.AspectRatioMode.KeepAspectRatio,
                    Qt.TransformationMode.SmoothTransformation,
                )
            )

        layout = QVBoxLayout(self)
        layout.setContentsMargins(24, 24, 24, 24)
        layout.setSpacing(12)
        layout.addStretch(1)
        layout.addWidget(self.message_label)
        layout.addWidget(self.qr_label, 0, Qt.AlignmentFlag.AlignCenter)
        layout.addStretch(1)
```

- [ ] **Step 5: Run the focused tests**

Run:

```powershell
uv run --no-sync pytest tests/ui/test_customization.py -q
```

Expected: `4 passed`.

- [ ] **Step 6: Commit**

```powershell
git add src/mobian/assets/myQR.jpg src/mobian/ui/customization.py tests/ui/test_customization.py
git commit -m "feat: add customization QR dialog"
```

---

### Task 2: Main Window Entry and Layout

**Files:**
- Modify: `tests/ui/test_customization.py`
- Modify: `tests/ui/test_main_window.py`
- Modify: `src/mobian/ui/main_window.py`

- [ ] **Step 1: Add the failing main-window tests**

At the top of `tests/ui/test_customization.py`, replace the import block with:

```python
from PIL import Image
from PySide6.QtCore import QPoint, Qt
from PySide6.QtWidgets import QLabel

import mobian.ui.customization as customization_module
import mobian.ui.main_window as main_window_module
from mobian.ui.customization import QR_MAX_SIZE, QR_PATH, CustomizationDialog
from tests.ui.test_main_window import make_window
```

Append these tests:

```python
def test_customization_link_is_above_main_content(qtbot):
    window = make_window(qtbot)
    qtbot.waitExposed(window)
    link = window.findChild(QLabel, "customizationLink")

    assert link is not None
    assert "点我定制" in link.text()
    assert link.textFormat() == Qt.TextFormat.RichText
    assert (
        link.textInteractionFlags()
        & Qt.TextInteractionFlag.LinksAccessibleByMouse
    )
    assert "#e05a4f" in link.text()
    assert "13px" in link.styleSheet()
    assert link.cursor().shape() == Qt.CursorShape.PointingHandCursor
    assert link.isVisible()

    link_pos = link.mapTo(window, QPoint(0, 0))
    canvas_pos = window.canvas.mapTo(window, QPoint(0, 0))
    tabs_pos = window.tabs.mapTo(window, QPoint(0, 0))
    assert link_pos.y() < canvas_pos.y()
    assert link_pos.y() < tabs_pos.y()
    left = window.canvas.parentWidget()
    assert left is not None
    left_pos = left.mapTo(window, QPoint(0, 0))
    assert link_pos.x() == left_pos.x()


def test_customization_link_opens_dialog(qtbot, monkeypatch):
    calls = []

    class FakeDialog:
        def __init__(self, parent=None):
            calls.append(("init", parent))

        def exec(self):
            calls.append(("exec", None))

    monkeypatch.setattr(main_window_module, "CustomizationDialog", FakeDialog)
    window = make_window(qtbot)
    link = window.findChild(QLabel, "customizationLink")

    assert link is not None
    link.linkActivated.emit("customize")

    assert calls == [("init", window), ("exec", None)]


def test_customization_dialog_does_not_change_state(qtbot, monkeypatch):
    class FakeDialog:
        def __init__(self, parent=None):
            self.parent = parent

        def exec(self):
            return None

    class FakeWorker:
        def cancel(self):
            pass

        def wait(self, timeout):
            pass

    monkeypatch.setattr(main_window_module, "CustomizationDialog", FakeDialog)
    window = make_window(qtbot)
    window.tabs.setCurrentWidget(window.notebook_view)
    current_widget = window.tabs.currentWidget()
    worker = FakeWorker()
    group_worker = FakeWorker()
    window._current_text = "甲"
    window._query_token = 7
    window._query_png = b"png"
    window._query_strokes = []
    window._recognition_worker = worker
    window._group_workers = {0: group_worker}
    window._word_worker = None
    link = window.findChild(QLabel, "customizationLink")

    assert link is not None
    link.linkActivated.emit("customize")

    assert window.tabs.currentWidget() is current_widget
    assert window._current_text == "甲"
    assert window._query_token == 7
    assert window._query_png == b"png"
    assert window._query_strokes == []
    assert window._recognition_worker is worker
    assert window._group_workers == {0: group_worker}
    assert window._word_worker is None
```

- [ ] **Step 2: Update the existing left-layout test**

In `tests/ui/test_main_window.py`, replace `test_left_layout_has_no_trailing_stretch` with:

```python
def test_left_layout_has_no_trailing_stretch(qtbot):
    window = make_window(qtbot)
    left = window.canvas.parentWidget()
    assert left is not None
    left_layout = left.layout()
    assert left_layout is not None
    assert all(
        left_layout.itemAt(i).spacerItem() is None
        for i in range(left_layout.count())
    )
```

- [ ] **Step 3: Run the tests to verify they fail**

Run:

```powershell
uv run --no-sync pytest tests/ui/test_customization.py -q
```

Expected: FAIL because `customizationLink` does not exist yet.

- [ ] **Step 4: Add imports and the dialog opener**

In `src/mobian/ui/main_window.py`, change the Qt imports to:

```python
from PySide6.QtCore import Qt
from PySide6.QtGui import QCloseEvent
from PySide6.QtWidgets import (
    QDialog,
    QHBoxLayout,
    QLabel,
    QMainWindow,
    QMessageBox,
    QPushButton,
    QSizePolicy,
    QTabWidget,
    QVBoxLayout,
    QWidget,
)
```

Add the dialog import between the canvas and notebook imports so the first-party imports stay alphabetized:

```python
from mobian.ui.canvas import Canvas
from mobian.ui.customization import CustomizationDialog
from mobian.ui.notebook_view import NotebookView
```

Add this method before `_rebuild_lookup`:

```python
    def _show_customization_dialog(self) -> None:
        CustomizationDialog(self).exec()
```

- [ ] **Step 5: Add the link widget**

In `MainWindow.__init__`, immediately after `self.settings_button.clicked.connect(self._open_settings)`, insert:

```python
        self.customization_link = QLabel(
            '<a href="customize" style="color:#e05a4f; '
            'text-decoration:none;">点我定制</a>'
        )
        self.customization_link.setObjectName("customizationLink")
        self.customization_link.setTextFormat(Qt.TextFormat.RichText)
        self.customization_link.setTextInteractionFlags(
            Qt.TextInteractionFlag.LinksAccessibleByMouse
        )
        self.customization_link.setAlignment(
            Qt.AlignmentFlag.AlignLeft | Qt.AlignmentFlag.AlignVCenter
        )
        self.customization_link.setCursor(Qt.CursorShape.PointingHandCursor)
        self.customization_link.setStyleSheet("font-size: 13px;")
        self.customization_link.linkActivated.connect(
            lambda _url: self._show_customization_dialog()
        )
```

- [ ] **Step 6: Wrap the central layout and add the header row**

Replace this block in `MainWindow.__init__`:

```python
        central = QWidget()
        layout = QHBoxLayout(central)
        layout.addWidget(left, 1)
        layout.addWidget(tabs, 1)
        self.setCentralWidget(central)
```

with:

```python
        header_row = QHBoxLayout()
        header_row.setContentsMargins(0, 0, 0, 0)
        header_row.addWidget(self.customization_link)
        header_row.addStretch(1)

        central = QWidget()
        outer = QVBoxLayout(central)
        outer.setContentsMargins(9, 9, 9, 9)
        outer.addLayout(header_row)
        content = QHBoxLayout()
        content.setContentsMargins(0, 0, 0, 0)
        content.addWidget(left, 1)
        content.addWidget(tabs, 1)
        outer.addLayout(content, 1)
        self.setCentralWidget(central)
```

Keep the outer layout's standard 9px margins; only the nested content layout uses 0 margins. The left column also uses zero top/bottom layout margins (`left_layout.setContentsMargins(9, 0, 9, 0)`) so the candidate panel keeps its 260px cap at the 760px minimum window height.

- [ ] **Step 7: Run the focused tests**

Run:

```powershell
uv run --no-sync pytest tests/ui/test_customization.py tests/ui/test_main_window.py -q
```

Expected: `tests/ui/test_customization.py` has 7 passing tests; all `test_main_window.py` tests pass.

- [ ] **Step 8: Commit**

```powershell
git add src/mobian/ui/main_window.py tests/ui/test_customization.py tests/ui/test_main_window.py
git commit -m "feat: add customization contact entry"
```

---

### Task 3: README Documentation

**Files:**
- Modify: `README.md`

- [ ] **Step 1: Add the feature bullet**

In the `## 功能` list, insert this line after the `TSV 生词本` bullet:

```markdown
- **点我定制**：通过本地二维码联系作者定制。
```

- [ ] **Step 2: Add the contact section**

Insert this section before `## 许可证`:

```markdown
## 联系与定制

<p align="center">
  <img src="src/mobian/assets/myQR.jpg" alt="个人定制二维码" width="240">
</p>

<p align="center">个人定制，请扫码联系，谢谢！</p>

「点我定制」只显示本地二维码图片，不会自动发送任何数据。
```

- [ ] **Step 3: Verify the asset path and Markdown diff**

Run:

```powershell
Test-Path src/mobian/assets/myQR.jpg
git diff --check
```

Expected: `True`; no whitespace errors.

- [ ] **Step 4: Commit**

```powershell
git add README.md
git commit -m "docs: document customization contact"
```

---

### Task 4: Full Verification and Packaging

**Files:**
- Modify: `openspec/changes/add-customization-contact/tasks.md` after verification.

- [ ] **Step 1: Run the full quality gate**

Run:

```powershell
uv run --no-sync pytest
uv run --no-sync ruff check .
uv run --no-sync mypy src
git diff --check
openspec validate --all --strict
```

Expected: `509 passed`; ruff and mypy clean; diff-check clean; `8 passed, 0 failed` for OpenSpec.

- [ ] **Step 2: Build the exe**

Run:

```powershell
Get-Process mobian -ErrorAction SilentlyContinue | Stop-Process -Force
$env:UV_OFFLINE = "1"
powershell -ExecutionPolicy Bypass -File scripts/build.ps1
"build_exit=$LASTEXITCODE"
```

Expected: `build_exit=0`.

- [ ] **Step 3: Verify the packaged QR asset**

Run:

```powershell
$root = "dist/mobian"
"qr=" + (Test-Path "$root\_internal\mobian\assets\myQR.jpg")
"assets=" + ((Get-ChildItem "$root\_internal\mobian\assets" | Measure-Object).Count)
```

Expected: `qr=True`; assets count is 11 (10 icon assets plus `myQR.jpg`).

- [ ] **Step 4: Launch for manual verification**

Run:

```powershell
$p = Start-Process -FilePath ".\dist\mobian\mobian.exe" -PassThru
"pid=$($p.Id)"
```

Expected: app starts. Hand off to the user:

1. `点我定制` appears at the top-left of the content area.
2. Clicking it opens the modal `个人定制` dialog.
3. The QR is centered, scannable, and fits within the window.
4. Closing the dialog leaves the canvas and selected tab unchanged.
5. No network access is required.

Do not tick OpenSpec `3.3` until the user confirms the manual checks.

- [ ] **Step 5: Tick OpenSpec tasks and commit**

After verification, tick the verified boxes in `openspec/changes/add-customization-contact/tasks.md`, then:

```powershell
git add openspec/changes/add-customization-contact/tasks.md
git commit -m "docs: mark customization contact verified"
```

---

## Plan Self-Review

- **Spec coverage:** top link and position (Task 2), modal open (Task 2), message/QR/centering (Task 1), missing QR fallback (Task 1), local packaged asset (Task 1 + Task 4), README (Task 3).
- **No placeholders:** every code step includes exact code and every command includes expected output.
- **Type/name consistency:** `CustomizationDialog`, `QR_PATH`, `QR_MAX_SIZE`, `customizationLink`, `_show_customization_dialog`, and `点我定制` are used consistently across tests and implementation.

## Workflow follow-up

- Archive `add-customization-contact` after implementation and manual verification.
- Update the main `customization-contact` spec Purpose if archive leaves a placeholder.
- Push the final commits to GitHub and Gitee.
