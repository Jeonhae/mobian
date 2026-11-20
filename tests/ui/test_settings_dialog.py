from PySide6.QtWidgets import QLineEdit

from mobian.services.settings_service import Settings
from mobian.ui.settings_dialog import SettingsDialog


class FakeSettingsService:
    def __init__(self):
        self.saved = None

    def load(self):
        return Settings("https://x/v1", "m", "sk-secret", "C:/nb.tsv")

    def save(self, settings):
        self.saved = settings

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
    assert service.tested.model == "m"
