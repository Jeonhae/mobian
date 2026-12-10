import time
from collections.abc import Callable, Sequence
from pathlib import Path
from typing import Any

from PySide6.QtCore import Qt, QUrl
from PySide6.QtGui import QCloseEvent, QDesktopServices
from PySide6.QtWidgets import (
    QDialog,
    QHBoxLayout,
    QLabel,
    QMainWindow,
    QMessageBox,
    QPushButton,
    QSizePolicy,
    QTabWidget,
    QVBoxLayout,
    QWidget,
)

from mobian.core.models import Stroke, TextCandidate
from mobian.core.text import fallback_chars, visible_chars
from mobian.core.validation import ModelOutputError, normalize_char
from mobian.infra.timing import log_timing
from mobian.infra.tsv_repository import TSVRepository
from mobian.infra.windows_ink import (
    ChineseHandwritingUnavailable,
    LocalRecognizerUnavailable,
)
from mobian.infra.word_dictionary import WordDictionary, WordEntry
from mobian.services.lookup_service import (
    MULTIPLE_CANDIDATES_WARNING,
    LookupItem,
    LookupService,
    TextRecognitionResult,
)
from mobian.services.notebook_service import NotebookService
from mobian.ui.candidate_panel import (
    CandidatePanel,
    CandidatePanelState,
)
from mobian.ui.canvas import Canvas
from mobian.ui.customization import CustomizationDialog
from mobian.ui.handwriting_setup import HandwritingSetupDialog
from mobian.ui.notebook_view import NotebookView
from mobian.ui.result_panel import (
    GroupResultView,
    GroupStatus,
    ResultPanel,
    WordStatus,
)
from mobian.ui.settings_dialog import SettingsDialog
from mobian.ui.worker import (
    GroupLookupWorker,
    TextRecognitionWorker,
    WordLookupWorker,
)

IDLE_STATUS_TEXT = "请手写或输入一个字或词进行查询"
UNDO_STATUS_TEXT = "已撤销上一笔"
FAILED_PLACEHOLDER = "识别失败，请重写"
MANUAL_INPUT_HINT = "请手动输入一个字或词"
HANDWRITING_MISSING_WARNING = (
    "未安装中文手写组件；请手动输入一个字或词，或点击状态栏的“安装手写组件”"
)
WINDOWS_INK_UNAVAILABLE_WARNING = (
    "Windows Ink 不可用，请检查系统后重启；请手动输入一个字或词"
)


class MainWindow(QMainWindow):
    def __init__(
        self,
        settings_service: Any,
        lookup_service: Any,
        notebook_service: Any,
        parent: QWidget | None = None,
        *,
        local_recognizer: Any | None = None,
        local_recognizer_factory: Callable[[], Any] | None = None,
        handwriting_missing: bool = False,
        handwriting_unavailable: bool = False,
        dictionary: Any | None = None,
        word_dictionary: WordDictionary | None = None,
        dictionary_warnings: Sequence[str] = (),
    ) -> None:
        super().__init__(parent)
        self.settings_service = settings_service
        self.lookup_service = lookup_service
        self.notebook_service = notebook_service
        self.local_recognizer = local_recognizer
        self.dictionary = (
            dictionary
            if dictionary is not None
            else getattr(lookup_service, "dictionary", None)
        )
        self.word_dictionary = word_dictionary
        self.local_recognizer_factory = local_recognizer_factory
        self._handwriting_missing = handwriting_missing
        self._handwriting_unavailable = handwriting_unavailable or handwriting_missing
        self._local_recognizer_warning: str | None
        if handwriting_missing:
            self._local_recognizer_warning = HANDWRITING_MISSING_WARNING
        elif handwriting_unavailable:
            self._local_recognizer_warning = WINDOWS_INK_UNAVAILABLE_WARNING
        else:
            self._local_recognizer_warning = None
        self._dictionary_warnings = tuple(
            warning for warning in dictionary_warnings if warning
        )
        self._handwriting_setup_dialog: HandwritingSetupDialog | None = None
        self._word_generation = 0
        self._word_worker: WordLookupWorker | None = None
        self._recognition_worker: TextRecognitionWorker | None = None
        self._current_text: str | None = None
        self._visible_chars: list[str] = []
        self._single_candidate_warning: str | None = None
        self._favorite_warning: str | None = None
        self._char_view_expanded = False
        self._char_view_loaded = False
        self._group_workers: dict[int, GroupLookupWorker] = {}
        self._group_generations: list[int] = []
        self._query_token = 0
        self._query_png: bytes | None = None
        self._query_strokes: list[Stroke] | None = None
        self._favorite_chars: set[str] = set()
        self.setWindowTitle("mobian 生僻字查询")
        self.setMinimumHeight(760)
        self.resize(900, 800)

        self.canvas = Canvas()
        self.canvas.setMinimumHeight(400)
        canvas_policy = self.canvas.sizePolicy()
        canvas_policy.setVerticalPolicy(QSizePolicy.Policy.Expanding)
        canvas_policy.setHorizontalPolicy(QSizePolicy.Policy.Expanding)
        self.canvas.setSizePolicy(canvas_policy)
        self.undo_button = QPushButton("撤销")
        self.query_button = QPushButton("查询")
        self.clear_button = QPushButton("清空")
        self.settings_button = QPushButton("设置")
        self.undo_button.clicked.connect(self._on_undo)
        self.query_button.clicked.connect(self._on_query)
        self.clear_button.clicked.connect(self._on_clear)
        self.settings_button.clicked.connect(self._open_settings)
        self.canvas.strokesChanged.connect(self._sync_undo_button)
        self._sync_undo_button()
        self.customization_link = QLabel(
            '<a href="customize" style="color:#e05a4f; '
            'text-decoration:none;">点我定制</a>'
        )
        self.customization_link.setObjectName("customizationLink")
        self.customization_link.setTextFormat(Qt.TextFormat.RichText)
        self.customization_link.setTextInteractionFlags(
            Qt.TextInteractionFlag.LinksAccessibleByMouse
        )
        self.customization_link.setAlignment(
            Qt.AlignmentFlag.AlignLeft | Qt.AlignmentFlag.AlignVCenter
        )
        self.customization_link.setCursor(Qt.CursorShape.PointingHandCursor)
        self.customization_link.setStyleSheet("font-size: 13px;")
        self.customization_link.linkActivated.connect(
            lambda _url: self._show_customization_dialog()
        )

        self.candidate_panel = CandidatePanel()
        self.candidate_panel.textCandidateSelected.connect(
            self._on_text_candidate_selected
        )
        self.candidate_panel.textManualSubmitted.connect(
            self._on_text_manual_submitted
        )

        self.result_panel = ResultPanel()
        self.result_panel.favoriteRequested.connect(self._on_favorite)
        self.result_panel.unfavoriteRequested.connect(self._on_unfavorite)
        self.result_panel.retryRequested.connect(self._on_retry)
        self.result_panel.word_card.charViewRequested.connect(
            self._on_char_view_requested
        )
        self.notebook_view = NotebookView(notebook_service)

        button_row = QHBoxLayout()
        button_row.addWidget(self.undo_button)
        button_row.addWidget(self.query_button)
        button_row.addWidget(self.clear_button)
        button_row.addWidget(self.settings_button)

        left = QWidget()
        left_layout = QVBoxLayout(left)
        left_layout.setContentsMargins(9, 0, 9, 0)
        left_layout.addWidget(self.canvas)
        left_layout.addLayout(button_row)
        left_layout.addWidget(self.candidate_panel)

        tabs = QTabWidget()
        tabs.addTab(self.result_panel, "查询结果")
        tabs.addTab(self.notebook_view, "生词本")
        self.tabs = tabs
        self._notebook_tab = tabs.indexOf(self.notebook_view)
        tabs.currentChanged.connect(self._on_tab_changed)

        header_row = QHBoxLayout()
        header_row.setContentsMargins(0, 0, 0, 0)
        header_row.addWidget(self.customization_link)
        header_row.addStretch(1)

        central = QWidget()
        outer = QVBoxLayout(central)
        outer.setContentsMargins(9, 9, 9, 9)
        outer.addLayout(header_row)
        content = QHBoxLayout()
        content.setContentsMargins(0, 0, 0, 0)
        content.addWidget(left, 1)
        content.addWidget(tabs, 1)
        outer.addLayout(content, 1)
        self.setCentralWidget(central)
        self.handwriting_setup_button = QPushButton("安装手写组件")
        self.handwriting_setup_button.setObjectName("handwritingSetupButton")
        self.handwriting_setup_button.setFlat(True)
        self.handwriting_setup_button.setVisible(handwriting_missing)
        self.handwriting_setup_button.clicked.connect(
            lambda: self.show_handwriting_setup()
        )
        self.statusBar().addPermanentWidget(self.handwriting_setup_button)
        self.statusBar().showMessage(self._idle_status_message())
        self.notebook_view.refresh()

    def _on_tab_changed(self, index: int) -> None:
        if index == self._notebook_tab:
            self.notebook_view.refresh()

    def _cancel_workers(self) -> None:
        self._query_token += 1
        if self._recognition_worker is not None:
            self._recognition_worker.cancel()
            self._recognition_worker = None
        for worker in self._group_workers.values():
            worker.cancel()
        self._group_workers.clear()
        self._group_generations.clear()
        self._word_generation += 1
        self._cancel_word_worker()

    def _cancel_word_worker(self) -> None:
        if self._word_worker is not None:
            self._word_worker.cancel()
            self._word_worker = None

    def _on_clear(self) -> None:
        self._cancel_workers()
        self._reset_multi_result()
        self._favorite_warning = None
        self.canvas.clear()
        self.candidate_panel.clear()
        self.result_panel.set_group_states([])
        self.result_panel.clear_word()
        self._query_png = None
        self._query_strokes = None
        self.query_button.setEnabled(True)
        self.statusBar().showMessage(self._idle_status_message())

    def _sync_undo_button(self) -> None:
        self.undo_button.setEnabled(not self.canvas.is_empty())

    def _on_undo(self) -> None:
        if self.canvas.is_empty():
            return
        self._cancel_workers()
        self._reset_multi_result()
        self._favorite_warning = None
        self.candidate_panel.clear()
        self.result_panel.set_group_states([])
        self.result_panel.clear_word()
        self._query_png = None
        self._query_strokes = None
        self.canvas.undo_last_stroke()
        self.query_button.setEnabled(True)
        self.statusBar().showMessage(self._undo_status_message())

    def _open_settings(self) -> None:
        dialog = SettingsDialog(self.settings_service, self)
        dialog.load()
        if dialog.exec() == QDialog.DialogCode.Accepted:
            self._rebuild_lookup()

    def _show_customization_dialog(self) -> None:
        CustomizationDialog(self).exec()

    def show_handwriting_setup(self) -> None:
        if not self._handwriting_missing:
            return
        if self._handwriting_setup_dialog is not None:
            self._handwriting_setup_dialog.raise_()
            self._handwriting_setup_dialog.activateWindow()
            return
        dialog = HandwritingSetupDialog(self)
        self._handwriting_setup_dialog = dialog
        dialog.settingsRequested.connect(
            lambda: self._open_language_settings(dialog)
        )
        dialog.retryRequested.connect(
            lambda: self._retry_handwriting(dialog)
        )
        dialog.finished.connect(
            lambda _result: self._clear_handwriting_setup_dialog(dialog)
        )
        dialog.exec()

    def _open_language_settings(self, dialog: HandwritingSetupDialog) -> None:
        try:
            opened = QDesktopServices.openUrl(QUrl("ms-settings:regionlanguage"))
        except Exception:
            opened = False
        if opened:
            dialog.clear_error()
        else:
            dialog.show_error("无法打开 Windows 设置，请手动打开语言和区域")

    def _retry_handwriting(self, dialog: HandwritingSetupDialog) -> None:
        factory = self.local_recognizer_factory
        if factory is None:
            dialog.show_error("无法重新检测，请重启应用")
            return
        dialog.set_retrying(True)
        try:
            recognizer = factory()
        except ChineseHandwritingUnavailable:
            dialog.show_error("仍未检测到中文手写组件，请完成安装后重试")
        except LocalRecognizerUnavailable:
            self._handwriting_missing = False
            self._handwriting_unavailable = True
            self._local_recognizer_warning = WINDOWS_INK_UNAVAILABLE_WARNING
            self.handwriting_setup_button.hide()
            self.statusBar().showMessage(WINDOWS_INK_UNAVAILABLE_WARNING)
            dialog.show_error("Windows Ink 不可用，请检查系统后重试")
        except Exception as exc:
            dialog.show_error(f"检测失败：{exc}")
        else:
            if recognizer is None:
                dialog.show_error("无法重新检测，请重启应用")
                return
            self.local_recognizer = recognizer
            self.lookup_service.local_recognizer = recognizer
            self._handwriting_missing = False
            self._handwriting_unavailable = False
            self._local_recognizer_warning = None
            self.handwriting_setup_button.hide()
            self.statusBar().showMessage("中文手写组件已就绪")
            dialog.accept()
        finally:
            dialog.set_retrying(False)

    def _clear_handwriting_setup_dialog(
        self, dialog: HandwritingSetupDialog
    ) -> None:
        if self._handwriting_setup_dialog is dialog:
            self._handwriting_setup_dialog = None
            dialog.deleteLater()

    def _rebuild_lookup(self) -> None:
        settings = self.settings_service.load()
        notebook_service = NotebookService(TSVRepository(Path(settings.notebook_path)))
        self.notebook_service = notebook_service
        self.lookup_service = LookupService(
            local_lookup=notebook_service.find_complete_row,
            local_recognizer=self.local_recognizer,
            dictionary=self.dictionary,
        )
        self.notebook_view.notebook_service = notebook_service
        self.notebook_view.refresh()
        self.statusBar().showMessage("设置已保存")

    def _on_query(self) -> None:
        started = time.perf_counter()
        png = self.canvas.render_png()
        log_timing(
            "render",
            (time.perf_counter() - started) * 1000,
            mode="text",
            bytes=len(png),
        )
        if not png:
            self.statusBar().showMessage("请先在画布上写字")
            return
        self._cancel_workers()
        if self._handwriting_unavailable:
            warning = self._local_recognizer_warning or HANDWRITING_MISSING_WARNING
            self._reset_multi_result()
            self._favorite_warning = None
            self._query_png = None
            self._query_strokes = None
            self.query_button.setEnabled(True)
            self.candidate_panel.set_state(CandidatePanelState.IDLE)
            self.statusBar().showMessage(
                self._idle_status_message(warning)
            )
            return
        token = self._query_token
        self._favorite_warning = None
        self._query_png = png
        self._query_strokes = list(self.canvas.strokes)
        self.candidate_panel.set_state(CandidatePanelState.RECOGNIZING)
        self.result_panel.set_group_states([])
        self.result_panel.clear_word()
        self.statusBar().showMessage("识别中…")

        worker = TextRecognitionWorker(
            self.lookup_service,
            self._query_strokes,
        )
        worker.textCandidatesReady.connect(
            lambda result, w=worker, t=token: self._on_text_candidates_ready(
                w, t, result
            )
        )
        worker.failed.connect(
            lambda error, w=worker, t=token: self._on_recognition_failed(
                w, t, error
            )
        )
        worker.finished.connect(lambda w=worker: self._on_recognition_finished(w))
        self._recognition_worker = worker
        self.query_button.setEnabled(False)
        worker.start()

    def _reset_multi_result(self) -> None:
        self._current_text = None
        self._visible_chars = []
        self._single_candidate_warning = None
        self._char_view_expanded = False
        self._char_view_loaded = False
        self._group_generations = []
        self._query_token += 1
        self._word_generation += 1
        self._cancel_word_worker()
        for worker in self._group_workers.values():
            worker.cancel()
        self._group_workers.clear()
        self.result_panel.set_group_states([])
        self.result_panel.clear_word()
        self.result_panel.set_cards_visible(True)
        self.result_panel.word_card.set_char_view_expanded(False)

    def _on_text_candidates_ready(
        self,
        worker: TextRecognitionWorker,
        token: int,
        result: TextRecognitionResult,
    ) -> None:
        if token != self._query_token or worker is not self._recognition_worker:
            return
        self._recognition_worker = None
        self.query_button.setEnabled(True)
        self._favorite_chars, favorite_warning = self._load_favorite_chars()
        self._favorite_warning = favorite_warning
        self.result_panel.set_favorite_chars(self._favorite_chars)
        candidates: list[TextCandidate] = list(result.candidates)
        self.candidate_panel.set_text_candidates(candidates)

        if not candidates:
            self._reset_multi_result()
            self.statusBar().showMessage(
                self._with_favorite_warning("无本地候选，请手动输入")
            )
            return

        top = candidates[0].text
        visible = visible_chars(top)
        warning = (
            MULTIPLE_CANDIDATES_WARNING
            if len(visible) == 1 and len(candidates) > 1
            else None
        )
        self._apply_multi_text(top, warning)

    def _on_text_candidate_selected(self, text: str) -> None:
        self._apply_multi_text(text)

    def _on_text_manual_submitted(self, text: str) -> None:
        self._apply_multi_text(text)

    def _apply_multi_text(
        self,
        text: str,
        candidate_warning: str | None = None,
    ) -> None:
        self._reset_multi_result()
        self._current_text = text
        visible = visible_chars(text)
        self._visible_chars = visible
        self._single_candidate_warning = candidate_warning

        if not visible:
            self.result_panel.set_group_states([])
            self.result_panel.clear_word()
            self._refresh_multi_status()
            return
        if len(visible) == 1:
            self._start_char_lookups([visible[0]])
        else:
            self._start_word_lookup(text)

    def _start_word_lookup(self, text: str) -> None:
        self._word_generation += 1
        generation = self._word_generation
        self._cancel_word_worker()
        if self.word_dictionary is None:
            self.result_panel.set_word_status(WordStatus.ERROR, text)
            self._refresh_multi_status()
            return
        self.result_panel.set_word_status(WordStatus.PENDING, text)
        self._refresh_multi_status()
        worker = WordLookupWorker(self.word_dictionary, generation, text)
        worker.resultReady.connect(self._on_word_result)
        worker.failed.connect(self._on_word_failed)
        worker.finished.connect(lambda w=worker: self._on_word_finished(w))
        self._word_worker = worker
        worker.start()

    def _start_char_lookups(self, chars: list[str]) -> None:
        self._group_generations = [0] * len(chars)
        self.result_panel.set_group_states(
            [
                GroupResultView(index, GroupStatus.PENDING)
                for index in range(len(chars))
            ],
        )
        for index, char in enumerate(chars):
            self._start_group_lookup(index, char, self._query_png, auto=True)
        self._refresh_multi_status()

    def _refresh_multi_status(self) -> None:
        message = self._multi_status_message()
        self.statusBar().showMessage(self._with_favorite_warning(message))

    def _multi_status_message(self) -> str:
        if self._single_candidate_warning:
            return self._single_candidate_warning
        if not self._current_text:
            return "本地无候选，请重新书写"
        if not self._visible_chars:
            return "没有可查询的文字"
        if self._char_view_expanded and self._group_generations:
            total = len(self._group_generations)
            items = [self.result_panel.item_at(index) for index in range(total)]
            ready = sum(1 for item in items if item is not None and item.ok())
            failures = sum(1 for item in items if item is not None and not item.ok())
            pending = total - ready - failures
            if pending:
                return f"逐字查询中… {ready}/{total}"
            if failures:
                return f"完成 {ready} 个字，{failures} 个失败"
            return f"完成 {ready} 个字"
        if len(self._visible_chars) == 1:
            item = self.result_panel.item_at(0)
            if item is None:
                return "查询中…"
            if item.ok():
                return f"完成「{self._visible_chars[0]}」"
            return getattr(item.error, "message", None) or "查询失败"
        status = self.result_panel.word_status
        if status is WordStatus.PENDING:
            return "查询词语…"
        if status is WordStatus.READY:
            return f"完成「{self._current_text}」"
        if status is WordStatus.NOT_FOUND:
            return "词语未收录，可逐字查看"
        if status is WordStatus.ERROR:
            return "词语查询失败，可逐字查看"
        return IDLE_STATUS_TEXT

    def _with_favorite_warning(self, message: str) -> str:
        if not self._favorite_warning:
            return message
        if self._favorite_warning in message:
            return message
        if message:
            return f"{message}；{self._favorite_warning}"
        return self._favorite_warning

    def _with_manual_hint(self, message: str | None) -> str:
        if not message:
            return MANUAL_INPUT_HINT
        if "手动输入" in message:
            return message
        return f"{message}；{MANUAL_INPUT_HINT}"

    def _idle_status_message(
        self, primary_warning: str | None = None
    ) -> str:
        warnings: list[str] = []
        warning = primary_warning or self._local_recognizer_warning
        if warning:
            warnings.append(warning)
        warnings.extend(self._dictionary_warnings)
        return "；".join(warnings) if warnings else IDLE_STATUS_TEXT

    def _undo_status_message(self) -> str:
        warning_status = self._idle_status_message()
        if warning_status == IDLE_STATUS_TEXT:
            return UNDO_STATUS_TEXT
        return warning_status

    def _on_char_view_requested(self) -> None:
        if not self._current_text or len(self._current_text) < 2:
            return
        self._char_view_expanded = not self._char_view_expanded
        self.result_panel.word_card.set_char_view_expanded(
            self._char_view_expanded
        )
        self.result_panel.set_cards_visible(self._char_view_expanded)
        if not self._char_view_expanded:
            self._refresh_multi_status()
            return
        if not self._char_view_loaded:
            chars = fallback_chars(self._current_text)
            if not chars:
                self._char_view_expanded = False
                self.result_panel.word_card.set_char_view_expanded(False)
                self.result_panel.set_cards_visible(False)
                self.statusBar().showMessage("没有可逐字查看的字")
                return
            self._char_view_loaded = True
            self._start_char_lookups(chars)
        self._refresh_multi_status()

    def _start_group_lookup(
        self,
        index: int,
        char: str,
        source_png: bytes | None,
        *,
        auto: bool,
    ) -> None:
        if not 0 <= index < len(self._group_generations):
            return
        old_worker = self._group_workers.pop(index, None)
        if old_worker is not None:
            old_worker.cancel()
        generation = self._group_generations[index] + 1
        self._group_generations[index] = generation
        if not auto:
            self.result_panel.set_group_status(index, GroupStatus.UPDATING)
            self._refresh_status()
        token = self._query_token
        worker = GroupLookupWorker(self.lookup_service, index, char, source_png)
        worker.resultReady.connect(
            lambda i, item, w=worker, t=token, g=generation: self._on_group_result(
                w, t, g, i, item
            )
        )
        worker.failed.connect(
            lambda i, error, w=worker, t=token, g=generation: self._on_group_failed(
                w, t, g, i, error
            )
        )
        worker.finished.connect(
            lambda w=worker, i=index: self._on_group_finished(i, w)
        )
        self._group_workers[index] = worker
        worker.start()

    def _on_group_result(
        self,
        worker: GroupLookupWorker,
        token: int,
        generation: int,
        index: int,
        item: LookupItem,
    ) -> None:
        if token != self._query_token:
            return
        if not 0 <= index < len(self._group_generations):
            return
        if self._group_generations[index] != generation:
            return
        self.result_panel.set_group_result(index, item)
        self._refresh_status()

    def _on_group_failed(
        self,
        worker: GroupLookupWorker,
        token: int,
        generation: int,
        index: int,
        error: Any,
    ) -> None:
        if token != self._query_token:
            return
        if not 0 <= index < len(self._group_generations):
            return
        if self._group_generations[index] != generation:
            return
        item = LookupItem(
            entry=None,
            error=error,
            source_png=worker.source_png,
            confirmed_char=worker.char,
        )
        self.result_panel.set_group_failure(index, item)
        self._refresh_status()

    def _on_group_finished(self, index: int, worker: GroupLookupWorker) -> None:
        if self._group_workers.get(index) is worker:
            del self._group_workers[index]

    def _on_word_result(self, generation: int, entry: WordEntry | None) -> None:
        if generation != self._word_generation:
            return
        if entry is None:
            self.result_panel.set_word_status(
                WordStatus.NOT_FOUND, self._current_text or ""
            )
        else:
            self.result_panel.set_word_result(entry)
        self._refresh_multi_status()

    def _on_word_failed(self, generation: int, error: object) -> None:
        if generation != self._word_generation:
            return
        self.result_panel.set_word_status(
            WordStatus.ERROR, self._current_text or ""
        )
        self._refresh_multi_status()

    def _on_word_finished(self, worker: WordLookupWorker) -> None:
        if self._word_worker is worker:
            self._word_worker = None

    def _on_recognition_finished(
        self, worker: TextRecognitionWorker
    ) -> None:
        if worker is not self._recognition_worker:
            return
        self._recognition_worker = None
        self.query_button.setEnabled(True)

    def _on_recognition_failed(
        self,
        worker: TextRecognitionWorker,
        token: int,
        error: Any,
    ) -> None:
        if token != self._query_token or worker is not self._recognition_worker:
            return
        self._recognition_worker = None
        self.query_button.setEnabled(True)
        message = getattr(error, "message", str(error))
        display_message = message or FAILED_PLACEHOLDER
        self.candidate_panel.set_state(CandidatePanelState.FAILED)
        self._reset_multi_result()
        self.statusBar().showMessage(self._with_manual_hint(display_message))

    def _refresh_status(self) -> None:
        self._refresh_multi_status()

    def _load_favorite_chars(self) -> tuple[set[str], str | None]:
        try:
            rows = self.notebook_service.list_rows()
        except Exception as exc:
            return set(), f"读取生词本失败：{exc}"
        favorite_chars: set[str] = set()
        for row in rows:
            try:
                favorite_chars.add(normalize_char(str(row.get("字", ""))))
            except ModelOutputError:
                continue
        return favorite_chars, None

    def _on_favorite(self, index: int, row: dict[str, str]) -> None:
        try:
            char = normalize_char(str(row.get("字", "")))
        except ModelOutputError as exc:
            QMessageBox.warning(self, "收藏失败", exc.message)
            return
        normalized = {**row, "字": char}
        try:
            self.notebook_service.save_rows([normalized])
        except Exception as exc:
            QMessageBox.warning(self, "收藏失败", str(exc))
            return
        self._favorite_chars.add(char)
        self.result_panel.set_favorite_chars(self._favorite_chars)
        self.notebook_view.refresh()
        self.statusBar().showMessage(f"已收藏「{char}」")

    def _on_unfavorite(self, index: int, char: str) -> None:
        try:
            char = normalize_char(char)
        except ModelOutputError as exc:
            QMessageBox.warning(self, "取消收藏失败", exc.message)
            return
        answer = QMessageBox.question(
            self,
            "取消收藏",
            f"从生词本移除「{char}」？",
        )
        if answer != QMessageBox.StandardButton.Yes:
            return
        try:
            self.notebook_service.remove_char(char)
        except Exception as exc:
            QMessageBox.warning(self, "取消收藏失败", str(exc))
            return
        self._favorite_chars.discard(char)
        self.result_panel.set_favorite_chars(self._favorite_chars)
        self.notebook_view.refresh()
        self.statusBar().showMessage(f"已取消收藏「{char}」")

    def _ensure_group_slot(self, index: int) -> None:
        while len(self._group_generations) <= index:
            self._group_generations.append(0)

    def _on_retry(self, index: int) -> None:
        item = self.result_panel.item_at(index)
        if item is None:
            return
        confirmed_char = item.confirmed_char
        if confirmed_char is None:
            self.statusBar().showMessage("无法重试，请重新书写或手动输入")
            return
        self._ensure_group_slot(index)
        self._start_group_lookup(
            index, confirmed_char, item.source_png, auto=False
        )

    def closeEvent(self, event: QCloseEvent) -> None:
        workers: list[
            GroupLookupWorker | TextRecognitionWorker | WordLookupWorker
        ] = list(self._group_workers.values())
        if self._recognition_worker is not None:
            workers.append(self._recognition_worker)
        if self._word_worker is not None:
            workers.append(self._word_worker)
        for worker in workers:
            worker.cancel()
        for worker in workers:
            worker.wait(2.0)
        super().closeEvent(event)
