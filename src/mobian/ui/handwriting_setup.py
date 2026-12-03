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

    def clear_error(self) -> None:
        self.error_label.clear()
        self.error_label.hide()

    def _on_later(self) -> None:
        self.laterRequested.emit()
        self.reject()
