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

    dialog.clear_error()
    assert dialog.error_label.isHidden()
