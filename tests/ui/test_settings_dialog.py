from PySide6.QtWidgets import QDialog

from mobian.services.settings_service import Settings
from mobian.ui.settings_dialog import SettingsDialog


class FakeSettingsService:
    def __init__(self):
        self.saved = None

    def load(self):
        return Settings("C:/nb.tsv")

    def save(self, settings):
        self.saved = settings


def test_dialog_only_has_notebook_path(qtbot):
    dialog = SettingsDialog(FakeSettingsService())
    qtbot.addWidget(dialog)
    assert not hasattr(dialog, "base_url")
    assert not hasattr(dialog, "model")
    assert not hasattr(dialog, "api_key")
    assert not hasattr(dialog, "test_button")
    assert not hasattr(dialog, "status")


def test_load_populates_notebook_path(qtbot):
    dialog = SettingsDialog(FakeSettingsService())
    qtbot.addWidget(dialog)
    dialog.load()
    assert dialog.notebook_path.text() == "C:/nb.tsv"


def test_save_persists_notebook_path_and_accepts(qtbot):
    service = FakeSettingsService()
    dialog = SettingsDialog(service)
    qtbot.addWidget(dialog)
    dialog.load()
    dialog.notebook_path.setText("D:/生词本.tsv")
    dialog.save()
    assert service.saved.notebook_path == "D:/生词本.tsv"
    assert dialog.result() == QDialog.DialogCode.Accepted


def test_cancel_rejects_without_saving(qtbot):
    service = FakeSettingsService()
    dialog = SettingsDialog(service)
    qtbot.addWidget(dialog)
    dialog.load()
    dialog.cancel_button.click()
    assert service.saved is None
    assert dialog.result() == QDialog.DialogCode.Rejected
