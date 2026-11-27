import time
from collections.abc import Callable
from functools import partial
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
    QTabWidget,
    QVBoxLayout,
    QWidget,
)

from mobian.core.errors import LocalMultiRecognitionError
from mobian.core.models import Candidate, Stroke
from mobian.core.validation import ModelOutputError, normalize_char
from mobian.infra.llm_client import LLMClient, LLMConfig
from mobian.infra.timing import log_timing
from mobian.infra.tsv_repository import TSVRepository
from mobian.services.lookup_service import LookupItem, LookupService, TooManySegmentsError
from mobian.services.notebook_service import NotebookService
from mobian.ui.candidate_panel import CandidatePanel
from mobian.ui.canvas import Canvas
from mobian.ui.notebook_view import NotebookView
from mobian.ui.result_panel import ResultPanel
from mobian.ui.settings_dialog import SettingsDialog
from mobian.ui.worker import LookupWorker, RecognitionWorker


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
        self._items: list[LookupItem] = []
        self._worker: LookupWorker | RecognitionWorker | None = None
        self._query_png: bytes | None = None
        self._query_strokes: list[Stroke] | None = None
        self._query_mode = "single"
        self._multi_failed_png: bytes | None = None
        self._candidates: list[Candidate] = []
        self._favorite_chars: set[str] = set()
        self._model_pending = False
        self.setWindowTitle("mobian 生僻字查询")
        self.resize(900, 700)

        self.canvas = Canvas()
        self.mode_single = QRadioButton("单字")
        self.mode_multi = QRadioButton("多字")
        self.mode_single.setChecked(True)
        self.query_button = QPushButton("查询")
        self.model_fallback_button = QPushButton("模型识别")
        self.model_fallback_button.setEnabled(False)
        self.model_fallback_button.setToolTip("多字本地识别失败后可手动使用模型识别")
        self.clear_button = QPushButton("清空")
        self.settings_button = QPushButton("设置")
        self.query_button.clicked.connect(self._on_query)
        self.model_fallback_button.clicked.connect(self._on_multi_model_requested)
        self.clear_button.clicked.connect(self._on_clear)
        self.settings_button.clicked.connect(self._open_settings)

        self.candidate_panel = CandidatePanel()
        self.candidate_panel.candidateSelected.connect(self._on_candidate_selected)
        self.candidate_panel.manualSubmitted.connect(self._on_candidate_selected)
        self.candidate_panel.modelRequested.connect(self._on_model_requested)
        self.candidate_panel.setVisible(False)
        self._sync_model_availability()

        self.result_panel = ResultPanel()
        self.result_panel.favoriteRequested.connect(self._on_favorite)
        self.result_panel.unfavoriteRequested.connect(self._on_unfavorite)
        self.result_panel.relookupRequested.connect(self._on_relookup)
        self.result_panel.retryRequested.connect(self._on_retry)
        self.notebook_view = NotebookView(notebook_service)

        mode_row = QHBoxLayout()
        mode_row.addWidget(self.mode_single)
        mode_row.addWidget(self.mode_multi)
        mode_row.addWidget(self.query_button)
        mode_row.addWidget(self.model_fallback_button)
        mode_row.addWidget(self.clear_button)
        mode_row.addWidget(self.settings_button)

        left = QWidget()
        left_layout = QVBoxLayout(left)
        left_layout.addWidget(self.canvas, 3)
        left_layout.addLayout(mode_row)
        left_layout.addWidget(self.candidate_panel)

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

    def _sync_model_availability(self) -> None:
        configured = self.settings_service.is_configured()
        self.candidate_panel.set_model_available(configured)
        self.model_fallback_button.setEnabled(
            configured and self._multi_failed_png is not None
        )
        if configured:
            self.model_fallback_button.setToolTip(
                "多字本地识别失败后可手动使用模型识别"
            )
        else:
            self.model_fallback_button.setToolTip("请先在设置中配置模型")

    def _on_tab_changed(self, index: int) -> None:
        if index == self._notebook_tab:
            self.notebook_view.refresh()

    def _reset_multi_failed(self) -> None:
        self._multi_failed_png = None
        self.model_fallback_button.setEnabled(False)

    def _on_clear(self) -> None:
        if isinstance(self._worker, RecognitionWorker):
            self._worker.cancel()
            self._worker = None
            self._model_pending = False
            self.candidate_panel.set_model_pending(False)
            self.candidate_panel.set_busy(False)
            self.query_button.setEnabled(True)
        self.canvas.clear()
        self.candidate_panel.clear()
        self.candidate_panel.setVisible(False)
        self._query_mode = "single"
        self._query_png = None
        self._query_strokes = None
        self._reset_multi_failed()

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
            LLMClient(LLMConfig(settings.base_url, settings.model, settings.api_key)),
            local_lookup=notebook_service.find_complete_row,
            local_recognizer=self.local_recognizer,
            dictionary=self.dictionary,
        )
        self.notebook_view.notebook_service = notebook_service
        self.notebook_view.refresh()
        self._sync_model_availability()
        self.statusBar().showMessage("设置已保存")

    def _launch(
        self,
        worker: LookupWorker,
        on_items: Callable[[list[LookupItem]], None],
        on_failed: Callable[[Any], None],
    ) -> None:
        worker.itemsReady.connect(
            lambda items, w=worker: self._on_worker_items(w, items, on_items)
        )
        worker.failed.connect(
            lambda error, w=worker: self._on_worker_failed(w, on_failed, error)
        )
        worker.finished.connect(lambda w=worker: self._on_finished(w))
        self._worker = worker
        self.query_button.setEnabled(False)
        worker.start()

    def _on_worker_items(
        self,
        worker: LookupWorker,
        items: list[LookupItem],
        on_items: Callable[[list[LookupItem]], None],
    ) -> None:
        if worker is not self._worker:
            return
        on_items(items)

    def _on_worker_failed(
        self,
        worker: LookupWorker,
        on_failed: Callable[[Any], None],
        error: Any,
    ) -> None:
        if worker is not self._worker:
            return
        try:
            on_failed(error)
        finally:
            if self._worker is worker:
                self._worker = None
                self.query_button.setEnabled(True)
                self.candidate_panel.set_busy(False)
                self._model_pending = False
                self.candidate_panel.set_model_pending(False)

    def _launch_recognition(self, worker: RecognitionWorker, png: bytes) -> None:
        self._query_png = png
        worker.localCandidatesReady.connect(
            lambda result, w=worker: self._on_local_candidates(w, result)
        )
        worker.modelStarted.connect(
            lambda w=worker: self._on_model_started(w)
        )
        worker.candidatesReady.connect(
            lambda result, w=worker: self._on_candidates(w, result)
        )
        worker.failed.connect(
            lambda error, w=worker: self._on_worker_failed(
                w, partial(self._show_failure, "识别失败"), error
            )
        )
        worker.finished.connect(lambda w=worker: self._on_finished(w))
        self._worker = worker
        self.query_button.setEnabled(False)
        self.candidate_panel.set_busy(True)
        worker.start()

    def _on_local_candidates(self, worker: RecognitionWorker, result: Any) -> None:
        if worker is not self._worker:
            return
        self._items = []
        self._candidates = list(result.candidates)
        self.result_panel.set_items([])
        self.candidate_panel.set_candidates(result.candidates)
        self.candidate_panel.setVisible(True)
        self.candidate_panel.set_busy(False)
        self._sync_model_availability()
        if result.warning:
            self.statusBar().showMessage(result.warning)
        elif result.candidates:
            self.statusBar().showMessage("本地候选已显示，请选择或点击模型再找找")
        else:
            self.statusBar().showMessage("本地无候选，可手动输入或点击模型再找找")

    def _on_model_started(self, worker: RecognitionWorker) -> None:
        if worker is not self._worker:
            return
        self._model_pending = True
        self.candidate_panel.set_model_pending(True)
        self.candidate_panel.set_busy(False)
        timeout = getattr(self.lookup_service, "manual_model_timeout", 60.0)
        if self._candidates:
            self.statusBar().showMessage(
                f"本地候选已显示，模型补充中（最长 {timeout:g} 秒）"
            )
        else:
            self.statusBar().showMessage(f"模型识别中（最长 {timeout:g} 秒）")

    def _on_candidates(self, worker: RecognitionWorker, result: Any) -> None:
        if worker is not self._worker:
            return
        self._model_pending = False
        self.candidate_panel.set_model_pending(False)
        self._items = []
        self._candidates = list(result.candidates)
        self.result_panel.set_items([])
        self.candidate_panel.set_candidates(result.candidates)
        self.candidate_panel.setVisible(True)
        self._sync_model_availability()
        if result.warning:
            self.statusBar().showMessage(result.warning)
        else:
            self.statusBar().showMessage(
                f"识别到 {len(result.candidates)} 个候选，请选择或手动输入"
            )

    def _cancel_model_supplement(self) -> None:
        worker = self._worker
        if isinstance(worker, RecognitionWorker):
            worker.cancel()
        self._worker = None
        self._model_pending = False
        self.candidate_panel.set_model_pending(False)
        self.candidate_panel.set_busy(False)
        self.query_button.setEnabled(True)
        self.statusBar().showMessage("已取消模型补充")

    def _on_candidate_selected(self, char: str) -> None:
        worker = self._worker
        if isinstance(worker, RecognitionWorker):
            self._cancel_model_supplement()
        elif worker is not None:
            self.statusBar().showMessage("请等待当前查询完成")
            return
        source_png = self._query_png
        service = self.lookup_service
        self.candidate_panel.set_busy(True)
        worker = LookupWorker(
            service,
            job=lambda: [service.lookup_confirmed(char, source_png)],
        )
        self._launch(worker, self._on_items, partial(self._show_failure, "查询失败"))

    def _on_query(self) -> None:
        mode = "multi" if self.mode_multi.isChecked() else "single"
        started = time.perf_counter()
        png = self.canvas.render_png()
        log_timing(
            "render",
            (time.perf_counter() - started) * 1000,
            mode=mode,
            bytes=len(png),
        )
        if not png:
            self.statusBar().showMessage("请先在画布上写字")
            return
        if self._worker is not None:
            return
        self._query_mode = mode
        self._reset_multi_failed()
        if mode == "multi":
            self._query_png = png
            self._items = []
            self._candidates = []
            self.result_panel.set_items([])
            self.candidate_panel.clear()
            self.candidate_panel.setVisible(False)
            self._query_strokes = None
            worker = LookupWorker(
                self.lookup_service,
                png,
                mode,
                strokes=list(self.canvas.strokes),
                canvas_size=(self.canvas.width(), self.canvas.height()),
            )
            self._launch(worker, self._on_items, self._on_failed)
            return
        self.candidate_panel.clear()
        self.candidate_panel.setVisible(False)
        self._candidates = []
        self._query_strokes = list(self.canvas.strokes)
        recognition_worker = RecognitionWorker(
            self.lookup_service, png, strokes=self._query_strokes
        )
        self._launch_recognition(recognition_worker, png)

    def _on_model_requested(self) -> None:
        if self._model_pending and isinstance(self._worker, RecognitionWorker):
            self._cancel_model_supplement()
            return
        if self._worker is not None:
            self.statusBar().showMessage("请等待当前查询完成")
            return
        if self._query_png is None:
            self.statusBar().showMessage("请先书写并识别后再使用模型")
            return
        if not self.settings_service.is_configured():
            self.statusBar().showMessage("请先在设置中配置模型端点")
            return
        worker = RecognitionWorker(
            self.lookup_service,
            self._query_png,
            existing_candidates=self._candidates,
        )
        self._launch_recognition(worker, self._query_png)

    def _on_multi_model_requested(self) -> None:
        if self._worker is not None:
            self.statusBar().showMessage("请等待当前查询完成")
            return
        if not self.settings_service.is_configured():
            self.statusBar().showMessage("请先在设置中配置模型端点")
            return
        png = self._multi_failed_png
        if png is None:
            return
        service = self.lookup_service
        self.model_fallback_button.setEnabled(False)
        worker = LookupWorker(
            service, job=lambda: service.lookup_multi_with_model(png)
        )
        self._launch(
            worker, self._on_multi_model_items, self._on_multi_model_failed
        )

    def _on_multi_model_items(self, items: list[LookupItem]) -> None:
        self._on_items(items)
        self._reset_multi_failed()

    def _on_multi_model_failed(self, error: Any) -> None:
        message = getattr(error, "message", None) or str(error)
        self.statusBar().showMessage(f"模型识别失败：{message}")
        if self._multi_failed_png is not None and self.settings_service.is_configured():
            self.model_fallback_button.setEnabled(True)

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

    def _on_items(self, items: list[LookupItem]) -> None:
        self._items = items
        self._favorite_chars, favorite_warning = self._load_favorite_chars()
        self.result_panel.set_items(items, favorite_chars=self._favorite_chars)
        failed = [item for item in items if not item.ok()]
        if failed:
            succeeded = len(items) - len(failed)
            if succeeded:
                self.statusBar().showMessage(f"完成 {succeeded} 个字，{len(failed)} 个失败")
            else:
                message = getattr(failed[0].error, "message", None) or "查询失败"
                self.statusBar().showMessage(f"查询失败：{message}")
        else:
            warnings = [item.warning for item in items if item.warning]
            if warnings:
                self.statusBar().showMessage(warnings[0])
            else:
                self.statusBar().showMessage(f"完成 {len(items)} 个字")
        if favorite_warning:
            self.statusBar().showMessage(f"{favorite_warning}；结果仍可查看")

    def _on_item_replaced(self, index: int, items: list[LookupItem], message: str) -> None:
        if not items or not 0 <= index < len(self._items):
            return
        item = items[0]
        self._items[index] = item
        self.result_panel.replace_item(index, item)
        if not item.ok():
            error_message = getattr(item.error, "message", None) or "查询失败"
            self.statusBar().showMessage(f"{message}失败：{error_message}")
            return
        if item.warning:
            self.statusBar().showMessage(item.warning)
            return
        self.statusBar().showMessage(message)

    def _show_failure(self, title: str, error: Any) -> None:
        QMessageBox.warning(self, title, getattr(error, "message", str(error)))

    def _on_failed(self, error: Any) -> None:
        if isinstance(error, LocalMultiRecognitionError) and self._query_mode == "multi":
            self._items = []
            self.result_panel.set_items([])
            self.statusBar().showMessage(error.message)
            self._multi_failed_png = self._query_png
            self._sync_model_availability()
            return
        if isinstance(error, TooManySegmentsError):
            if not self._confirm_excessive(error.count):
                self.statusBar().showMessage("已取消逐字查询")
                return
            worker = LookupWorker(self.lookup_service, segments=error.segments)
            self._launch(worker, self._on_items, partial(self._show_failure, "逐字查询失败"))
            return
        self._show_failure("查询失败", error)

    def _confirm_excessive(self, count: int) -> bool:
        answer = QMessageBox.question(
            self,
            "切分过碎",
            f"检测到 {count} 段，可能是切分过碎。继续逐字查询吗？",
        )
        return answer == QMessageBox.StandardButton.Yes

    def _on_finished(self, worker: LookupWorker | RecognitionWorker) -> None:
        if worker is not self._worker:
            return
        self._worker = None
        self.query_button.setEnabled(True)
        self.candidate_panel.set_busy(False)
        self._model_pending = False
        self.candidate_panel.set_model_pending(False)
        self._sync_model_availability()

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

    def _on_relookup(self, index: int, char: str) -> None:
        try:
            char = normalize_char(char)
        except ModelOutputError as exc:
            QMessageBox.warning(self, "字无效", exc.message)
            return
        if self._worker is not None:
            self.statusBar().showMessage("请等待当前查询完成")
            return
        if not 0 <= index < len(self._items):
            return
        source_png = self._items[index].source_png
        service = self.lookup_service
        worker = LookupWorker(
            service,
            job=lambda: [service.relookup_item(char, source_png)],
        )
        self._launch(
            worker,
            lambda items: self._on_item_replaced(index, items, f"已按“{char}”重查"),
            partial(self._show_failure, "重查失败"),
        )

    def _on_retry(self, index: int) -> None:
        if self._worker is not None:
            self.statusBar().showMessage("请等待当前查询完成")
            return
        if not 0 <= index < len(self._items):
            return
        item = self._items[index]
        confirmed_char = item.confirmed_char
        if confirmed_char is None:
            self.statusBar().showMessage("无法重试，请重新书写或手动输入")
            return
        source_png = item.source_png
        service = self.lookup_service

        def job() -> list[LookupItem]:
            return [service.lookup_confirmed(confirmed_char, source_png)]

        worker = LookupWorker(service, job=job)
        self._launch(
            worker,
            lambda items: self._on_item_replaced(index, items, "已重试"),
            partial(self._show_failure, "重试失败"),
        )

    def closeEvent(self, event: QCloseEvent) -> None:
        if self._worker is not None:
            self._worker.cancel()
            self._worker.wait(2.0)
        super().closeEvent(event)

