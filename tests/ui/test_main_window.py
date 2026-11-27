import threading
import time

from PySide6.QtCore import QPoint, Qt, QTimer
from PySide6.QtWidgets import QApplication, QMessageBox

from mobian.core.dictionary import DictionaryEntry
from mobian.core.errors import LocalMultiRecognitionError, UserFacingError
from mobian.core.models import (
    TSV_HEADER,
    Candidate,
    RareCharEntry,
    Reading,
    RecognitionResult,
)
from mobian.core.recognition import (
    GroupCandidates,
    RecognitionGroup,
    RecognitionPlan,
)
from mobian.infra.tsv_repository import NotebookFormatError, TSVRepository
from mobian.services.lookup_service import (
    MODEL_RECOGNITION_WARNING,
    MULTI_CANDIDATE_WARNING,
    LookupItem,
    TooManySegmentsError,
)
from mobian.services.notebook_service import NotebookService
from mobian.services.settings_service import Settings
from mobian.ui.candidate_panel import CandidatePanel
from mobian.ui.main_window import MainWindow
from mobian.ui.worker import LookupWorker, RecognitionWorker


class FakeSettings:
    def is_configured(self):
        return True

    def load(self):
        return Settings("https://x/v1", "m", "sk", "C:/nb.tsv")


class PathSettings(FakeSettings):
    def __init__(self, notebook_path):
        self.notebook_path = notebook_path

    def load(self):
        return Settings("https://x/v1", "m", "sk", self.notebook_path)


class MutableSettings:
    def __init__(self, notebook_path="C:/nb.tsv"):
        self.configured = False
        self.notebook_path = notebook_path

    def is_configured(self):
        return self.configured

    def load(self):
        return Settings("https://x/v1", "m", "sk", self.notebook_path)


LOCAL_ROW = {column: "" for column in TSV_HEADER}
LOCAL_ROW.update({"字": "甲", "拼音": "jiǎ", "现代义项": "义"})


class SinglePlanFake:
    def build_recognition_plan(self, mode, png, strokes, canvas_size):
        group = RecognitionGroup(tuple(strokes or ()), png)
        return RecognitionPlan(mode, (group,), auto_select=False)

    def recognize_plan(self, plan):
        results = []
        for group in plan.groups:
            result = self.recognize_local(list(group.strokes))
            results.append(
                GroupCandidates(group, tuple(result.candidates), result.warning)
            )
        return results


class FakeLookup(SinglePlanFake):
    def __init__(self):
        self.calls = 0
        self.lookup_calls = 0
        self.recognize_calls = 0
        self.recognize_strokes = None
        self.model_retry_called = False
        self.model_retry_existing = None
        self.multi_calls = 0
        self.multi_strokes = None
        self.multi_canvas_size = None
        self.confirmed_chars = []
        self.relookup_calls = []
        self.relookup_pngs = []

    manual_model_timeout = 60.0

    def recognize_local(self, strokes=None):
        self.recognize_calls += 1
        self.recognize_strokes = strokes
        return RecognitionResult([
            Candidate("龘", 1.0, "三个龙", source="local"),
            Candidate("龖", 0.6, source="local"),
        ])

    def recognize_with_model(
        self, png, existing_candidates, *, timeout=None, warning=None
    ):
        self.model_retry_called = True
        self.model_retry_existing = existing_candidates
        return RecognitionResult([
            Candidate(c.char, c.confidence, c.evidence, source="model")
            for c in existing_candidates
        ])

    def lookup_confirmed(self, char, source_png=None):
        self.confirmed_chars.append(char)
        if char == "甲":
            return LookupItem(entry=None, error=None, source_png=source_png,
                              source="local", row=LOCAL_ROW, confirmed_char=char)
        entry = RareCharEntry(char, [Reading("x", [], ["义"])], updated_at="t")
        return LookupItem(entry=entry, error=None, source_png=source_png,
                          source="model-unverified", confirmed_char=char)

    def lookup_multi(self, png, strokes=None, canvas_size=None):
        self.multi_calls += 1
        self.multi_strokes = strokes
        self.multi_canvas_size = canvas_size
        return [LookupItem(RareCharEntry("甲", [Reading("x", [], ["义"])], updated_at="t"), None, png)]

    def lookup_segments(self, segments):
        return [LookupItem(RareCharEntry("甲", [Reading("x", [], ["义"])], updated_at="t"), None, b"a")]

    def relookup_item(self, char, source_png=None):
        self.relookup_calls.append(char)
        self.relookup_pngs.append(source_png)
        entry = RareCharEntry(char, [Reading("x", [], ["义"])], updated_at="t")
        return LookupItem(
            entry=entry,
            error=None,
            source_png=source_png,
            source="model-unverified",
            confirmed_char=char,
        )


class FakeNotebook:
    def __init__(
        self,
        rows=None,
        *,
        fail_on_list=False,
        fail_on_save=False,
        fail_on_remove=False,
    ):
        self.saved = None
        self.removed = []
        self.rows = [dict(row) for row in rows or []]
        self.fail_on_list = fail_on_list
        self.fail_on_save = fail_on_save
        self.fail_on_remove = fail_on_remove
        self.list_calls = 0

    def save_rows(self, rows):
        if self.fail_on_save:
            raise OSError("保存失败")
        self.saved = rows
        for row in rows:
            self.rows = [item for item in self.rows if item.get("字") != row.get("字")]
            self.rows.append(dict(row))

    def list_rows(self):
        self.list_calls += 1
        if self.fail_on_list:
            raise NotebookFormatError("生词本表头与固定列不一致")
        return [dict(row) for row in self.rows]

    def remove_char(self, char):
        if self.fail_on_remove:
            raise OSError("删除失败")
        self.removed.append(char)
        self.rows = [row for row in self.rows if row.get("字") != char]


def make_window(qtbot, lookup=None, notebook=None):
    window = MainWindow(FakeSettings(), lookup or FakeLookup(), notebook or FakeNotebook())
    qtbot.addWidget(window)
    window.show()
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
    qtbot.waitUntil(
        lambda: len(window.candidate_panel.candidate_buttons) == 2, timeout=2000
    )
    window.candidate_panel.candidate_buttons[0].click()
    qtbot.waitUntil(lambda: len(window.result_panel._items) == 1, timeout=2000)
    assert window.result_panel._items[0].entry.char == "龘"


def test_single_query_passes_strokes(qtbot):
    lookup = FakeLookup()
    window = make_window(qtbot, lookup)
    draw_stroke(qtbot, window.canvas)
    window.query_button.click()
    qtbot.waitUntil(lambda: lookup.recognize_strokes is not None, timeout=2000)
    assert lookup.recognize_strokes


def test_query_without_model_config_still_runs_local(qtbot):
    class UnconfiguredSettings(FakeSettings):
        def is_configured(self):
            return False

    lookup = FakeLookup()
    window = MainWindow(UnconfiguredSettings(), lookup, FakeNotebook())
    qtbot.addWidget(window)
    window.show()
    window._open_settings = lambda: None
    draw_stroke(qtbot, window.canvas)
    window.mode_single.setChecked(True)
    window.query_button.click()
    qtbot.waitUntil(
        lambda: len(window.candidate_panel.candidate_buttons) == 2, timeout=2000
    )
    assert lookup.recognize_calls >= 1


def test_single_local_candidates_do_not_auto_start_model(qtbot):
    lookup = FakeLookup()
    window = make_window(qtbot, lookup)
    draw_stroke(qtbot, window.canvas)
    window.query_button.click()
    qtbot.waitUntil(
        lambda: len(window.candidate_panel.candidate_buttons) == 2, timeout=2000
    )
    qtbot.waitUntil(lambda: window._worker is None, timeout=2000)
    assert lookup.model_retry_called is False
    status = window.statusBar().currentMessage()
    assert "等待模型补充" not in status
    assert "模型识别中" not in status


def test_model_retry_uses_existing_candidates(qtbot):
    lookup = FakeLookup()
    window = make_window(qtbot, lookup)
    window.candidate_panel.set_model_available(True)
    draw_stroke(qtbot, window.canvas)
    window.query_button.click()
    qtbot.waitUntil(
        lambda: len(window.candidate_panel.candidate_buttons) == 2, timeout=2000
    )
    qtbot.waitUntil(lambda: window._worker is None, timeout=2000)
    window.candidate_panel.model_button.click()
    qtbot.waitUntil(lambda: lookup.model_retry_called, timeout=2000)
    assert [c.char for c in lookup.model_retry_existing] == ["龘", "龖"]


def test_recognition_warning_shows_in_status(qtbot):
    class WarningLookup(FakeLookup):
        def recognize_local(self, strokes=None):
            return RecognitionResult(
                [Candidate("龘", 1.0, source="local")],
                warning="本地手写识别失败",
            )

    window = make_window(qtbot, WarningLookup())
    draw_stroke(qtbot, window.canvas)
    window.query_button.click()
    qtbot.waitUntil(
        lambda: "本地手写识别失败" in window.statusBar().currentMessage(),
        timeout=2000,
    )


def test_multi_does_not_open_single_candidate_panel(qtbot):
    lookup = FakeLookup()
    window = make_window(qtbot, lookup)
    draw_stroke(qtbot, window.canvas)
    window.mode_multi.setChecked(True)
    window.query_button.click()
    qtbot.waitUntil(lambda: lookup.multi_calls == 1, timeout=2000)
    assert lookup.recognize_strokes is None
    assert not window.candidate_panel.isVisible()


def test_multi_query_passes_strokes_and_canvas_size(qtbot):
    lookup = FakeLookup()
    window = make_window(qtbot, lookup)
    draw_stroke(qtbot, window.canvas)
    window.mode_multi.setChecked(True)
    window.query_button.click()
    qtbot.waitUntil(lambda: lookup.multi_calls == 1, timeout=2000)
    assert lookup.multi_strokes
    assert lookup.multi_canvas_size == (
        window.canvas.width(),
        window.canvas.height(),
    )


class LocalMultiFailLookup(FakeLookup):
    def __init__(self, result=None):
        super().__init__()
        self.result = result
        self.model_pngs = []

    def lookup_multi(self, png, strokes=None, canvas_size=None):
        self.multi_calls += 1
        self.multi_strokes = strokes
        self.multi_canvas_size = canvas_size
        raise LocalMultiRecognitionError()

    def lookup_multi_with_model(self, png):
        self.model_pngs.append(png)
        if self.result is not None:
            return self.result
        entry = RareCharEntry("甲", [Reading("x", [], ["义"])], updated_at="t")
        return [LookupItem(entry=entry, error=None, source_png=png, source="model-unverified")]


def _run_multi_failure(qtbot, lookup, settings=None):
    window = MainWindow(settings or FakeSettings(), lookup, FakeNotebook())
    qtbot.addWidget(window)
    window.show()
    draw_stroke(qtbot, window.canvas)
    window.mode_multi.setChecked(True)
    window.query_button.click()
    qtbot.waitUntil(
        lambda: "多字本地识别失败" in window.statusBar().currentMessage(),
        timeout=2000,
    )
    qtbot.waitUntil(lambda: window._worker is None, timeout=2000)
    return window


def test_multi_local_failure_enables_model_button_when_configured(qtbot):
    lookup = LocalMultiFailLookup()
    window = _run_multi_failure(qtbot, lookup)
    assert window.model_fallback_button.isEnabled()
    assert window._multi_failed_png == window._query_png
    assert window._query_png is not None
    assert "配置" not in window.model_fallback_button.toolTip()


def test_multi_local_failure_keeps_model_button_disabled_when_unconfigured(qtbot):
    class UnconfiguredSettings(FakeSettings):
        def is_configured(self):
            return False

    lookup = LocalMultiFailLookup()
    window = _run_multi_failure(qtbot, lookup, UnconfiguredSettings())
    assert not window.model_fallback_button.isEnabled()
    assert window._multi_failed_png == window._query_png
    assert "配置" in window.model_fallback_button.toolTip()


def test_multi_local_failure_clears_prior_result_cards(qtbot):
    lookup = LocalMultiFailLookup()
    window = make_window(qtbot, lookup)
    window._items = [make_item("甲")]
    window.result_panel.set_items(window._items)
    assert window.result_panel._cards

    draw_stroke(qtbot, window.canvas)
    window.mode_multi.setChecked(True)
    window.query_button.click()
    qtbot.waitUntil(
        lambda: "多字本地识别失败" in window.statusBar().currentMessage(),
        timeout=2000,
    )
    qtbot.waitUntil(lambda: window._worker is None, timeout=2000)

    assert window._items == []
    assert window.result_panel._items == []
    assert window.result_panel._cards == []


def test_multi_model_button_is_disabled_until_failure(qtbot):
    lookup = FakeLookup()
    window = make_window(qtbot, lookup)
    assert not window.model_fallback_button.isEnabled()
    draw_stroke(qtbot, window.canvas)
    window.mode_multi.setChecked(True)
    window.query_button.click()
    qtbot.waitUntil(lambda: lookup.multi_calls == 1, timeout=2000)
    qtbot.waitUntil(lambda: window._worker is None, timeout=2000)
    assert not window.model_fallback_button.isEnabled()


def test_multi_model_button_calls_lookup_multi_with_model(qtbot):
    lookup = LocalMultiFailLookup()
    window = _run_multi_failure(qtbot, lookup)
    assert lookup.model_pngs == []

    window.model_fallback_button.click()

    qtbot.waitUntil(lambda: len(window.result_panel._items) == 1, timeout=2000)
    qtbot.waitUntil(lambda: window._worker is None, timeout=2000)
    assert lookup.model_pngs == [window._query_png]
    assert window._multi_failed_png is None
    assert not window.model_fallback_button.isEnabled()


def test_lookup_worker_multi_passes_strokes_and_canvas_size(qtbot):
    class FakeService:
        def __init__(self):
            self.args = None

        def lookup_multi(self, png, strokes=None, canvas_size=None):
            self.args = (png, strokes, canvas_size)
            return []

    service = FakeService()
    strokes = [[(1.0, 2.0, 0.5)]]
    worker = LookupWorker(
        service, b"png", "multi", strokes=strokes, canvas_size=(200, 100)
    )
    with qtbot.waitSignal(worker.finished, timeout=2000):
        worker.start()
    assert service.args == (b"png", strokes, (200, 100))


def test_model_retry_respects_config_gate(qtbot):
    class UnconfiguredSettings(FakeSettings):
        def is_configured(self):
            return False

    lookup = FakeLookup()
    window = MainWindow(UnconfiguredSettings(), lookup, FakeNotebook())
    qtbot.addWidget(window)
    window.candidate_panel.set_model_available(True)
    window._query_png = b"png"
    window._candidates = [Candidate("龘", 1.0, source="local")]
    window.candidate_panel.model_button.click()
    assert not lookup.model_retry_called
    assert "配置" in window.statusBar().currentMessage()


def test_model_request_without_query_png_shows_status(qtbot):
    window = make_window(qtbot)
    window._query_png = None

    window._on_model_requested()

    assert "书写" in window.statusBar().currentMessage()
    assert window._worker is None


def test_clear_cancels_active_recognition_worker(qtbot):
    window = make_window(qtbot)
    worker = RecognitionWorker(FakeLookup(), b"png")
    window._worker = worker
    window._query_png = b"png"
    window._query_mode = "multi"

    window._on_clear()

    assert worker._cancelled is True
    assert window._worker is None
    assert window._query_png is None
    assert window._query_mode == "single"
    assert not window.candidate_panel.isVisible()


def test_candidate_model_button_visible_but_disabled_when_unavailable(qtbot):
    panel = CandidatePanel()
    qtbot.addWidget(panel)
    panel.show()
    panel.set_candidates([Candidate("甲", 1.0, source="local")])
    panel.set_model_available(False)
    assert panel.model_button.isVisible()
    assert not panel.model_button.isEnabled()
    assert "配置" in panel.model_button.toolTip()


def test_candidate_model_button_respects_busy_and_available(qtbot):
    panel = CandidatePanel()
    qtbot.addWidget(panel)
    panel.show()
    panel.set_candidates([Candidate("甲", 1.0, source="local")])

    panel.set_model_available(True)
    panel.set_busy(False)
    assert panel.model_button.isEnabled()

    panel.set_busy(True)
    assert not panel.model_button.isEnabled()

    panel.set_busy(False)
    panel.set_model_available(False)
    assert not panel.model_button.isEnabled()

    panel.set_model_available(True)
    assert panel.model_button.isEnabled()
    assert "配置" not in panel.model_button.toolTip()


def test_failed_query_with_modal_warning_reenables_button(qtbot):
    class FailingLookup(FakeLookup):
        def recognize_local(self, strokes=None):
            raise UserFacingError("没有识别到字")

    window = make_window(qtbot, FailingLookup())
    draw_stroke(qtbot, window.canvas)
    window.mode_single.setChecked(True)

    def close_modal():
        modal = QApplication.activeModalWidget()
        if modal is not None:
            modal.close()
        else:
            QTimer.singleShot(20, close_modal)

    QTimer.singleShot(20, close_modal)
    window.query_button.click()
    qtbot.waitUntil(lambda: window.query_button.isEnabled(), timeout=3000)
    assert window._worker is None


def test_failed_worker_reenables_button_even_without_finished_signal(qtbot):
    window = make_window(qtbot)
    worker = LookupWorker(job=lambda: [])
    window._worker = worker
    window.query_button.setEnabled(False)
    window._on_worker_failed(
        worker, lambda error: None, UserFacingError("没有识别到字")
    )
    assert window._worker is None
    assert window.query_button.isEnabled()


def test_stale_worker_failure_does_not_clear_current_worker(qtbot):
    window = make_window(qtbot)
    old = LookupWorker(job=lambda: [])
    new = LookupWorker(job=lambda: [])
    window._worker = new
    window.query_button.setEnabled(False)
    window._on_worker_failed(old, lambda error: None, UserFacingError("stale"))
    assert window._worker is new
    assert not window.query_button.isEnabled()


def test_stale_worker_items_do_not_replace_results(qtbot):
    window = make_window(qtbot)
    old = LookupWorker(job=lambda: [])
    new = LookupWorker(job=lambda: [])
    window._worker = new
    called = []
    window._on_worker_items(old, [], lambda items: called.append(items))
    assert called == []


def test_worker_cancel_sets_flag(qtbot):
    worker = LookupWorker(FakeLookup(), b"png", "single")
    worker.cancel()
    assert worker._cancelled is True


class TooManyLookup(FakeLookup):
    def lookup_multi(self, png, strokes=None, canvas_size=None):
        raise TooManySegmentsError([b"a", b"b"])


def test_multi_confirm_then_lookup_segments(qtbot):
    window = make_window(qtbot, TooManyLookup())
    draw_stroke(qtbot, window.canvas)
    window.mode_multi.setChecked(True)
    window._confirm_excessive = lambda count: True
    window.query_button.click()
    qtbot.waitUntil(lambda: len(window.result_panel._items) == 1, timeout=2000)


def _candidates(window):
    return window.candidate_panel.candidate_buttons


def test_single_query_shows_candidates_without_lookup(qtbot):
    lookup = FakeLookup()
    window = make_window(qtbot, lookup)
    draw_stroke(qtbot, window.canvas)
    window.query_button.click()
    qtbot.waitUntil(lambda: len(_candidates(window)) == 2, timeout=2000)
    assert window.result_panel._items == []
    assert lookup.confirmed_chars == []


def test_selecting_candidate_triggers_confirmed_lookup(qtbot):
    lookup = FakeLookup()
    window = make_window(qtbot, lookup)
    draw_stroke(qtbot, window.canvas)
    window.query_button.click()
    qtbot.waitUntil(lambda: len(_candidates(window)) == 2, timeout=2000)
    _candidates(window)[0].click()
    qtbot.waitUntil(
        lambda: lookup.confirmed_chars == ["龘"]
        and len(window.result_panel._items) == 1,
        timeout=2000,
    )
    assert window.result_panel._items[0].confirmed_char == "龘"


def test_local_result_shows_source(qtbot):
    window = make_window(qtbot)
    draw_stroke(qtbot, window.canvas)
    window.query_button.click()
    qtbot.waitUntil(lambda: len(_candidates(window)) == 2, timeout=2000)
    window.candidate_panel.manual_input.setText("甲")
    window.candidate_panel.manual_button.click()
    qtbot.waitUntil(lambda: len(window.result_panel._items) == 1, timeout=2000)
    assert window.result_panel._cards[0].source_label is not None
    assert "本地生词本" in window.result_panel._cards[0].source_label.text()


def test_stage2_error_retry_uses_confirmed_char(qtbot):
    class FailingConfirm(FakeLookup):
        def __init__(self):
            super().__init__()
            self.fail_next = True

        def lookup_confirmed(self, char, source_png=None):
            if self.fail_next:
                self.fail_next = False
                self.confirmed_chars.append(char)
                return LookupItem(entry=None, error=UserFacingError("释义失败"),
                                  source_png=source_png, source="model",
                                  confirmed_char=char)
            return super().lookup_confirmed(char, source_png)

    lookup = FailingConfirm()
    window = make_window(qtbot, lookup)
    draw_stroke(qtbot, window.canvas)
    window.query_button.click()
    qtbot.waitUntil(lambda: len(_candidates(window)) == 2, timeout=2000)
    _candidates(window)[0].click()
    qtbot.waitUntil(lambda: len(window.result_panel._items) == 1, timeout=2000)
    window.result_panel.request_retry(0)
    qtbot.waitUntil(lambda: lookup.confirmed_chars == ["龘", "龘"], timeout=2000)
    assert lookup.lookup_calls == 0


def test_stage2_error_item_shows_failure_status(qtbot):
    class FailingConfirm(FakeLookup):
        def lookup_confirmed(self, char, source_png=None):
            self.confirmed_chars.append(char)
            return LookupItem(entry=None, error=UserFacingError("连接超时"),
                              source_png=source_png, source="model",
                              confirmed_char=char)

    window = make_window(qtbot, FailingConfirm())
    draw_stroke(qtbot, window.canvas)
    window.query_button.click()
    qtbot.waitUntil(lambda: len(_candidates(window)) == 2, timeout=2000)
    _candidates(window)[0].click()
    qtbot.waitUntil(lambda: len(window.result_panel._items) == 1, timeout=2000)
    status = window.statusBar().currentMessage()
    assert "完成 1 个字" not in status
    assert "失败" in status


def test_mixed_batch_status_reports_failures(qtbot):
    window = make_window(qtbot)
    failed = LookupItem(entry=None, error=UserFacingError("超时"), source_png=b"png")
    window._on_items([make_item(), failed])
    status = window.statusBar().currentMessage()
    assert "失败" in status
    assert "完成 1 个字" in status


def test_batch_status_prefers_failure_over_warning(qtbot):
    window = make_window(qtbot)
    failed = LookupItem(
        entry=None,
        error=UserFacingError("超时"),
        source_png=b"png",
        warning="权威字库不可用",
    )
    window._on_items([failed])
    status = window.statusBar().currentMessage()
    assert "失败" in status
    assert "权威字库不可用" not in status


def test_relookup_uses_relookup_item_source(qtbot):
    lookup = FakeLookup()
    window = make_window(qtbot, lookup)
    draw_stroke(qtbot, window.canvas)
    window.query_button.click()
    qtbot.waitUntil(lambda: len(_candidates(window)) == 2, timeout=2000)
    window.candidate_panel.manual_input.setText("甲")
    window.candidate_panel.manual_button.click()
    qtbot.waitUntil(lambda: len(window.result_panel._items) == 1, timeout=2000)
    window.result_panel.set_edited_char(0, "乙")
    window.result_panel.request_relookup(0)
    qtbot.waitUntil(
        lambda: lookup.relookup_calls == ["乙"]
        and window.result_panel._items
        and window.result_panel._items[0].source == "model-unverified",
        timeout=2000,
    )
    assert window.result_panel._items[0].source == "model-unverified"


def test_multi_still_uses_one_shot_lookup(qtbot):
    lookup = FakeLookup()
    window = make_window(qtbot, lookup)
    draw_stroke(qtbot, window.canvas)
    window.mode_multi.setChecked(True)
    window.query_button.click()
    qtbot.waitUntil(lambda: lookup.multi_calls == 1, timeout=2000)
    assert lookup.recognize_calls == 0
    assert window.candidate_panel.candidate_buttons == []


def test_relookup_updates_item(qtbot):
    window = make_window(qtbot)
    draw_stroke(qtbot, window.canvas)
    window.mode_single.setChecked(True)
    window.query_button.click()
    qtbot.waitUntil(
        lambda: len(window.candidate_panel.candidate_buttons) == 2, timeout=2000
    )
    window.candidate_panel.manual_input.setText("甲")
    window.candidate_panel.manual_button.click()
    qtbot.waitUntil(lambda: len(window.result_panel._items) == 1, timeout=2000)
    window.result_panel.set_edited_char(0, "乙")
    window.result_panel.request_relookup(0)
    qtbot.waitUntil(
        lambda: window.result_panel._items[0].entry is not None
        and window.result_panel._items[0].entry.char == "乙",
        timeout=2000,
    )


def test_rebuild_lookup_uses_saved_settings(qtbot):
    window = make_window(qtbot)
    window._rebuild_lookup()
    assert window.lookup_service.client.config.model == "m"


def test_window_starts_without_model_configuration(qtbot):
    window = MainWindow(MutableSettings(), FakeLookup(), FakeNotebook())
    qtbot.addWidget(window)
    window.show()

    assert window.query_button.isEnabled()
    assert not window.candidate_panel.model_button.isEnabled()
    assert not window.model_fallback_button.isEnabled()
    assert "配置模型" not in window.statusBar().currentMessage()


def test_model_configuration_change_enables_single_model_button(qtbot):
    settings = MutableSettings()
    window = MainWindow(settings, FakeLookup(), FakeNotebook())
    qtbot.addWidget(window)
    assert not window.candidate_panel.model_button.isEnabled()

    settings.configured = True
    window._rebuild_lookup()

    assert window.candidate_panel.model_button.isEnabled()


def test_model_configuration_change_enables_multi_button_after_failure(qtbot):
    settings = MutableSettings()
    window = _run_multi_failure(qtbot, LocalMultiFailLookup(), settings)
    assert window._multi_failed_png is not None
    assert not window.model_fallback_button.isEnabled()

    settings.configured = True
    window._rebuild_lookup()

    assert window.model_fallback_button.isEnabled()

    no_failure = MainWindow(settings, FakeLookup(), FakeNotebook())
    qtbot.addWidget(no_failure)
    no_failure._rebuild_lookup()
    assert not no_failure.model_fallback_button.isEnabled()


def test_rebuild_lookup_retains_dictionary(qtbot):
    dictionary = object()
    window = MainWindow(
        FakeSettings(), FakeLookup(), FakeNotebook(), dictionary=dictionary
    )
    qtbot.addWidget(window)

    window._rebuild_lookup()

    assert window.dictionary is dictionary
    assert window.lookup_service.dictionary is dictionary


def test_window_inherits_dictionary_from_lookup_service(qtbot):
    lookup = FakeLookup()
    dictionary = object()
    lookup.dictionary = dictionary
    window = MainWindow(FakeSettings(), lookup, FakeNotebook())
    qtbot.addWidget(window)
    assert window.dictionary is dictionary


def test_explicit_dictionary_overrides_service_dictionary(qtbot):
    lookup = FakeLookup()
    lookup.dictionary = object()
    explicit = object()
    window = MainWindow(
        FakeSettings(), lookup, FakeNotebook(), dictionary=explicit
    )
    qtbot.addWidget(window)
    assert window.dictionary is explicit


class GatedRelookup(FakeLookup):
    def __init__(self):
        super().__init__()
        self.started = threading.Event()
        self.release = threading.Event()

    def relookup_item(self, char, source_png=None):
        self.started.set()
        self.release.wait(2.0)
        entry = RareCharEntry(char, [Reading("x", [], ["义"])], updated_at="t")
        return LookupItem(
            entry=entry,
            error=None,
            source_png=source_png,
            source="model-unverified",
            confirmed_char=char,
        )


class GatedRetry(FakeLookup):
    def __init__(self):
        super().__init__()
        self.started = threading.Event()
        self.release = threading.Event()

    def lookup_confirmed(self, char, source_png=None):
        self.started.set()
        self.release.wait(2.0)
        return LookupItem(
            entry=RareCharEntry(char, [Reading("x", [], ["义"])], updated_at="t"),
            error=None,
            source_png=source_png,
            confirmed_char=char,
        )


class FailingRelookup(FakeLookup):
    def relookup_item(self, char, source_png=None):
        raise UserFacingError("重查服务失败")


class FailingRetry(FakeLookup):
    def lookup_confirmed(self, char, source_png=None):
        raise UserFacingError("重试服务失败")


class FailingSegmentsLookup(FakeLookup):
    def lookup_multi(self, png, strokes=None, canvas_size=None):
        raise TooManySegmentsError([b"a", b"b"])

    def lookup_segments(self, segments):
        raise UserFacingError("分段查询失败")


def make_item(char="龘", source_png=b"png"):
    return LookupItem(
        entry=RareCharEntry(char, [Reading("x", [], ["义"])], updated_at="t"),
        error=None,
        source_png=source_png,
    )


def capture_warnings(monkeypatch):
    warnings = []
    monkeypatch.setattr(QMessageBox, "warning", lambda *args, **kwargs: warnings.append(args))
    return warnings


def test_worker_emits_failed_for_unexpected_exception(qtbot):
    def boom():
        raise ValueError("kaboom")

    worker = LookupWorker(job=boom)
    failures = []
    finished = []
    worker.failed.connect(failures.append)
    worker.finished.connect(lambda: finished.append(True))

    with qtbot.waitSignal(worker.finished, timeout=2000):
        worker.start()

    assert len(failures) == 1
    assert "kaboom" in failures[0].message
    assert finished == [True]


def test_worker_emits_failed_for_user_facing_job_error(qtbot):
    error = UserFacingError("boom")

    def fail():
        raise error

    worker = LookupWorker(job=fail)
    failures = []
    worker.failed.connect(failures.append)

    with qtbot.waitSignal(worker.finished, timeout=2000):
        worker.start()

    assert failures == [error]


def test_relookup_runs_in_worker_and_replaces_target(qtbot):
    lookup = GatedRelookup()
    window = make_window(qtbot, lookup)
    window._items = [make_item()]
    window.result_panel.set_items(window._items)
    window.result_panel.set_edited_char(0, "甲")

    window.result_panel.request_relookup(0)

    assert lookup.started.wait(1.0)
    assert window._worker is not None
    assert not window.query_button.isEnabled()

    lookup.release.set()
    qtbot.waitUntil(lambda: window.result_panel._items[0].entry.char == "甲", timeout=2000)
    qtbot.waitUntil(lambda: window._worker is None, timeout=2000)
    assert window.query_button.isEnabled()


def test_retry_without_confirmed_char_does_not_start_worker(qtbot):
    lookup = FakeLookup()
    window = make_window(qtbot, lookup)
    window._items = [
        LookupItem(entry=None, error=UserFacingError("失败"), source_png=b"png")
    ]
    window.result_panel.set_items(window._items)

    window.result_panel.request_retry(0)

    assert window._worker is None
    assert lookup.confirmed_chars == []
    assert "无法重试" in window.statusBar().currentMessage()


def test_retry_with_confirmed_char_uses_lookup_confirmed(qtbot):
    lookup = FakeLookup()
    window = make_window(qtbot, lookup)
    window._items = [
        LookupItem(
            entry=None,
            error=UserFacingError("失败"),
            source_png=b"png",
            confirmed_char="乙",
        )
    ]
    window.result_panel.set_items(window._items)

    window.result_panel.request_retry(0)

    qtbot.waitUntil(lambda: lookup.confirmed_chars == ["乙"], timeout=2000)
    qtbot.waitUntil(lambda: window._worker is None, timeout=2000)
    assert window._items[0].entry.char == "乙"


def test_retry_runs_in_worker_and_replaces_target(qtbot):
    lookup = GatedRetry()
    window = make_window(qtbot, lookup)
    window._items = [
        LookupItem(
            entry=None,
            error=UserFacingError("失败"),
            source_png=b"png",
            confirmed_char="甲",
        )
    ]
    window.result_panel.set_items(window._items)

    window.result_panel.request_retry(0)

    assert lookup.started.wait(1.0)
    assert window._worker is not None
    assert not window.query_button.isEnabled()

    lookup.release.set()
    qtbot.waitUntil(
        lambda: window.result_panel._items[0].entry is not None
        and window.result_panel._items[0].entry.char == "甲",
        timeout=2000,
    )
    qtbot.waitUntil(lambda: window._worker is None, timeout=2000)
    assert window.query_button.isEnabled()


def test_relookup_is_blocked_while_worker_is_active(qtbot):
    lookup = GatedRelookup()
    window = make_window(qtbot, lookup)
    window._items = [make_item()]
    window.result_panel.set_items(window._items)
    window._worker = LookupWorker(job=lambda: [])

    window.result_panel.set_edited_char(0, "甲")
    window.result_panel.request_relookup(0)

    assert not lookup.started.wait(0.2)
    assert window.statusBar().currentMessage() == "请等待当前查询完成"
    window._worker = None


def test_relookup_failure_surfaces_warning(qtbot, monkeypatch):
    warnings = capture_warnings(monkeypatch)
    window = make_window(qtbot, FailingRelookup())
    window._items = [make_item()]
    window.result_panel.set_items(window._items)
    window.result_panel.set_edited_char(0, "甲")

    window.result_panel.request_relookup(0)

    qtbot.waitUntil(lambda: bool(warnings), timeout=2000)
    assert warnings[0][1] == "重查失败"
    assert "重查服务失败" in warnings[0][2]
    qtbot.waitUntil(lambda: window._worker is None, timeout=2000)
    assert window.query_button.isEnabled()


class ErrorRelookup(FakeLookup):
    def relookup_item(self, char, source_png=None):
        self.relookup_calls.append(char)
        return LookupItem(
            entry=None,
            error=UserFacingError("重查接口失败"),
            source_png=source_png,
            source="model-unverified",
            confirmed_char=char,
        )


class WarningRelookup(FakeLookup):
    def relookup_item(self, char, source_png=None):
        self.relookup_calls.append(char)
        entry = RareCharEntry(char, [Reading("x", [], ["义"])], updated_at="t")
        return LookupItem(
            entry=entry,
            error=None,
            source_png=source_png,
            source="local-dictionary",
            confirmed_char=char,
            warning="权威字库字符为 甲，已保留 乙",
        )


class ErrorRetry(FakeLookup):
    def lookup_confirmed(self, char, source_png=None):
        return LookupItem(
            entry=None,
            error=UserFacingError("重试接口失败"),
            source_png=source_png,
            source="model-unverified",
            confirmed_char=char,
        )


def test_relookup_error_item_reports_failure_status(qtbot):
    lookup = ErrorRelookup()
    window = make_window(qtbot, lookup)
    window._items = [make_item()]
    window.result_panel.set_items(window._items)
    window.result_panel.set_edited_char(0, "乙")

    window.result_panel.request_relookup(0)

    qtbot.waitUntil(lambda: window._worker is None, timeout=2000)
    status = window.statusBar().currentMessage()
    assert "重查失败" in status
    assert "重查接口失败" in status
    assert not window._items[0].ok()
    assert lookup.relookup_calls == ["乙"]


def test_relookup_warning_item_is_surfaced(qtbot):
    lookup = WarningRelookup()
    window = make_window(qtbot, lookup)
    window._items = [make_item()]
    window.result_panel.set_items(window._items)
    window.result_panel.set_edited_char(0, "乙")

    window.result_panel.request_relookup(0)

    qtbot.waitUntil(lambda: window._worker is None, timeout=2000)
    assert window.statusBar().currentMessage() == "权威字库字符为 甲，已保留 乙"


def test_retry_error_item_reports_failure_status(qtbot):
    lookup = ErrorRetry()
    window = make_window(qtbot, lookup)
    window._items = [
        LookupItem(
            entry=None,
            error=UserFacingError("失败"),
            source_png=b"png",
            confirmed_char="甲",
        )
    ]
    window.result_panel.set_items(window._items)

    window.result_panel.request_retry(0)

    qtbot.waitUntil(lambda: window._worker is None, timeout=2000)
    status = window.statusBar().currentMessage()
    assert "重试失败" in status
    assert "重试接口失败" in status
    assert not window._items[0].ok()


def test_retry_failure_surfaces_warning(qtbot, monkeypatch):
    warnings = capture_warnings(monkeypatch)
    window = make_window(qtbot, FailingRetry())
    window._items = [
        LookupItem(
            entry=None,
            error=UserFacingError("失败"),
            source_png=b"png",
            confirmed_char="甲",
        )
    ]
    window.result_panel.set_items(window._items)

    window.result_panel.request_retry(0)

    qtbot.waitUntil(lambda: bool(warnings), timeout=2000)
    assert warnings[0][1] == "重试失败"
    assert "重试服务失败" in warnings[0][2]
    qtbot.waitUntil(lambda: window._worker is None, timeout=2000)
    assert window.query_button.isEnabled()


def test_segments_worker_failure_is_reported(qtbot, monkeypatch):
    warnings = capture_warnings(monkeypatch)
    window = make_window(qtbot, FailingSegmentsLookup())
    draw_stroke(qtbot, window.canvas)
    window.mode_multi.setChecked(True)
    window._confirm_excessive = lambda count: True

    window.query_button.click()

    qtbot.waitUntil(lambda: bool(warnings), timeout=2000)
    assert warnings[0][1] == "逐字查询失败"
    assert "分段查询失败" in warnings[0][2]
    qtbot.waitUntil(lambda: window._worker is None, timeout=2000)
    assert window.query_button.isEnabled()


def test_declined_excessive_prompt_shows_no_extra_warning(qtbot, monkeypatch):
    warnings = capture_warnings(monkeypatch)
    window = make_window(qtbot, TooManyLookup())
    draw_stroke(qtbot, window.canvas)
    window.mode_multi.setChecked(True)
    window._confirm_excessive = lambda count: False

    window.query_button.click()

    qtbot.waitUntil(lambda: window.query_button.isEnabled(), timeout=2000)
    assert window._worker is None
    assert warnings == []


def test_rebuild_updates_notebook_path(qtbot, tmp_path):
    old_repo = TSVRepository(tmp_path / "old.tsv")
    notebook = NotebookService(old_repo)
    window = MainWindow(PathSettings(str(tmp_path / "new.tsv")), FakeLookup(), notebook)
    qtbot.addWidget(window)

    window._rebuild_lookup()
    window._on_favorite(0, {"字": "甲"})

    assert (tmp_path / "new.tsv").exists()
    assert not (tmp_path / "old.tsv").exists()
    assert window.notebook_service.list_rows()[0]["字"] == "甲"


def test_notebook_refreshes_on_startup_and_tab_change(qtbot):
    notebook = FakeNotebook()
    window = MainWindow(FakeSettings(), FakeLookup(), notebook)
    qtbot.addWidget(window)

    assert notebook.list_calls == 1
    window.tabs.setCurrentWidget(window.notebook_view)
    assert notebook.list_calls == 2


class FactsRelookup(FakeLookup):
    def relookup_item(self, char, source_png=None):
        self.relookup_calls.append(char)
        return LookupItem(
            entry=RareCharEntry(
                char, [Reading("xù", meanings=["玉名"])], updated_at="t"
            ),
            error=None,
            source_png=source_png,
            source="local-dictionary",
            confirmed_char=char,
            authoritative=DictionaryEntry(char, ("xù",), ("jade",)),
        )


def test_facts_card_correction_relookup_saves_corrected_char(qtbot):
    notebook = FakeNotebook()
    lookup = FactsRelookup()
    window = make_window(qtbot, lookup, notebook)
    facts_item = LookupItem(
        entry=RareCharEntry("㺷", [Reading("xù", meanings=["玉名"])], updated_at="t"),
        error=None,
        source_png=b"png",
        source="local-dictionary",
        confirmed_char="㺷",
        authoritative=DictionaryEntry("㺷", ("xù",), ("jade",)),
    )
    window._items = [facts_item]
    window.result_panel.set_items(window._items)
    window.result_panel.set_edited_char(0, "甲")

    window.result_panel.request_relookup(0)

    qtbot.waitUntil(lambda: lookup.relookup_calls == ["甲"], timeout=2000)
    qtbot.waitUntil(lambda: window._worker is None, timeout=2000)
    assert window.result_panel._items[0].entry.char == "甲"
    assert window.result_panel._cards[0].fact_labels["字"].text() == "甲"

    window.result_panel._cards[0].favorite_button.click()
    assert notebook.saved[0]["字"] == "甲"


def test_relookup_preserves_other_card_edits(qtbot):
    window = make_window(qtbot)
    window._items = [make_item("甲"), make_item("乙")]
    window.result_panel.set_items(window._items)
    window.result_panel.set_edited_char(0, "丙")
    window.result_panel.set_edited_char(1, "保留")

    window._on_relookup(0, "丙")

    qtbot.waitUntil(lambda: window._items[0].entry.char == "丙", timeout=2000)
    assert window.result_panel._cards[1].fields["字"].text() == "保留"


def test_relookup_rejects_empty_char(qtbot, monkeypatch):
    warnings = capture_warnings(monkeypatch)
    window = make_window(qtbot)
    window._items = [make_item()]
    window.result_panel.set_items(window._items)

    window._on_relookup(0, "")

    assert warnings and "恰好是一个字" in warnings[0][2]
    assert window._worker is None


def test_relookup_rejects_multi_character_char(qtbot, monkeypatch):
    warnings = capture_warnings(monkeypatch)
    window = make_window(qtbot)
    window._items = [make_item()]
    window.result_panel.set_items(window._items)

    window._on_relookup(0, "甲乙")

    assert warnings and "恰好是一个字" in warnings[0][2]
    assert window._worker is None


def test_relookup_accepts_non_bmp_char(qtbot):
    window = make_window(qtbot)
    window._items = [make_item()]
    window.result_panel.set_items(window._items)

    window._on_relookup(0, "𠀀")

    qtbot.waitUntil(lambda: window._items[0].entry.char == "𠀀", timeout=2000)


def test_favorite_handler_rejects_empty_char(qtbot, monkeypatch):
    warnings = capture_warnings(monkeypatch)
    notebook = FakeNotebook()
    window = make_window(qtbot, notebook=notebook)

    window._on_favorite(0, {"字": ""})

    assert notebook.saved is None
    assert warnings and "恰好是一个字" in warnings[0][2]


def test_favorite_handler_rejects_multi_character_char(qtbot, monkeypatch):
    warnings = capture_warnings(monkeypatch)
    notebook = FakeNotebook()
    window = make_window(qtbot, notebook=notebook)

    window._on_favorite(0, {"字": "甲乙"})

    assert notebook.saved is None
    assert warnings and "恰好是一个字" in warnings[0][2]


def test_favorite_handler_accepts_non_bmp_char(qtbot):
    notebook = FakeNotebook()
    window = make_window(qtbot, notebook=notebook)
    window._on_items([make_item("𠀀")])

    window._on_favorite(0, {"字": "𠀀"})

    assert notebook.saved[0]["字"] == "𠀀"
    assert window.result_panel._cards[0].favorite_button.text() == "★"


def test_saved_char_shows_filled_star_and_unsaved_shows_hollow(qtbot):
    notebook = FakeNotebook(rows=[{"字": "甲", "拼音": "jiǎ", "现代义项": "义"}])
    window = make_window(qtbot, notebook=notebook)

    window._on_items([make_item("甲"), make_item("乙")])

    assert window.result_panel._cards[0].favorite_button.text() == "★"
    assert window.result_panel._cards[1].favorite_button.text() == "☆"


def test_clicking_hollow_star_saves_one_row_and_syncs_same_char_cards(qtbot):
    notebook = FakeNotebook()
    window = make_window(qtbot, notebook=notebook)
    window._on_items([make_item("甲"), make_item("甲")])
    before_refresh = notebook.list_calls

    window.result_panel._cards[0].favorite_button.click()

    assert notebook.saved is not None
    assert len(notebook.saved) == 1
    assert notebook.saved[0]["字"] == "甲"
    assert [card.favorite_button.text() for card in window.result_panel._cards] == [
        "★",
        "★",
    ]
    assert notebook.list_calls > before_refresh
    assert window.statusBar().currentMessage() == "已收藏「甲」"


def test_unfavorite_confirm_yes_removes_row_and_clears_star(qtbot, monkeypatch):
    notebook = FakeNotebook(rows=[{"字": "甲", "拼音": "jiǎ", "现代义项": "义"}])
    window = make_window(qtbot, notebook=notebook)
    window._on_items([make_item("甲")])
    monkeypatch.setattr(
        QMessageBox, "question", lambda *args, **kwargs: QMessageBox.StandardButton.Yes
    )

    window.result_panel._cards[0].favorite_button.click()

    assert notebook.removed == ["甲"]
    assert notebook.rows == []
    assert window.result_panel._cards[0].favorite_button.text() == "☆"
    assert window.statusBar().currentMessage() == "已取消收藏「甲」"


def test_unfavorite_confirm_no_keeps_row_and_star(qtbot, monkeypatch):
    notebook = FakeNotebook(rows=[{"字": "甲", "拼音": "jiǎ", "现代义项": "义"}])
    window = make_window(qtbot, notebook=notebook)
    window._on_items([make_item("甲")])
    monkeypatch.setattr(
        QMessageBox, "question", lambda *args, **kwargs: QMessageBox.StandardButton.No
    )

    window.result_panel._cards[0].favorite_button.click()

    assert notebook.removed == []
    assert notebook.rows == [{"字": "甲", "拼音": "jiǎ", "现代义项": "义"}]
    assert window.result_panel._cards[0].favorite_button.text() == "★"


def test_favorite_save_failure_keeps_hollow_star_and_shows_error(qtbot, monkeypatch):
    warnings = capture_warnings(monkeypatch)
    notebook = FakeNotebook(fail_on_save=True)
    window = make_window(qtbot, notebook=notebook)
    window._on_items([make_item("甲")])

    window.result_panel._cards[0].favorite_button.click()

    assert notebook.saved is None
    assert window.result_panel._cards[0].favorite_button.text() == "☆"
    assert warnings and warnings[0][1] == "收藏失败"
    assert "保存失败" in warnings[0][2]


def test_unfavorite_delete_failure_keeps_filled_star_and_shows_error(
    qtbot, monkeypatch
):
    warnings = capture_warnings(monkeypatch)
    notebook = FakeNotebook(
        rows=[{"字": "甲", "拼音": "jiǎ", "现代义项": "义"}], fail_on_remove=True
    )
    window = make_window(qtbot, notebook=notebook)
    window._on_items([make_item("甲")])
    monkeypatch.setattr(
        QMessageBox, "question", lambda *args, **kwargs: QMessageBox.StandardButton.Yes
    )

    window.result_panel._cards[0].favorite_button.click()

    assert notebook.removed == []
    assert window.result_panel._cards[0].favorite_button.text() == "★"
    assert warnings and warnings[0][1] == "取消收藏失败"
    assert "删除失败" in warnings[0][2]


def test_edited_local_char_updates_star_and_favorite_uses_normalized_char(qtbot):
    notebook = FakeNotebook()
    window = make_window(qtbot, notebook=notebook)
    local_item = LookupItem(
        entry=None, error=None, source_png=b"", source="local", row=dict(LOCAL_ROW)
    )
    window._on_items([local_item])
    card = window.result_panel._cards[0]

    card.fields["字"].setText(" 乙 ")
    assert card.favorite_button.text() == "☆"

    card.favorite_button.click()

    assert notebook.saved[0]["字"] == "乙"
    assert card.favorite_button.text() == "★"


def test_edited_local_char_to_saved_char_fills_star(qtbot):
    notebook = FakeNotebook(rows=[{"字": "乙", "拼音": "", "现代义项": ""}])
    window = make_window(qtbot, notebook=notebook)
    local_item = LookupItem(
        entry=None, error=None, source_png=b"", source="local", row=dict(LOCAL_ROW)
    )
    window._on_items([local_item])

    window.result_panel._cards[0].fields["字"].setText(" 乙 ")

    assert window.result_panel._cards[0].favorite_button.text() == "★"


def test_on_items_notebook_read_failure_shows_results_and_warning(qtbot):
    notebook = FakeNotebook(fail_on_list=True)
    window = make_window(qtbot, notebook=notebook)

    window._on_items([make_item("甲")])

    assert len(window.result_panel._cards) == 1
    assert window.result_panel._cards[0].favorite_button.text() == "☆"
    status = window.statusBar().currentMessage()
    assert "完成 1 个字" in status
    assert "读取生词本失败" in status


def test_replace_item_preserves_favorite_state_without_saving(qtbot):
    notebook = FakeNotebook(rows=[{"字": "甲", "拼音": "jiǎ", "现代义项": "义"}])
    window = make_window(qtbot, notebook=notebook)
    window._on_items([make_item("甲")])
    assert window.result_panel._cards[0].favorite_button.text() == "★"

    window._on_item_replaced(0, [make_item("甲")], "已重查")

    assert window.result_panel._cards[0].favorite_button.text() == "★"
    assert notebook.saved is None


class FakeRecognition(SinglePlanFake):
    manual_model_timeout = 60.0

    def recognize_local(self, strokes=None):
        return RecognitionResult([Candidate("龘", 0.9)])

    def recognize_with_model(
        self, png, existing_candidates, *, timeout=None, warning=None
    ):
        return RecognitionResult(existing_candidates)


def test_recognition_worker_single_plan_requires_one_group(qtbot):
    class Service:
        manual_model_timeout = 60.0

        def build_recognition_plan(self, mode, png, strokes, canvas_size):
            groups = (
                RecognitionGroup(([(1.0, 1.0, 0.5)],), b"png-1"),
                RecognitionGroup(([(2.0, 2.0, 0.5)],), b"png-2"),
            )
            return RecognitionPlan(mode, groups, auto_select=False)

        def recognize_plan(self, plan):
            return [
                GroupCandidates(group, (Candidate("甲", 1.0, source="local"),))
                for group in plan.groups
            ]

        def recognize_with_model(self, *args, **kwargs):
            raise AssertionError("multi-group single plan must not fall through")

    worker = RecognitionWorker(Service(), b"png", strokes=[[(1.0, 1.0, 0.5)]])
    failures = []
    worker.failed.connect(failures.append)
    with qtbot.waitSignal(worker.finished, timeout=2000):
        worker.start()
    assert failures


def test_recognition_worker_passes_strokes(qtbot):
    class FakeService(SinglePlanFake):
        manual_model_timeout = 60.0

        def __init__(self):
            self.calls = []

        def recognize_local(self, strokes=None):
            self.calls.append(("local", None, strokes))
            return RecognitionResult([Candidate("龘", 1.0, source="local")])

        def recognize_with_model(
            self, png, existing_candidates, *, timeout=None, warning=None
        ):
            self.calls.append(("model", png, existing_candidates))
            return RecognitionResult(existing_candidates)

    service = FakeService()
    worker = RecognitionWorker(service, b"png", strokes=[[(1.0, 1.0, 0.5)]])
    with qtbot.waitSignal(worker.finished, timeout=2000):
        worker.start()
    assert service.calls[0][2] == [[(1.0, 1.0, 0.5)]]


def test_recognition_worker_uses_existing_candidates_for_model_retry(qtbot):
    class FakeService:
        manual_model_timeout = 60.0

        def __init__(self):
            self.calls = []

        def recognize_with_model(
            self, png, existing_candidates, *, timeout=None, warning=None
        ):
            self.calls.append((png, existing_candidates))
            return RecognitionResult(existing_candidates)

    service = FakeService()
    existing = [Candidate("甲", 1.0, source="local")]
    worker = RecognitionWorker(service, b"png", existing_candidates=existing)
    with qtbot.waitSignal(worker.finished, timeout=2000):
        worker.start()
    assert service.calls == [(b"png", existing)]


def test_recognition_worker_emits_local_candidates(qtbot):
    results = []
    worker = RecognitionWorker(FakeRecognition(), b"png")
    worker.localCandidatesReady.connect(results.append)
    with qtbot.waitSignal(worker.finished, timeout=2000):
        worker.start()
    assert [c.char for c in results[0].candidates] == ["龘"]


def test_recognition_worker_reports_failure(qtbot):
    class Broken(SinglePlanFake):
        manual_model_timeout = 60.0

        def recognize_local(self, strokes=None):
            raise UserFacingError("识别失败")

    failures = []
    worker = RecognitionWorker(Broken(), b"png")
    worker.failed.connect(failures.append)
    with qtbot.waitSignal(worker.finished, timeout=2000):
        worker.start()
    assert failures[0].message == "识别失败"


def test_recognition_worker_local_multiple_never_starts_model(qtbot):
    class Service(SinglePlanFake):
        manual_model_timeout = 60.0

        def __init__(self):
            self.model_calls = 0

        def recognize_local(self, strokes=None):
            return RecognitionResult([
                Candidate("甲", 1.0, source="local"),
                Candidate("乙", 0.6, source="local"),
            ])

        def recognize_with_model(self, *args, **kwargs):
            self.model_calls += 1
            return RecognitionResult([])

    service = Service()
    worker = RecognitionWorker(service, b"png", strokes=[[(1.0, 1.0, 0.5)]])
    local = []
    model = []
    finals = []
    worker.localCandidatesReady.connect(local.append)
    worker.modelStarted.connect(lambda: model.append(True))
    worker.candidatesReady.connect(finals.append)
    with qtbot.waitSignal(worker.finished, timeout=2000):
        worker.start()
    assert [c.char for c in local[0].candidates] == ["甲", "乙"]
    assert model == []
    assert finals == []
    assert service.model_calls == 0


def test_recognition_worker_local_empty_never_starts_model(qtbot):
    class Service(SinglePlanFake):
        manual_model_timeout = 60.0

        def __init__(self):
            self.model_calls = 0

        def recognize_local(self, strokes=None):
            return RecognitionResult([])

        def recognize_with_model(self, *args, **kwargs):
            self.model_calls += 1
            return RecognitionResult([])

    service = Service()
    worker = RecognitionWorker(service, b"png", strokes=[[(1.0, 1.0, 0.5)]])
    local = []
    model = []
    worker.localCandidatesReady.connect(local.append)
    worker.modelStarted.connect(lambda: model.append(True))
    with qtbot.waitSignal(worker.finished, timeout=2000):
        worker.start()
    assert local[0].candidates == []
    assert model == []
    assert service.model_calls == 0


def test_recognition_worker_cancel_sets_flag(qtbot):
    worker = RecognitionWorker(FakeRecognition(), b"png")
    worker.cancel()
    assert worker._cancelled is True


def test_recognition_worker_unique_local_skips_model(qtbot):
    class Service(SinglePlanFake):
        manual_model_timeout = 60.0

        def recognize_local(self, strokes):
            return RecognitionResult([Candidate("甲", 1.0, source="local")])

        def recognize_with_model(self, *args, **kwargs):
            raise AssertionError("unique local must not call model")

    worker = RecognitionWorker(Service(), b"png")
    model_started = []
    worker.modelStarted.connect(lambda: model_started.append(True))
    with qtbot.waitSignal(worker.finished, timeout=2000):
        worker.start()
    assert model_started == []


def test_recognition_worker_existing_candidates_uses_manual_timeout(qtbot):
    seen = []

    class Service:
        manual_model_timeout = 60.0

        def recognize_with_model(self, png, existing, *, timeout=None, warning=None):
            seen.append(timeout)
            return RecognitionResult(existing)

    existing = [Candidate("甲", 1.0, source="local")]
    worker = RecognitionWorker(Service(), b"png", existing_candidates=existing)
    with qtbot.waitSignal(worker.finished, timeout=2000):
        worker.start()
    assert seen == [60.0]


def test_candidate_selected_before_model_started_cancels_worker(qtbot):
    lookup = FakeLookup()
    window = make_window(qtbot, lookup)
    window._query_png = b"png"
    window._candidates = [Candidate("龘", 1.0, source="local")]
    worker = RecognitionWorker(lookup, b"png", strokes=[[(1.0, 1.0, 0.5)]])
    window._worker = worker
    assert window._model_pending is False

    window._on_candidate_selected("龘")

    assert worker._cancelled is True
    assert window._worker is not worker
    qtbot.waitUntil(lambda: lookup.confirmed_chars == ["龘"], timeout=2000)
    qtbot.waitUntil(lambda: window._worker is None, timeout=2000)
    assert window.result_panel._items
    assert window.result_panel._items[0].confirmed_char == "龘"


def test_manual_model_retry_status_shows_60_seconds(qtbot):
    lookup = FakeLookup()
    window = make_window(qtbot, lookup)
    existing = [Candidate("龘", 1.0, source="local")]
    worker = RecognitionWorker(lookup, b"png", existing_candidates=existing)
    window._worker = worker
    window._on_model_started(worker)
    assert "60 秒" in window.statusBar().currentMessage()
    assert window._model_pending is True


def test_cancel_model_supplement_during_manual_retry(qtbot):
    gate = threading.Event()

    class SlowLookup(FakeLookup):
        def recognize_with_model(self, png, existing, *, timeout=None, warning=None):
            gate.wait(5)
            return RecognitionResult(existing)

    lookup = SlowLookup()
    window = make_window(qtbot, lookup)
    window.candidate_panel.set_model_available(True)
    window._query_png = b"png"
    window._candidates = [Candidate("龘", 1.0, source="local")]
    window.candidate_panel.set_candidates(window._candidates)
    window.candidate_panel.setVisible(True)
    try:
        window.candidate_panel.model_button.click()
        qtbot.waitUntil(lambda: window._model_pending, timeout=2000)
        assert window.candidate_panel.model_button.text() == "取消模型补充"
        assert window.candidate_panel.model_button.isEnabled()
        window.candidate_panel.model_button.click()
        assert "已取消模型补充" in window.statusBar().currentMessage()
        assert window._worker is None
        assert window.query_button.isEnabled()
        assert window.candidate_panel.model_button.text() == "模型再找找"
    finally:
        gate.set()


def test_recognition_worker_hard_deadline_manual_retry(qtbot):
    release = threading.Event()

    class Service:
        manual_model_timeout = 0.05

        def recognize_with_model(self, png, existing, *, timeout=None, warning=None):
            release.wait(5)
            return RecognitionResult(existing)

    existing = [
        Candidate("甲", 1.0, source="local"),
        Candidate("乙", 0.6, source="local"),
    ]
    worker = RecognitionWorker(Service(), b"png", existing_candidates=existing)
    results = []
    worker.candidatesReady.connect(results.append)
    started = time.monotonic()
    try:
        with qtbot.waitSignal(worker.finished, timeout=2000):
            worker.start()
    finally:
        release.set()
    elapsed = time.monotonic() - started
    assert elapsed < 2.0
    assert len(results) == 1
    assert results[0].candidates == existing
    assert "超时" in (results[0].warning or "")


def make_multi_facts_item(char, pinyin, source_png, warning=None):
    entry = RareCharEntry(char, [Reading(pinyin, meanings=["玉名"])], updated_at="t")
    return LookupItem(
        entry=entry,
        error=None,
        source_png=source_png,
        source="local-dictionary",
        confirmed_char=char,
        warning=warning,
        authoritative=DictionaryEntry(char, (pinyin,), ("jade",), total_strokes=3),
    )


class MultiFactsLookup(FakeLookup):
    def __init__(self, *, warning=None):
        super().__init__()
        self.multi_warning = warning

    def lookup_multi(self, png, strokes=None, canvas_size=None):
        self.multi_calls += 1
        return [
            make_multi_facts_item("㺷", "xù", b"first", self.multi_warning),
            make_multi_facts_item("玊", "sù", b"second", self.multi_warning),
        ]


def test_multi_local_results_render_facts_and_source_cards(qtbot):
    window = make_window(qtbot, MultiFactsLookup())
    draw_stroke(qtbot, window.canvas)
    window.mode_multi.setChecked(True)
    window.query_button.click()
    qtbot.waitUntil(lambda: len(window.result_panel._cards) == 2, timeout=2000)
    for card, char in zip(window.result_panel._cards, ["㺷", "玊"], strict=True):
        assert card.fact_labels["字"].text() == char
        assert "jade" in card.fact_labels["字库释义"].text()
        assert card.explanation_fields == {}
        assert card.source_label is not None
        assert "本地字库" in card.source_label.text()


def test_multi_candidate_warning_visible_in_status_and_card(qtbot):
    window = make_window(qtbot, MultiFactsLookup(warning=MULTI_CANDIDATE_WARNING))
    draw_stroke(qtbot, window.canvas)
    window.mode_multi.setChecked(True)
    window.query_button.click()
    qtbot.waitUntil(lambda: len(window.result_panel._cards) == 2, timeout=2000)
    assert MULTI_CANDIDATE_WARNING in window.statusBar().currentMessage()
    for card in window.result_panel._cards:
        assert card.warning_label is not None
        assert MULTI_CANDIDATE_WARNING in card.warning_label.text()


def test_manual_model_results_render_model_unverified(qtbot):
    window = make_window(qtbot)
    items = [
        LookupItem(
            entry=RareCharEntry("甲", [Reading("x", [], ["义"])], updated_at="t"),
            error=None,
            source_png=b"first",
            source="model-unverified",
            warning=MODEL_RECOGNITION_WARNING,
        ),
        LookupItem(
            entry=RareCharEntry("乙", [Reading("y", [], ["义"])], updated_at="t"),
            error=None,
            source_png=b"second",
            source="model-unverified",
            warning=MODEL_RECOGNITION_WARNING,
        ),
    ]

    window._on_items(items)

    assert MODEL_RECOGNITION_WARNING in window.statusBar().currentMessage()
    assert len(window.result_panel._cards) == 2
    for card in window.result_panel._cards:
        assert card.source_label is not None
        assert "模型解释（未校验）" in card.source_label.text()
        assert "本地生词本" not in card.source_label.text()
        assert card.fact_labels == {}
        assert card.warning_label is not None
        assert MODEL_RECOGNITION_WARNING in card.warning_label.text()


def test_multi_relookup_uses_item_source_png_and_preserves_other_card(qtbot):
    lookup = FakeLookup()
    window = make_window(qtbot, lookup)
    window._items = [
        make_multi_facts_item("㺷", "xù", b"first"),
        make_multi_facts_item("玊", "sù", b"second"),
    ]
    window.result_panel.set_items(window._items)
    window.result_panel.set_edited_char(1, "玉")

    window.result_panel.request_relookup(1)

    qtbot.waitUntil(lambda: lookup.relookup_calls == ["玉"], timeout=2000)
    qtbot.waitUntil(lambda: window._worker is None, timeout=2000)
    assert lookup.relookup_pngs == [b"second"]
    assert window._items[0].authoritative.char == "㺷"
    assert window.result_panel._cards[0].fact_labels["字"].text() == "㺷"
    assert window.result_panel._cards[1].fields["字"].text() == "玉"
    assert window._items[1].confirmed_char == "玉"
