from PySide6.QtWidgets import QPushButton, QTableWidget, QTableWidgetItem, QVBoxLayout, QWidget

from mobian.services.notebook_service import NotebookService


class NotebookView(QWidget):
    def __init__(self, notebook_service: NotebookService, parent: QWidget | None = None) -> None:
        super().__init__(parent)
        self.notebook_service = notebook_service
        self.table = QTableWidget(0, 3)
        self.table.setHorizontalHeaderLabels(["字", "拼音", "更新时间"])
        self.refresh_button = QPushButton("刷新")
        self.refresh_button.clicked.connect(self.refresh)
        layout = QVBoxLayout(self)
        layout.addWidget(self.refresh_button)
        layout.addWidget(self.table)

    def refresh(self) -> None:
        rows: list[dict[str, str]] = self.notebook_service.list_rows()
        self.table.setRowCount(len(rows))
        for row_index, row in enumerate(rows):
            for column, key in enumerate(("字", "拼音", "更新时间")):
                self.table.setItem(row_index, column, QTableWidgetItem(row.get(key, "")))
