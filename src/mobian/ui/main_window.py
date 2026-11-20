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

from mobian.infra.llm_client import LLMClient, LLMConfig
from mobian.services.lookup_service import LookupItem, LookupService, TooManySegmentsError
from mobian.ui.canvas import Canvas
from mobian.ui.notebook_view import NotebookView
from mobian.ui.result_panel import ResultPanel
from mobian.ui.settings_dialog import SettingsDialog
from mobian.ui.worker import LookupWorker


class MainWindow(QMainWindow):
    def __init__(
        self,
        settings_service: Any,
        lookup_service: Any,
        notebook_service: Any,
        parent: QWidget | None = None,
    ) -> None:
        super().__init__(parent)
        self.settings_service = settings_service
        self.lookup_service = lookup_service
        self.notebook_service = notebook_service
        self._items: list[LookupItem] = []
        self._worker: LookupWorker | None = None
        self.setWindowTitle("mobian 生僻字查询")
        self.resize(900, 700)

        self.canvas = Canvas()
        self.mode_single = QRadioButton("单字")
        self.mode_multi = QRadioButton("多字")
        self.mode_single.setChecked(True)
        self.query_button = QPushButton("查询")
        self.clear_button = QPushButton("清空")
        self.settings_button = QPushButton("设置")
        self.query_button.clicked.connect(self._on_query)
        self.clear_button.clicked.connect(self.canvas.clear)
        self.settings_button.clicked.connect(self._open_settings)

        self.result_panel = ResultPanel()
        self.result_panel.saveRequested.connect(self._on_save)
        self.result_panel.relookupRequested.connect(self._on_relookup)
        self.result_panel.retryRequested.connect(self._on_retry)
        self.notebook_view = NotebookView(notebook_service)

        mode_row = QHBoxLayout()
        mode_row.addWidget(self.mode_single)
        mode_row.addWidget(self.mode_multi)
        mode_row.addWidget(self.query_button)
        mode_row.addWidget(self.clear_button)
        mode_row.addWidget(self.settings_button)

        left = QWidget()
        left_layout = QVBoxLayout(left)
        left_layout.addWidget(self.canvas, 3)
        left_layout.addLayout(mode_row)

        tabs = QTabWidget()
        tabs.addTab(self.result_panel, "查询结果")
        tabs.addTab(self.notebook_view, "生词本")

        central = QWidget()
        layout = QHBoxLayout(central)
        layout.addWidget(left, 1)
        layout.addWidget(tabs, 1)
        self.setCentralWidget(central)
        self.statusBar().showMessage("准备就绪")

        if not self.settings_service.is_configured():
            self.statusBar().showMessage("请先在设置中配置模型端点")

    def _open_settings(self) -> None:
        dialog = SettingsDialog(self.settings_service, self)
        dialog.load()
        if dialog.exec() == QDialog.DialogCode.Accepted:
            self._rebuild_lookup()

    def _rebuild_lookup(self) -> None:
        settings = self.settings_service.load()
        self.lookup_service = LookupService(
            LLMClient(LLMConfig(settings.base_url, settings.model, settings.api_key))
        )
        self.statusBar().showMessage("设置已保存")

    def _on_query(self) -> None:
        png = self.canvas.render_png()
        if not png:
            self.statusBar().showMessage("请先在画布上写字")
            return
        if not self.settings_service.is_configured():
            self.statusBar().showMessage("请先在设置中配置模型端点")
            self._open_settings()
            return
        if self._worker is not None:
            return
        self.query_button.setEnabled(False)
        mode = "multi" if self.mode_multi.isChecked() else "single"
        worker = LookupWorker(self.lookup_service, png, mode)
        worker.itemsReady.connect(self._on_items)
        worker.failed.connect(self._on_failed)
        worker.finished.connect(self._on_finished)
        self._worker = worker
        worker.start()

    def _on_items(self, items: list[LookupItem]) -> None:
        self._items = items
        self.result_panel.set_items(items)
        self.statusBar().showMessage(f"完成 {len(items)} 个字")

    def _on_failed(self, error: Any) -> None:
        if isinstance(error, TooManySegmentsError) and self._confirm_excessive(error.count):
            worker = LookupWorker(self.lookup_service, segments=error.segments)
            worker.itemsReady.connect(self._on_items)
            worker.finished.connect(self._on_finished)
            self._worker = worker
            worker.start()
            return
        QMessageBox.warning(self, "查询失败", getattr(error, "message", str(error)))

    def _confirm_excessive(self, count: int) -> bool:
        answer = QMessageBox.question(
            self,
            "切分过碎",
            f"检测到 {count} 段，可能是切分过碎。继续逐字查询吗？",
        )
        return answer == QMessageBox.StandardButton.Yes

    def _on_finished(self) -> None:
        if self.sender() is not self._worker:
            return
        self._worker = None
        self.query_button.setEnabled(True)

    def _on_save(self, rows: list[dict[str, str]]) -> None:
        try:
            self.notebook_service.save_rows(rows)
            self.notebook_view.refresh()
            self.statusBar().showMessage("已保存到生词本")
        except Exception as exc:
            QMessageBox.warning(self, "保存失败", str(exc))

    def _on_relookup(self, index: int, char: str) -> None:
        if not char:
            self.statusBar().showMessage("请先填写要重查的字")
            return
        item = self._items[index]
        try:
            entry = self.lookup_service.relookup(char, item.source_png)
            self._items[index] = LookupItem(entry=entry, error=None, source_png=item.source_png)
            self.result_panel.set_items(self._items)
            self.statusBar().showMessage(f"已按“{char}”重查")
        except Exception as exc:
            QMessageBox.warning(self, "重查失败", getattr(exc, "message", str(exc)))

    def _on_retry(self, index: int) -> None:
        item = self._items[index]
        if item.source_png is None:
            return
        try:
            entry = self.lookup_service.lookup_single(item.source_png)
            self._items[index] = LookupItem(entry=entry, error=None, source_png=item.source_png)
            self.result_panel.set_items(self._items)
        except Exception as exc:
            QMessageBox.warning(self, "重试失败", getattr(exc, "message", str(exc)))

    def closeEvent(self, event: QCloseEvent) -> None:
        if self._worker is not None:
            self._worker.cancel()
            self._worker.wait(2.0)
        super().closeEvent(event)
