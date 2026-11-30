import threading
from pathlib import Path

from PySide6.QtCore import QPoint, Qt
from PySide6.QtWidgets import QApplication, QMessageBox

from mobian.core.errors import UserFacingError
from mobian.core.models import Candidate, RareCharEntry, Reading
from mobian.core.recognition import (
    GroupCandidates,
    RecognitionGroup,
    RecognitionMode,
    RecognitionPlan,
)
from mobian.infra.tsv_repository import TSVRepository
from mobian.services.lookup_service import LookupItem
from mobian.services.notebook_service import NotebookService
from mobian.services.settings_service import Settings
from mobian.ui.candidate_panel import (
    FAILED_PLACEHOLDER,
    IDLE_PLACEHOLDER,
    MAX_HEIGHT,
    RECOGNIZING_PLACEHOLDER,
    CandidatePanelState,
)
from mobian.ui.main_window import MainWindow


class _Settings:
    def load(self):
        return Settings("nb.tsv")


class GatedLookupService:
    """Real recognition plan with a release gate, mimicking LookupService."""

    def __init__(self):
        self.started = threading.Event()
        self.release = threading.Event()
        self.fail = False

    def build_recognition_plan(self, mode, png, strokes, canvas_size):
        group = RecognitionGroup(tuple(strokes or ()), png)
        return RecognitionPlan(mode, (group,), auto_select=False)

    def recognize_plan(self, plan):
        self.started.set()
        if not self.release.wait(2.0):
            raise UserFacingError("识别超时")
        if self.fail:
            raise UserFacingError("")
        return [
            GroupCandidates(
                plan.groups[0],
                (Candidate("甲", 1.0, source="local"),),
            )
        ]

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

    def build_recognition_plan(self, mode, png, strokes, canvas_size):
        return None

    def recognize_plan(self, plan):
        return []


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
    lookup = GatedLookupService()
    window = _make_window(qtbot, lookup, tmp_path)

    assert window.candidate_panel.isVisible()
    assert window.candidate_panel.state is CandidatePanelState.IDLE
    assert window.candidate_panel.placeholder_text == IDLE_PLACEHOLDER
    assert window.candidate_panel.group_count == 0

    _draw_stroke(qtbot, window.canvas)
    window.query_button.click()
    assert lookup.started.wait(1.0)
    assert window.candidate_panel.isVisible()
    assert window.candidate_panel.state is CandidatePanelState.RECOGNIZING
    assert window.candidate_panel.placeholder_text == RECOGNIZING_PLACEHOLDER
    assert window.candidate_panel.manual_inputs == []

    lookup.release.set()
    qtbot.waitUntil(
        lambda: window.candidate_panel.state is CandidatePanelState.READY,
        timeout=3000,
    )
    assert window.candidate_panel.group_count == 1
    assert window.candidate_panel.candidate_buttons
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
    qtbot.waitUntil(lambda: window._recognition_worker is None, timeout=3000)
    assert window.candidate_panel.isVisible()
    assert window.candidate_panel.state is CandidatePanelState.FAILED
    assert window.candidate_panel.placeholder_text == FAILED_PLACEHOLDER
    assert window.candidate_panel.manual_inputs == []
    assert window.statusBar().currentMessage() == FAILED_PLACEHOLDER
    assert warnings and warnings[-1][1] == "识别失败"
    assert warnings[-1][2] == FAILED_PLACEHOLDER

    window.clear_button.click()

    assert window.candidate_panel.isVisible()
    assert window.candidate_panel.state is CandidatePanelState.IDLE
    assert window.candidate_panel.placeholder_text == IDLE_PLACEHOLDER
    assert window.candidate_panel.group_count == 0
    assert window.statusBar().currentMessage() == "准备就绪"


def test_mode_switch_clears_candidates_and_cancels_recognition(
    qtbot, tmp_path: Path
):
    lookup = GatedLookupService()
    window = _make_window(qtbot, lookup, tmp_path)

    _draw_stroke(qtbot, window.canvas)
    window.query_button.click()
    assert lookup.started.wait(1.0)
    worker = window._recognition_worker
    old_token = window._query_token
    assert worker is not None

    window.mode_multi.setChecked(True)

    assert worker._cancelled is True
    assert window._recognition_worker is None
    assert window.query_button.isEnabled()
    assert window.candidate_panel.isVisible()
    assert window.candidate_panel.state is CandidatePanelState.IDLE
    assert window.candidate_panel.group_count == 0
    assert window.candidate_panel.placeholder_text == IDLE_PLACEHOLDER
    assert window.statusBar().currentMessage() == "准备就绪"

    lookup.release.set()
    worker.wait(2.0)
    qtbot.wait(50)
    assert window.candidate_panel.state is CandidatePanelState.IDLE
    assert window.candidate_panel.group_count == 0

    stale_groups = [
        GroupCandidates(
            RecognitionGroup((), b"old"), (Candidate("甲", 1.0),)
        )
    ]
    window._on_groups_ready(worker, old_token, stale_groups)

    assert window.candidate_panel.state is CandidatePanelState.IDLE
    assert window.candidate_panel.group_count == 0


def test_candidate_panel_content_height_caps_and_scrolls(qtbot, tmp_path: Path):
    window = _make_window(qtbot, IdleLookupService(), tmp_path)
    one_group = [
        GroupCandidates(
            RecognitionGroup((), b""),
            (Candidate("甲", 1.0),),
        )
    ]

    window.candidate_panel.set_groups(one_group, RecognitionMode.MULTI)
    QApplication.processEvents()
    one_group_height = window.candidate_panel.sizeHint().height()
    assert window.candidate_panel._scroll.verticalScrollBar().maximum() == 0

    groups = [
        GroupCandidates(
            RecognitionGroup((), b""),
            (Candidate(chr(0x4E00 + index), 1.0),),
        )
        for index in range(12)
    ]
    window.candidate_panel.set_groups(groups, RecognitionMode.MULTI)
    QApplication.processEvents()

    panel = window.candidate_panel
    scroll_bar = panel._scroll.verticalScrollBar()
    assert panel.sizeHint().height() > one_group_height
    assert panel.sizeHint().height() == MAX_HEIGHT == 260
    assert panel._scroll.height() == panel._max_content_height()
    assert scroll_bar.maximum() > 0


def test_canvas_stays_fixed_while_candidates_expand(qtbot, tmp_path: Path):
    window = _make_window(qtbot, IdleLookupService(), tmp_path)
    assert window.canvas.height() == 400
    assert window.canvas.minimumHeight() == 400
    assert window.canvas.maximumHeight() == 400
    assert window.minimumHeight() == 760

    before = window.canvas.height()
    groups = [
        GroupCandidates(
            RecognitionGroup((), b""),
            (Candidate(chr(0x4E00 + index), 1.0),),
        )
        for index in range(12)
    ]
    window.candidate_panel.set_groups(groups, RecognitionMode.MULTI)
    QApplication.processEvents()

    assert window.candidate_panel.group_count == 12
    assert window.candidate_panel._scroll.verticalScrollBar().maximum() > 0
    assert window.canvas.height() == before == 400
    assert window.canvas.minimumHeight() == 400
    assert window.canvas.maximumHeight() == 400


def test_candidate_panel_height_caps_at_260(qtbot, tmp_path: Path):
    window = _make_window(qtbot, IdleLookupService(), tmp_path)
    groups = [
        GroupCandidates(
            RecognitionGroup((), b""),
            (Candidate(chr(0x4E00 + index), 1.0),),
        )
        for index in range(12)
    ]
    window.candidate_panel.set_groups(groups, RecognitionMode.MULTI)
    QApplication.processEvents()

    panel = window.candidate_panel
    assert MAX_HEIGHT == 260
    assert panel.sizeHint().height() == 260
    assert panel.height() <= 260
    assert panel.maximumHeight() == 260
    assert panel._scroll.verticalScrollBar().maximum() > 0
