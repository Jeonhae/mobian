import hashlib

from PIL import Image
from PySide6.QtCore import Qt

import mobian.ui.customization as customization_module
from mobian.ui.customization import QR_MAX_SIZE, QR_PATH, CustomizationDialog

EXPECTED_QR_SHA256 = (
    "8e9e19d5f4db0cff04abe8a319d6a00fc1426825fca95399e7288f25378d9d93"
)


def test_qr_asset_exists_and_is_readable():
    assert QR_PATH.is_file()
    with Image.open(QR_PATH) as image:
        image.load()
        assert image.width > 0
        assert image.height > 0
        assert image.size == (570, 571)
    assert hashlib.sha256(QR_PATH.read_bytes()).hexdigest() == EXPECTED_QR_SHA256


def test_customization_dialog_centers_text_and_qr(qtbot):
    dialog = CustomizationDialog()
    qtbot.addWidget(dialog)

    assert dialog.windowTitle() == "个人定制"
    assert dialog.isModal()
    assert dialog.message_label.wordWrap()
    assert dialog.message_label.text() == "个人定制，请扫码联系，谢谢！"
    assert dialog.message_label.alignment() & Qt.AlignmentFlag.AlignHCenter
    assert dialog.qr_label.alignment() & Qt.AlignmentFlag.AlignHCenter

    pixmap = dialog.qr_label.pixmap()
    assert pixmap.isNull() is False
    assert max(pixmap.width(), pixmap.height()) <= QR_MAX_SIZE

    with Image.open(QR_PATH) as image:
        expected_ratio = image.width / image.height
    assert abs(pixmap.width() / pixmap.height() - expected_ratio) < 0.01


def test_customization_dialog_handles_missing_qr(qtbot, monkeypatch, tmp_path):
    monkeypatch.setattr(customization_module, "QR_PATH", tmp_path / "missing.jpg")

    dialog = CustomizationDialog()
    qtbot.addWidget(dialog)

    assert dialog.qr_label.text() == "二维码图片缺失"
    assert dialog.qr_label.pixmap().isNull()
    dialog.show()
    dialog.reject()
    assert not dialog.isVisible()


def test_customization_dialog_handles_corrupt_qr(qtbot, monkeypatch, tmp_path):
    broken = tmp_path / "broken.jpg"
    broken.write_bytes(b"not a jpeg")
    monkeypatch.setattr(customization_module, "QR_PATH", broken)

    dialog = CustomizationDialog()
    qtbot.addWidget(dialog)

    assert dialog.qr_label.text() == "二维码图片缺失"
    assert dialog.qr_label.pixmap().isNull()
