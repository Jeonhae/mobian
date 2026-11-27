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
    QToolButton,
    QVBoxLayout,
    QWidget,
)

from mobian.core.dictionary import DictionaryEntry
from mobian.core.errors import LocalDictionaryMiss
from mobian.core.models import TSV_HEADER
from mobian.core.validation import ModelOutputError, normalize_char
from mobian.services.lookup_service import LookupItem

LONG_FIELDS = {"同音字", "现代义项", "文言语境例句", "异体通假"}
FACT_COLUMNS = ("字", "拼音", "字库释义", "结构/笔画", "来源/版本")
MISSING_DEFINITION = "字库未提供释义"
MISSING_FACT = "字库未提供"


def _normalized_char(raw: str) -> str | None:
    try:
        return normalize_char(raw)
    except ModelOutputError:
        return None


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


def _definition_text(entry: DictionaryEntry) -> str:
    if not entry.has_definitions:
        return MISSING_DEFINITION
    definitions = "；".join(entry.definitions)
    source = entry.definition_source or entry.source
    if entry.definition_language == "zh":
        return f"字库释义（{source}）：{definitions}"
    return f"字库释义（{source}，英文）：{definitions}"


def _source_segment(
    source: str | None, version: str | None, license: str | None
) -> str:
    parts = [part for part in (source, version) if part]
    text = " ".join(parts)
    if license:
        return f"{text}（{license}）" if text else license
    return text


def _source_version_text(entry: DictionaryEntry) -> str:
    primary = (entry.source, entry.source_version, entry.source_license)
    segments: list[str] = []
    primary_text = _source_segment(*primary)
    if primary_text:
        segments.append(primary_text)
    definition = (
        entry.definition_source,
        entry.definition_source_version,
        entry.definition_source_license,
    )
    definition_text = _source_segment(*definition)
    if definition_text and definition != primary:
        segments.append(f"释义：{definition_text}")
    return "；".join(segments) if segments else MISSING_FACT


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
        "local-dictionary": "来源：本地字库",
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
        self.source_label: QLabel | None = None
        self.warning_label: QLabel | None = None
        self.favorite_button: QToolButton | None = None
        self.favorite_error_label: QLabel | None = None
        layout = QVBoxLayout(self)
        if item.ok():
            self._add_favorite_header(layout)
        if item.authoritative is not None:
            self._build_facts(layout, item)
            self._add_source_label(layout, item)
        elif item.display_row():
            self._build_fields(layout, item.display_row())
            self._add_source_label(layout, item)
            self._add_relookup(layout)
        else:
            message = item.error.message if item.error else "未知错误"
            if not isinstance(item.error, LocalDictionaryMiss):
                message = f"失败：{message}"
            layout.addWidget(QLabel(message))
            correction = QHBoxLayout()
            correction.addWidget(QLabel("修正识读字"))
            self.char_input = QLineEdit(item.confirmed_char or "")
            correction.addWidget(self.char_input)
            relookup = QPushButton("按字重查")
            relookup.clicked.connect(lambda: panel.request_relookup(index))
            correction.addWidget(relookup)
            layout.addLayout(correction)
            retry = QPushButton("重试")
            retry.clicked.connect(lambda: panel.request_retry(index))
            layout.addWidget(retry)
        if item.warning:
            self.warning_label = QLabel(item.warning)
            self.warning_label.setWordWrap(True)
            layout.addWidget(self.warning_label)
        self._update_favorite_state()

    def _add_favorite_header(self, layout: QVBoxLayout) -> None:
        header = QHBoxLayout()
        header.addStretch()
        self.favorite_button = QToolButton(self)
        self.favorite_button.setAutoRaise(True)
        self.favorite_button.clicked.connect(self._on_favorite_clicked)
        header.addWidget(self.favorite_button)
        layout.addLayout(header)
        self.favorite_error_label = QLabel(self)
        self.favorite_error_label.setWordWrap(True)
        self.favorite_error_label.hide()
        layout.addWidget(self.favorite_error_label)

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
            if column == "字":
                field.textChanged.connect(self._on_char_field_changed)

    def _build_facts(self, layout: QVBoxLayout, item: LookupItem) -> None:
        authoritative = item.authoritative
        assert authoritative is not None
        layout.addWidget(QLabel("字库事实（只读）"))
        self.fact_labels["字"] = QLabel(authoritative.char)
        self.fact_labels["拼音"] = QLabel(" / ".join(authoritative.readings))
        self.fact_labels["字库释义"] = QLabel(_definition_text(authoritative))
        self.fact_labels["结构/笔画"] = QLabel(_structure_text(authoritative))
        self.fact_labels["来源/版本"] = QLabel(_source_version_text(authoritative))
        for column in FACT_COLUMNS:
            label = self.fact_labels[column]
            label.setWordWrap(True)
            if column == "字库释义":
                layout.addWidget(label)
            else:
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
            row["现代义项"] = "；".join(authoritative.definitions)
            if self.item.entry is not None:
                row["更新时间"] = self.item.entry.updated_at
            return row
        return {column: _field_text(field) for column, field in self.fields.items()}

    def current_char(self) -> str:
        if self.item.authoritative is not None:
            if self.item.entry is not None:
                raw = self.item.entry.char
            else:
                raw = self.item.authoritative.char
        else:
            raw = self.edited_row().get("字", "")
        return _normalized_char(raw) or raw

    def refresh_favorite(self) -> None:
        self._update_favorite_state()

    def _update_favorite_state(self) -> None:
        if self.favorite_button is None:
            return
        favorite = self.panel is not None and self.panel.is_favorite(
            self.current_char()
        )
        self.favorite_button.setText("★" if favorite else "☆")
        self.favorite_button.setToolTip("取消收藏" if favorite else "收藏")

    def _on_char_field_changed(self) -> None:
        self._clear_favorite_error()
        self._update_favorite_state()

    def _on_favorite_clicked(self) -> None:
        if self.panel is None:
            return
        try:
            char = normalize_char(self.current_char())
        except ModelOutputError as exc:
            self._show_favorite_error(exc.message)
            return
        self._clear_favorite_error()
        if self.panel.is_favorite(char):
            self.panel.unfavoriteRequested.emit(self.index, char)
        else:
            self.panel.favoriteRequested.emit(self.index, self.edited_row())

    def _show_favorite_error(self, message: str) -> None:
        if self.favorite_error_label is None:
            return
        self.favorite_error_label.setText(message)
        self.favorite_error_label.show()

    def _clear_favorite_error(self) -> None:
        if self.favorite_error_label is None:
            return
        self.favorite_error_label.clear()
        self.favorite_error_label.hide()

    def _source_text(self, source: str) -> str:
        return self._SOURCE_TEXT.get(source, f"来源：{source}")


def _field_text(field: QLineEdit | QPlainTextEdit) -> str:
    return field.text() if isinstance(field, QLineEdit) else field.toPlainText()


class ResultPanel(QWidget):
    favoriteRequested = Signal(int, object)
    unfavoriteRequested = Signal(int, str)
    relookupRequested = Signal(int, str)
    retryRequested = Signal(int)

    def __init__(self, parent: QWidget | None = None) -> None:
        super().__init__(parent)
        self._items: list[LookupItem] = []
        self._cards: list[ResultCard] = []
        self._favorite_chars: set[str] = set()
        self._layout = QVBoxLayout(self)
        self._scroll = QScrollArea()
        self._scroll.setWidgetResizable(True)
        self._scroll.setHorizontalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAlwaysOff)
        self._container = QWidget()
        self._cards_layout = QVBoxLayout(self._container)
        self._scroll.setWidget(self._container)
        self._layout.addWidget(self._scroll)

    def set_items(
        self,
        items: list[LookupItem],
        favorite_chars: set[str] | None = None,
    ) -> None:
        self._items = items
        self._favorite_chars = set(favorite_chars) if favorite_chars else set()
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
        self.refresh_favorites()

    def set_favorite_chars(self, chars: set[str]) -> None:
        self._favorite_chars = set(chars)
        self.refresh_favorites()

    def is_favorite(self, char: str) -> bool:
        normalized = _normalized_char(char)
        return normalized is not None and normalized in self._favorite_chars

    def refresh_favorites(self) -> None:
        for card in self._cards:
            card.refresh_favorite()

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
        self.refresh_favorites()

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
