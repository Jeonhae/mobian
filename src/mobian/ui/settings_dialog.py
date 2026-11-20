from PySide6.QtWidgets import (
    QCheckBox,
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
        self.setWindowTitle("模型设置")
        self.base_url = QLineEdit()
        self.model = QLineEdit()
        self.api_key = QLineEdit()
        self.api_key.setEchoMode(QLineEdit.EchoMode.Password)
        self.show_key = QCheckBox("显示密钥")
        self.show_key.toggled.connect(
            lambda shown: self.api_key.setEchoMode(
                QLineEdit.EchoMode.Normal if shown else QLineEdit.EchoMode.Password
            )
        )
        self.notebook_path = QLineEdit()
        self.test_button = QPushButton("测试连接")
        self.status = QLineEdit()
        self.status.setReadOnly(True)
        self.test_button.clicked.connect(self._test)
        self.save_button = QPushButton("保存")
        self.save_button.clicked.connect(self.save)

        form = QFormLayout()
        form.addRow("Base URL", self.base_url)
        form.addRow("模型名", self.model)
        form.addRow("API Key", self.api_key)
        form.addRow("", self.show_key)
        form.addRow("生词本路径", self.notebook_path)
        layout = QVBoxLayout(self)
        layout.addLayout(form)
        layout.addWidget(self.test_button)
        layout.addWidget(self.status)
        layout.addWidget(self.save_button)

    def load(self) -> None:
        settings = self.settings_service.load()
        self.base_url.setText(settings.base_url)
        self.model.setText(settings.model)
        self.api_key.setText(settings.api_key)
        self.notebook_path.setText(settings.notebook_path)

    def values(self) -> Settings:
        return Settings(
            base_url=self.base_url.text(),
            model=self.model.text(),
            api_key=self.api_key.text(),
            notebook_path=self.notebook_path.text(),
        )

    def save(self) -> None:
        self.settings_service.save(self.values())
        self.accept()

    def _test(self) -> None:
        try:
            self.settings_service.test_connection(self.values())
            self.status.setText("连接成功")
        except Exception as exc:
            self.status.setText(str(exc))
