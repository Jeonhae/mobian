from PySide6.QtWidgets import (
    QLabel,
    QPushButton,
    QTableWidget,
    QTableWidgetItem,
    QVBoxLayout,
    QWidget,
)

from mobian.infra.tsv_repository import NotebookFormatError
from mobian.services.notebook_service import NotebookService


class NotebookView(QWidget):
    def __init__(self, notebook_service: NotebookService, parent: QWidget | None = None) -> None:
        super().__init__(parent)
        self.notebook_service = notebook_service
        self.table = QTableWidget(0, 3)
        self.table.setHorizontalHeaderLabels(["字", "拼音", "更新时间"])
        self.message = QLabel()
        self.message.setWordWrap(True)
        self.message.hide()
        self.refresh_button = QPushButton("刷新")
        self.refresh_button.clicked.connect(self.refresh)
        layout = QVBoxLayout(self)
        layout.addWidget(self.refresh_button)
        layout.addWidget(self.message)
        layout.addWidget(self.table)

    def refresh(self) -> None:
        try:
            rows: list[dict[str, str]] = self.notebook_service.list_rows()
        except NotebookFormatError as exc:
            self._show_error(str(exc))
            return
        except UnicodeDecodeError:
            self._show_error("生词本文件编码无法识别，请用 UTF-8 重新保存")
            return
        self.message.hide()
        self.table.setRowCount(len(rows))
        for row_index, row in enumerate(rows):
            for column, key in enumerate(("字", "拼音", "更新时间")):
                self.table.setItem(row_index, column, QTableWidgetItem(row.get(key, "")))

    def _show_error(self, text: str) -> None:
        self.table.setRowCount(0)
        self.message.setText(text)
        self.message.show()
