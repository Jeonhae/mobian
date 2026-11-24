from PySide6.QtCore import Qt, Signal
from PySide6.QtGui import QResizeEvent, QShowEvent
from PySide6.QtWidgets import (
    QGroupBox,
    QHBoxLayout,
    QLabel,
    QLineEdit,
    QPlainTextEdit,
    QPushButton,
    QScrollArea,
    QVBoxLayout,
    QWidget,
)

from mobian.core.models import TSV_HEADER
from mobian.services.lookup_service import LookupItem

LONG_FIELDS = {"同音字", "现代义项", "文言语境例句", "异体通假"}


class FieldEditor(QPlainTextEdit):
    def __init__(self, text: str = "", parent: QWidget | None = None) -> None:
        super().__init__(text, parent)
        self.setLineWrapMode(QPlainTextEdit.LineWrapMode.WidgetWidth)
        self.setHorizontalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAlwaysOff)
        self.setVerticalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAsNeeded)
        self.setTabChangesFocus(True)
        self._line_height = self.fontMetrics().lineSpacing()
        self._min_height = self._line_height + 2 * self.frameWidth() + 8
        self._max_height = self._line_height * 8 + 2 * self.frameWidth() + 8
        self.textChanged.connect(self._fit_height)
        self._fit_height()

    def _fit_height(self) -> None:
        line_count = int(self.document().size().height())
        content_height = line_count * self._line_height + 2 * self.frameWidth() + 8
        target = max(self._min_height, min(self._max_height, content_height))
        if self.minimumHeight() != target or self.maximumHeight() != target:
            self.setFixedHeight(target)

    def resizeEvent(self, event: QResizeEvent) -> None:
        super().resizeEvent(event)
        if hasattr(self, "_line_height"):
            self._fit_height()

    def showEvent(self, event: QShowEvent) -> None:
        super().showEvent(event)
        self._fit_height()

    def text(self) -> str:
        return self.toPlainText()

    def setText(self, text: str) -> None:
        self.setPlainText(text)


class ResultCard(QGroupBox):
    _SOURCE_TEXT = {
        "local": "来源：本地生词本",
        "authoritative+model": "来源：权威字库 + 模型解释",
        "authoritative": "来源：权威字库（模型解释失败）",
        "model-unverified": "来源：模型解释（未校验）",
        "model": "来源：模型",
    }

    def __init__(self, item: LookupItem, index: int, panel: "ResultPanel") -> None:
        super().__init__(f"结果 {index + 1}")
        self.index = index
        self.panel = panel
        self.fields: dict[str, QLineEdit | QPlainTextEdit] = {}
        self.source_label: QLabel | None = None
        layout = QVBoxLayout(self)
        row = item.display_row()
        if row:
            for column in TSV_HEADER:
                if column in LONG_FIELDS:
                    field: QLineEdit | QPlainTextEdit = FieldEditor(row.get(column, ""))
                else:
                    line_field = QLineEdit(row.get(column, ""))
                    line_field.setReadOnly(column == "更新时间")
                    field = line_field
                self.fields[column] = field
                layout.addWidget(QLabel(column))
                layout.addWidget(field)
            if item.source is not None:
                self.source_label = QLabel(self._source_text(item.source))
                layout.addWidget(self.source_label)
            buttons = QHBoxLayout()
            relookup = QPushButton("按字重查")
            relookup.clicked.connect(lambda: panel.request_relookup(index))
            buttons.addWidget(relookup)
            layout.addLayout(buttons)
        else:
            layout.addWidget(QLabel(f"失败：{item.error.message if item.error else '未知错误'}"))
            retry = QPushButton("重试")
            retry.clicked.connect(lambda: panel.request_retry(index))
            layout.addWidget(retry)

    def _source_text(self, source: str) -> str:
        return self._SOURCE_TEXT.get(source, f"来源：{source}")


def _field_text(field: QLineEdit | QPlainTextEdit) -> str:
    return field.text() if isinstance(field, QLineEdit) else field.toPlainText()


class ResultPanel(QWidget):
    saveRequested = Signal(list)
    cancelRequested = Signal()
    relookupRequested = Signal(int, str)
    retryRequested = Signal(int)

    def __init__(self, parent: QWidget | None = None) -> None:
        super().__init__(parent)
        self._items: list[LookupItem] = []
        self._cards: list[ResultCard] = []
        self._layout = QVBoxLayout(self)
        self._scroll = QScrollArea()
        self._scroll.setWidgetResizable(True)
        self._scroll.setHorizontalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAlwaysOff)
        self._container = QWidget()
        self._cards_layout = QVBoxLayout(self._container)
        self._scroll.setWidget(self._container)
        self._layout.addWidget(self._scroll)
        buttons = QHBoxLayout()
        self.save_button = QPushButton("保存全部成功项")
        self.cancel_button = QPushButton("取消")
        self.save_button.clicked.connect(lambda: self.saveRequested.emit(self.edited_rows()))
        self.cancel_button.clicked.connect(self.cancelRequested.emit)
        buttons.addWidget(self.save_button)
        buttons.addWidget(self.cancel_button)
        self._layout.addLayout(buttons)

    def set_items(self, items: list[LookupItem]) -> None:
        self._items = items
        while self._cards_layout.count():
            layout_item = self._cards_layout.takeAt(0)
            widget = layout_item.widget() if layout_item is not None else None
            if widget:
                widget.deleteLater()
        self._cards = []
        for index, item in enumerate(items):
            card = ResultCard(item, index, self)
            self._cards.append(card)
            self._cards_layout.addWidget(card)

    def replace_item(self, index: int, item: LookupItem) -> None:
        if not 0 <= index < len(self._items):
            return
        old_card = self._cards[index]
        self._cards_layout.removeWidget(old_card)
        old_card.deleteLater()
        self._items[index] = item
        card = ResultCard(item, index, self)
        self._cards[index] = card
        self._cards_layout.insertWidget(index, card)

    def set_edited_char(self, index: int, char: str) -> None:
        field = self._cards[index].fields["字"]
        if isinstance(field, QLineEdit):
            field.setText(char)

    def request_relookup(self, index: int) -> None:
        field = self._cards[index].fields["字"]
        char = field.text().strip() if isinstance(field, QLineEdit) else ""
        self.relookupRequested.emit(index, char)

    def request_retry(self, index: int) -> None:
        self.retryRequested.emit(index)

    def edited_rows(self) -> list[dict[str, str]]:
        rows = []
        for item, card in zip(self._items, self._cards, strict=True):
            if item.ok():
                rows.append({column: _field_text(field) for column, field in card.fields.items()})
        return rows
