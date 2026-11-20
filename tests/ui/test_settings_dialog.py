import threading

from PySide6.QtWidgets import QDialog, QLineEdit, QMessageBox

from mobian.core.errors import UserFacingError
from mobian.services.settings_service import SaveResult, Settings
from mobian.ui.settings_dialog import SettingsDialog


class FakeSettingsService:
    def __init__(self):
        self.saved = None

    def load(self):
        return Settings("https://x/v1", "m", "sk-secret", "C:/nb.tsv")

    def save(self, settings):
        self.saved = settings
        return SaveResult(persisted=True)

    def test_connection(self, settings):
        self.tested = settings


def test_password_is_masked_and_saved(qtbot):
    service = FakeSettingsService()
    dialog = SettingsDialog(service)
    qtbot.addWidget(dialog)
    dialog.load()
    assert dialog.api_key.echoMode() == QLineEdit.Password
    assert dialog.api_key.text() == "sk-secret"
    dialog.api_key.setText("sk-new")
    dialog.save()
    assert service.saved.api_key == "sk-new"


def test_show_checkbox_reveals_key(qtbot):
    service = FakeSettingsService()
    dialog = SettingsDialog(service)
    qtbot.addWidget(dialog)
    dialog.load()
    dialog.show_key.setChecked(True)
    assert dialog.api_key.echoMode() == QLineEdit.Normal


def test_test_button_calls_service(qtbot):
    service = FakeSettingsService()
    dialog = SettingsDialog(service)
    qtbot.addWidget(dialog)
    dialog.load()
    dialog.test_button.click()
    qtbot.waitUntil(lambda: getattr(service, "tested", None) is not None, timeout=2000)
    assert service.tested.model == "m"


class GatedConnectionService(FakeSettingsService):
    def __init__(self):
        super().__init__()
        self.started = threading.Event()
        self.release = threading.Event()

    def test_connection(self, settings):
        self.tested = settings
        self.started.set()
        self.release.wait(2.0)


def test_connection_test_runs_off_ui_thread(qtbot):
    service = GatedConnectionService()
    dialog = SettingsDialog(service)
    qtbot.addWidget(dialog)
    dialog.load()

    dialog.test_button.click()

    assert service.started.wait(1.0)
    assert dialog.status.text() == "测试中…"
    assert not dialog.test_button.isEnabled()
    assert not dialog.save_button.isEnabled()

    service.release.set()
    qtbot.waitUntil(lambda: dialog.status.text() == "连接成功：m", timeout=2000)
    assert dialog.test_button.isEnabled()
    assert dialog.save_button.isEnabled()


def test_connection_failure_shows_message(qtbot):
    class FailingService(FakeSettingsService):
        def test_connection(self, settings):
            raise UserFacingError("端点不可达")

    dialog = SettingsDialog(FailingService())
    qtbot.addWidget(dialog)
    dialog.load()

    dialog.test_button.click()

    qtbot.waitUntil(lambda: dialog.status.text() == "端点不可达", timeout=2000)
    assert dialog.test_button.isEnabled()


def test_save_accepts_and_warns_when_session_only(qtbot, monkeypatch):
    warnings = []
    monkeypatch.setattr(QMessageBox, "warning", lambda *args, **kwargs: warnings.append(args))

    class SessionOnlyService(FakeSettingsService):
        def save(self, settings):
            self.saved = settings
            return SaveResult(persisted=False, warning="仅保存在本次会话")

    dialog = SettingsDialog(SessionOnlyService())
    qtbot.addWidget(dialog)
    dialog.load()
    dialog.save_button.click()

    assert warnings and warnings[0][1] == "仅本次会话"
    assert "仅保存在本次会话" in warnings[0][2]
    assert dialog.result() == QDialog.DialogCode.Accepted
