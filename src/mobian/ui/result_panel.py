import unicodedata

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

from mobian.core.dictionary import DictionaryEntry
from mobian.core.models import TSV_HEADER, RareCharEntry
from mobian.services.lookup_service import LookupItem

LONG_FIELDS = {"同音字", "现代义项", "文言语境例句", "异体通假"}
EXPLANATION_COLUMNS = ("同音字", "现代义项", "文言语境例句", "异体通假", "专名读音")
FACT_COLUMNS = ("字", "拼音", "字库释义", "结构/笔画", "来源/版本")
MISSING_DEFINITION = "字库未提供释义"
MISSING_FACT = "字库未提供"
NO_MODEL_EXPLANATION = "未采用模型解释"
ADOPTED_MODEL_SOURCE = "authoritative+model"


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


def _normalize_reading(value: str) -> str:
    return unicodedata.normalize("NFC", value).strip()


def _explanation_values(
    entry: RareCharEntry, allowed_readings: tuple[str, ...]
) -> dict[str, str]:
    allowed = {_normalize_reading(reading) for reading in allowed_readings}
    readings = [
        reading
        for reading in entry.readings
        if _normalize_reading(reading.pinyin) in allowed
    ]
    proper_name_reading = _normalize_reading(entry.proper_name_reading)
    if proper_name_reading not in allowed:
        proper_name_reading = ""
    return {
        "同音字": "；".join(
            "、".join(reading.homophones)
            for reading in readings
            if reading.homophones
        ),
        "现代义项": "；".join(
            "；".join(reading.meanings)
            for reading in readings
            if reading.meanings
        ),
        "文言语境例句": "；".join(entry.examples),
        "异体通假": "；".join(entry.variants),
        "专名读音": proper_name_reading,
    }


def _structure_text(entry: DictionaryEntry) -> str:
    parts: list[str] = []
    if entry.total_strokes is not None:
        parts.append(f"总笔画：{entry.total_strokes}")
    if entry.radical_stroke:
        parts.append(f"部首笔画：{entry.radical_stroke}")
    return "；".join(parts) if parts else MISSING_FACT


class ResultCard(QGroupBox):
    _SOURCE_TEXT = {
        "local": "来源：本地生词本",
        "authoritative+model": "来源：权威字库 + 模型解释",
        "authoritative": "来源：权威字库（未采用模型解释）",
        "model-unverified": "来源：模型解释（未校验）",
    }

    def __init__(self, item: LookupItem, index: int, panel: "ResultPanel") -> None:
        super().__init__(f"结果 {index + 1}")
        self.index = index
        self.panel = panel
        self.item = item
        self.fields: dict[str, QLineEdit | QPlainTextEdit] = {}
        self.fact_labels: dict[str, QLabel] = {}
        self.explanation_fields: dict[str, QLineEdit | QPlainTextEdit] = {}
        self.char_input: QLineEdit | None = None
        self.explanation_label: QLabel | None = None
        self.source_label: QLabel | None = None
        self.warning_label: QLabel | None = None
        layout = QVBoxLayout(self)
        if item.authoritative is not None:
            self._build_facts(layout, item)
            self._add_source_label(layout, item)
        elif item.display_row():
            self._build_fields(layout, item.display_row())
            self._add_source_label(layout, item)
            self._add_relookup(layout)
        else:
            layout.addWidget(
                QLabel(f"失败：{item.error.message if item.error else '未知错误'}")
            )
            retry = QPushButton("重试")
            retry.clicked.connect(lambda: panel.request_retry(index))
            layout.addWidget(retry)
        if item.warning:
            self.warning_label = QLabel(item.warning)
            self.warning_label.setWordWrap(True)
            layout.addWidget(self.warning_label)

    def _build_fields(self, layout: QVBoxLayout, row: dict[str, str]) -> None:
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

    def _build_facts(self, layout: QVBoxLayout, item: LookupItem) -> None:
        authoritative = item.authoritative
        assert authoritative is not None
        layout.addWidget(QLabel("字库事实（只读）"))
        self.fact_labels["字"] = QLabel(authoritative.char)
        self.fact_labels["拼音"] = QLabel(" / ".join(authoritative.readings))
        if authoritative.has_definitions:
            self.fact_labels["字库释义"] = QLabel(
                "；".join(authoritative.definitions)
            )
        else:
            self.fact_labels["字库释义"] = QLabel(MISSING_DEFINITION)
        self.fact_labels["结构/笔画"] = QLabel(_structure_text(authoritative))
        source = " ".join(
            part for part in (authoritative.source, authoritative.source_version) if part
        )
        self.fact_labels["来源/版本"] = QLabel(source or MISSING_FACT)
        for column in FACT_COLUMNS:
            label = self.fact_labels[column]
            label.setWordWrap(True)
            layout.addWidget(QLabel(column))
            layout.addWidget(label)

        correction = QHBoxLayout()
        correction.addWidget(QLabel("修正识读字"))
        self.char_input = QLineEdit(item.confirmed_char or authoritative.char)
        correction.addWidget(self.char_input)
        relookup = QPushButton("按字重查")
        relookup.clicked.connect(lambda: self.panel.request_relookup(self.index))
        correction.addWidget(relookup)
        layout.addLayout(correction)

        if item.explanation is not None and item.source == ADOPTED_MODEL_SOURCE:
            self.explanation_label = QLabel("模型解释（可编辑）")
            layout.addWidget(self.explanation_label)
            values = _explanation_values(item.explanation, authoritative.readings)
            for column in EXPLANATION_COLUMNS:
                if column in LONG_FIELDS:
                    field: QLineEdit | QPlainTextEdit = FieldEditor(values[column])
                else:
                    field = QLineEdit(values[column])
                self.explanation_fields[column] = field
                layout.addWidget(QLabel(column))
                layout.addWidget(field)
        else:
            self.explanation_label = QLabel(NO_MODEL_EXPLANATION)
            layout.addWidget(self.explanation_label)

    def _add_source_label(self, layout: QVBoxLayout, item: LookupItem) -> None:
        if item.source is not None:
            self.source_label = QLabel(self._source_text(item.source))
            layout.addWidget(self.source_label)

    def _add_relookup(self, layout: QVBoxLayout) -> None:
        buttons = QHBoxLayout()
        relookup = QPushButton("按字重查")
        relookup.clicked.connect(lambda: self.panel.request_relookup(self.index))
        buttons.addWidget(relookup)
        layout.addLayout(buttons)

    def edited_row(self) -> dict[str, str]:
        if self.item.authoritative is not None:
            authoritative = self.item.authoritative
            row = {column: "" for column in TSV_HEADER}
            row["字"] = (
                self.item.entry.char
                if self.item.entry is not None
                else authoritative.char
            )
            row["拼音"] = " / ".join(authoritative.readings)
            for column in EXPLANATION_COLUMNS:
                field = self.explanation_fields.get(column)
                row[column] = _field_text(field) if field is not None else ""
            if self.item.entry is not None:
                row["更新时间"] = self.item.entry.updated_at
            return row
        return {column: _field_text(field) for column, field in self.fields.items()}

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
        card = self._cards[index]
        if card.char_input is not None:
            card.char_input.setText(char)
            return
        field = card.fields.get("字")
        if isinstance(field, QLineEdit):
            field.setText(char)

    def request_relookup(self, index: int) -> None:
        card = self._cards[index]
        if card.char_input is not None:
            char = card.char_input.text().strip()
        else:
            field = card.fields.get("字")
            char = field.text().strip() if isinstance(field, QLineEdit) else ""
        self.relookupRequested.emit(index, char)

    def request_retry(self, index: int) -> None:
        self.retryRequested.emit(index)

    def edited_rows(self) -> list[dict[str, str]]:
        rows = []
        for item, card in zip(self._items, self._cards, strict=True):
            if item.ok():
                rows.append(card.edited_row())
        return rows
