from PySide6.QtWidgets import (
    QCheckBox,
    QDialog,
    QFormLayout,
    QLineEdit,
    QMessageBox,
    QPushButton,
    QVBoxLayout,
    QWidget,
)

from mobian.services.settings_service import Settings, SettingsService
from mobian.ui.worker import ConnectionTestWorker


class SettingsDialog(QDialog):
    def __init__(self, settings_service: SettingsService, parent: QWidget | None = None) -> None:
        super().__init__(parent)
        self.settings_service = settings_service
        self._test_worker: ConnectionTestWorker | None = None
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
        result = self.settings_service.save(self.values())
        if result is not None and not getattr(result, "persisted", True):
            warning = getattr(result, "warning", "")
            if warning:
                QMessageBox.warning(self, "仅本次会话", warning)
            else:
                self.status.setText("设置已保存（仅本次会话）")
        self.accept()

    def _set_busy(self, busy: bool) -> None:
        for widget in (
            self.base_url,
            self.model,
            self.api_key,
            self.show_key,
            self.notebook_path,
            self.test_button,
            self.save_button,
        ):
            widget.setEnabled(not busy)

    def _test(self) -> None:
        if self._test_worker is not None:
            return
        self.status.setText("测试中…")
        self._set_busy(True)
        worker = ConnectionTestWorker(self.settings_service, self.values())
        self._test_worker = worker
        worker.succeeded.connect(self._on_test_succeeded)
        worker.failed.connect(self._on_test_failed)
        worker.finished.connect(self._on_test_finished)
        worker.start()

    def _on_test_succeeded(self, model: str) -> None:
        self.status.setText(f"连接成功：{model}")

    def _on_test_failed(self, error: object) -> None:
        self.status.setText(getattr(error, "message", str(error)))

    def _on_test_finished(self) -> None:
        self._test_worker = None
        self._set_busy(False)
