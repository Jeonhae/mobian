from PySide6.QtCore import QPoint, Qt

from mobian.core.models import RareCharEntry, Reading
from mobian.services.lookup_service import LookupItem, TooManySegmentsError
from mobian.ui.main_window import MainWindow
from mobian.ui.worker import LookupWorker


class FakeSettings:
    def is_configured(self):
        return True

    def load(self):
        from mobian.services.settings_service import Settings

        return Settings("https://x/v1", "m", "sk", "C:/nb.tsv")


class FakeLookup:
    def __init__(self):
        self.calls = 0

    def lookup_single(self, png):
        self.calls += 1
        return RareCharEntry("龘", [Reading("dá", [], ["义"])], updated_at="t")

    def lookup_multi(self, png):
        raise TooManySegmentsError([b"a", b"b"])

    def lookup_segments(self, segments):
        return [LookupItem(RareCharEntry("甲", [Reading("x", [], ["义"])], updated_at="t"), None, b"a")]

    def relookup(self, char, source_png=None):
        return RareCharEntry(char, [Reading("x", [], ["义"])], updated_at="t")


class FakeNotebook:
    def __init__(self):
        self.saved = None

    def save_rows(self, rows):
        self.saved = rows

    def list_rows(self):
        return []


def make_window(qtbot, lookup=None):
    window = MainWindow(FakeSettings(), lookup or FakeLookup(), FakeNotebook())
    qtbot.addWidget(window)
    return window


def draw_stroke(qtbot, canvas):
    canvas.resize(200, 200)
    qtbot.mousePress(canvas, Qt.LeftButton, pos=QPoint(10, 10))
    qtbot.mouseMove(canvas, pos=QPoint(30, 30))
    qtbot.mouseRelease(canvas, Qt.LeftButton, pos=QPoint(30, 30))


def test_empty_canvas_shows_message_and_does_not_query(qtbot):
    lookup = FakeLookup()
    window = make_window(qtbot, lookup)
    window.query_button.click()
    assert lookup.calls == 0


def test_single_lookup_shows_result(qtbot):
    window = make_window(qtbot)
    draw_stroke(qtbot, window.canvas)
    window.mode_single.setChecked(True)
    window.query_button.click()
    qtbot.waitUntil(lambda: len(window.result_panel._items) == 1, timeout=2000)
    assert window.result_panel._items[0].entry.char == "龘"


def test_worker_cancel_sets_flag(qtbot):
    worker = LookupWorker(FakeLookup(), b"png", "single")
    worker.cancel()
    assert worker._cancelled is True


def test_multi_confirm_then_lookup_segments(qtbot):
    window = make_window(qtbot)
    draw_stroke(qtbot, window.canvas)
    window.mode_multi.setChecked(True)
    window._confirm_excessive = lambda count: True
    window.query_button.click()
    qtbot.waitUntil(lambda: len(window.result_panel._items) == 1, timeout=2000)


def test_relookup_updates_item(qtbot):
    window = make_window(qtbot)
    draw_stroke(qtbot, window.canvas)
    window.mode_single.setChecked(True)
    window.query_button.click()
    qtbot.waitUntil(lambda: len(window.result_panel._items) == 1, timeout=2000)
    window.result_panel.set_edited_char(0, "甲")
    window.result_panel.request_relookup(0)
    qtbot.waitUntil(
        lambda: window.result_panel._items[0].entry.char == "甲", timeout=2000
    )


def test_rebuild_lookup_uses_saved_settings(qtbot):
    window = make_window(qtbot)
    window._rebuild_lookup()
    assert window.lookup_service.client.config.model == "m"
