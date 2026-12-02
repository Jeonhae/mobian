from __future__ import annotations

from pathlib import Path

from PySide6.QtCore import Qt
from PySide6.QtGui import QPixmap
from PySide6.QtWidgets import QDialog, QLabel, QVBoxLayout, QWidget

from mobian.ui.icons import assets_dir

QR_PATH: Path = assets_dir() / "myQR.jpg"
QR_MAX_SIZE = 300


class CustomizationDialog(QDialog):
    def __init__(self, parent: QWidget | None = None) -> None:
        super().__init__(parent)
        self.setWindowTitle("个人定制")
        self.setModal(True)

        self.message_label = QLabel("个人定制，请扫码联系，谢谢！", self)
        self.message_label.setObjectName("customizationMessage")
        self.message_label.setAlignment(Qt.AlignmentFlag.AlignCenter)
        self.message_label.setWordWrap(True)

        self.qr_label = QLabel(self)
        self.qr_label.setObjectName("customizationQr")
        self.qr_label.setAlignment(Qt.AlignmentFlag.AlignCenter)
        pixmap = QPixmap(str(QR_PATH))
        if pixmap.isNull():
            self.qr_label.setText("二维码图片缺失")
        else:
            self.qr_label.setPixmap(
                pixmap.scaled(
                    QR_MAX_SIZE,
                    QR_MAX_SIZE,
                    Qt.AspectRatioMode.KeepAspectRatio,
                    Qt.TransformationMode.SmoothTransformation,
                )
            )

        layout = QVBoxLayout(self)
        layout.setContentsMargins(24, 24, 24, 24)
        layout.setSpacing(12)
        layout.addStretch(1)
        layout.addWidget(self.message_label)
        layout.addWidget(self.qr_label, 0, Qt.AlignmentFlag.AlignCenter)
        layout.addStretch(1)
