from PySide6.QtWidgets import (
    QDialog,
    QFormLayout,
    QLineEdit,
    QPushButton,
    QVBoxLayout,
    QWidget,
)

from mobian.services.settings_service import Settings, SettingsService


class SettingsDialog(QDialog):
    def __init__(self, settings_service: SettingsService, parent: QWidget | None = None) -> None:
        super().__init__(parent)
        self.settings_service = settings_service
        self.setWindowTitle("设置")
        self.notebook_path = QLineEdit()
        self.save_button = QPushButton("保存")
        self.save_button.clicked.connect(self.save)
        self.cancel_button = QPushButton("取消")
        self.cancel_button.clicked.connect(self.reject)

        form = QFormLayout()
        form.addRow("生词本路径", self.notebook_path)
        layout = QVBoxLayout(self)
        layout.addLayout(form)
        layout.addWidget(self.save_button)
        layout.addWidget(self.cancel_button)

    def load(self) -> None:
        settings = self.settings_service.load()
        self.notebook_path.setText(settings.notebook_path)

    def values(self) -> Settings:
        return Settings(notebook_path=self.notebook_path.text())

    def save(self) -> None:
        self.settings_service.save(self.values())
        self.accept()
