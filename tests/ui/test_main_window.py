import threading
import time

from PySide6.QtCore import QPoint, Qt, QTimer
from PySide6.QtWidgets import QApplication, QMessageBox

from mobian.core.dictionary import DictionaryEntry
from mobian.core.errors import UserFacingError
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
    RecognitionMode,
    RecognitionPlan,
)
from mobian.infra.tsv_repository import TSVRepository
from mobian.services.lookup_service import (
    MULTI_CANDIDATE_WARNING,
    MULTI_FALLBACK_WARNING,
    LookupItem,
    TooManySegmentsError,
)
from mobian.services.notebook_service import NotebookService
from mobian.services.settings_service import Settings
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

    auto_model_timeout = 15.0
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

    def lookup_single(self, png):
        self.calls += 1
        self.lookup_calls += 1
        return RareCharEntry("龘", [Reading("x", [], ["义"])], updated_at="t")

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
    def __init__(self):
        self.saved = None
        self.list_calls = 0

    def save_rows(self, rows):
        self.saved = rows

    def list_rows(self):
        self.list_calls += 1
        return []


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


def test_candidate_shows_source_in_panel(qtbot):
    gate = threading.Event()

    class GatedLookup(FakeLookup):
        def recognize_with_model(self, png, existing, *, timeout=None, warning=None):
            gate.wait(2)
            return super().recognize_with_model(
                png, existing, timeout=timeout, warning=warning
            )

    window = make_window(qtbot, GatedLookup())
    draw_stroke(qtbot, window.canvas)
    window.query_button.click()
    qtbot.waitUntil(
        lambda: len(window.candidate_panel.candidate_buttons) == 2, timeout=2000
    )
    assert "本地识别" in window.candidate_panel.candidate_buttons[0].text()
    assert "本地识别" in window.candidate_panel.candidate_buttons[1].text()
    gate.set()
    qtbot.waitUntil(lambda: window._worker is None, timeout=2000)
    assert "模型识别" in window.candidate_panel.candidate_buttons[0].text()
    assert "模型识别" in window.candidate_panel.candidate_buttons[1].text()


def test_model_retry_uses_existing_candidates(qtbot):
    lookup = FakeLookup()
    window = make_window(qtbot, lookup)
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


def test_lookup_worker_single_path_unchanged(qtbot):
    class FakeService:
        def __init__(self):
            self.lookup_args = None

        def lookup_single(self, png):
            self.lookup_args = png
            return RareCharEntry("甲", [Reading("x", [], ["义"])], updated_at="t")

        def lookup_multi(self, *args, **kwargs):
            raise AssertionError("single mode must not call lookup_multi")

    service = FakeService()
    worker = LookupWorker(
        service, b"png", "single", strokes=[[(1.0, 2.0, 0.5)]], canvas_size=(200, 100)
    )
    with qtbot.waitSignal(worker.finished, timeout=2000):
        worker.start()
    assert service.lookup_args == b"png"


def test_model_retry_respects_config_gate(qtbot):
    class UnconfiguredSettings(FakeSettings):
        def is_configured(self):
            return False

    lookup = FakeLookup()
    window = MainWindow(UnconfiguredSettings(), lookup, FakeNotebook())
    qtbot.addWidget(window)
    window._query_png = b"png"
    window._candidates = [Candidate("龘", 1.0, source="local")]
    window.candidate_panel.model_button.click()
    assert not lookup.model_retry_called
    assert "配置" in window.statusBar().currentMessage()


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

    def lookup_single(self, png):
        self.started.set()
        self.release.wait(2.0)
        return RareCharEntry("甲", [Reading("x", [], ["义"])], updated_at="t")


class FailingRelookup(FakeLookup):
    def relookup_item(self, char, source_png=None):
        raise UserFacingError("重查服务失败")


class FailingRetry(FakeLookup):
    def lookup_single(self, png):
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


def test_retry_runs_in_worker_and_replaces_target(qtbot):
    lookup = GatedRetry()
    window = make_window(qtbot, lookup)
    window._items = [LookupItem(entry=None, error=UserFacingError("失败"), source_png=b"png")]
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
            source="authoritative+model",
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
    window._items = [LookupItem(entry=None, error=UserFacingError("失败"), source_png=b"png")]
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
    window._on_save([{"字": "甲"}])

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
            source="authoritative+model",
            confirmed_char=char,
            authoritative=DictionaryEntry(char, ("xù",), ("jade",)),
            explanation=RareCharEntry(char, [Reading("xù", meanings=["玉名"])]),
        )


def test_facts_card_correction_relookup_saves_corrected_char(qtbot):
    notebook = FakeNotebook()
    lookup = FactsRelookup()
    window = make_window(qtbot, lookup, notebook)
    facts_item = LookupItem(
        entry=RareCharEntry("㺷", [Reading("xù", meanings=["玉名"])], updated_at="t"),
        error=None,
        source_png=b"png",
        source="authoritative+model",
        confirmed_char="㺷",
        authoritative=DictionaryEntry("㺷", ("xù",), ("jade",)),
        explanation=RareCharEntry("㺷", [Reading("xù", meanings=["玉名"])]),
    )
    window._items = [facts_item]
    window.result_panel.set_items(window._items)
    window.result_panel.set_edited_char(0, "甲")

    window.result_panel.request_relookup(0)

    qtbot.waitUntil(lambda: lookup.relookup_calls == ["甲"], timeout=2000)
    qtbot.waitUntil(lambda: window._worker is None, timeout=2000)
    assert window.result_panel._items[0].entry.char == "甲"
    assert window.result_panel._cards[0].fact_labels["字"].text() == "甲"

    window._on_save(window.result_panel.edited_rows())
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


def test_save_rejects_empty_char(qtbot, monkeypatch):
    warnings = capture_warnings(monkeypatch)
    notebook = FakeNotebook()
    window = make_window(qtbot, notebook=notebook)

    window._on_save([{"字": ""}])

    assert notebook.saved is None
    assert warnings and "恰好是一个字" in warnings[0][2]


def test_save_rejects_multi_character_char(qtbot, monkeypatch):
    warnings = capture_warnings(monkeypatch)
    notebook = FakeNotebook()
    window = make_window(qtbot, notebook=notebook)

    window._on_save([{"字": "甲乙"}])

    assert notebook.saved is None
    assert warnings and "恰好是一个字" in warnings[0][2]


def test_save_accepts_non_bmp_char(qtbot):
    notebook = FakeNotebook()
    window = make_window(qtbot, notebook=notebook)

    window._on_save([{"字": "𠀀"}])

    assert notebook.saved[0]["字"] == "𠀀"


class FakeRecognition(SinglePlanFake):
    auto_model_timeout = 15.0
    manual_model_timeout = 60.0

    def recognize_local(self, strokes=None):
        return RecognitionResult([Candidate("龘", 0.9)])

    def recognize_with_model(
        self, png, existing_candidates, *, timeout=None, warning=None
    ):
        return RecognitionResult(existing_candidates)


def test_recognition_worker_uses_single_plan(qtbot):
    gate = threading.Event()

    class Service:
        auto_model_timeout = 15.0
        manual_model_timeout = 60.0

        def __init__(self):
            self.plan_args = None
            self.recognize_plan_calls = 0

        def build_recognition_plan(self, mode, png, strokes, canvas_size):
            self.plan_args = (mode, png, strokes, canvas_size)
            group = RecognitionGroup(tuple(strokes), png)
            return RecognitionPlan(mode, (group,), auto_select=False)

        def recognize_plan(self, plan):
            self.recognize_plan_calls += 1
            return [
                GroupCandidates(
                    plan.groups[0],
                    (
                        Candidate("甲", 1.0, source="local"),
                        Candidate("乙", 0.6, source="local"),
                    ),
                )
            ]

        def recognize_with_model(self, png, existing, *, timeout=None, warning=None):
            gate.wait(2)
            return RecognitionResult(existing)

    service = Service()
    strokes = [[(1.0, 1.0, 0.5)]]
    worker = RecognitionWorker(service, b"png", strokes=strokes)
    order = []
    worker.localCandidatesReady.connect(lambda r: order.append("local"))
    worker.modelStarted.connect(lambda: order.append("model"))
    worker.candidatesReady.connect(lambda r: order.append("final"))
    worker.start()
    qtbot.waitUntil(lambda: "model" in order, timeout=2000)
    assert order[:2] == ["local", "model"]
    assert service.plan_args == (RecognitionMode.SINGLE, b"png", strokes, None)
    assert service.recognize_plan_calls == 1
    gate.set()
    qtbot.waitUntil(lambda: "final" in order, timeout=2000)


def test_recognition_worker_plan_unique_candidate_skips_model(qtbot):
    class Service:
        auto_model_timeout = 15.0
        manual_model_timeout = 60.0

        def build_recognition_plan(self, mode, png, strokes, canvas_size):
            group = RecognitionGroup(tuple(strokes), png)
            return RecognitionPlan(mode, (group,), auto_select=False)

        def recognize_plan(self, plan):
            return [
                GroupCandidates(
                    plan.groups[0], (Candidate("甲", 1.0, source="local"),)
                )
            ]

        def recognize_with_model(self, *args, **kwargs):
            raise AssertionError("unique local must not call model")

    worker = RecognitionWorker(Service(), b"png", strokes=[[(1.0, 1.0, 0.5)]])
    model_started = []
    finals = []
    worker.modelStarted.connect(lambda: model_started.append(True))
    worker.candidatesReady.connect(finals.append)
    with qtbot.waitSignal(worker.finished, timeout=2000):
        worker.start()
    assert model_started == []
    assert [c.char for c in finals[0].candidates] == ["甲"]


def test_recognition_worker_plan_none_uses_model_only(qtbot):
    class Service:
        auto_model_timeout = 15.0
        manual_model_timeout = 60.0

        def __init__(self):
            self.model_called = False
            self.existing = None

        def build_recognition_plan(self, mode, png, strokes, canvas_size):
            return None

        def recognize_plan(self, plan):
            raise AssertionError("no plan to recognize")

        def recognize_with_model(self, png, existing, *, timeout=None, warning=None):
            self.model_called = True
            self.existing = existing
            return RecognitionResult([Candidate("龘", 1.0, source="model")])

    service = Service()
    worker = RecognitionWorker(service, b"png", strokes=[[(1.0, 1.0, 0.5)]])
    local_results = []
    final_results = []
    worker.localCandidatesReady.connect(local_results.append)
    worker.candidatesReady.connect(final_results.append)
    with qtbot.waitSignal(worker.finished, timeout=2000):
        worker.start()
    assert service.model_called is True
    assert service.existing == []
    assert local_results[0].candidates == []
    assert [c.char for c in final_results[0].candidates] == ["龘"]


def test_recognition_worker_single_plan_requires_one_group(qtbot):
    class Service:
        auto_model_timeout = 15.0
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
        auto_model_timeout = 15.0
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
        auto_model_timeout = 15.0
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


def test_recognition_worker_emits_candidates(qtbot):
    results = []
    worker = RecognitionWorker(FakeRecognition(), b"png")
    worker.candidatesReady.connect(results.append)
    with qtbot.waitSignal(worker.finished, timeout=2000):
        worker.start()
    assert [c.char for c in results[0].candidates] == ["龘"]


def test_recognition_worker_reports_failure(qtbot):
    class Broken(SinglePlanFake):
        auto_model_timeout = 15.0
        manual_model_timeout = 60.0

        def recognize_local(self, strokes=None):
            raise UserFacingError("识别失败")

    failures = []
    worker = RecognitionWorker(Broken(), b"png")
    worker.failed.connect(failures.append)
    with qtbot.waitSignal(worker.finished, timeout=2000):
        worker.start()
    assert failures[0].message == "识别失败"


def test_recognition_worker_cancel_sets_flag(qtbot):
    worker = RecognitionWorker(FakeRecognition(), b"png")
    worker.cancel()
    assert worker._cancelled is True


def test_recognition_worker_emits_local_before_model(qtbot):
    gate = threading.Event()

    class Service(SinglePlanFake):
        auto_model_timeout = 15.0
        manual_model_timeout = 60.0

        def recognize_local(self, strokes):
            return RecognitionResult([
                Candidate("甲", 1.0, source="local"),
                Candidate("乙", 0.6, source="local"),
            ])

        def recognize_with_model(self, png, existing, *, timeout=None, warning=None):
            gate.wait(2)
            return RecognitionResult(existing)

    worker = RecognitionWorker(Service(), b"png", strokes=[[(1.0, 1.0, 0.5)]])
    order = []
    worker.localCandidatesReady.connect(lambda r: order.append("local"))
    worker.modelStarted.connect(lambda: order.append("model"))
    worker.candidatesReady.connect(lambda r: order.append("final"))
    worker.start()
    qtbot.waitUntil(lambda: "model" in order, timeout=2000)
    assert order[:2] == ["local", "model"]
    gate.set()
    qtbot.waitUntil(lambda: "final" in order, timeout=2000)


def test_recognition_worker_unique_local_skips_model(qtbot):
    class Service(SinglePlanFake):
        auto_model_timeout = 15.0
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
        auto_model_timeout = 15.0
        manual_model_timeout = 60.0

        def recognize_with_model(self, png, existing, *, timeout=None, warning=None):
            seen.append(timeout)
            return RecognitionResult(existing)

    existing = [Candidate("甲", 1.0, source="local")]
    worker = RecognitionWorker(Service(), b"png", existing_candidates=existing)
    with qtbot.waitSignal(worker.finished, timeout=2000):
        worker.start()
    assert seen == [60.0]


def test_recognition_worker_cancel_after_local_skips_final(qtbot):
    gate = threading.Event()
    local_ready = threading.Event()

    class Service(SinglePlanFake):
        auto_model_timeout = 15.0
        manual_model_timeout = 60.0

        def recognize_local(self, strokes):
            return RecognitionResult([
                Candidate("甲", 1.0, source="local"),
                Candidate("乙", 0.6, source="local"),
            ])

        def recognize_with_model(self, png, existing, *, timeout=None, warning=None):
            gate.wait(2)
            return RecognitionResult(existing)

    worker = RecognitionWorker(Service(), b"png", strokes=[[(1.0, 1.0, 0.5)]])
    finals = []
    worker.candidatesReady.connect(finals.append)
    worker.localCandidatesReady.connect(lambda r: local_ready.set())
    finished = []
    worker.finished.connect(lambda: finished.append(True))
    worker.start()
    qtbot.waitUntil(local_ready.is_set, timeout=2000)
    worker.cancel()
    gate.set()
    qtbot.waitUntil(lambda: finished == [True], timeout=2000)
    assert finals == []


def test_local_candidates_visible_while_model_pending(qtbot):
    gate = threading.Event()

    class SlowLookup(FakeLookup):
        def recognize_with_model(self, png, existing, *, timeout=None, warning=None):
            self.model_retry_called = True
            gate.wait(2)
            return RecognitionResult(existing)

    lookup = SlowLookup()
    window = make_window(qtbot, lookup)
    draw_stroke(qtbot, window.canvas)
    window.query_button.click()
    qtbot.waitUntil(
        lambda: len(window.candidate_panel.candidate_buttons) == 2,
        timeout=2000,
    )
    assert "模型补充中" in window.statusBar().currentMessage()
    assert window.candidate_panel.candidate_buttons[0].isEnabled()
    gate.set()
    qtbot.waitUntil(lambda: window._worker is None, timeout=2000)


def test_local_empty_shows_model_pending_status(qtbot):
    gate = threading.Event()

    class EmptyLookup(FakeLookup):
        def recognize_local(self, strokes=None):
            return RecognitionResult([])

        def recognize_with_model(self, png, existing, *, timeout=None, warning=None):
            gate.wait(2)
            return RecognitionResult([])

    window = make_window(qtbot, EmptyLookup())
    draw_stroke(qtbot, window.canvas)
    window.query_button.click()
    qtbot.waitUntil(
        lambda: "模型识别中" in window.statusBar().currentMessage(),
        timeout=2000,
    )
    assert window.candidate_panel.isVisible()
    gate.set()
    qtbot.waitUntil(lambda: window._worker is None, timeout=2000)


def test_candidate_selected_during_pending_cancels_model(qtbot):
    gate = threading.Event()

    class SlowLookup(FakeLookup):
        def recognize_with_model(self, png, existing, *, timeout=None, warning=None):
            gate.wait(2)
            return RecognitionResult(existing)

    lookup = SlowLookup()
    window = make_window(qtbot, lookup)
    draw_stroke(qtbot, window.canvas)
    window.query_button.click()
    qtbot.waitUntil(
        lambda: len(window.candidate_panel.candidate_buttons) == 2,
        timeout=2000,
    )
    qtbot.waitUntil(lambda: window._model_pending, timeout=2000)
    worker = window._worker
    window.candidate_panel.candidate_buttons[0].click()
    qtbot.waitUntil(lambda: lookup.confirmed_chars == ["龘"], timeout=2000)
    gate.set()
    worker.wait(2.0)
    qtbot.waitUntil(lambda: window._worker is None, timeout=2000)
    assert lookup.confirmed_chars == ["龘"]
    assert window.result_panel._items
    assert window.result_panel._items[0].confirmed_char == "龘"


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


def test_cancel_model_supplement_restores_query(qtbot):
    gate = threading.Event()

    class SlowLookup(FakeLookup):
        def recognize_with_model(self, png, existing, *, timeout=None, warning=None):
            gate.wait(2)
            return RecognitionResult(existing)

    lookup = SlowLookup()
    window = make_window(qtbot, lookup)
    draw_stroke(qtbot, window.canvas)
    window.query_button.click()
    qtbot.waitUntil(lambda: window._model_pending, timeout=2000)
    worker = window._worker
    window.candidate_panel.model_button.click()
    assert "已取消模型补充" in window.statusBar().currentMessage()
    assert window.query_button.isEnabled()
    assert len(window.candidate_panel.candidate_buttons) == 2
    assert window.candidate_panel.model_button.text() == "模型再找找"
    gate.set()
    worker.wait(2.0)


def test_model_timeout_warning_keeps_local(qtbot):
    class TimeoutLookup(FakeLookup):
        def recognize_with_model(self, png, existing, *, timeout=None, warning=None):
            return RecognitionResult(list(existing), warning="模型补充超时")

    lookup = TimeoutLookup()
    window = make_window(qtbot, lookup)
    draw_stroke(qtbot, window.canvas)
    window.query_button.click()
    qtbot.waitUntil(
        lambda: "超时" in window.statusBar().currentMessage(), timeout=2000
    )
    assert len(window.candidate_panel.candidate_buttons) == 2
    assert all(
        "本地识别" in button.text()
        for button in window.candidate_panel.candidate_buttons
    )
    qtbot.waitUntil(lambda: window._worker is None, timeout=2000)
    assert window._model_pending is False
    assert window.candidate_panel.model_button.text() == "模型再找找"


def test_cancel_without_local_keeps_manual_input(qtbot):
    gate = threading.Event()

    class EmptyLookup(FakeLookup):
        def recognize_local(self, strokes=None):
            return RecognitionResult([])

        def recognize_with_model(self, png, existing, *, timeout=None, warning=None):
            gate.wait(2)
            return RecognitionResult([])

    lookup = EmptyLookup()
    window = make_window(qtbot, lookup)
    draw_stroke(qtbot, window.canvas)
    window.query_button.click()
    qtbot.waitUntil(lambda: window._model_pending, timeout=2000)
    worker = window._worker
    window.candidate_panel.model_button.click()
    assert "已取消模型补充" in window.statusBar().currentMessage()
    assert window.candidate_panel.isVisible()
    assert window.candidate_panel.manual_input.isEnabled()
    assert window.candidate_panel.manual_button.isEnabled()
    assert window.query_button.isEnabled()
    window.candidate_panel.manual_input.setText("甲")
    window.candidate_panel.manual_button.click()
    qtbot.waitUntil(lambda: lookup.confirmed_chars == ["甲"], timeout=2000)
    qtbot.waitUntil(lambda: window._worker is None, timeout=2000)
    gate.set()
    worker.wait(2.0)


def test_manual_model_retry_status_shows_60_seconds(qtbot):
    lookup = FakeLookup()
    window = make_window(qtbot, lookup)
    existing = [Candidate("龘", 1.0, source="local")]
    worker = RecognitionWorker(lookup, b"png", existing_candidates=existing)
    window._worker = worker
    window._on_model_started(worker)
    assert "60 秒" in window.statusBar().currentMessage()
    assert window._model_pending is True


def test_auto_model_supplement_status_shows_15_seconds(qtbot):
    lookup = FakeLookup()
    window = make_window(qtbot, lookup)
    worker = RecognitionWorker(lookup, b"png", strokes=[[(1.0, 1.0, 0.5)]])
    window._worker = worker
    window._on_model_started(worker)
    assert "15 秒" in window.statusBar().currentMessage()
    assert window._model_pending is True


def test_cancel_model_supplement_during_manual_retry(qtbot):
    gate = threading.Event()

    class SlowLookup(FakeLookup):
        def recognize_with_model(self, png, existing, *, timeout=None, warning=None):
            gate.wait(5)
            return RecognitionResult(existing)

    lookup = SlowLookup()
    window = make_window(qtbot, lookup)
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


def test_empty_local_then_timeout_allows_manual_retry(qtbot):
    class EmptyThenRetryLookup(FakeLookup):
        def __init__(self):
            super().__init__()
            self.model_calls = []

        def recognize_local(self, strokes=None):
            return RecognitionResult([])

        def recognize_with_model(self, png, existing, *, timeout=None, warning=None):
            self.model_calls.append(list(existing))
            if len(self.model_calls) == 1:
                return RecognitionResult([], warning="模型补充超时")
            return RecognitionResult([Candidate("龘", 1.0, source="model")])

    lookup = EmptyThenRetryLookup()
    window = make_window(qtbot, lookup)
    draw_stroke(qtbot, window.canvas)
    window.query_button.click()
    qtbot.waitUntil(
        lambda: window._worker is None
        and "超时" in window.statusBar().currentMessage(),
        timeout=2000,
    )
    assert window._candidates == []
    assert window.candidate_panel.model_button.isEnabled()

    window.candidate_panel.model_button.click()
    qtbot.waitUntil(lambda: len(lookup.model_calls) == 2, timeout=2000)
    qtbot.waitUntil(lambda: window._worker is None, timeout=2000)
    assert lookup.model_calls == [[], []]
    assert [c.char for c in window._candidates] == ["龘"]


def test_auto_model_hard_deadline_keeps_local(qtbot):
    release = threading.Event()

    class BlockingLookup(FakeLookup):
        auto_model_timeout = 0.05
        manual_model_timeout = 0.05

        def recognize_with_model(self, png, existing, *, timeout=None, warning=None):
            release.wait(5)
            return RecognitionResult(existing)

    window = make_window(qtbot, BlockingLookup())
    draw_stroke(qtbot, window.canvas)
    started = time.monotonic()
    try:
        window.query_button.click()
        qtbot.waitUntil(lambda: window._worker is None, timeout=2000)
    finally:
        release.set()
    elapsed = time.monotonic() - started
    assert elapsed < 2.0
    assert "超时" in window.statusBar().currentMessage()
    assert len(window.candidate_panel.candidate_buttons) == 2
    assert all(
        "本地识别" in button.text()
        for button in window.candidate_panel.candidate_buttons
    )
    assert window.query_button.isEnabled()


def test_recognition_worker_hard_deadline_finishes_without_model(qtbot):
    release = threading.Event()

    class Service(SinglePlanFake):
        auto_model_timeout = 0.05
        manual_model_timeout = 0.05

        def recognize_local(self, strokes):
            return RecognitionResult([
                Candidate("甲", 1.0, source="local"),
                Candidate("乙", 0.6, source="local"),
            ])

        def recognize_with_model(self, png, existing, *, timeout=None, warning=None):
            release.wait(5)
            return RecognitionResult(existing)

    worker = RecognitionWorker(Service(), b"png", strokes=[[(1.0, 1.0, 0.5)]])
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
    assert [c.char for c in results[0].candidates] == ["甲", "乙"]
    assert "超时" in (results[0].warning or "")


def test_recognition_worker_hard_deadline_manual_retry(qtbot):
    release = threading.Event()

    class Service:
        auto_model_timeout = 0.05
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
        source="authoritative+model",
        confirmed_char=char,
        warning=warning,
        authoritative=DictionaryEntry(char, (pinyin,), ("jade",), total_strokes=3),
        explanation=RareCharEntry(char, [Reading(pinyin, meanings=["玉名"])]),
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
        assert card.explanation_fields["现代义项"].toPlainText() == "玉名"
        assert card.source_label is not None
        assert "权威字库 + 模型解释" in card.source_label.text()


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


class MultiFallbackLookup(FakeLookup):
    def lookup_multi(self, png, strokes=None, canvas_size=None):
        self.multi_calls += 1
        return [
            LookupItem(
                entry=RareCharEntry("甲", [Reading("x", [], ["义"])], updated_at="t"),
                error=None,
                source_png=b"first",
                source="model-unverified",
                warning=MULTI_FALLBACK_WARNING,
            ),
            LookupItem(
                entry=RareCharEntry("乙", [Reading("y", [], ["义"])], updated_at="t"),
                error=None,
                source_png=b"second",
                source="model-unverified",
                warning=MULTI_FALLBACK_WARNING,
            ),
        ]


def test_multi_vlm_fallback_marks_model_unverified(qtbot):
    window = make_window(qtbot, MultiFallbackLookup())
    draw_stroke(qtbot, window.canvas)
    window.mode_multi.setChecked(True)
    window.query_button.click()
    qtbot.waitUntil(lambda: len(window.result_panel._cards) == 2, timeout=2000)
    assert MULTI_FALLBACK_WARNING in window.statusBar().currentMessage()
    for card in window.result_panel._cards:
        assert card.source_label is not None
        assert "模型解释（未校验）" in card.source_label.text()
        assert "本地生词本" not in card.source_label.text()
        assert card.fact_labels == {}
        assert card.warning_label is not None
        assert MULTI_FALLBACK_WARNING in card.warning_label.text()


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
