# Add Handwriting Setup Guide Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** Detect a missing Windows Chinese handwriting component, guide the user to install it from Windows Settings, allow an in-app retry, and keep manual lookup usable.

**Architecture:** Add a specific `ChineseHandwritingUnavailable` exception, a standalone setup dialog, MainWindow status-bar/retry/manual-input integration, and startup orchestration in `app.py`. No Microsoft CAB/FOD is bundled.

**Tech Stack:** PySide6, Windows Ink WinRT, pytest + pytest-qt, ruff, mypy, PyInstaller.

---

## File Structure

- Modify: `src/mobian/infra/windows_ink.py` — specific missing-handwriting exception.
- Create: `src/mobian/ui/handwriting_setup.py` — setup dialog and signals.
- Modify: `src/mobian/ui/main_window.py` — status entry, guide, retry, manual-input fallback.
- Modify: `src/mobian/app.py` — startup detection, warnings, guide scheduling, smoke skip.
- Modify: `tests/infra/test_windows_ink.py` — exception distinction.
- Create: `tests/ui/test_handwriting_setup.py` — dialog tests.
- Create: `tests/ui/test_handwriting_setup_flow.py` — MainWindow integration tests.
- Modify: `tests/ui/test_main_window.py` — `make_window` helper accepts the new state.
- Modify: `tests/test_app.py` — startup state, scheduling, smoke skip.
- Modify: `README.md` — installation guide and fallback behavior.
- Modify: `openspec/changes/add-handwriting-setup-guide/tasks.md` — tick after verification.

Baseline: `main` at `2c1558d` with 509 passing tests. New tests: 1 exception-boundary + 4 dialog + 10 MainWindow flow + 4 app = 19. Expected full suite: 528 passed.

---

### Task 1: Distinguish Missing Chinese Handwriting

**Files:**
- Modify: `src/mobian/infra/windows_ink.py:20-52`
- Test: `tests/infra/test_windows_ink.py:7-31`

- [ ] **Step 1: Update the failing exception test**

In `tests/infra/test_windows_ink.py`, change the import to:

```python
from mobian.infra.windows_ink import (
    ChineseHandwritingUnavailable,
    LocalRecognizerUnavailable,
    WindowsInkRecognizer,
)
```

Change the no-Chinese test’s expectation to:

```python
    with pytest.raises(ChineseHandwritingUnavailable, match="中文"):
        WindowsInkRecognizer()
```

- [ ] **Step 2: Run the test to verify it fails**

Run:

```powershell
uv run --no-sync pytest tests/infra/test_windows_ink.py -q
```

Expected: FAIL because `ChineseHandwritingUnavailable` does not exist.

- [ ] **Step 3: Implement the exception**

In `src/mobian/infra/windows_ink.py`, after `LocalRecognizerUnavailable`, add:

```python
class ChineseHandwritingUnavailable(LocalRecognizerUnavailable):
    pass
```

Change the missing-Chinese branch in `WindowsInkRecognizer.__init__` from:

```python
            if chinese is None:
                raise LocalRecognizerUnavailable("未安装中文手写识别语言包")
```

to:

```python
            if chinese is None:
                raise ChineseHandwritingUnavailable("未安装中文手写识别语言包")
```

Keep the WinRT import/container failures raising `LocalRecognizerUnavailable`.

- [ ] **Step 4: Run the tests**

```powershell
uv run --no-sync pytest tests/infra/test_windows_ink.py -q
```

Expected: all tests pass.

- [ ] **Step 5: Commit**

```powershell
git add src/mobian/infra/windows_ink.py tests/infra/test_windows_ink.py
git commit -m "feat: distinguish missing Chinese handwriting"
```

---

### Task 2: Add the Handwriting Setup Dialog

**Files:**
- Create: `src/mobian/ui/handwriting_setup.py`
- Create: `tests/ui/test_handwriting_setup.py`

- [ ] **Step 1: Write the failing dialog tests**

Create `tests/ui/test_handwriting_setup.py` with:

```python
from PySide6.QtCore import Qt

from mobian.ui.handwriting_setup import HandwritingSetupDialog


def test_dialog_content_and_buttons(qtbot):
    dialog = HandwritingSetupDialog()
    qtbot.addWidget(dialog)

    assert dialog.windowTitle() == "安装中文手写组件"
    assert dialog.isModal()
    assert "中文手写组件" in dialog.message_label.text()
    assert "Windows 10 为“下载”" in dialog.message_label.text()
    assert dialog.later_button.isDefault()
    assert dialog.message_label.wordWrap()
    assert dialog.message_label.alignment() & Qt.AlignmentFlag.AlignHCenter
    assert dialog.settings_button.text() == "打开语言设置"
    assert dialog.retry_button.text() == "重新检测"
    assert dialog.later_button.text() == "稍后"
    assert dialog.error_label.isHidden()


def test_dialog_button_signals(qtbot):
    dialog = HandwritingSetupDialog()
    qtbot.addWidget(dialog)
    dialog.show()
    qtbot.waitExposed(dialog)

    with qtbot.waitSignal(dialog.settingsRequested):
        dialog.settings_button.click()
    with qtbot.waitSignal(dialog.retryRequested):
        dialog.retry_button.click()
    with qtbot.waitSignal(dialog.laterRequested):
        dialog.later_button.click()
    assert not dialog.isVisible()


def test_dialog_busy_state_can_be_reset(qtbot):
    dialog = HandwritingSetupDialog()
    qtbot.addWidget(dialog)

    dialog.show_error("仍未检测到中文手写组件")
    dialog.set_retrying(True)
    assert not dialog.retry_button.isEnabled()
    assert dialog.retry_button.text() == "检测中…"
    assert dialog.settings_button.isEnabled()
    assert dialog.later_button.isEnabled()
    assert dialog.error_label.isHidden()

    dialog.set_retrying(False)
    assert dialog.retry_button.isEnabled()
    assert dialog.retry_button.text() == "重新检测"


def test_dialog_error_label_is_visible(qtbot):
    dialog = HandwritingSetupDialog()
    qtbot.addWidget(dialog)

    dialog.show_error("Windows Ink 不可用")
    assert not dialog.error_label.isHidden()
    assert dialog.error_label.text() == "Windows Ink 不可用"
```

- [ ] **Step 2: Run the tests to verify they fail**

```powershell
uv run --no-sync pytest tests/ui/test_handwriting_setup.py -q
```

Expected: FAIL with `ModuleNotFoundError: No module named 'mobian.ui.handwriting_setup'`.

- [ ] **Step 3: Implement the dialog**

Create `src/mobian/ui/handwriting_setup.py` with:

```python
from __future__ import annotations

from PySide6.QtCore import Qt, Signal
from PySide6.QtWidgets import (
    QDialog,
    QHBoxLayout,
    QLabel,
    QPushButton,
    QVBoxLayout,
    QWidget,
)


class HandwritingSetupDialog(QDialog):
    settingsRequested = Signal()
    retryRequested = Signal()
    laterRequested = Signal()

    def __init__(self, parent: QWidget | None = None) -> None:
        super().__init__(parent)
        self.setWindowTitle("安装中文手写组件")
        self.setModal(True)

        self.message_label = QLabel(
            "手写识别需要 Windows 中文手写组件。\n"
            "1. 打开“语言和区域”（Windows 10 为“语言”）\n"
            "2. 中文(简体) -> 语言选项（Windows 10 为“选项”）\n"
            "3. 手写 -> 安装（Windows 10 为“下载”）",
            self,
        )
        self.message_label.setObjectName("handwritingSetupMessage")
        self.message_label.setAlignment(Qt.AlignmentFlag.AlignCenter)
        self.message_label.setWordWrap(True)

        self.error_label = QLabel(self)
        self.error_label.setObjectName("handwritingSetupError")
        self.error_label.setAlignment(Qt.AlignmentFlag.AlignCenter)
        self.error_label.setWordWrap(True)
        self.error_label.hide()

        self.settings_button = QPushButton("打开语言设置", self)
        self.retry_button = QPushButton("重新检测", self)
        self.later_button = QPushButton("稍后", self)
        self.later_button.setDefault(True)
        self.settings_button.clicked.connect(
            lambda: self.settingsRequested.emit()
        )
        self.retry_button.clicked.connect(
            lambda: self.retryRequested.emit()
        )
        self.later_button.clicked.connect(self._on_later)

        button_row = QHBoxLayout()
        button_row.addWidget(self.settings_button)
        button_row.addWidget(self.retry_button)
        button_row.addWidget(self.later_button)

        layout = QVBoxLayout(self)
        layout.setContentsMargins(24, 24, 24, 24)
        layout.setSpacing(12)
        layout.addStretch(1)
        layout.addWidget(self.message_label)
        layout.addWidget(self.error_label)
        layout.addLayout(button_row)
        layout.addStretch(1)

    def set_retrying(self, retrying: bool) -> None:
        self.retry_button.setEnabled(not retrying)
        self.retry_button.setText("检测中…" if retrying else "重新检测")
        if retrying:
            self.error_label.hide()

    def show_error(self, message: str) -> None:
        self.error_label.setText(message)
        self.error_label.show()

    def _on_later(self) -> None:
        self.laterRequested.emit()
        self.reject()
```

- [ ] **Step 4: Run the focused tests**

```powershell
uv run --no-sync pytest tests/ui/test_handwriting_setup.py -q
```

Expected: `4 passed`.

- [ ] **Step 5: Commit**

```powershell
git add src/mobian/ui/handwriting_setup.py tests/ui/test_handwriting_setup.py
git commit -m "feat: add handwriting setup dialog"
```

---

### Task 3: Integrate Guide, Status Entry, Retry, and Manual Input

**Files:**
- Modify: `src/mobian/ui/main_window.py`
- Modify: `tests/ui/test_main_window.py:151-160`
- Create: `tests/ui/test_handwriting_setup_flow.py`

- [ ] **Step 1: Let the test helper accept handwriting state**

In `tests/ui/test_main_window.py`, replace `make_window` with:

```python
def make_window(
    qtbot,
    lookup=None,
    notebook=None,
    *,
    word_dictionary=None,
    local_recognizer=None,
    local_recognizer_factory=None,
    handwriting_missing=False,
    handwriting_unavailable=False,
):
    window = MainWindow(
        FakeSettings(),
        lookup or FakeLookup(),
        notebook or FakeNotebook(),
        local_recognizer=local_recognizer,
        local_recognizer_factory=local_recognizer_factory,
        handwriting_missing=handwriting_missing,
        handwriting_unavailable=handwriting_unavailable,
        word_dictionary=word_dictionary,
    )
    qtbot.addWidget(window)
    window.show()
    return window
```

- [ ] **Step 2: Write the failing MainWindow flow tests**

Create `tests/ui/test_handwriting_setup_flow.py` with:

```python
from PySide6.QtCore import QUrl

from mobian.infra.windows_ink import ChineseHandwritingUnavailable
from mobian.ui import main_window as main_window_module
from mobian.ui.candidate_panel import CandidatePanelState
from mobian.ui.handwriting_setup import HandwritingSetupDialog
from tests.ui.test_main_window import draw_stroke, make_window


def test_setup_button_visibility(qtbot):
    normal = make_window(qtbot)
    assert normal.handwriting_setup_button.isHidden()

    missing = make_window(
        qtbot,
        handwriting_missing=True,
        handwriting_unavailable=True,
    )
    assert not missing.handwriting_setup_button.isHidden()


def test_setup_button_opens_dialog(qtbot, monkeypatch):
    calls = []

    def fake_exec(self):
        calls.append(self)
        return 0

    monkeypatch.setattr(
        main_window_module.HandwritingSetupDialog, "exec", fake_exec
    )
    window = make_window(
        qtbot,
        handwriting_missing=True,
        handwriting_unavailable=True,
    )

    window.handwriting_setup_button.click()

    assert len(calls) == 1
    assert calls[0].windowTitle() == "安装中文手写组件"


def test_open_language_settings_uses_ms_settings(qtbot, monkeypatch):
    opened = []

    def fake_open_url(url: QUrl) -> bool:
        opened.append(url.toString())
        return True

    monkeypatch.setattr(
        main_window_module.QDesktopServices, "openUrl", fake_open_url
    )
    window = make_window(
        qtbot,
        handwriting_missing=True,
        handwriting_unavailable=True,
    )
    dialog = HandwritingSetupDialog(window)
    qtbot.addWidget(dialog)

    window._open_language_settings(dialog)

    assert opened == ["ms-settings:regionlanguage"]
    assert dialog.error_label.isHidden()


def test_retry_success_updates_recognizer(qtbot):
    recognizer = object()
    window = make_window(
        qtbot,
        handwriting_missing=True,
        handwriting_unavailable=True,
        local_recognizer_factory=lambda: recognizer,
    )
    dialog = HandwritingSetupDialog(window)
    qtbot.addWidget(dialog)

    window._retry_handwriting(dialog)

    assert window.local_recognizer is recognizer
    assert window.lookup_service.local_recognizer is recognizer
    assert window._handwriting_missing is False
    assert window.handwriting_setup_button.isHidden()
    assert window.statusBar().currentMessage() == "中文手写组件已就绪"


def test_retry_failure_keeps_dialog_and_shows_reason(qtbot):
    def fail():
        raise ChineseHandwritingUnavailable("未安装中文手写识别语言包")

    window = make_window(
        qtbot,
        handwriting_missing=True,
        handwriting_unavailable=True,
        local_recognizer_factory=fail,
    )
    dialog = HandwritingSetupDialog(window)
    qtbot.addWidget(dialog)

    window._retry_handwriting(dialog)

    assert window._handwriting_missing is True
    assert not dialog.error_label.isHidden()
    assert "仍未检测到中文手写组件" in dialog.error_label.text()


def test_query_without_handwriting_shows_manual_input(qtbot):
    window = make_window(
        qtbot,
        handwriting_missing=True,
        handwriting_unavailable=True,
    )
    draw_stroke(qtbot, window.canvas)

    window.query_button.click()

    assert window.candidate_panel.state is CandidatePanelState.READY
    assert window.candidate_panel.manual_input is not None
    assert "未安装中文手写组件" in window.statusBar().currentMessage()
    assert window._recognition_worker is None


def test_windows_ink_failure_has_no_setup_entry_or_guide(qtbot):
    window = make_window(qtbot, handwriting_unavailable=True)

    assert window.handwriting_setup_button.isHidden()
    window.show_handwriting_setup()
    assert window._handwriting_setup_dialog is None
```

- [ ] **Step 3: Run the tests to verify they fail**

```powershell
uv run --no-sync pytest tests/ui/test_handwriting_setup_flow.py -q
```

Expected: FAIL because `MainWindow` does not yet accept the new keyword arguments or expose the status button/methods.

- [ ] **Step 4: Add imports, constants, and constructor state**

In `src/mobian/ui/main_window.py`, update the standard-library/Qt imports:

```python
import time
from collections.abc import Callable
from pathlib import Path
from typing import Any

from PySide6.QtCore import Qt, QUrl
from PySide6.QtGui import QCloseEvent, QDesktopServices
```

Add the infrastructure and dialog imports:

```python
from mobian.infra.windows_ink import (
    ChineseHandwritingUnavailable,
    LocalRecognizerUnavailable,
)
from mobian.ui.handwriting_setup import HandwritingSetupDialog
```

Add module constants after the imports:

```python
HANDWRITING_MISSING_WARNING = (
    "未安装中文手写组件，请点击状态栏的“安装手写组件”；也可手动输入"
)
WINDOWS_INK_UNAVAILABLE_WARNING = (
    "Windows Ink 不可用，请检查系统后重启；也可手动输入"
)
```

Change the `MainWindow.__init__` signature to:

```python
    def __init__(
        self,
        settings_service: Any,
        lookup_service: Any,
        notebook_service: Any,
        parent: QWidget | None = None,
        *,
        local_recognizer: Any | None = None,
        local_recognizer_factory: Callable[[], Any] | None = None,
        handwriting_missing: bool = False,
        handwriting_unavailable: bool = False,
        dictionary: Any | None = None,
        word_dictionary: WordDictionary | None = None,
    ) -> None:
```

After `self.word_dictionary = word_dictionary`, add:

```python
        self.local_recognizer_factory = local_recognizer_factory
        self._handwriting_missing = handwriting_missing
        self._handwriting_unavailable = handwriting_unavailable or handwriting_missing
        self._local_recognizer_warning: str | None
        if handwriting_missing:
            self._local_recognizer_warning = HANDWRITING_MISSING_WARNING
        elif handwriting_unavailable:
            self._local_recognizer_warning = WINDOWS_INK_UNAVAILABLE_WARNING
        else:
            self._local_recognizer_warning = None
        self._handwriting_setup_dialog: HandwritingSetupDialog | None = None
```

- [ ] **Step 5: Add the status bar entry**

At the end of `MainWindow.__init__`, replace:

```python
        self.setCentralWidget(central)
        self.statusBar().showMessage("准备就绪")
        self.notebook_view.refresh()
```

with:

```python
        self.setCentralWidget(central)
        self.handwriting_setup_button = QPushButton("安装手写组件")
        self.handwriting_setup_button.setObjectName("handwritingSetupButton")
        self.handwriting_setup_button.setFlat(True)
        self.handwriting_setup_button.setVisible(handwriting_missing)
        self.handwriting_setup_button.clicked.connect(
            lambda: self.show_handwriting_setup()
        )
        self.statusBar().addPermanentWidget(self.handwriting_setup_button)
        self.statusBar().showMessage("准备就绪")
        self.notebook_view.refresh()
```

- [ ] **Step 6: Add guide, settings, and retry methods**

Before `_rebuild_lookup`, add:

```python
    def show_handwriting_setup(self) -> None:
        if not self._handwriting_missing:
            return
        if self._handwriting_setup_dialog is not None:
            self._handwriting_setup_dialog.raise_()
            self._handwriting_setup_dialog.activateWindow()
            return
        dialog = HandwritingSetupDialog(self)
        self._handwriting_setup_dialog = dialog
        dialog.settingsRequested.connect(
            lambda: self._open_language_settings(dialog)
        )
        dialog.retryRequested.connect(
            lambda: self._retry_handwriting(dialog)
        )
        dialog.finished.connect(
            lambda _result: self._clear_handwriting_setup_dialog(dialog)
        )
        dialog.exec()

    def _open_language_settings(self, dialog: HandwritingSetupDialog) -> None:
        if not QDesktopServices.openUrl(QUrl("ms-settings:regionlanguage")):
            dialog.show_error("无法打开 Windows 设置，请手动打开语言和区域")

    def _retry_handwriting(self, dialog: HandwritingSetupDialog) -> None:
        factory = self.local_recognizer_factory
        if factory is None:
            dialog.show_error("无法重新检测，请重启应用")
            return
        dialog.set_retrying(True)
        try:
            recognizer = factory()
        except ChineseHandwritingUnavailable:
            dialog.show_error("仍未检测到中文手写组件，请完成安装后重试")
        except LocalRecognizerUnavailable:
            dialog.show_error("Windows Ink 不可用，请检查系统后重试")
        except Exception as exc:
            dialog.show_error(f"检测失败：{exc}")
        else:
            self.local_recognizer = recognizer
            self.lookup_service.local_recognizer = recognizer
            self._handwriting_missing = False
            self._handwriting_unavailable = False
            self._local_recognizer_warning = None
            self.handwriting_setup_button.hide()
            self.statusBar().showMessage("中文手写组件已就绪")
            dialog.accept()
        finally:
            dialog.set_retrying(False)

    def _clear_handwriting_setup_dialog(
        self, dialog: HandwritingSetupDialog
    ) -> None:
        if self._handwriting_setup_dialog is dialog:
            self._handwriting_setup_dialog = None
```

- [ ] **Step 7: Add the manual-input fallback**

In `MainWindow._on_query`, after `self._cancel_workers()`, insert:

```python
        if self._handwriting_unavailable:
            warning = self._local_recognizer_warning or HANDWRITING_MISSING_WARNING
            self.result_panel.set_group_states([])
            self.result_panel.clear_word()
            self._query_png = None
            self._query_strokes = None
            self.candidate_panel.set_text_candidates([], warning=warning)
            self.statusBar().showMessage(warning)
            return
```

This must run after the existing empty-canvas check and after `_cancel_workers()`.

- [ ] **Step 8: Run the focused tests**

```powershell
uv run --no-sync pytest tests/ui/test_handwriting_setup_flow.py tests/ui/test_main_window.py -q
```

Expected: 10 flow tests pass and all existing MainWindow tests pass.

- [ ] **Step 9: Commit**

```powershell
git add src/mobian/ui/main_window.py tests/ui/test_main_window.py tests/ui/test_handwriting_setup_flow.py
git commit -m "feat: integrate handwriting setup guidance"
```

#### Review hardening (Task 3)

Code-quality review added the following behavior and test hardening:

- Retrying and discovering a Windows Ink failure clears `_handwriting_missing`, sets `_handwriting_unavailable`, restores the Windows Ink warning, and hides the status-bar setup entry so the guide no longer implies a missing language component.
- `HandwritingSetupDialog.clear_error()` clears stale errors, and `_open_language_settings` treats an exception from `QDesktopServices.openUrl` as a failure instead of crashing.
- The manual-input fallback in `_on_query` uses `_reset_multi_result()` so stale text, visible chars, char-view state, group/word workers, and result cards are cleared. It also re-enables the query button.
- A factory returning `None` in the retry success path is reported as a failure instead of installing an unusable recognizer.
- Added 3 flow tests (dialog reuse, open-settings failure, Windows Ink retry). The final counts after all review hardening are 19 new tests and 528 passed.

---

### Task 4: Wire Startup State and Smoke Behavior

**Files:**
- Modify: `src/mobian/app.py`
- Modify: `tests/test_app.py`

- [ ] **Step 1: Update the app fakes and add failing startup tests**

In `tests/test_app.py`, change the import to:

```python
from mobian.infra.windows_ink import (
    ChineseHandwritingUnavailable,
    LocalRecognizerUnavailable,
)
```

In `_install_fakes`, change `FakeWindow.__init__` to:

```python
        def __init__(
            self,
            settings_service,
            lookup_service,
            notebook_service,
            *,
            local_recognizer=None,
            local_recognizer_factory=None,
            handwriting_missing=False,
            handwriting_unavailable=False,
            dictionary=None,
            word_dictionary=None,
        ):
            self.local_recognizer = local_recognizer
            self.local_recognizer_factory = local_recognizer_factory
            self.handwriting_missing = handwriting_missing
            self.handwriting_unavailable = handwriting_unavailable
            self.dictionary = dictionary
            self.word_dictionary = word_dictionary
            captured["window"] = self
            captured.setdefault("events", []).append("window")
```

Add this method to `FakeWindow` below `show`:

```python
        def show_handwriting_setup(self):
            captured.setdefault("events", []).append("handwriting_setup")
```

In `test_main_injects_local_lookup`, after the existing generic-unavailable assertions, add:

```python
    assert captured["window"].handwriting_missing is False
    assert captured["window"].handwriting_unavailable is True
```

Add these tests at the end of `tests/test_app.py`:

```python
def test_main_marks_missing_chinese_handwriting(monkeypatch):
    captured = {}
    scheduled = []
    _install_fakes(monkeypatch, captured, smoke=False)

    class MissingChineseRecognizer:
        def __init__(self):
            raise ChineseHandwritingUnavailable("未安装中文手写识别语言包")

    monkeypatch.setattr(app, "WindowsInkRecognizer", MissingChineseRecognizer)
    monkeypatch.setattr(
        app.QTimer,
        "singleShot",
        lambda delay, callback: scheduled.append(callback),
    )

    assert app.main([]) == 0
    assert captured["window"].handwriting_missing is True
    assert captured["window"].handwriting_unavailable is True
    assert captured["window"].local_recognizer_factory is MissingChineseRecognizer
    assert "中文手写组件" in captured["message"]
    assert len(scheduled) == 1
    assert scheduled[0].__self__ is captured["window"]
    assert scheduled[0].__name__ == "show_handwriting_setup"


def test_main_smoke_skips_handwriting_setup(monkeypatch):
    captured = {}
    scheduled = []
    _install_fakes(monkeypatch, captured, smoke=True)

    class MissingChineseRecognizer:
        def __init__(self):
            raise ChineseHandwritingUnavailable("未安装中文手写识别语言包")

    monkeypatch.setattr(app, "WindowsInkRecognizer", MissingChineseRecognizer)
    monkeypatch.setattr(
        app.QTimer,
        "singleShot",
        lambda delay, callback: scheduled.append(callback),
    )

    assert app.main([]) == 0
    assert captured["window"].handwriting_missing is True
    assert scheduled == []
    assert "handwriting_setup" not in captured.get("events", [])
```

- [ ] **Step 2: Run the tests to verify they fail**

```powershell
uv run --no-sync pytest tests/test_app.py -q
```

Expected: FAIL because `app.main` does not pass the new constructor arguments or schedule the guide.

- [ ] **Step 3: Update app startup**

In `src/mobian/app.py`, change the Qt import to:

```python
from PySide6.QtCore import QStandardPaths, QTimer
```

Change the Windows Ink import to:

```python
from mobian.infra.windows_ink import (
    ChineseHandwritingUnavailable,
    LocalRecognizerUnavailable,
    WindowsInkRecognizer,
)
```

Change the MainWindow import to:

```python
from mobian.ui.main_window import (
    HANDWRITING_MISSING_WARNING,
    WINDOWS_INK_UNAVAILABLE_WARNING,
    MainWindow,
)
```

Replace the recognizer construction:

```python
    try:
        local_recognizer = WindowsInkRecognizer()
    except LocalRecognizerUnavailable:
        local_recognizer = None
```

with:

```python
    handwriting_missing = False
    handwriting_unavailable = False
    try:
        local_recognizer = WindowsInkRecognizer()
    except ChineseHandwritingUnavailable:
        local_recognizer = None
        handwriting_missing = True
        handwriting_unavailable = True
    except LocalRecognizerUnavailable:
        local_recognizer = None
        handwriting_unavailable = True
```

Pass the new values to `MainWindow`:

```python
    window = MainWindow(
        settings_service,
        lookup_service,
        notebook_service,
        local_recognizer=local_recognizer,
        local_recognizer_factory=WindowsInkRecognizer,
        handwriting_missing=handwriting_missing,
        handwriting_unavailable=handwriting_unavailable,
        dictionary=dictionary,
        word_dictionary=word_dictionary,
    )
```

Replace the generic warning block:

```python
    if local_recognizer is None:
        warnings.append(
            "Windows 手写识别不可用，本地识别不可用；请检查中文手写语言包和 Windows Ink 支持后重启"
        )
```

with:

```python
    if handwriting_missing:
        warnings.append(HANDWRITING_MISSING_WARNING)
    elif handwriting_unavailable:
        warnings.append(WINDOWS_INK_UNAVAILABLE_WARNING)
```

After `window.show()`, replace the final smoke block with:

```python
    if os.environ.get("MOBIAN_SMOKE_TEST") == "1":
        qt_app.processEvents()
        return 0
    if handwriting_missing:
        QTimer.singleShot(0, window.show_handwriting_setup)
    return qt_app.exec()
```

- [ ] **Step 4: Run the app tests**

```powershell
uv run --no-sync pytest tests/test_app.py -q
```

Expected: all app tests pass, including the two new startup tests.

- [ ] **Step 5: Commit**

```powershell
git add src/mobian/app.py tests/test_app.py
git commit -m "feat: add handwriting setup startup flow"
```

#### Review hardening (Task 4)

TDD reconciliation updated the pre-existing startup tests to the new behavior: `test_main_combines_startup_warnings` now raises `ChineseHandwritingUnavailable` and asserts the Chinese-handwriting warning, and `test_app_warns_when_windows_ink_unavailable_without_model` keeps the generic `LocalRecognizerUnavailable` while asserting the new Windows Ink warning.

Code-quality review further hardened the startup coverage:

- A non-smoke generic Windows Ink failure is tested to set `handwriting_unavailable` without `handwriting_missing` and to not schedule the setup guide.
- Missing-Chinese paths assert that the generic `Windows Ink 不可用` warning is absent.
- A stale generic exception message in `test_main_injects_local_lookup` was corrected to `Windows Ink 不可用`.

The final count is 19 new tests and an expected full suite of 528 passed.

---

### Task 5: Update README

**Files:**
- Modify: `README.md`

**Review hardening (Task 5):** Windows 10 uses the `下载` button label (not `安装`); manual-input timing is stated explicitly (after writing a stroke and clicking `查询`); table and limitation wording name Windows 语言功能 / FOD and "不安装或分发". These are README-only edits; the final suite remains 528 passed.

- [ ] **Step 1: Update the environment table**

Change the handwrite row in `## 环境要求` to:

```markdown
| 手写识别 | 系统中已安装中文手写组件（Windows 语言功能 / FOD） |
```

- [ ] **Step 2: Replace the installation paragraph**

Replace:

```markdown
中文手写语言包安装位置：**设置 → 时间和语言 → 语言和区域 → 中文(简体) → 语言选项 → 手写**。没有该语言包时，Windows Ink 识别不可用，程序会提示原因并保留手动输入。
```

with:

```markdown
中文手写组件安装位置：

- **Windows 11**：设置 → 时间和语言 → 语言和区域 → 中文(简体) → 语言选项 → 手写 → 安装。
- **Windows 10**：设置 → 时间和语言 → 语言 → 中文(简体) → 选项 → 手写 → 下载。

如果列表中没有中文，先添加中文语言。Windows 10 可能需要管理员权限；Windows 11 标准用户通常可以直接安装。

mobian 不随程序分发微软语言包/功能按需（Feature on Demand，FOD）组件。安装通常通过 Windows 设置完成（多数情况下经 Windows Update 下载）；离线或企业环境可使用微软官方语言与可选功能介质。

缺少组件时，启动会显示安装引导，状态栏也保留“安装手写组件”入口。关闭引导后，在画布上写一笔并点击“查询”，候选面板会显示手动输入入口，可直接输入一个字或词。
```

- [ ] **Step 3: Update the known-limitations bullet**

Change:

```markdown
- 仅支持 Windows；依赖 Windows Ink 与中文手写语言包。
```

to:

```markdown
- 仅支持 Windows；依赖 Windows Ink 与中文手写组件；应用不安装或分发微软 FOD。
```

- [ ] **Step 4: Verify the README diff and asset claim**

```powershell
git diff --check
rg -n "Windows 10|下载|手动输入|FOD|语言功能" README.md
```

Expected: the Windows 10 path says `下载`; manual-input timing is explicit; no whitespace errors; no CAB/ISO/MSU path is added.

- [ ] **Step 5: Commit**

```powershell
git add README.md
git commit -m "docs: document handwriting setup guide"
```

---

### Task 6: Full Verification and Packaging

**Files:**
- Modify: `openspec/changes/add-handwriting-setup-guide/tasks.md` after verification.

- [ ] **Step 1: Run the full quality gate**

```powershell
uv run --no-sync pytest -o addopts="" -q
uv run --no-sync ruff check .
uv run --no-sync mypy src
git diff --check
openspec validate --all --strict
```

Expected: `528 passed`; ruff/mypy/diff-check clean; OpenSpec `9 passed, 0 failed`.

- [ ] **Step 2: Build the exe**

```powershell
Get-Process mobian -ErrorAction SilentlyContinue | Stop-Process -Force
$env:UV_OFFLINE = "1"
powershell -ExecutionPolicy Bypass -File scripts/build.ps1
"build_exit=$LASTEXITCODE"
```

Expected: `build_exit=0`.

- [ ] **Step 3: Verify normal startup and smoke**

```powershell
$smoke = Join-Path $env:TEMP ("mobian-handwriting-smoke-" + [guid]::NewGuid().ToString("N"))
New-Item -ItemType Directory -Path $smoke | Out-Null
$oldA = $env:APPDATA
$oldS = $env:MOBIAN_SMOKE_TEST
$env:APPDATA = $smoke
$env:MOBIAN_SMOKE_TEST = "1"
$p = Start-Process -FilePath ".\dist\mobian\mobian.exe" -Wait -PassThru
"smoke_exit=$($p.ExitCode)"
$env:APPDATA = $oldA
$env:MOBIAN_SMOKE_TEST = $oldS
```

Expected: `smoke_exit=0`, and no setup dialog appears.

- [ ] **Step 4: Manual normal-path check**

Launch the built exe:

```powershell
$p = Start-Process -FilePath ".\dist\mobian\mobian.exe" -PassThru
"pid=$($p.Id)"
```

Since this machine already has the Chinese handwriting component installed, verify:

1. No setup guide appears on startup.
2. Status bar has no “安装手写组件” button.
3. Existing handwriting query still works.
4. The missing-component guide and manual-input path are covered by the automated tests; do not uninstall the system component for this check.

- [ ] **Step 5: Tick OpenSpec tasks and commit**

After verification, tick the boxes in `openspec/changes/add-handwriting-setup-guide/tasks.md`, then:

```powershell
git add openspec/changes/add-handwriting-setup-guide/tasks.md
git commit -m "docs: mark handwriting setup guide verified"
```

---

#### Review hardening (final)

Final branch review fixed one Important issue and a few cleanup items:

- `_retry_handwriting` now sets the status bar to `WINDOWS_INK_UNAVAILABLE_WARNING` when a retry discovers Windows Ink is unavailable, so it no longer tells the user to click the now-hidden “安装手写组件” button.
- Added a normal-recognizer non-scheduling test (`test_main_available_recognizer_does_not_schedule`) proving startup schedules no setup dialog when recognition is available.
- `_clear_handwriting_setup_dialog` now calls `dialog.deleteLater()` after clearing its reference.
- Design wording was aligned with the code’s `_handwriting_unavailable` guard, and the “稍后” busy-state note now states that detection runs synchronously on the UI thread with no claim of interrupting a hung constructor.

Final counts: 19 new tests, 528 passed.

---

## Plan Self-Review

- **Spec coverage:** missing-component guide and status entry (Task 3), open settings URI (Task 3), retry success/failure (Tasks 1/3), later behavior (Tasks 2/3), manual input fallback (Task 3), distinction from Windows Ink errors (Tasks 1/3), smoke skip (Task 4), README (Task 5).
- **No placeholders:** every code step includes exact code and every command includes expected behavior.
- **Type/name consistency:** `ChineseHandwritingUnavailable`, `HandwritingSetupDialog`, `handwriting_setup_button`, `show_handwriting_setup`, `_retry_handwriting`, `_open_language_settings`, `HANDWRITING_MISSING_WARNING`, and `WINDOWS_INK_UNAVAILABLE_WARNING` are used consistently.

## Workflow follow-up

- Archive `add-handwriting-setup-guide` after implementation and verification.
- Update the main `local-handwriting-recognition` spec if archive leaves stale wording.
- Push the final commits to GitHub and Gitee after review.
