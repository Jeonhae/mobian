import time
from dataclasses import replace
from pathlib import Path
from typing import Any

from PySide6.QtGui import QCloseEvent
from PySide6.QtWidgets import (
    QDialog,
    QHBoxLayout,
    QMainWindow,
    QMessageBox,
    QPushButton,
    QRadioButton,
    QSizePolicy,
    QTabWidget,
    QVBoxLayout,
    QWidget,
)

from mobian.core.models import Stroke, TextCandidate
from mobian.core.recognition import GroupCandidates, RecognitionMode
from mobian.core.text import fallback_chars, visible_chars
from mobian.core.validation import ModelOutputError, normalize_char
from mobian.infra.timing import log_timing
from mobian.infra.tsv_repository import TSVRepository
from mobian.infra.word_dictionary import WordDictionary, WordEntry
from mobian.services.lookup_service import (
    MULTI_CANDIDATE_WARNING,
    LookupItem,
    LookupService,
    TextRecognitionResult,
)
from mobian.services.notebook_service import NotebookService
from mobian.ui.candidate_panel import (
    FAILED_PLACEHOLDER,
    CandidatePanel,
    CandidatePanelState,
)
from mobian.ui.canvas import Canvas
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
    GroupRecognitionWorker,
    TextRecognitionWorker,
    WordLookupWorker,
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
        dictionary: Any | None = None,
        word_dictionary: WordDictionary | None = None,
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
        self._word_generation = 0
        self._word_worker: WordLookupWorker | None = None
        self._current_chars: list[str | None] = []
        self._recognition_worker: (
            GroupRecognitionWorker | TextRecognitionWorker | None
        ) = None
        self._current_text: str | None = None
        self._visible_chars: list[str] = []
        self._single_candidate_warning: str | None = None
        self._char_view_expanded = False
        self._char_view_loaded = False
        self._group_workers: dict[int, GroupLookupWorker] = {}
        self._group_generations: list[int] = []
        self._group_candidate_warnings: list[str | None] = []
        self._group_recognition_warnings: list[str | None] = []
        self._group_empty: list[bool] = []
        self._query_token = 0
        self._query_png: bytes | None = None
        self._query_strokes: list[Stroke] | None = None
        self._query_mode = RecognitionMode.SINGLE
        self._favorite_chars: set[str] = set()
        self.setWindowTitle("mobian 生僻字查询")
        self.setMinimumHeight(760)
        self.resize(900, 800)

        self.canvas = Canvas()
        self.canvas.setFixedHeight(400)
        canvas_policy = self.canvas.sizePolicy()
        canvas_policy.setVerticalPolicy(QSizePolicy.Policy.Fixed)
        canvas_policy.setHorizontalPolicy(QSizePolicy.Policy.Expanding)
        self.canvas.setSizePolicy(canvas_policy)
        self.mode_single = QRadioButton("单字")
        self.mode_multi = QRadioButton("多字")
        self.mode_single.setChecked(True)
        self.query_button = QPushButton("查询")
        self.clear_button = QPushButton("清空")
        self.settings_button = QPushButton("设置")
        self.query_button.clicked.connect(self._on_query)
        self.clear_button.clicked.connect(self._on_clear)
        self.settings_button.clicked.connect(self._open_settings)

        self.candidate_panel = CandidatePanel()
        self.candidate_panel.groupSelected.connect(self._on_group_selected)
        self.candidate_panel.manualSubmitted.connect(self._on_group_selected)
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
        self.mode_single.toggled.connect(self._on_mode_toggled)
        self.mode_multi.toggled.connect(self._on_mode_toggled)
        self.notebook_view = NotebookView(notebook_service)

        mode_row = QHBoxLayout()
        mode_row.addWidget(self.mode_single)
        mode_row.addWidget(self.mode_multi)
        mode_row.addWidget(self.query_button)
        mode_row.addWidget(self.clear_button)
        mode_row.addWidget(self.settings_button)

        left = QWidget()
        left_layout = QVBoxLayout(left)
        left_layout.addWidget(self.canvas)
        left_layout.addLayout(mode_row)
        left_layout.addWidget(self.candidate_panel)
        left_layout.addStretch(1)

        tabs = QTabWidget()
        tabs.addTab(self.result_panel, "查询结果")
        tabs.addTab(self.notebook_view, "生词本")
        self.tabs = tabs
        self._notebook_tab = tabs.indexOf(self.notebook_view)
        tabs.currentChanged.connect(self._on_tab_changed)

        central = QWidget()
        layout = QHBoxLayout(central)
        layout.addWidget(left, 1)
        layout.addWidget(tabs, 1)
        self.setCentralWidget(central)
        self.statusBar().showMessage("准备就绪")
        self.notebook_view.refresh()

    def _on_tab_changed(self, index: int) -> None:
        if index == self._notebook_tab:
            self.notebook_view.refresh()

    def _on_mode_toggled(self, checked: bool) -> None:
        if not checked:
            return
        mode = (
            RecognitionMode.MULTI
            if self.mode_multi.isChecked()
            else RecognitionMode.SINGLE
        )
        self._cancel_workers()
        self._reset_multi_result()
        self.candidate_panel.clear()
        self.query_button.setEnabled(True)
        self.result_panel.set_group_states([], mode)
        self.result_panel.clear_word()
        self._query_mode = mode
        self._query_png = None
        self._query_strokes = None
        self.statusBar().showMessage("准备就绪")

    def _cancel_workers(self) -> None:
        self._query_token += 1
        if self._recognition_worker is not None:
            self._recognition_worker.cancel()
            self._recognition_worker = None
        for worker in self._group_workers.values():
            worker.cancel()
        self._group_workers.clear()
        self._group_generations.clear()
        self._group_candidate_warnings.clear()
        self._group_recognition_warnings.clear()
        self._group_empty.clear()
        self._word_generation += 1
        self._cancel_word_worker()
        self._current_chars.clear()

    def _cancel_word_worker(self) -> None:
        if self._word_worker is not None:
            self._word_worker.cancel()
            self._word_worker = None

    def _on_clear(self) -> None:
        self._cancel_workers()
        self._reset_multi_result()
        self.canvas.clear()
        self.candidate_panel.clear()
        self.result_panel.set_group_states([], RecognitionMode.SINGLE)
        self.result_panel.clear_word()
        self._query_mode = RecognitionMode.SINGLE
        self._query_png = None
        self._query_strokes = None
        self.query_button.setEnabled(True)
        self.statusBar().showMessage("准备就绪")

    def _open_settings(self) -> None:
        dialog = SettingsDialog(self.settings_service, self)
        dialog.load()
        if dialog.exec() == QDialog.DialogCode.Accepted:
            self._rebuild_lookup()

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
        mode = (
            RecognitionMode.MULTI
            if self.mode_multi.isChecked()
            else RecognitionMode.SINGLE
        )
        started = time.perf_counter()
        png = self.canvas.render_png()
        log_timing(
            "render",
            (time.perf_counter() - started) * 1000,
            mode=mode.value,
            bytes=len(png),
        )
        if not png:
            self.statusBar().showMessage("请先在画布上写字")
            return
        self._cancel_workers()
        token = self._query_token
        self._query_mode = mode
        self._query_png = png
        self._query_strokes = list(self.canvas.strokes)
        self.candidate_panel.set_state(CandidatePanelState.RECOGNIZING)
        self.result_panel.set_group_states([], mode)
        self.result_panel.clear_word()
        self.statusBar().showMessage("识别中…")

        if mode == RecognitionMode.MULTI:
            text_worker = TextRecognitionWorker(
                self.lookup_service,
                self._query_strokes,
            )
            text_worker.textCandidatesReady.connect(
                lambda result, w=text_worker, t=token: self._on_text_candidates_ready(
                    w, t, result
                )
            )
            worker: GroupRecognitionWorker | TextRecognitionWorker = text_worker
        else:
            group_worker = GroupRecognitionWorker(
                self.lookup_service,
                mode,
                png,
                strokes=self._query_strokes,
                canvas_size=(self.canvas.width(), self.canvas.height()),
            )
            group_worker.groupsReady.connect(
                lambda groups, w=group_worker, t=token: self._on_groups_ready(
                    w, t, groups
                )
            )
            worker = group_worker
        worker.failed.connect(
            lambda error, w=worker, t=token: self._on_recognition_failed(
                w, t, error
            )
        )
        worker.finished.connect(lambda w=worker: self._on_recognition_finished(w))
        self._recognition_worker = worker
        self.query_button.setEnabled(False)
        worker.start()

    def _on_groups_ready(
        self,
        worker: GroupRecognitionWorker,
        token: int,
        groups: list[GroupCandidates],
    ) -> None:
        if token != self._query_token or worker is not self._recognition_worker:
            return
        self._recognition_worker = None
        self.query_button.setEnabled(True)
        self._group_generations = [0] * len(groups)
        self._group_candidate_warnings = [
            MULTI_CANDIDATE_WARNING if len(group.candidates) > 1 else None
            for group in groups
        ]
        self._group_recognition_warnings = [group.warning for group in groups]
        self._group_empty = [not group.candidates for group in groups]
        self._current_chars = [
            group.candidates[0].char if group.candidates else None
            for group in groups
        ]
        if not groups:
            self.candidate_panel.set_state(
                CandidatePanelState.FAILED,
                "本地无候选，请重新书写",
            )
            self.result_panel.set_group_states([], self._query_mode)
            self.result_panel.clear_word()
            self._refresh_status()
            return
        self.candidate_panel.set_groups(groups, self._query_mode)
        self.candidate_panel.set_busy(False)
        self.result_panel.set_group_states(
            [
                GroupResultView(
                    index,
                    GroupStatus.EMPTY if not group.candidates else GroupStatus.PENDING,
                )
                for index, group in enumerate(groups)
            ],
            self._query_mode,
        )
        self._favorite_chars, favorite_warning = self._load_favorite_chars()
        self.result_panel.set_favorite_chars(self._favorite_chars)
        if favorite_warning:
            self._group_recognition_warnings = [
                _combine_warnings(warning, favorite_warning)
                for warning in self._group_recognition_warnings
            ]
        self._refresh_status()
        for index, group in enumerate(groups):
            if group.candidates:
                self._start_group_lookup(
                    index,
                    group.candidates[0].char,
                    group.group.source_png,
                    auto=True,
                )
        self._refresh_word()

    def _reset_multi_result(self) -> None:
        self._current_text = None
        self._visible_chars = []
        self._single_candidate_warning = None
        self._char_view_expanded = False
        self._char_view_loaded = False
        self._group_generations = []
        self._group_candidate_warnings = []
        self._group_recognition_warnings = []
        self._group_empty = []
        self._current_chars = []
        self._query_token += 1
        self._word_generation += 1
        self._cancel_word_worker()
        for worker in self._group_workers.values():
            worker.cancel()
        self._group_workers.clear()
        self.result_panel.set_group_states([], RecognitionMode.MULTI)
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
        self.result_panel.set_favorite_chars(self._favorite_chars)
        candidates: list[TextCandidate] = list(result.candidates)
        self.candidate_panel.set_text_candidates(candidates)

        if not candidates:
            self._reset_multi_result()
            self.statusBar().showMessage("无本地候选，请手动输入")
            return

        top = candidates[0].text
        visible = visible_chars(top)
        warning = (
            MULTI_CANDIDATE_WARNING
            if len(visible) == 1 and len(candidates) > 1
            else None
        )
        self._apply_multi_text(top, warning)
        if favorite_warning:
            self.statusBar().showMessage(favorite_warning)

    def _on_text_candidate_selected(self, text: str) -> None:
        if self._query_mode != RecognitionMode.MULTI:
            return
        self._apply_multi_text(text)

    def _on_text_manual_submitted(self, text: str) -> None:
        if self._query_mode != RecognitionMode.MULTI:
            return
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
            self.result_panel.set_group_states([], RecognitionMode.MULTI)
            self.result_panel.clear_word()
            self.statusBar().showMessage("没有可查询的文字")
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
        self._group_candidate_warnings = [None] * len(chars)
        self._group_recognition_warnings = [None] * len(chars)
        self._group_empty = [False] * len(chars)
        self._current_chars = list(chars)
        self.result_panel.set_group_states(
            [
                GroupResultView(index, GroupStatus.PENDING)
                for index in range(len(chars))
            ],
            RecognitionMode.SINGLE,
        )
        for index, char in enumerate(chars):
            self._start_group_lookup(index, char, self._query_png, auto=True)
        self._refresh_multi_status()

    def _refresh_multi_status(self) -> None:
        if self._single_candidate_warning:
            self.statusBar().showMessage(self._single_candidate_warning)
            return
        if not self._current_text:
            self.statusBar().showMessage("本地无候选，请重新书写")
            return
        if not self._visible_chars:
            self.statusBar().showMessage("没有可查询的文字")
            return
        if self._char_view_expanded and self._group_generations:
            total = len(self._group_generations)
            items = [self.result_panel.item_at(index) for index in range(total)]
            ready = sum(1 for item in items if item is not None and item.ok())
            failures = sum(1 for item in items if item is not None and not item.ok())
            pending = total - ready - failures
            if pending:
                self.statusBar().showMessage(f"逐字查询中… {ready}/{total}")
            elif failures:
                self.statusBar().showMessage(f"完成 {ready} 个字，{failures} 个失败")
            else:
                self.statusBar().showMessage(f"完成 {ready} 个字")
            return
        if len(self._visible_chars) == 1:
            item = self.result_panel.item_at(0)
            if item is None:
                self.statusBar().showMessage("查询中…")
            elif item.ok():
                self.statusBar().showMessage(f"完成「{self._visible_chars[0]}」")
            else:
                message = getattr(item.error, "message", None) or "查询失败"
                self.statusBar().showMessage(message)
            return
        status = self.result_panel.word_status
        if status is WordStatus.PENDING:
            self.statusBar().showMessage("查询词语…")
        elif status is WordStatus.READY:
            self.statusBar().showMessage(f"完成「{self._current_text}」")
        elif status is WordStatus.NOT_FOUND:
            self.statusBar().showMessage("词语未收录，可逐字查看")
        elif status is WordStatus.ERROR:
            self.statusBar().showMessage("词语查询失败，可逐字查看")
        else:
            self.statusBar().showMessage("准备就绪")

    def _on_char_view_requested(self) -> None:
        if self._query_mode is not RecognitionMode.MULTI:
            return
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

    def _on_group_selected(self, index: int, char: str) -> None:
        if not 0 <= index < len(self._group_generations):
            return
        if not 0 <= index < len(self.candidate_panel.group_widgets):
            return
        if index < len(self._group_candidate_warnings):
            self._group_candidate_warnings[index] = None
        if index < len(self._current_chars):
            self._current_chars[index] = char
        source_png = self.candidate_panel.group_widgets[index].source_png
        self._start_group_lookup(index, char, source_png, auto=False)
        self._refresh_word()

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
        if index < len(self._group_empty):
            self._group_empty[index] = False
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
        candidate_warning = (
            self._group_candidate_warnings[index]
            if index < len(self._group_candidate_warnings)
            else None
        )
        combined_warning = _combine_warnings(item.warning, candidate_warning)
        if combined_warning != item.warning:
            item = replace(item, warning=combined_warning)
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

    def _refresh_word(self) -> None:
        if self._query_mode == RecognitionMode.MULTI:
            return
        if self.mode_single.isChecked() or self._query_mode != RecognitionMode.MULTI:
            self._word_generation += 1
            self._cancel_word_worker()
            self.result_panel.clear_word()
            return
        if len(self._current_chars) < 2 or any(
            char is None for char in self._current_chars
        ):
            self._word_generation += 1
            self._cancel_word_worker()
            self.result_panel.set_word_status(WordStatus.WAITING)
            return
        word = "".join(char for char in self._current_chars if char is not None)
        self._word_generation += 1
        generation = self._word_generation
        self._cancel_word_worker()
        if self.word_dictionary is None:
            self.result_panel.set_word_status(WordStatus.ERROR)
            return
        self.result_panel.set_word_status(WordStatus.PENDING)
        worker = WordLookupWorker(self.word_dictionary, generation, word)
        worker.resultReady.connect(self._on_word_result)
        worker.failed.connect(self._on_word_failed)
        worker.finished.connect(lambda w=worker: self._on_word_finished(w))
        self._word_worker = worker
        worker.start()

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
        self, worker: GroupRecognitionWorker | TextRecognitionWorker
    ) -> None:
        if worker is not self._recognition_worker:
            return
        self._recognition_worker = None
        self.query_button.setEnabled(True)

    def _on_recognition_failed(
        self,
        worker: GroupRecognitionWorker | TextRecognitionWorker,
        token: int,
        error: Any,
    ) -> None:
        if token != self._query_token or worker is not self._recognition_worker:
            return
        self._recognition_worker = None
        self.query_button.setEnabled(True)
        message = getattr(error, "message", str(error))
        display_message = message or FAILED_PLACEHOLDER
        self.candidate_panel.set_state(
            CandidatePanelState.FAILED, message or None
        )
        if self._query_mode == RecognitionMode.MULTI:
            self._reset_multi_result()
        else:
            self._group_generations = []
            self._group_candidate_warnings = []
            self._group_recognition_warnings = []
            self._group_empty = []
            self._word_generation += 1
            self._cancel_word_worker()
            self._current_chars.clear()
            self.result_panel.set_group_states([], self._query_mode)
            self.result_panel.clear_word()
        if self._query_mode == RecognitionMode.MULTI:
            self.statusBar().showMessage(display_message)
            return
        self.statusBar().showMessage(display_message)
        self._show_failure("识别失败", display_message)

    def _group_label(self, index: int) -> str:
        if self._query_mode == RecognitionMode.MULTI:
            return f"第 {index + 1} 字"
        return ""

    def _refresh_status(self) -> None:
        if self._query_mode == RecognitionMode.MULTI:
            self._refresh_multi_status()
            return
        total = len(self._group_generations)
        items = [self.result_panel.item_at(index) for index in range(total)]
        failures = [
            (index, item)
            for index, item in enumerate(items)
            if item is not None and not item.ok()
        ]
        warnings: list[str] = []
        for item in items:
            if item is not None and item.warning:
                warnings.append(item.warning)
        for index in range(total):
            if index < len(self._group_recognition_warnings):
                warning = self._group_recognition_warnings[index]
                if warning:
                    warnings.append(warning)
        if failures:
            succeeded = [
                item for item in items if item is not None and item.ok()
            ]
            if succeeded:
                self.statusBar().showMessage(
                    f"完成 {len(succeeded)} 个字，{len(failures)} 个失败"
                )
            elif len(failures) == 1:
                index, item = failures[0]
                message = getattr(item.error, "message", None) or "查询失败"
                label = self._group_label(index)
                prefix = f"{label}" if label else ""
                self.statusBar().showMessage(f"{prefix}查询失败：{message}")
            else:
                self.statusBar().showMessage(f"{len(failures)} 个字查询失败")
            return
        if warnings:
            self.statusBar().showMessage("；".join(dict.fromkeys(warnings)))
            return
        ready = [item for item in items if item is not None]
        empty_count = sum(
            1
            for index, item in enumerate(items)
            if item is None
            and index < len(self._group_empty)
            and self._group_empty[index]
        )
        pending_count = total - len(ready) - empty_count
        if ready:
            if pending_count and empty_count:
                status = (
                    f"完成 {len(ready)}/{total} 个字，"
                    "其余查询中或等待手动输入"
                )
            elif pending_count:
                status = f"完成 {len(ready)}/{total} 个字，其余查询中"
            elif empty_count:
                status = f"完成 {len(ready)}/{total} 个字，其余等待手动输入"
            else:
                status = f"完成 {len(ready)} 个字"
            self.statusBar().showMessage(status)
            return
        if total:
            if pending_count:
                self.statusBar().showMessage("查询中…")
            elif empty_count:
                self.statusBar().showMessage("等待手动输入")
            else:
                self.statusBar().showMessage("查询完成")
            return
        self.statusBar().showMessage("本地无候选，请重新书写")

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

    def _show_failure(self, title: str, message: str) -> None:
        QMessageBox.warning(self, title, message)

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
            self._group_candidate_warnings.append(None)
            self._group_recognition_warnings.append(None)
            self._group_empty.append(False)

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
            GroupLookupWorker
            | GroupRecognitionWorker
            | TextRecognitionWorker
            | WordLookupWorker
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


def _combine_warnings(*warnings: str | None) -> str | None:
    combined: list[str] = []
    for warning in warnings:
        if warning and warning not in combined:
            combined.append(warning)
    return "；".join(combined) if combined else None
