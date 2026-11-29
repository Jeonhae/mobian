from dataclasses import dataclass
from enum import Enum

from PySide6.QtCore import Qt, Signal
from PySide6.QtGui import QPalette, QResizeEvent, QShowEvent
from PySide6.QtWidgets import (
    QFrame,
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
from mobian.core.recognition import RecognitionMode
from mobian.core.validation import ModelOutputError, normalize_char
from mobian.infra.word_dictionary import WordEntry
from mobian.services.lookup_service import LookupItem

LONG_FIELDS = {"同音字", "现代义项", "文言语境例句", "异体通假"}
FACT_COLUMNS = ("字", "拼音", "字库释义", "结构/笔画", "来源/版本")
MISSING_DEFINITION = "字库未提供释义"
MISSING_FACT = "字库未提供"
PENDING_TEXT = "更新中"
UPDATING_TEXT = "更新中"
EMPTY_TEXT = "等待手动输入"
ERROR_TEXT = "查询失败"


class GroupStatus(Enum):
    PENDING = "pending"
    UPDATING = "updating"
    READY = "ready"
    EMPTY = "empty"
    ERROR = "error"


class WordStatus(Enum):
    WAITING = "waiting"
    PENDING = "pending"
    READY = "ready"
    NOT_FOUND = "not_found"
    ERROR = "error"


WORD_STATUS_TEXT = {
    WordStatus.WAITING: "等待组字",
    WordStatus.PENDING: "更新中",
    WordStatus.NOT_FOUND: "词语未收录",
    WordStatus.ERROR: "词语查询失败",
}


def _word_status_text(status: WordStatus) -> str:
    return WORD_STATUS_TEXT.get(status, WORD_STATUS_TEXT[WordStatus.WAITING])


@dataclass
class GroupResultView:
    index: int
    status: GroupStatus
    item: LookupItem | None = None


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


def _make_card_layout(card: QGroupBox) -> QVBoxLayout:
    layout = QVBoxLayout(card)
    layout.setContentsMargins(12, 12, 12, 12)
    layout.setSpacing(8)
    return layout


class ResultCard(QGroupBox):
    _SOURCE_TEXT = {
        "local": "来源：本地生词本",
        "local-dictionary": "来源：本地字库",
    }

    def __init__(self, item: LookupItem, index: int, panel: "ResultPanel") -> None:
        super().__init__(f"结果 {index + 1}")
        self.index = index
        self.panel = panel
        self.item = item
        self.fields: dict[str, QLineEdit | QPlainTextEdit] = {}
        self.fact_labels: dict[str, QLabel] = {}
        self.explanation_fields: dict[str, QLineEdit | QPlainTextEdit] = {}
        self.char_input = None
        self.source_label: QLabel | None = None
        self.warning_label: QLabel | None = None
        self.favorite_button: QToolButton | None = None
        self.favorite_error_label: QLabel | None = None
        layout = _make_card_layout(self)
        if item.ok():
            self._add_favorite_header(layout)
        if item.authoritative is not None:
            self._build_facts(layout, item)
            self._add_source_label(layout, item)
        elif item.display_row():
            self._build_fields(layout, item.display_row())
            self._add_source_label(layout, item)
        else:
            message = item.error.message if item.error else "未知错误"
            if not isinstance(item.error, LocalDictionaryMiss):
                message = f"失败：{message}"
            layout.addWidget(QLabel(message))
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

    def _add_source_label(self, layout: QVBoxLayout, item: LookupItem) -> None:
        if item.source is not None:
            self.source_label = QLabel(self._source_text(item.source))
            layout.addWidget(self.source_label)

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


class PlaceholderCard(QGroupBox):
    def __init__(
        self,
        view: GroupResultView,
        panel: "ResultPanel",
        numbered: bool,
    ) -> None:
        super().__init__(f"结果 {view.index + 1}")
        self.index = view.index
        self.panel = panel
        self.status = view.status
        self.item = view.item
        self.fields: dict[str, QLineEdit | QPlainTextEdit] = {}
        self.fact_labels: dict[str, QLabel] = {}
        self.explanation_fields: dict[str, QLineEdit | QPlainTextEdit] = {}
        self.char_input = None
        self.favorite_button = None
        self.favorite_error_label: QLabel | None = None
        self.source_label: QLabel | None = None
        self.warning_label: QLabel | None = None
        self._text = self._placeholder_text(view, numbered)
        layout = _make_card_layout(self)
        label = QLabel(self._text)
        label.setWordWrap(True)
        layout.addWidget(label)
        if view.status is GroupStatus.ERROR and view.item is not None:
            if view.item.confirmed_char is not None:
                retry = QPushButton("重试")
                retry.clicked.connect(lambda: panel.request_retry(view.index))
                layout.addWidget(retry)

    @staticmethod
    def _placeholder_text(view: GroupResultView, numbered: bool) -> str:
        if view.status is GroupStatus.EMPTY:
            text = EMPTY_TEXT
        elif view.status is GroupStatus.ERROR:
            error = view.item.error if view.item is not None else None
            message = getattr(error, "message", None) or ERROR_TEXT
            text = ERROR_TEXT if message == ERROR_TEXT else f"{ERROR_TEXT}：{message}"
        else:
            text = PENDING_TEXT if view.status is GroupStatus.PENDING else UPDATING_TEXT
        if numbered:
            return f"第 {view.index + 1} 字{text}"
        return text

    def placeholder_text(self) -> str:
        return self._text

    def refresh_favorite(self) -> None:
        return None


def _field_text(field: QLineEdit | QPlainTextEdit) -> str:
    return field.text() if isinstance(field, QLineEdit) else field.toPlainText()


class DefinitionView(QPlainTextEdit):
    """Read-only, height-capped view for word definitions.

    Long definitions scroll internally instead of stretching the word card and
    starving the group result scroll area below it.
    """

    MAX_HEIGHT = 180

    def __init__(self, text: str = "", parent: QWidget | None = None) -> None:
        super().__init__(text, parent)
        self.setReadOnly(True)
        self.setFrameShape(QFrame.Shape.NoFrame)
        self.setCursorWidth(0)
        self.setAutoFillBackground(False)
        palette = self.palette()
        palette.setColor(QPalette.ColorRole.Base, Qt.GlobalColor.transparent)
        self.setPalette(palette)
        viewport_palette = self.viewport().palette()
        viewport_palette.setColor(QPalette.ColorRole.Base, Qt.GlobalColor.transparent)
        self.viewport().setPalette(viewport_palette)
        self.document().setDocumentMargin(0)
        self.setLineWrapMode(QPlainTextEdit.LineWrapMode.WidgetWidth)
        self.setHorizontalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAlwaysOff)
        self.setVerticalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAsNeeded)
        self.setTabChangesFocus(True)
        self._line_height = self.fontMetrics().lineSpacing()
        self._min_height = self._line_height
        self.textChanged.connect(self._fit_height)
        self._fit_height()

    def _fit_height(self) -> None:
        line_count = int(self.document().size().height())
        content_height = line_count * self._line_height
        target = min(self.MAX_HEIGHT, max(self._min_height, content_height))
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


class WordResultCard(QGroupBox):
    def __init__(self, parent: QWidget | None = None) -> None:
        super().__init__("词语结果", parent)
        self.favorite_button: QToolButton | None = None
        self._entry: WordEntry | None = None
        self._status = WordStatus.WAITING
        self.field_labels: dict[str, QLabel] = {}
        self.word_label = QLabel()
        self.pinyin_label = QLabel()
        self.definition_label = DefinitionView()
        self.source_label = QLabel()
        layout = _make_card_layout(self)
        for name, value in self._field_rows():
            if isinstance(value, QLabel):
                value.setWordWrap(True)
            label = QLabel(name)
            label.setWordWrap(True)
            self.field_labels[name] = label
            layout.addWidget(label)
            layout.addWidget(value)
        self._refresh()

    def _field_rows(self) -> tuple[tuple[str, QLabel | DefinitionView], ...]:
        return (
            ("词语", self.word_label),
            ("拼音", self.pinyin_label),
            ("释义", self.definition_label),
            ("来源", self.source_label),
        )

    def set_status(self, status: WordStatus) -> None:
        if status is WordStatus.READY:
            raise ValueError("READY 状态只能通过 set_word_result 设置")
        self._status = status
        self._entry = None
        self._refresh()

    def set_entry(self, entry: WordEntry) -> None:
        self._entry = entry
        self._status = WordStatus.READY
        self._refresh()

    def clear(self) -> None:
        self._entry = None
        self._status = WordStatus.WAITING
        self._refresh()

    def text(self) -> str:
        if self._status is WordStatus.READY and self._entry is not None:
            return self._entry.word
        return _word_status_text(self._status)

    def _refresh(self) -> None:
        entry = self._entry
        if self._status is WordStatus.READY and entry is not None:
            self.word_label.setText(entry.word)
            self.pinyin_label.setText(entry.pinyin)
            self.definition_label.setText("；".join(entry.definitions))
            source = _source_segment(
                entry.source, entry.source_version, entry.source_license
            )
            self.source_label.setText(source)
            for name, value in self._field_rows():
                visible = bool(source) if name == "来源" else True
                self.field_labels[name].setVisible(visible)
                value.setVisible(visible)
            return
        self.word_label.setText(_word_status_text(self._status))
        for name, value in self._field_rows():
            if name == "词语":
                continue
            value.clear()
            self.field_labels[name].hide()
            value.hide()


class ResultPanel(QWidget):
    favoriteRequested = Signal(int, object)
    unfavoriteRequested = Signal(int, str)
    retryRequested = Signal(int)

    def __init__(self, parent: QWidget | None = None) -> None:
        super().__init__(parent)
        self._items: list[LookupItem | None] = []
        self._states: list[GroupResultView] = []
        self._cards: list[ResultCard | PlaceholderCard] = []
        self._favorite_chars: set[str] = set()
        self._numbered = False
        self._layout = QVBoxLayout(self)
        self._scroll = QScrollArea()
        self._scroll.setWidgetResizable(True)
        self._scroll.setHorizontalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAlwaysOff)
        self._container = QWidget()
        self._content_layout = QVBoxLayout(self._container)
        self.word_card = WordResultCard(self._container)
        self.word_card.hide()
        self._content_layout.addWidget(self.word_card)
        self._cards_layout = QVBoxLayout()
        self._content_layout.addLayout(self._cards_layout)
        self._content_layout.addStretch(1)
        self._scroll.setWidget(self._container)
        self._layout.addWidget(self._scroll)

    def set_group_states(
        self,
        states: list[GroupResultView],
        mode: RecognitionMode | bool = RecognitionMode.SINGLE,
    ) -> None:
        self._validate_states(states)
        self._states = list(states)
        self._numbered = mode if isinstance(mode, bool) else mode == RecognitionMode.MULTI
        self._sync_items()
        self._rebuild_cards()

    def set_group_result(self, index: int, item: LookupItem) -> None:
        self._ensure_length(index + 1)
        self._states[index] = GroupResultView(index, GroupStatus.READY, item)
        self._sync_items()
        self._replace_card(index)
        self.refresh_favorites()

    def set_group_failure(self, index: int, item: LookupItem) -> None:
        self._ensure_length(index + 1)
        self._states[index] = GroupResultView(index, GroupStatus.ERROR, item)
        self._sync_items()
        self._replace_card(index)
        self.refresh_favorites()

    def set_group_status(self, index: int, status: GroupStatus) -> None:
        self._ensure_length(index + 1)
        existing = self._states[index]
        item = existing.item if status is GroupStatus.READY else None
        self._states[index] = GroupResultView(index, status, item)
        self._sync_items()
        self._replace_card(index)
        self.refresh_favorites()

    def set_word_status(self, status: WordStatus) -> None:
        if status is WordStatus.READY:
            raise ValueError("READY 状态只能通过 set_word_result 设置")
        self.word_card.set_status(status)
        self.word_card.show()

    def set_word_result(self, entry: WordEntry) -> None:
        self.word_card.set_entry(entry)
        self.word_card.show()

    def clear_word(self) -> None:
        self.word_card.clear()
        self.word_card.hide()

    def item_at(self, index: int) -> LookupItem | None:
        if not 0 <= index < len(self._states):
            return None
        return self._states[index].item

    def set_favorite_chars(self, chars: set[str]) -> None:
        self._favorite_chars = set(chars)
        self.refresh_favorites()

    def is_favorite(self, char: str) -> bool:
        normalized = _normalized_char(char)
        return normalized is not None and normalized in self._favorite_chars

    def refresh_favorites(self) -> None:
        for card in self._cards:
            card.refresh_favorite()

    def set_edited_char(self, index: int, char: str) -> None:
        if not 0 <= index < len(self._cards):
            return
        field = self._cards[index].fields.get("字")
        if isinstance(field, QLineEdit):
            field.setText(char)

    def request_retry(self, index: int) -> None:
        self.retryRequested.emit(index)

    @staticmethod
    def _validate_states(states: list[GroupResultView]) -> None:
        if [view.index for view in states] != list(range(len(states))):
            raise ValueError("group result views must use contiguous indices from 0")

    def _sync_items(self) -> None:
        self._items = [view.item for view in self._states]

    def _ensure_length(self, length: int) -> None:
        if len(self._states) >= length:
            return
        for next_index in range(len(self._states), length):
            self._states.append(GroupResultView(next_index, GroupStatus.PENDING))
        self._sync_items()
        self._rebuild_cards()

    def _rebuild_cards(self) -> None:
        while self._cards_layout.count():
            layout_item = self._cards_layout.takeAt(0)
            widget = layout_item.widget() if layout_item is not None else None
            if widget:
                widget.deleteLater()
        self._cards = []
        for view in self._states:
            card = self._make_card(view, self._numbered)
            self._cards.append(card)
            self._cards_layout.addWidget(card)
        self.refresh_favorites()

    def _replace_card(self, index: int) -> None:
        old_card = self._cards[index]
        self._cards_layout.removeWidget(old_card)
        old_card.deleteLater()
        card = self._make_card(self._states[index], self._numbered)
        self._cards[index] = card
        self._cards_layout.insertWidget(index, card)

    def _make_card(
        self,
        view: GroupResultView,
        numbered: bool,
    ) -> ResultCard | PlaceholderCard:
        if view.status is GroupStatus.READY and view.item is not None:
            return ResultCard(view.item, view.index, self)
        if (
            view.status is GroupStatus.ERROR
            and view.item is not None
            and not view.item.ok()
        ):
            return ResultCard(view.item, view.index, self)
        return PlaceholderCard(view, self, numbered)
