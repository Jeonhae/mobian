from PySide6.QtCore import QUrl
from PySide6.QtWidgets import QDialog

from mobian.infra.windows_ink import (
    ChineseHandwritingUnavailable,
    LocalRecognizerUnavailable,
)
from mobian.ui import main_window as main_window_module
from mobian.ui.candidate_panel import CandidatePanelState
from mobian.ui.handwriting_setup import HandwritingSetupDialog
from tests.ui.test_main_window import FakeTextService, draw_stroke, make_window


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
        self.finished.emit(0)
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
    assert window._handwriting_setup_dialog is None


def test_setup_button_reuses_active_dialog(qtbot, monkeypatch):
    dialogs = []

    def fake_exec(self):
        dialogs.append(self)
        return 0

    monkeypatch.setattr(
        main_window_module.HandwritingSetupDialog, "exec", fake_exec
    )
    window = make_window(
        qtbot,
        handwriting_missing=True,
        handwriting_unavailable=True,
    )

    window.show_handwriting_setup()
    window.show_handwriting_setup()

    assert len(dialogs) == 1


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


def test_open_language_settings_failure_shows_error(qtbot, monkeypatch):
    monkeypatch.setattr(
        main_window_module.QDesktopServices,
        "openUrl",
        lambda url: False,
    )
    window = make_window(
        qtbot,
        handwriting_missing=True,
        handwriting_unavailable=True,
    )
    dialog = HandwritingSetupDialog(window)
    qtbot.addWidget(dialog)

    window._open_language_settings(dialog)

    assert not dialog.error_label.isHidden()
    assert "无法打开 Windows 设置" in dialog.error_label.text()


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
    assert window._handwriting_unavailable is False
    assert window._local_recognizer_warning is None
    assert window.handwriting_setup_button.isHidden()
    assert window.statusBar().currentMessage() == "中文手写组件已就绪"
    assert dialog.result() == QDialog.DialogCode.Accepted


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
    assert dialog.retry_button.isEnabled()


def test_retry_windows_ink_failure_hides_setup_entry(qtbot):
    def fail():
        raise LocalRecognizerUnavailable("Windows Ink 不可用")

    window = make_window(
        qtbot,
        handwriting_missing=True,
        handwriting_unavailable=True,
        local_recognizer_factory=fail,
    )
    dialog = HandwritingSetupDialog(window)
    qtbot.addWidget(dialog)

    window._retry_handwriting(dialog)

    assert window._handwriting_missing is False
    assert window._handwriting_unavailable is True
    assert window.handwriting_setup_button.isHidden()
    assert "Windows Ink 不可用" in dialog.error_label.text()
    assert "Windows Ink 不可用" in window.statusBar().currentMessage()
    assert "安装手写组件" not in window.statusBar().currentMessage()


def test_query_without_handwriting_shows_manual_input(qtbot):
    service = FakeTextService()
    window = make_window(
        qtbot,
        service,
        handwriting_missing=True,
        handwriting_unavailable=True,
    )
    draw_stroke(qtbot, window.canvas)

    window.query_button.click()

    assert window.candidate_panel.state is CandidatePanelState.IDLE
    assert window.candidate_panel.manual_input is not None
    assert window.candidate_panel.manual_input.isEnabled()
    assert "未安装中文手写组件" in window.statusBar().currentMessage()
    assert window.query_button.isEnabled()
    assert service.text_calls == 0
    assert window._recognition_worker is None


def test_query_without_handwriting_preserves_dictionary_warning(qtbot):
    service = FakeTextService()
    window = make_window(
        qtbot,
        service,
        handwriting_missing=True,
        handwriting_unavailable=True,
        dictionary_warnings=["Unihan 字库不可用"],
    )
    draw_stroke(qtbot, window.canvas)

    window.query_button.click()

    message = window.statusBar().currentMessage()
    assert "未安装中文手写组件" in message
    assert "Unihan 字库不可用" in message
    assert service.text_calls == 0
    assert window._recognition_worker is None


def test_startup_with_missing_handwriting_shows_manual_warning(qtbot):
    window = make_window(
        qtbot,
        handwriting_missing=True,
        handwriting_unavailable=True,
    )

    assert window.candidate_panel.state is CandidatePanelState.IDLE
    assert window.candidate_panel.manual_input.isEnabled()
    assert window.statusBar().currentMessage() == (
        "未安装中文手写组件；请手动输入一个字或词，或点击状态栏的“安装手写组件”"
    )


def test_startup_with_windows_ink_unavailable_shows_manual_warning(qtbot):
    window = make_window(qtbot, handwriting_unavailable=True)

    assert window.candidate_panel.state is CandidatePanelState.IDLE
    assert window.candidate_panel.manual_input.isEnabled()
    assert window.statusBar().currentMessage() == (
        "Windows Ink 不可用，请检查系统后重启；请手动输入一个字或词"
    )


def test_windows_ink_failure_has_no_setup_entry_or_guide(qtbot):
    window = make_window(qtbot, handwriting_unavailable=True)

    assert window.handwriting_setup_button.isHidden()
    window.show_handwriting_setup()
    assert window._handwriting_setup_dialog is None


def test_clear_after_retry_success_shows_idle(qtbot):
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
    window._on_clear()

    assert window.candidate_panel.state is CandidatePanelState.IDLE
    assert window.candidate_panel.manual_input.isEnabled()
    assert (
        window.statusBar().currentMessage()
        == "请手写或输入一个字或词进行查询"
    )


def test_clear_after_retry_success_keeps_dictionary_warning(qtbot):
    recognizer = object()
    window = make_window(
        qtbot,
        handwriting_missing=True,
        handwriting_unavailable=True,
        local_recognizer_factory=lambda: recognizer,
        dictionary_warnings=["Unihan 字库不可用"],
    )
    dialog = HandwritingSetupDialog(window)
    qtbot.addWidget(dialog)

    window._retry_handwriting(dialog)
    window._on_clear()

    assert window.candidate_panel.state is CandidatePanelState.IDLE
    assert window.statusBar().currentMessage() == "Unihan 字库不可用"
