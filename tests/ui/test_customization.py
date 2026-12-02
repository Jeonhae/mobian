import hashlib

from PIL import Image
from PySide6.QtCore import QPoint, Qt
from PySide6.QtWidgets import QLabel

import mobian.ui.customization as customization_module
import mobian.ui.main_window as main_window_module
from mobian.ui.customization import QR_MAX_SIZE, QR_PATH, CustomizationDialog
from tests.ui.test_main_window import make_window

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


def test_customization_link_is_above_main_content(qtbot):
    window = make_window(qtbot)
    qtbot.waitExposed(window)
    link = window.findChild(QLabel, "customizationLink")

    assert link is not None
    assert "点我定制" in link.text()
    assert link.textFormat() == Qt.TextFormat.RichText
    assert (
        link.textInteractionFlags()
        & Qt.TextInteractionFlag.LinksAccessibleByMouse
    )
    assert "#e05a4f" in link.text()
    assert "13px" in link.styleSheet()
    assert link.cursor().shape() == Qt.CursorShape.PointingHandCursor
    assert link.isVisible()

    link_pos = link.mapTo(window, QPoint(0, 0))
    canvas_pos = window.canvas.mapTo(window, QPoint(0, 0))
    tabs_pos = window.tabs.mapTo(window, QPoint(0, 0))
    assert link_pos.y() < canvas_pos.y()
    assert link_pos.y() < tabs_pos.y()
    left = window.canvas.parentWidget()
    assert left is not None
    left_pos = left.mapTo(window, QPoint(0, 0))
    assert link_pos.x() == left_pos.x()


def test_customization_link_opens_dialog(qtbot, monkeypatch):
    calls = []

    class FakeDialog:
        def __init__(self, parent=None):
            calls.append(("init", parent))

        def exec(self):
            calls.append(("exec", None))

    monkeypatch.setattr(main_window_module, "CustomizationDialog", FakeDialog)
    window = make_window(qtbot)
    link = window.findChild(QLabel, "customizationLink")

    assert link is not None
    link.linkActivated.emit("customize")

    assert calls == [("init", window), ("exec", None)]


def test_customization_dialog_does_not_change_state(qtbot, monkeypatch):
    class FakeDialog:
        def __init__(self, parent=None):
            self.parent = parent

        def exec(self):
            return None

    class FakeWorker:
        def cancel(self):
            pass

        def wait(self, timeout):
            pass

    monkeypatch.setattr(main_window_module, "CustomizationDialog", FakeDialog)
    window = make_window(qtbot)
    window.tabs.setCurrentWidget(window.notebook_view)
    current_widget = window.tabs.currentWidget()
    worker = FakeWorker()
    group_worker = FakeWorker()
    window._current_text = "甲"
    window._query_token = 7
    window._query_png = b"png"
    window._query_strokes = []
    window._recognition_worker = worker
    window._group_workers = {0: group_worker}
    window._word_worker = None
    link = window.findChild(QLabel, "customizationLink")

    assert link is not None
    link.linkActivated.emit("customize")

    assert window.tabs.currentWidget() is current_widget
    assert window._current_text == "甲"
    assert window._query_token == 7
    assert window._query_png == b"png"
    assert window._query_strokes == []
    assert window._recognition_worker is worker
    assert window._group_workers == {0: group_worker}
    assert window._word_worker is None
