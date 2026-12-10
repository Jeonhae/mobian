import threading
from pathlib import Path

from PySide6.QtCore import QPoint, Qt
from PySide6.QtWidgets import QApplication, QMessageBox

from mobian.core.errors import UserFacingError
from mobian.core.models import RareCharEntry, Reading, TextCandidate
from mobian.infra.tsv_repository import TSVRepository
from mobian.services.lookup_service import LookupItem, TextRecognitionResult
from mobian.services.notebook_service import NotebookService
from mobian.services.settings_service import Settings
from mobian.ui.candidate_panel import (
    MAX_HEIGHT,
    MIN_HEIGHT,
    CandidatePanelState,
)
from mobian.ui.main_window import FAILED_PLACEHOLDER, MainWindow


class _Settings:
    def load(self):
        return Settings("nb.tsv")


class GatedTextLookupService:
    """Text recognition with a release gate, mimicking LookupService."""

    def __init__(self):
        self.started = threading.Event()
        self.release = threading.Event()
        self.fail = False
        self.recognized_strokes: list[
            list[list[tuple[float, float, float]]]
        ] = []

    def recognize_text(self, strokes):
        self.recognized_strokes.append(
            [[tuple(point) for point in stroke] for stroke in strokes]
        )
        self.started.set()
        if not self.release.wait(2.0):
            raise UserFacingError("识别超时")
        if self.fail:
            raise UserFacingError("")
        return TextRecognitionResult((TextCandidate("甲", 1.0),))

    def lookup_confirmed(self, char, source_png=None):
        entry = RareCharEntry(char, [Reading("x", [], ["义"])], updated_at="t")
        return LookupItem(
            entry=entry,
            error=None,
            source_png=source_png,
            source="local-dictionary",
            confirmed_char=char,
        )


class IdleLookupService:
    """Only needed to construct MainWindow; no recognition is started."""

    def lookup_confirmed(self, char, source_png=None):
        raise AssertionError("no lookup expected")


class ThreeCandidateLookupService(GatedTextLookupService):
    def recognize_text(self, strokes):
        return TextRecognitionResult(
            (
                TextCandidate("甲", 1.0),
                TextCandidate("乙", 1.0),
                TextCandidate("丙", 1.0),
            )
        )


def _make_window(qtbot, lookup, tmp_path: Path):
    notebook = NotebookService(TSVRepository(tmp_path / "nb.tsv"))
    window = MainWindow(_Settings(), lookup, notebook)
    qtbot.addWidget(window)
    window.show()
    return window


def _draw_stroke(qtbot, canvas):
    canvas.resize(200, 200)
    qtbot.mousePress(canvas, Qt.LeftButton, pos=QPoint(10, 10))
    qtbot.mouseMove(canvas, pos=QPoint(30, 30))
    qtbot.mouseRelease(canvas, Qt.LeftButton, pos=QPoint(30, 30))


def test_candidate_panel_lifecycle_from_startup_to_clear(
    qtbot, monkeypatch, tmp_path: Path
):
    warnings = []
    monkeypatch.setattr(
        QMessageBox, "warning", lambda *args: warnings.append(args)
    )
    lookup = GatedTextLookupService()
    window = _make_window(qtbot, lookup, tmp_path)

    assert window.candidate_panel.isVisible()
    assert window.candidate_panel.state is CandidatePanelState.IDLE
    assert [slot.text() for slot in window.candidate_panel.candidate_slots] == [
        "空槽",
        "空槽",
        "空槽",
    ]
    assert all(
        not slot.isEnabled() for slot in window.candidate_panel.candidate_slots
    )
    assert window.candidate_panel.manual_input.isEnabled()
    assert (
        window.statusBar().currentMessage()
        == "请手写或输入一个字或词进行查询"
    )

    _draw_stroke(qtbot, window.canvas)
    window.query_button.click()
    assert lookup.started.wait(1.0)
    assert window.candidate_panel.isVisible()
    assert window.candidate_panel.state is CandidatePanelState.RECOGNIZING
    assert all(
        not slot.isEnabled() for slot in window.candidate_panel.candidate_slots
    )
    assert not window.candidate_panel.manual_input.isEnabled()
    assert window.statusBar().currentMessage() == "识别中…"

    lookup.release.set()
    qtbot.waitUntil(
        lambda: window.candidate_panel.state is CandidatePanelState.READY,
        timeout=3000,
    )
    text_group = window.candidate_panel.text_group
    assert text_group is not None
    assert [button.text() for button in text_group.candidate_buttons] == ["甲"]
    assert [slot.text() for slot in window.candidate_panel.candidate_slots] == [
        "甲",
        "空槽",
        "空槽",
    ]
    qtbot.waitUntil(
        lambda: window.result_panel.item_at(0) is not None, timeout=3000
    )
    QApplication.processEvents()
    scroll_bar = window.candidate_panel._scroll.verticalScrollBar()
    assert window.candidate_panel.sizeHint().height() < MAX_HEIGHT
    assert scroll_bar.maximum() == 0

    lookup.started.clear()
    lookup.release.clear()
    lookup.fail = True
    window.query_button.click()
    assert lookup.started.wait(1.0)
    assert window.candidate_panel.state is CandidatePanelState.RECOGNIZING

    lookup.release.set()
    qtbot.waitUntil(
        lambda: window.candidate_panel.state is CandidatePanelState.FAILED,
        timeout=3000,
    )
    assert window._recognition_worker is None
    assert window.candidate_panel.isVisible()
    assert window.candidate_panel.state is CandidatePanelState.FAILED
    assert [slot.text() for slot in window.candidate_panel.candidate_slots] == [
        "空槽",
        "空槽",
        "空槽",
    ]
    assert window.candidate_panel.manual_input.isEnabled()
    assert window.statusBar().currentMessage() == (
        f"{FAILED_PLACEHOLDER}；请手动输入一个字或词"
    )
    assert warnings == []

    window.clear_button.click()

    assert window.candidate_panel.isVisible()
    assert window.candidate_panel.state is CandidatePanelState.IDLE
    assert [slot.text() for slot in window.candidate_panel.candidate_slots] == [
        "空槽",
        "空槽",
        "空槽",
    ]
    assert window.candidate_panel.manual_input.isEnabled()
    assert (
        window.statusBar().currentMessage()
        == "请手写或输入一个字或词进行查询"
    )


def test_three_candidates_fill_three_slots(qtbot, tmp_path: Path):
    window = _make_window(qtbot, ThreeCandidateLookupService(), tmp_path)
    _draw_stroke(qtbot, window.canvas)
    window.query_button.click()

    qtbot.waitUntil(
        lambda: window.candidate_panel.state is CandidatePanelState.READY,
        timeout=3000,
    )
    assert [slot.text() for slot in window.candidate_panel.candidate_slots] == [
        "甲",
        "乙",
        "丙",
    ]
    assert all(
        slot.isEnabled() for slot in window.candidate_panel.candidate_slots
    )


def test_clear_cancels_recognition_and_ignores_stale_result(
    qtbot, tmp_path: Path
):
    lookup = GatedTextLookupService()
    window = _make_window(qtbot, lookup, tmp_path)

    _draw_stroke(qtbot, window.canvas)
    window.query_button.click()
    assert lookup.started.wait(1.0)
    worker = window._recognition_worker
    old_token = window._query_token
    assert worker is not None

    window.clear_button.click()

    assert worker._cancelled is True
    assert window._recognition_worker is None
    assert window.query_button.isEnabled()
    assert window.candidate_panel.isVisible()
    assert window.candidate_panel.state is CandidatePanelState.IDLE
    assert window.candidate_panel.text_group is None
    assert [slot.text() for slot in window.candidate_panel.candidate_slots] == [
        "空槽",
        "空槽",
        "空槽",
    ]
    assert window.candidate_panel.manual_input.isEnabled()
    assert (
        window.statusBar().currentMessage()
        == "请手写或输入一个字或词进行查询"
    )

    lookup.release.set()
    worker.wait(2.0)
    qtbot.wait(50)
    assert window.candidate_panel.state is CandidatePanelState.IDLE

    stale = TextRecognitionResult((TextCandidate("甲", 1.0),))
    window._on_text_candidates_ready(worker, old_token, stale)

    assert window.candidate_panel.state is CandidatePanelState.IDLE
    assert window.candidate_panel.text_group is None


def test_undo_after_query_resets_results_and_allows_requery(
    qtbot, tmp_path: Path
):
    lookup = GatedTextLookupService()
    window = _make_window(qtbot, lookup, tmp_path)
    _draw_stroke(qtbot, window.canvas)
    _draw_stroke(qtbot, window.canvas)
    assert len(window.canvas.strokes) == 2

    window.query_button.click()
    assert lookup.started.wait(1.0)
    lookup.release.set()
    qtbot.waitUntil(
        lambda: window.candidate_panel.state is CandidatePanelState.READY,
        timeout=3000,
    )
    qtbot.waitUntil(
        lambda: window.result_panel.item_at(0) is not None,
        timeout=3000,
    )
    assert len(lookup.recognized_strokes[0]) == 2

    window.undo_button.click()

    assert len(window.canvas.strokes) == 1
    assert window.candidate_panel.state is CandidatePanelState.IDLE
    assert window.result_panel.item_at(0) is None
    assert window._query_png is None
    assert window._query_strokes is None
    assert window.query_button.isEnabled()
    assert window.statusBar().currentMessage() == "已撤销上一笔"

    lookup.started.clear()
    lookup.release.clear()
    window.query_button.click()
    assert lookup.started.wait(1.0)
    lookup.release.set()
    qtbot.waitUntil(
        lambda: window.candidate_panel.state is CandidatePanelState.READY,
        timeout=3000,
    )
    assert len(lookup.recognized_strokes[1]) == 1


def test_candidate_panel_height_is_fixed(qtbot, tmp_path: Path):
    window = _make_window(qtbot, IdleLookupService(), tmp_path)
    panel = window.candidate_panel

    panel.set_text_candidates([TextCandidate("甲", 1.0)])
    QApplication.processEvents()
    one_candidate_height = panel.sizeHint().height()

    panel.set_text_candidates(
        [
            TextCandidate("甲", 1.0),
            TextCandidate("乙", 1.0),
            TextCandidate("丙", 1.0),
        ]
    )
    QApplication.processEvents()

    assert panel.sizeHint().height() == one_candidate_height
    assert MIN_HEIGHT <= one_candidate_height <= MAX_HEIGHT


def test_canvas_height_stable_with_fixed_candidate_panel(
    qtbot, tmp_path: Path
):
    window = _make_window(qtbot, IdleLookupService(), tmp_path)
    assert window.canvas.minimumHeight() == 400
    QApplication.processEvents()
    before = window.canvas.height()

    window.candidate_panel.set_text_candidates(
        [
            TextCandidate("甲", 1.0),
            TextCandidate("乙", 1.0),
            TextCandidate("丙", 1.0),
        ]
    )
    QApplication.processEvents()
    QApplication.processEvents()

    assert window.canvas.height() == before
    assert window.canvas.height() >= 400

    window.resize(900, 760)
    QApplication.processEvents()
    assert window.height() == 760
    assert window.canvas.height() >= 400
    assert window.candidate_panel.height() <= MAX_HEIGHT


def test_candidate_panel_height_below_max(qtbot, tmp_path: Path):
    window = _make_window(qtbot, IdleLookupService(), tmp_path)
    panel = window.candidate_panel
    panel.set_text_candidates(
        [
            TextCandidate("甲", 1.0),
            TextCandidate("乙", 1.0),
            TextCandidate("丙", 1.0),
        ]
    )
    QApplication.processEvents()

    assert MAX_HEIGHT == 260
    assert panel.sizeHint().height() <= MAX_HEIGHT
    assert panel.height() <= MAX_HEIGHT
    assert panel.maximumHeight() == MAX_HEIGHT
