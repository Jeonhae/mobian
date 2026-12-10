import io
import threading

from PIL import Image
from PySide6.QtCore import QPoint, Qt
from PySide6.QtWidgets import (
    QApplication,
    QMessageBox,
    QPushButton,
    QSizePolicy,
)

from mobian.core.errors import (
    LocalDictionaryMiss,
    LocalMultiRecognitionError,
    UserFacingError,
)
from mobian.core.models import (
    TSV_HEADER,
    RareCharEntry,
    Reading,
    TextCandidate,
)
from mobian.infra.tsv_repository import NotebookFormatError, TSVRepository
from mobian.infra.windows_ink import LocalRecognitionError
from mobian.infra.word_dictionary import WordEntry
from mobian.services.lookup_service import (
    LookupItem,
    TextRecognitionResult,
)
from mobian.services.notebook_service import NotebookService
from mobian.services.settings_service import Settings
from mobian.ui.candidate_panel import (
    MAX_HEIGHT,
    CandidatePanelState,
)
from mobian.ui.main_window import (
    HANDWRITING_MISSING_WARNING,
    UNDO_STATUS_TEXT,
    MainWindow,
)
from mobian.ui.result_panel import GroupResultView, GroupStatus, WordStatus
from mobian.ui.worker import (
    GroupLookupWorker,
    TextRecognitionWorker,
    WordLookupWorker,
)


class FakeSettings:
    def load(self):
        return Settings("C:/nb.tsv")


class PathSettings(FakeSettings):
    def __init__(self, notebook_path):
        self.notebook_path = notebook_path

    def load(self):
        return Settings(self.notebook_path)

LOCAL_ROW = {column: "" for column in TSV_HEADER}
LOCAL_ROW.update({"字": "甲", "拼音": "jiǎ", "现代义项": "义"})


class FakeLookup:
    def __init__(self):
        self.confirmed_chars = []

    def lookup_confirmed(self, char, source_png=None):
        self.confirmed_chars.append(char)
        if char == "甲":
            return LookupItem(entry=None, error=None, source_png=source_png,
                              source="local", row=LOCAL_ROW, confirmed_char=char)
        entry = RareCharEntry(char, [Reading("x", [], ["义"])], updated_at="t")
        return LookupItem(entry=entry, error=None, source_png=source_png,
                          source="local-dictionary", confirmed_char=char)


class FakeTextService:
    def __init__(self, texts=("四川", "罒川")):
        self.texts = list(texts)
        self.text_calls = 0
        self.text_strokes = None
        self.lookup_chars = []

    def recognize_text(self, strokes):
        self.text_calls += 1
        self.text_strokes = strokes
        return TextRecognitionResult(
            tuple(TextCandidate(text, 1.0) for text in self.texts)
        )

    def lookup_confirmed(self, char, source_png=None):
        self.lookup_chars.append((char, source_png))
        entry = RareCharEntry(char, [Reading("x", [], ["义"])], updated_at="t")
        return LookupItem(
            entry=entry,
            error=None,
            source_png=source_png,
            source="local-dictionary",
            confirmed_char=char,
        )


class FailingTextService(FakeTextService):
    def recognize_text(self, strokes):
        raise LocalMultiRecognitionError()


class InkFailingTextService(FakeTextService):
    def recognize_text(self, strokes):
        raise LocalRecognitionError("Windows Ink 识别失败")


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


def make_window(
    qtbot,
    lookup=None,
    notebook=None,
    *,
    word_dictionary=None,
    local_recognizer=None,
    local_recognizer_factory=None,
    handwriting_missing=False,
    handwriting_unavailable=False,
    dictionary_warnings=(),
):
    window = MainWindow(
        FakeSettings(),
        lookup or FakeLookup(),
        notebook or FakeNotebook(),
        local_recognizer=local_recognizer,
        local_recognizer_factory=local_recognizer_factory,
        handwriting_missing=handwriting_missing,
        handwriting_unavailable=handwriting_unavailable,
        word_dictionary=word_dictionary,
        dictionary_warnings=dictionary_warnings,
    )
    qtbot.addWidget(window)
    window.show()
    return window


def show_group_states(window, states, *, favorites=None):
    if favorites is None:
        favorites, _ = window._load_favorite_chars()
    window._favorite_chars = set(favorites)
    window._group_generations = [0] * len(states)
    window.result_panel.set_group_states(states)
    window.result_panel.set_favorite_chars(window._favorite_chars)
    window._refresh_status()


def show_ready_items(window, items, *, favorites=None):
    show_group_states(
        window,
        [
            GroupResultView(index, GroupStatus.READY, item)
            for index, item in enumerate(items)
        ],
        favorites=favorites,
    )


class FakeWordDictionary:
    def __init__(self, entries=None):
        self.entries = dict(entries or {})
        self.calls = []

    def lookup(self, word):
        self.calls.append(word)
        return self.entries.get(word)


class GatedWordDictionary(FakeWordDictionary):
    def __init__(self, entries=None):
        super().__init__(entries)
        self.started = {}
        self.release = {}

    def lookup(self, word):
        self.calls.append(word)
        self.started.setdefault(word, threading.Event()).set()
        self.release.setdefault(word, threading.Event()).wait(2.0)
        return self.entries.get(word)


class FailingWordDictionary:
    def lookup(self, word):
        raise UserFacingError("词语库损坏")


def make_word_entry(word, pinyin="p", meaning="释义"):
    return WordEntry(
        word=word,
        pinyin=pinyin,
        definitions=(meaning,),
        source="汉语拼音辞典",
        source_version="2021",
        source_license="MIT",
    )


def draw_stroke(qtbot, canvas):
    canvas.resize(200, 200)
    qtbot.mousePress(canvas, Qt.LeftButton, pos=QPoint(10, 10))
    qtbot.mouseMove(canvas, pos=QPoint(30, 30))
    qtbot.mouseRelease(canvas, Qt.LeftButton, pos=QPoint(30, 30))


def wait_idle(qtbot, window, timeout=3000):
    qtbot.waitUntil(
        lambda: window._recognition_worker is None and not window._group_workers,
        timeout=timeout,
    )


def test_empty_canvas_shows_message_and_does_not_query(qtbot):
    lookup = FakeLookup()
    window = make_window(qtbot, lookup)
    window.query_button.click()
    assert window.statusBar().currentMessage() == "请先在画布上写字"
    assert window.candidate_panel.state is CandidatePanelState.IDLE
    assert window.candidate_panel.manual_input.isEnabled()


def test_no_mode_radios_and_text_worker_is_used(qtbot):
    service = FakeTextService()
    window = make_window(qtbot, service)
    assert not hasattr(window, "mode_single")
    assert not hasattr(window, "mode_multi")
    draw_stroke(qtbot, window.canvas)
    window.query_button.click()

    qtbot.waitUntil(
        lambda: window.candidate_panel.text_group is not None, timeout=2000
    )
    assert service.text_calls == 1


def test_candidate_panel_visible_idle_at_startup(qtbot):
    window = make_window(qtbot)

    panel = window.candidate_panel
    assert panel.isVisible()
    assert panel.state is CandidatePanelState.IDLE
    assert [slot.text() for slot in panel.candidate_slots] == ["空槽", "空槽", "空槽"]
    assert all(not slot.isEnabled() for slot in panel.candidate_slots)
    assert panel.manual_input is not None
    assert panel.manual_input.isEnabled()
    assert (
        window.statusBar().currentMessage()
        == "请手写或输入一个字或词进行查询"
    )


def test_undo_button_is_left_of_query_and_starts_disabled(qtbot):
    window = make_window(qtbot)
    QApplication.processEvents()

    assert window.undo_button.text() == "撤销"
    assert (
        window.undo_button.x()
        < window.query_button.x()
        < window.clear_button.x()
        < window.settings_button.x()
    )
    assert not window.undo_button.isEnabled()


def test_undo_removes_last_stroke_and_updates_button(qtbot):
    window = make_window(qtbot)
    draw_stroke(qtbot, window.canvas)
    assert window.undo_button.isEnabled()

    window.undo_button.click()

    assert window.canvas.is_empty()
    assert not window.undo_button.isEnabled()
    assert window.query_button.isEnabled()
    assert window.statusBar().currentMessage() == UNDO_STATUS_TEXT


def test_clear_disables_undo(qtbot):
    window = make_window(qtbot)
    draw_stroke(qtbot, window.canvas)
    assert window.undo_button.isEnabled()

    window.clear_button.click()

    assert not window.undo_button.isEnabled()


def test_undo_removes_strokes_one_at_a_time(qtbot):
    window = make_window(qtbot)
    draw_stroke(qtbot, window.canvas)
    draw_stroke(qtbot, window.canvas)
    assert len(window.canvas.strokes) == 2

    window.undo_button.click()
    assert len(window.canvas.strokes) == 1
    assert window.undo_button.isEnabled()

    window.undo_button.click()
    assert window.canvas.is_empty()
    assert not window.undo_button.isEnabled()


def test_canvas_has_minimum_height_and_expands(qtbot):
    window = make_window(qtbot)

    assert window.canvas.minimumHeight() == 400
    assert window.canvas.maximumHeight() > 400
    assert (
        window.canvas.sizePolicy().verticalPolicy()
        == QSizePolicy.Policy.Expanding
    )
    assert (
        window.canvas.sizePolicy().horizontalPolicy()
        == QSizePolicy.Policy.Expanding
    )
    assert window.canvas.height() >= 400


def test_window_uses_tall_default_with_minimum_height(qtbot):
    window = make_window(qtbot)

    assert window.minimumHeight() == 760
    assert window.width() == 900
    assert window.height() == 800


def test_canvas_grows_with_window_and_never_below_minimum(qtbot):
    window = make_window(qtbot)

    window.resize(900, 760)
    QApplication.processEvents()
    small = window.canvas.height()

    window.resize(900, 800)
    QApplication.processEvents()
    assert window.canvas.height() > small

    window.resize(900, 760)
    QApplication.processEvents()
    assert window.canvas.height() >= 400


def test_long_text_candidates_stay_within_max_height_and_keep_canvas_minimum(
    qtbot,
):
    window = make_window(qtbot)
    QApplication.processEvents()
    before = window.canvas.height()

    window.candidate_panel.set_text_candidates(
        [
            TextCandidate("一" * 40),
            TextCandidate("二" * 40),
            TextCandidate("三" * 40),
        ]
    )
    QApplication.processEvents()
    QApplication.processEvents()

    panel = window.candidate_panel
    assert panel.text_group is not None
    assert panel.height() <= MAX_HEIGHT
    assert window.canvas.height() == before
    assert window.canvas.height() >= 400

    window.resize(900, 760)
    QApplication.processEvents()
    assert window.canvas.height() >= 400
    assert panel.height() <= MAX_HEIGHT


def test_left_layout_has_no_trailing_stretch(qtbot):
    window = make_window(qtbot)
    left = window.canvas.parentWidget()
    assert left is not None
    left_layout = left.layout()
    assert left_layout is not None
    assert all(
        left_layout.itemAt(i).spacerItem() is None
        for i in range(left_layout.count())
    )


def test_query_after_shrink_uses_full_ink(qtbot):
    service = FakeTextService(texts=["四"])
    window = make_window(qtbot, service)
    canvas = window.canvas
    bottom = canvas.height() - 5

    canvas.begin_stroke(10, 10, 1.0)
    canvas.extend_stroke(30, bottom, 1.0)
    canvas.end_stroke()
    original_strokes = [list(stroke) for stroke in canvas.strokes]
    assert canvas.height() > bottom

    window.resize(900, 760)
    QApplication.processEvents()
    assert canvas.height() < bottom

    window.query_button.click()
    qtbot.waitUntil(
        lambda: window.candidate_panel.text_group is not None, timeout=2000
    )

    assert service.text_strokes == original_strokes
    assert window._query_png is not None
    image = Image.open(io.BytesIO(window._query_png))
    assert image.size == (20 * 2 + 2 * 24, (bottom - 10) * 2 + 2 * 24)
    assert canvas.height() >= 400
    wait_idle(qtbot, window)


def test_clear_cancels_active_recognition_and_group_workers(qtbot):
    window = make_window(qtbot)
    recognition = TextRecognitionWorker(FakeTextService(), [])
    group_worker = GroupLookupWorker(FakeLookup(), 0, "甲", b"png")
    window._recognition_worker = recognition
    window._group_workers = {0: group_worker}
    window._group_generations = [1]
    window._query_png = b"png"

    window._on_clear()

    assert recognition._cancelled is True
    assert group_worker._cancelled is True
    assert window._recognition_worker is None
    assert window._group_workers == {}
    assert window._query_png is None
    assert window.candidate_panel.isVisible()
    assert window.candidate_panel.state is CandidatePanelState.IDLE
    assert [slot.text() for slot in window.candidate_panel.candidate_slots] == [
        "空槽",
        "空槽",
        "空槽",
    ]
    assert window.candidate_panel.manual_input.isEnabled()
    assert window.statusBar().currentMessage() == "请手写或输入一个字或词进行查询"


def test_text_candidate_selection_replaces_result(qtbot):
    service = FakeTextService(texts=["甲", "乙"])
    window = make_window(qtbot, service)
    draw_stroke(qtbot, window.canvas)
    window.query_button.click()
    qtbot.waitUntil(
        lambda: window.result_panel.item_at(0) is not None
        and window.result_panel.item_at(0).confirmed_char == "甲",
        timeout=2000,
    )
    buttons = window.candidate_panel.text_group.candidate_buttons
    qtbot.waitUntil(lambda: len(buttons) == 2, timeout=2000)
    buttons[1].click()
    qtbot.waitUntil(
        lambda: window.result_panel.item_at(0) is not None
        and window.result_panel.item_at(0).confirmed_char == "乙",
        timeout=2000,
    )


class LocalRowTextService(FakeTextService):
    def lookup_confirmed(self, char, source_png=None):
        self.lookup_chars.append((char, source_png))
        return LookupItem(
            entry=None,
            error=None,
            source_png=source_png,
            source="local",
            row=dict(LOCAL_ROW),
            confirmed_char=char,
        )


def test_local_result_shows_source(qtbot):
    service = LocalRowTextService(texts=[])
    window = make_window(qtbot, service)
    draw_stroke(qtbot, window.canvas)
    window.query_button.click()
    qtbot.waitUntil(
        lambda: window.candidate_panel.text_group is not None, timeout=2000
    )
    window.candidate_panel.text_group.manual_input.setText("甲")
    window.candidate_panel.text_group.manual_button.click()
    qtbot.waitUntil(
        lambda: window.result_panel.item_at(0) is not None
        and window.result_panel.item_at(0).confirmed_char == "甲",
        timeout=2000,
    )
    assert window.result_panel._cards[0].source_label is not None
    assert "本地生词本" in window.result_panel._cards[0].source_label.text()


def test_stage2_error_retry_uses_confirmed_char(qtbot):
    class FailingConfirm(FakeTextService):
        def __init__(self):
            super().__init__(texts=["甲"])
            self.fail_next = True
            self.confirmed_chars = []

        def lookup_confirmed(self, char, source_png=None):
            self.confirmed_chars.append(char)
            if self.fail_next:
                self.fail_next = False
                return LookupItem(
                    entry=None,
                    error=UserFacingError("释义失败"),
                    source_png=source_png,
                    source="local-dictionary",
                    confirmed_char=char,
                )
            return super().lookup_confirmed(char, source_png)

    lookup = FailingConfirm()
    window = make_window(qtbot, lookup)
    draw_stroke(qtbot, window.canvas)
    window.query_button.click()
    qtbot.waitUntil(
        lambda: window.result_panel.item_at(0) is not None
        and not window.result_panel.item_at(0).ok(),
        timeout=2000,
    )
    window.result_panel.request_retry(0)
    qtbot.waitUntil(lambda: lookup.confirmed_chars == ["甲", "甲"], timeout=2000)
    qtbot.waitUntil(
        lambda: window.result_panel.item_at(0) is not None
        and window.result_panel.item_at(0).ok(),
        timeout=2000,
    )


def test_stage2_error_item_shows_failure_status(qtbot):
    class FailingConfirm(FakeTextService):
        def __init__(self):
            super().__init__(texts=["甲"])

        def lookup_confirmed(self, char, source_png=None):
            return LookupItem(
                entry=None,
                error=UserFacingError("连接超时"),
                source_png=source_png,
                source="local-dictionary",
                confirmed_char=char,
            )

    window = make_window(qtbot, FailingConfirm())
    draw_stroke(qtbot, window.canvas)
    window.query_button.click()
    qtbot.waitUntil(
        lambda: window.result_panel.item_at(0) is not None, timeout=2000
    )
    status = window.statusBar().currentMessage()
    assert "完成 1 个字" not in status
    assert "连接超时" in status


class FirstCandidateMissTextService(FakeTextService):
    def __init__(self):
        super().__init__(texts=["甲", "乙"])

    def lookup_confirmed(self, char, source_png=None):
        self.lookup_chars.append((char, source_png))
        return LookupItem(
            entry=None,
            error=LocalDictionaryMiss(),
            source_png=source_png,
            source=None,
            confirmed_char=char,
        )


def test_first_candidate_miss_does_not_try_second_candidate(qtbot):
    lookup = FirstCandidateMissTextService()
    window = make_window(qtbot, lookup)
    draw_stroke(qtbot, window.canvas)
    window.query_button.click()
    qtbot.waitUntil(
        lambda: window.result_panel.item_at(0) is not None, timeout=2000
    )
    wait_idle(qtbot, window)
    assert len(window.candidate_panel.text_group.candidate_buttons) == 2
    assert [char for char, _ in lookup.lookup_chars] == ["甲"]
    item = window.result_panel.item_at(0)
    assert isinstance(item.error, LocalDictionaryMiss)

class GatedTextService(FakeTextService):
    def __init__(self):
        super().__init__(texts=["甲"])
        self.started = threading.Event()
        self.release = threading.Event()

    def recognize_text(self, strokes):
        self.started.set()
        self.release.wait(2.0)
        return super().recognize_text(strokes)


def test_undo_cancels_active_recognition(qtbot):
    service = GatedTextService()
    window = make_window(qtbot, service)
    draw_stroke(qtbot, window.canvas)

    window.query_button.click()
    assert service.started.wait(1.0)
    worker = window._recognition_worker
    assert worker is not None

    window.undo_button.click()

    assert window._recognition_worker is None
    assert window.canvas.is_empty()
    assert window.query_button.isEnabled()
    assert not window.undo_button.isEnabled()
    assert window.statusBar().currentMessage() == UNDO_STATUS_TEXT

    service.release.set()
    worker.wait(2.0)
    assert window.candidate_panel.state is CandidatePanelState.IDLE
    assert window.result_panel.item_at(0) is None


def test_query_keeps_candidate_panel_visible_while_recognizing(qtbot):
    service = GatedTextService()
    window = make_window(qtbot, service)
    draw_stroke(qtbot, window.canvas)

    window.query_button.click()
    assert service.started.wait(1.0)

    assert window.candidate_panel.isVisible()
    assert window.candidate_panel.state is CandidatePanelState.RECOGNIZING
    assert window.statusBar().currentMessage() == "识别中…"
    assert not window.candidate_panel.manual_input.isEnabled()
    assert all(
        not slot.isEnabled() for slot in window.candidate_panel.candidate_slots
    )

    service.release.set()
    qtbot.waitUntil(lambda: window._recognition_worker is None, timeout=2000)


def test_recognition_failure_keeps_candidate_panel_visible_and_failed(qtbot):
    class FailingText(FakeTextService):
        def recognize_text(self, strokes):
            raise UserFacingError("没有识别到字")

    window = make_window(qtbot, FailingText())
    draw_stroke(qtbot, window.canvas)
    window.query_button.click()
    qtbot.waitUntil(lambda: window._recognition_worker is None, timeout=2000)

    assert window.candidate_panel.isVisible()
    assert window.candidate_panel.state is CandidatePanelState.FAILED
    assert window.candidate_panel.manual_input.isEnabled()
    assert "没有识别到字" in window.statusBar().currentMessage()
    assert "请手动输入一个字或词" in window.statusBar().currentMessage()
    assert window.query_button.isEnabled()


def test_recognition_failure_does_not_duplicate_manual_hint(qtbot):
    class AlreadyHintedText(FakeTextService):
        def recognize_text(self, strokes):
            raise UserFacingError("没有识别到字，请手动输入")

    window = make_window(qtbot, AlreadyHintedText())
    draw_stroke(qtbot, window.canvas)
    window.query_button.click()
    qtbot.waitUntil(lambda: window._recognition_worker is None, timeout=2000)

    message = window.statusBar().currentMessage()
    assert message == "没有识别到字，请手动输入"
    assert message.count("请手动输入") == 1


def test_recognition_failure_with_empty_message_uses_default_placeholder(
    qtbot, monkeypatch
):
    warnings = capture_warnings(monkeypatch)

    class EmptyMessageText(FakeTextService):
        def recognize_text(self, strokes):
            raise UserFacingError("")

    window = make_window(qtbot, EmptyMessageText())
    draw_stroke(qtbot, window.canvas)
    window.query_button.click()
    qtbot.waitUntil(lambda: window._recognition_worker is None, timeout=2000)

    assert window.candidate_panel.isVisible()
    assert window.candidate_panel.state is CandidatePanelState.FAILED
    assert window.candidate_panel.manual_input.isEnabled()
    assert (
        window.statusBar().currentMessage()
        == "识别失败，请重写；请手动输入一个字或词"
    )
    assert warnings == []


def test_manual_input_queries_after_recognition_failure(qtbot):
    class FailingText(FakeTextService):
        def recognize_text(self, strokes):
            raise UserFacingError("没有识别到字")

    service = FailingText()
    window = make_window(qtbot, service)
    draw_stroke(qtbot, window.canvas)
    window.query_button.click()
    qtbot.waitUntil(
        lambda: window.candidate_panel.state is CandidatePanelState.FAILED,
        timeout=2000,
    )

    window.candidate_panel.manual_input.setText("甲")
    window.candidate_panel.manual_button.click()

    qtbot.waitUntil(
        lambda: [char for char, _ in service.lookup_chars] == ["甲"],
        timeout=2000,
    )


def test_clear_keeps_candidate_panel_visible_and_idle(qtbot):
    window = make_window(qtbot, FakeTextService())
    draw_stroke(qtbot, window.canvas)
    window.query_button.click()
    qtbot.waitUntil(
        lambda: window.candidate_panel.text_group is not None, timeout=2000
    )

    window._on_clear()

    assert window.candidate_panel.isVisible()
    assert window.candidate_panel.state is CandidatePanelState.IDLE
    assert [slot.text() for slot in window.candidate_panel.candidate_slots] == ["空槽", "空槽", "空槽"]
    assert window.candidate_panel.manual_input.isEnabled()
    assert window.statusBar().currentMessage() == "请手写或输入一个字或词进行查询"


def test_undo_after_query_clears_candidates_and_results(qtbot):
    window = make_window(qtbot, FakeTextService(texts=["甲"]))
    draw_stroke(qtbot, window.canvas)
    window.query_button.click()
    qtbot.waitUntil(
        lambda: window.candidate_panel.state is CandidatePanelState.READY,
        timeout=2000,
    )
    qtbot.waitUntil(
        lambda: window.result_panel.item_at(0) is not None,
        timeout=2000,
    )

    window.undo_button.click()

    assert window.canvas.is_empty()
    assert window.candidate_panel.state is CandidatePanelState.IDLE
    assert window.result_panel.item_at(0) is None
    assert window._query_png is None
    assert window._query_strokes is None
    assert window.query_button.isEnabled()
    assert window.statusBar().currentMessage() == UNDO_STATUS_TEXT


def test_undo_after_word_query_clears_word_card(qtbot):
    service = FakeTextService(texts=["四川"])
    word_dictionary = FakeWordDictionary({"四川": make_word_entry("四川")})
    window = make_window(qtbot, service, word_dictionary=word_dictionary)
    draw_stroke(qtbot, window.canvas)
    window.query_button.click()
    qtbot.waitUntil(
        lambda: window.result_panel.word_status is WordStatus.READY,
        timeout=2000,
    )

    window.undo_button.click()

    assert window.canvas.is_empty()
    assert window.result_panel.item_at(0) is None
    assert window.result_panel.word_card.isHidden()
    assert window.result_panel.word_status is WordStatus.WAITING
    assert window.statusBar().currentMessage() == UNDO_STATUS_TEXT


def test_clear_preserves_missing_handwriting_warning(qtbot):
    window = make_window(
        qtbot,
        handwriting_missing=True,
        handwriting_unavailable=True,
    )
    window.candidate_panel.set_text_candidates([TextCandidate("甲")])

    window._on_clear()

    panel = window.candidate_panel
    assert panel.state is CandidatePanelState.IDLE
    assert [slot.text() for slot in panel.candidate_slots] == ["空槽", "空槽", "空槽"]
    assert panel.manual_input.isEnabled()
    assert window.statusBar().currentMessage() == (
        "未安装中文手写组件；请手动输入一个字或词，或点击状态栏的“安装手写组件”"
    )


def test_clear_preserves_windows_ink_warning(qtbot):
    window = make_window(qtbot, handwriting_unavailable=True)
    window.candidate_panel.set_text_candidates([TextCandidate("甲")])

    window._on_clear()

    assert window.candidate_panel.state is CandidatePanelState.IDLE
    assert window.statusBar().currentMessage() == (
        "Windows Ink 不可用，请检查系统后重启；请手动输入一个字或词"
    )


def test_clear_preserves_dictionary_warning(qtbot):
    window = make_window(
        qtbot,
        dictionary_warnings=["Unihan 字库不可用"],
    )
    window.candidate_panel.set_text_candidates([TextCandidate("甲")])

    window._on_clear()

    assert window.candidate_panel.state is CandidatePanelState.IDLE
    assert window.statusBar().currentMessage() == "Unihan 字库不可用"


def test_undo_preserves_missing_handwriting_warning(qtbot):
    window = make_window(
        qtbot,
        handwriting_missing=True,
        handwriting_unavailable=True,
    )
    draw_stroke(qtbot, window.canvas)

    window.undo_button.click()

    assert window.statusBar().currentMessage() == HANDWRITING_MISSING_WARNING


def test_undo_preserves_dictionary_warning(qtbot):
    window = make_window(
        qtbot,
        dictionary_warnings=["Unihan 字库不可用"],
    )
    draw_stroke(qtbot, window.canvas)

    window.undo_button.click()

    assert window.statusBar().currentMessage() == "Unihan 字库不可用"


def test_startup_combines_recognizer_and_dictionary_warnings(qtbot):
    window = make_window(
        qtbot,
        handwriting_unavailable=True,
        dictionary_warnings=["Unihan 字库不可用"],
    )

    assert window.statusBar().currentMessage() == (
        "Windows Ink 不可用，请检查系统后重启；请手动输入一个字或词；"
        "Unihan 字库不可用"
    )


def test_rebuild_lookup_stays_local(qtbot):
    window = make_window(qtbot)
    window._rebuild_lookup()
    assert not hasattr(window.lookup_service, "client")


def test_window_has_no_model_controls(qtbot):
    window = MainWindow(FakeSettings(), FakeLookup(), FakeNotebook())
    qtbot.addWidget(window)
    window.show()

    assert window.query_button.isEnabled()
    assert not hasattr(window, "model_fallback_button")
    assert not hasattr(window.candidate_panel, "model_button")
    assert not hasattr(window, "_model_pending")
    assert "配置模型" not in window.statusBar().currentMessage()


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


class FailingRetry(FakeLookup):
    def lookup_confirmed(self, char, source_png=None):
        raise UserFacingError("重试服务失败")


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


def test_retry_without_confirmed_char_does_not_start_worker(qtbot):
    lookup = FakeLookup()
    window = make_window(qtbot, lookup)
    show_ready_items(
        window,
        [LookupItem(entry=None, error=UserFacingError("失败"), source_png=b"png")],
    )

    window.result_panel.request_retry(0)

    assert not window._group_workers
    assert lookup.confirmed_chars == []
    assert "无法重试" in window.statusBar().currentMessage()


def test_retry_with_confirmed_char_uses_lookup_confirmed(qtbot):
    lookup = FakeLookup()
    window = make_window(qtbot, lookup)
    show_ready_items(
        window,
        [
            LookupItem(
                entry=None,
                error=UserFacingError("失败"),
                source_png=b"png",
                confirmed_char="乙",
            )
        ],
    )

    window.result_panel.request_retry(0)

    qtbot.waitUntil(lambda: lookup.confirmed_chars == ["乙"], timeout=2000)
    qtbot.waitUntil(lambda: not window._group_workers, timeout=2000)
    assert window.result_panel.item_at(0).entry.char == "乙"


def test_retry_runs_in_worker_and_replaces_target(qtbot):
    lookup = GatedRetry()
    window = make_window(qtbot, lookup)
    show_ready_items(
        window,
        [
            LookupItem(
                entry=None,
                error=UserFacingError("失败"),
                source_png=b"png",
                confirmed_char="甲",
            )
        ],
    )

    window.result_panel.request_retry(0)

    assert lookup.started.wait(1.0)
    assert window._group_workers
    assert window.query_button.isEnabled()

    lookup.release.set()
    qtbot.waitUntil(
        lambda: window.result_panel.item_at(0) is not None
        and window.result_panel.item_at(0).entry is not None
        and window.result_panel.item_at(0).entry.char == "甲",
        timeout=2000,
    )
    qtbot.waitUntil(lambda: not window._group_workers, timeout=2000)
    assert window.query_button.isEnabled()


def test_retry_uses_streamed_group_item(qtbot):
    lookup = FakeLookup()
    window = make_window(qtbot, lookup)
    show_group_states(
        window,
        [
            GroupResultView(0, GroupStatus.EMPTY),
            GroupResultView(1, GroupStatus.EMPTY),
        ],
        favorites=set(),
    )
    streamed = LookupItem(
        entry=None,
        error=UserFacingError("失败"),
        source_png=b"streamed",
        confirmed_char="新",
    )
    window.result_panel.set_group_result(1, streamed)

    window.result_panel.request_retry(1)

    qtbot.waitUntil(lambda: lookup.confirmed_chars == ["新"], timeout=2000)
    qtbot.waitUntil(lambda: not window._group_workers, timeout=2000)


class FailingCharService(FakeTextService):
    def lookup_confirmed(self, char, source_png=None):
        self.lookup_chars.append((char, source_png))
        raise UserFacingError("查询失败")


def test_unified_one_char_retry_failure_status(qtbot):
    service = FailingCharService(texts=["甲"])
    window = make_window(qtbot, service)
    draw_stroke(qtbot, window.canvas)
    window.query_button.click()

    qtbot.waitUntil(
        lambda: window.result_panel.item_at(0) is not None, timeout=2000
    )
    card = window.result_panel._cards[0]
    retry = next(
        button for button in card.findChildren(QPushButton) if button.text() == "重试"
    )

    retry.click()

    qtbot.waitUntil(lambda: len(service.lookup_chars) == 2, timeout=2000)
    qtbot.waitUntil(lambda: not window._group_workers, timeout=2000)
    assert "查询失败" in window.statusBar().currentMessage()
    assert not window.result_panel.item_at(0).ok()


def test_retry_exception_shows_failed_result_item(qtbot):
    window = make_window(qtbot, FailingRetry())
    show_ready_items(
        window,
        [
            LookupItem(
                entry=None,
                error=UserFacingError("失败"),
                source_png=b"png",
                confirmed_char="甲",
            )
        ],
    )

    window.result_panel.request_retry(0)

    qtbot.waitUntil(lambda: not window._group_workers, timeout=2000)
    item = window.result_panel.item_at(0)
    assert item is not None
    assert not item.ok()
    assert "重试服务失败" in item.error.message
    assert window.query_button.isEnabled()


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


def test_window_has_no_relookup_handler(qtbot):
    window = make_window(qtbot)
    assert not hasattr(window, "_on_relookup")
    assert not hasattr(window.result_panel, "relookupRequested")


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
    show_ready_items(window, [make_item("𠀀")])

    window._on_favorite(0, {"字": "𠀀"})

    assert notebook.saved[0]["字"] == "𠀀"
    assert window.result_panel._cards[0].favorite_button.text() == "★"


def test_unified_one_char_favorite_saves(qtbot):
    service = FakeTextService(texts=["甲"])
    notebook = FakeNotebook()
    window = make_window(qtbot, service, notebook)
    draw_stroke(qtbot, window.canvas)
    window.query_button.click()
    qtbot.waitUntil(
        lambda: window.result_panel.item_at(0) is not None, timeout=2000
    )
    window.result_panel._cards[0].favorite_button.click()
    assert notebook.saved is not None
    assert notebook.saved[0]["字"] == "甲"


def test_saved_char_shows_filled_star_and_unsaved_shows_hollow(qtbot):
    notebook = FakeNotebook(rows=[{"字": "甲", "拼音": "jiǎ", "现代义项": "义"}])
    window = make_window(qtbot, notebook=notebook)

    show_ready_items(window, [make_item("甲"), make_item("乙")])

    assert window.result_panel._cards[0].favorite_button.text() == "★"
    assert window.result_panel._cards[1].favorite_button.text() == "☆"


def test_clicking_hollow_star_saves_one_row_and_syncs_same_char_cards(qtbot):
    notebook = FakeNotebook()
    window = make_window(qtbot, notebook=notebook)
    show_ready_items(window, [make_item("甲"), make_item("甲")])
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
    show_ready_items(window, [make_item("甲")])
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
    show_ready_items(window, [make_item("甲")])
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
    show_ready_items(window, [make_item("甲")])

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
    show_ready_items(window, [make_item("甲")])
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
    show_ready_items(window, [local_item])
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
    show_ready_items(window, [local_item])

    window.result_panel._cards[0].fields["字"].setText(" 乙 ")

    assert window.result_panel._cards[0].favorite_button.text() == "★"


def test_unified_notebook_read_failure_shows_warning(qtbot):
    service = FakeTextService(texts=["甲"])
    notebook = FakeNotebook(fail_on_list=True)
    window = make_window(qtbot, service, notebook)
    draw_stroke(qtbot, window.canvas)
    window.query_button.click()

    qtbot.waitUntil(
        lambda: window.result_panel.item_at(0) is not None, timeout=2000
    )
    assert "读取生词本失败" in window.statusBar().currentMessage()
    assert window.result_panel._cards[0].favorite_button.text() == "☆"


def test_favorite_warning_does_not_mask_char_failure(qtbot):
    window = make_window(
        qtbot,
        FailingCharService(texts=["甲"]),
        FakeNotebook(fail_on_list=True),
    )
    draw_stroke(qtbot, window.canvas)
    window.query_button.click()
    qtbot.waitUntil(
        lambda: "查询失败" in window.statusBar().currentMessage()
        and "读取生词本失败" in window.statusBar().currentMessage(),
        timeout=2000,
    )


def test_favorite_warning_does_not_mask_word_failure(qtbot):
    window = make_window(
        qtbot,
        FakeTextService(texts=["四川"]),
        FakeNotebook(fail_on_list=True),
        word_dictionary=FailingWordDictionary(),
    )
    draw_stroke(qtbot, window.canvas)
    window.query_button.click()
    qtbot.waitUntil(
        lambda: "词语查询失败" in window.statusBar().currentMessage()
        and "读取生词本失败" in window.statusBar().currentMessage(),
        timeout=2000,
    )


def test_favorite_warning_does_not_mask_no_text(qtbot):
    window = make_window(
        qtbot,
        FakeTextService(texts=["，，"]),
        FakeNotebook(fail_on_list=True),
    )
    draw_stroke(qtbot, window.canvas)
    window.query_button.click()
    qtbot.waitUntil(
        lambda: "没有可查询的文字" in window.statusBar().currentMessage()
        and "读取生词本失败" in window.statusBar().currentMessage(),
        timeout=2000,
    )


def test_no_candidates_with_notebook_failure_shows_both(qtbot):
    window = make_window(
        qtbot,
        FakeTextService(texts=[]),
        FakeNotebook(fail_on_list=True),
    )
    draw_stroke(qtbot, window.canvas)
    window.query_button.click()
    qtbot.waitUntil(
        lambda: "无本地候选" in window.statusBar().currentMessage(),
        timeout=2000,
    )
    assert "读取生词本失败" in window.statusBar().currentMessage()


def test_set_group_result_preserves_favorite_state_without_saving(qtbot):
    notebook = FakeNotebook(rows=[{"字": "甲", "拼音": "jiǎ", "现代义项": "义"}])
    window = make_window(qtbot, notebook=notebook)
    show_ready_items(window, [make_item("甲")])
    assert window.result_panel._cards[0].favorite_button.text() == "★"

    window.result_panel.set_group_result(0, make_item("甲"))

    assert window.result_panel._cards[0].favorite_button.text() == "★"
    assert notebook.saved is None


def test_group_lookup_worker_carries_index(qtbot):
    service = FakeLookup()
    worker = GroupLookupWorker(service, 2, "乙", b"seg")

    with qtbot.waitSignal(worker.resultReady, timeout=2000) as blocker:
        worker.start()

    index, item = blocker.args
    assert index == 2
    assert item.confirmed_char == "乙"
    assert item.source_png == b"seg"
    assert service.confirmed_chars == ["乙"]


def test_group_lookup_worker_reports_indexed_failure(qtbot):
    class Broken:
        def lookup_confirmed(self, char, source_png=None):
            raise UserFacingError("释义失败")

    failures = []
    worker = GroupLookupWorker(Broken(), 3, "乙", b"seg")
    worker.failed.connect(lambda index, error: failures.append((index, error)))

    with qtbot.waitSignal(worker.finished, timeout=2000):
        worker.start()

    assert failures[0][0] == 3
    assert failures[0][1].message == "释义失败"


def test_word_lookup_worker_emits_generation_and_entry(qtbot):
    entry = make_word_entry("动脉")
    dictionary = FakeWordDictionary({"动脉": entry})
    worker = WordLookupWorker(dictionary, 7, "动脉")

    with qtbot.waitSignal(worker.resultReady, timeout=2000) as blocker:
        worker.start()

    assert blocker.args == [7, entry]
    assert dictionary.calls == ["动脉"]


def test_word_lookup_worker_emits_generation_on_failure(qtbot):
    worker = WordLookupWorker(FailingWordDictionary(), 4, "动脉")
    failures = []
    worker.failed.connect(lambda generation, error: failures.append((generation, error)))

    with qtbot.waitSignal(worker.finished, timeout=2000):
        worker.start()

    assert failures[0][0] == 4
    assert "词语库损坏" in failures[0][1].message


def test_multi_query_shows_whole_candidates_and_word(qtbot):
    service = FakeTextService()
    word_dictionary = FakeWordDictionary({"四川": make_word_entry("四川")})
    window = make_window(qtbot, service, word_dictionary=word_dictionary)
    draw_stroke(qtbot, window.canvas)
    window.query_button.click()

    qtbot.waitUntil(
        lambda: window.candidate_panel.text_group is not None, timeout=2000
    )
    assert [
        button.text()
        for button in window.candidate_panel.text_group.candidate_buttons
    ] == ["四川", "罒川"]
    qtbot.waitUntil(
        lambda: window.result_panel.word_status is WordStatus.READY
        and word_dictionary.calls == ["四川"],
        timeout=2000,
    )
    assert word_dictionary.calls[0] == "四川"
    assert service.text_calls == 1
    assert service.text_strokes == window._query_strokes


def test_multi_recognition_failure_has_no_modal(qtbot, monkeypatch):
    calls = []
    monkeypatch.setattr(
        QMessageBox,
        "warning",
        lambda *args, **kwargs: calls.append((args, kwargs)),
    )
    window = make_window(qtbot, FailingTextService())
    draw_stroke(qtbot, window.canvas)
    window.query_button.click()

    qtbot.waitUntil(
        lambda: window.candidate_panel.state is CandidatePanelState.FAILED,
        timeout=2000,
    )
    assert calls == []


def test_multi_word_dictionary_missing_shows_error(qtbot):
    window = make_window(qtbot, FakeTextService(texts=["四川"]))
    draw_stroke(qtbot, window.canvas)
    window.query_button.click()

    qtbot.waitUntil(
        lambda: window.result_panel.word_card.status_label.text() == "词语查询失败",
        timeout=2000,
    )
    assert window.result_panel.word_card.word_label.text() == "四川"


def test_multi_word_dictionary_failure_shows_error(qtbot):
    window = make_window(
        qtbot,
        FakeTextService(texts=["四川"]),
        word_dictionary=FailingWordDictionary(),
    )
    draw_stroke(qtbot, window.canvas)
    window.query_button.click()

    qtbot.waitUntil(
        lambda: window.result_panel.word_card.status_label.text() == "词语查询失败",
        timeout=2000,
    )
    assert window.result_panel.word_card.word_label.text() == "四川"


def test_multi_one_character_shows_single_result(qtbot):
    service = FakeTextService(texts=["四"])
    window = make_window(qtbot, service)
    draw_stroke(qtbot, window.canvas)
    window.query_button.click()

    qtbot.waitUntil(
        lambda: window.result_panel.item_at(0) is not None, timeout=2000
    )
    assert window.result_panel.word_card.isHidden()
    assert window.result_panel.item_at(0).confirmed_char == "四"


def test_multi_punctuated_single_char_routes_to_char(qtbot):
    service = FakeTextService(texts=["四，"])
    window = make_window(qtbot, service)
    draw_stroke(qtbot, window.canvas)
    window.query_button.click()

    qtbot.waitUntil(
        lambda: window.result_panel.item_at(0) is not None, timeout=2000
    )
    assert window.result_panel.item_at(0).confirmed_char == "四"
    assert window.result_panel.word_card.isHidden()
    assert service.lookup_chars[0][0] == "四"


def test_multi_punctuated_word_routes_to_word(qtbot):
    service = FakeTextService(texts=["四川，"])
    dictionary = FakeWordDictionary(
        {"四川，": make_word_entry("四川")}
    )
    window = make_window(qtbot, service, word_dictionary=dictionary)
    draw_stroke(qtbot, window.canvas)
    window.query_button.click()

    qtbot.waitUntil(
        lambda: window.result_panel.word_status is WordStatus.READY,
        timeout=2000,
    )
    assert window.result_panel.word_card.word_label.text() == "四川"


def test_multi_zero_visible_chars_does_not_query(qtbot):
    service = FakeTextService(texts=["，，"])
    window = make_window(qtbot, service, word_dictionary=FakeWordDictionary({}))
    draw_stroke(qtbot, window.canvas)
    window.query_button.click()

    qtbot.waitUntil(
        lambda: window.candidate_panel.text_group is not None, timeout=2000
    )
    assert service.lookup_chars == []
    assert window.result_panel.word_card.isHidden()
    assert "没有可查询的文字" in window.statusBar().currentMessage()


def test_repeated_char_text_routes_to_word(qtbot):
    service = FakeTextService(texts=["哈哈"])
    dictionary = FakeWordDictionary({"哈哈": make_word_entry("哈哈")})
    window = make_window(qtbot, service, word_dictionary=dictionary)
    draw_stroke(qtbot, window.canvas)
    window.query_button.click()

    qtbot.waitUntil(
        lambda: window.result_panel.word_status is WordStatus.READY,
        timeout=2000,
    )
    assert window.result_panel.word_card.word_label.text() == "哈哈"


def test_one_char_multiple_candidates_warning_persists(qtbot):
    service = FakeTextService(texts=["四", "匹"])
    window = make_window(qtbot, service)
    draw_stroke(qtbot, window.canvas)
    window.query_button.click()

    qtbot.waitUntil(
        lambda: "本地识别有多个候选" in window.statusBar().currentMessage(),
        timeout=2000,
    )
    qtbot.waitUntil(
        lambda: window.result_panel.item_at(0) is not None, timeout=2000
    )
    assert "本地识别有多个候选" in window.statusBar().currentMessage()
    assert "本地识别有多个候选" not in (
        window.result_panel.item_at(0).warning or ""
    )

    window.candidate_panel.text_group.candidate_buttons[1].click()
    qtbot.waitUntil(
        lambda: "本地识别有多个候选" not in window.statusBar().currentMessage(),
        timeout=2000,
    )


def test_multi_empty_candidates_show_manual_input(qtbot):
    service = FakeTextService(texts=[])
    window = make_window(qtbot, service)
    draw_stroke(qtbot, window.canvas)
    window.query_button.click()

    qtbot.waitUntil(
        lambda: window.candidate_panel.text_group is not None, timeout=2000
    )
    assert window.candidate_panel.text_group.manual_input is not None
    assert window.result_panel.word_card.isHidden()


def test_multi_candidate_switch_requeries_word(qtbot):
    service = FakeTextService()
    word_dictionary = FakeWordDictionary(
        {
            "四川": make_word_entry("四川"),
            "罒川": make_word_entry("罒川"),
        }
    )
    window = make_window(qtbot, service, word_dictionary=word_dictionary)
    draw_stroke(qtbot, window.canvas)
    window.query_button.click()

    qtbot.waitUntil(lambda: word_dictionary.calls == ["四川"], timeout=2000)
    window.candidate_panel.text_group.candidate_buttons[1].click()
    qtbot.waitUntil(lambda: word_dictionary.calls[-1] == "罒川", timeout=2000)


def test_multi_manual_input_requeries_word(qtbot):
    service = FakeTextService(texts=[])
    word_dictionary = FakeWordDictionary({"重庆": make_word_entry("重庆")})
    window = make_window(qtbot, service, word_dictionary=word_dictionary)
    draw_stroke(qtbot, window.canvas)
    window.query_button.click()

    qtbot.waitUntil(
        lambda: window.candidate_panel.text_group is not None, timeout=2000
    )
    window.candidate_panel.text_group.manual_input.setText("重庆")
    window.candidate_panel.text_group.manual_button.click()
    qtbot.waitUntil(lambda: word_dictionary.calls == ["重庆"], timeout=2000)


def test_char_view_expands_and_looks_up_unique_chars(qtbot):
    service = FakeTextService(texts=["四川"])
    word_dictionary = FakeWordDictionary({})
    window = make_window(qtbot, service, word_dictionary=word_dictionary)
    draw_stroke(qtbot, window.canvas)
    window.query_button.click()

    qtbot.waitUntil(
        lambda: window.result_panel.word_card.status_label.text() == "词语未收录",
        timeout=2000,
    )
    window.result_panel.word_card.char_view_button.click()
    qtbot.waitUntil(
        lambda: len(window.result_panel._cards) == 2, timeout=2000
    )
    qtbot.waitUntil(
        lambda: all(
            window.result_panel.item_at(index) is not None
            for index in range(2)
        ),
        timeout=2000,
    )
    assert service.lookup_chars == [
        ("四", window._query_png),
        ("川", window._query_png),
    ]


def test_char_view_skips_punctuation_and_dedupes(qtbot):
    service = FakeTextService(texts=["一 心，一意"])
    window = make_window(qtbot, service, word_dictionary=FakeWordDictionary({}))
    draw_stroke(qtbot, window.canvas)
    window.query_button.click()

    qtbot.waitUntil(
        lambda: window.result_panel.word_card.status_label.text() == "词语未收录",
        timeout=2000,
    )
    window.result_panel.word_card.char_view_button.click()
    qtbot.waitUntil(
        lambda: len(window.result_panel._cards) == 3, timeout=2000
    )
    qtbot.waitUntil(
        lambda: all(
            window.result_panel.item_at(index) is not None
            for index in range(3)
        ),
        timeout=2000,
    )
    assert [
        window.result_panel.item_at(index).confirmed_char
        for index in range(3)
    ] == ["一", "心", "意"]


def test_char_view_toggles_card_visibility(qtbot):
    service = FakeTextService(texts=["四川"])
    window = make_window(qtbot, service, word_dictionary=FakeWordDictionary({}))
    draw_stroke(qtbot, window.canvas)
    window.query_button.click()

    qtbot.waitUntil(
        lambda: window.result_panel.word_card.status_label.text() == "词语未收录",
        timeout=2000,
    )
    button = window.result_panel.word_card.char_view_button
    button.click()
    qtbot.waitUntil(
        lambda: len(window.result_panel._cards) == 2, timeout=2000
    )
    assert not any(card.isHidden() for card in window.result_panel._cards)
    button.click()
    assert all(card.isHidden() for card in window.result_panel._cards)


def test_char_view_favorite_saves_char(qtbot):
    service = FakeTextService(texts=["四川"])
    notebook = FakeNotebook()
    window = make_window(
        qtbot,
        service,
        notebook,
        word_dictionary=FakeWordDictionary({}),
    )
    draw_stroke(qtbot, window.canvas)
    window.query_button.click()

    qtbot.waitUntil(
        lambda: window.result_panel.word_card.status_label.text() == "词语未收录",
        timeout=2000,
    )
    window.result_panel.word_card.char_view_button.click()
    qtbot.waitUntil(
        lambda: window.result_panel.item_at(0) is not None, timeout=2000
    )
    card = window.result_panel._cards[0]
    card.favorite_button.click()
    assert notebook.saved is not None
    assert notebook.saved[0]["字"] == "四"


def test_char_view_no_chars_resets_toggle(qtbot):
    window = make_window(qtbot)
    window._current_text = "，，"
    window.result_panel.word_card.set_char_view_expanded(False)
    window._on_char_view_requested()

    assert window.result_panel.word_card.char_view_button.text() == "逐字查看"
    assert window.statusBar().currentMessage() == "没有可逐字查看的字"


def test_char_view_reexpand_does_not_refetch(qtbot):
    service = FakeTextService(texts=["四川"])
    window = make_window(qtbot, service, word_dictionary=FakeWordDictionary({}))
    draw_stroke(qtbot, window.canvas)
    window.query_button.click()

    qtbot.waitUntil(
        lambda: window.result_panel.word_card.status_label.text() == "词语未收录",
        timeout=2000,
    )
    button = window.result_panel.word_card.char_view_button
    button.click()
    qtbot.waitUntil(
        lambda: len(service.lookup_chars) == 2, timeout=2000
    )
    button.click()
    button.click()
    assert len(service.lookup_chars) == 2


def test_char_view_works_when_word_hits(qtbot):
    service = FakeTextService(texts=["四川"])
    word_dictionary = FakeWordDictionary({"四川": make_word_entry("四川")})
    window = make_window(qtbot, service, word_dictionary=word_dictionary)
    draw_stroke(qtbot, window.canvas)
    window.query_button.click()

    qtbot.waitUntil(
        lambda: window.result_panel.word_status is WordStatus.READY,
        timeout=2000,
    )
    window.result_panel.word_card.char_view_button.click()
    qtbot.waitUntil(
        lambda: len(service.lookup_chars) == 2, timeout=2000
    )
    assert window.result_panel.word_card.status_label.isHidden()
    assert len(window.result_panel._cards) == 2


def test_unified_ink_failure_has_no_modal(qtbot, monkeypatch):
    calls = []
    monkeypatch.setattr(
        QMessageBox,
        "warning",
        lambda *args, **kwargs: calls.append((args, kwargs)),
    )
    window = make_window(qtbot, InkFailingTextService())
    draw_stroke(qtbot, window.canvas)
    window.query_button.click()

    qtbot.waitUntil(
        lambda: window.candidate_panel.state is CandidatePanelState.FAILED,
        timeout=2000,
    )
    assert calls == []
    assert "Windows Ink 识别失败" in window.statusBar().currentMessage()
    assert "请手动输入一个字或词" in window.statusBar().currentMessage()
    assert window.query_button.isEnabled()
    assert window.candidate_panel.manual_input.isEnabled()
