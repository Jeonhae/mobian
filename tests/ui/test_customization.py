from PIL import Image
from PySide6.QtCore import Qt

import mobian.ui.customization as customization_module
from mobian.ui.customization import QR_MAX_SIZE, QR_PATH, CustomizationDialog


def test_qr_asset_exists_and_is_readable():
    assert QR_PATH.is_file()
    with Image.open(QR_PATH) as image:
        image.load()
        assert image.width > 0
        assert image.height > 0


def test_customization_dialog_centers_text_and_qr(qtbot):
    dialog = CustomizationDialog()
    qtbot.addWidget(dialog)

    assert dialog.windowTitle() == "个人定制"
    assert dialog.message_label.text() == "个人定制，请扫码联系，谢谢！"
    assert dialog.message_label.alignment() & Qt.AlignmentFlag.AlignHCenter
    assert dialog.qr_label.alignment() & Qt.AlignmentFlag.AlignHCenter

    pixmap = dialog.qr_label.pixmap()
    assert pixmap is not None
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
    assert dialog.qr_label.pixmap() is None or dialog.qr_label.pixmap().isNull()
    dialog.show()
    qtbot.waitExposed(dialog)
    dialog.close()
    assert not dialog.isVisible()
