from enum import Enum

from PySide6.QtCore import QSize, Signal
from PySide6.QtWidgets import (
    QFrame,
    QHBoxLayout,
    QLabel,
    QLineEdit,
    QPushButton,
    QScrollArea,
    QSizePolicy,
    QStyle,
    QVBoxLayout,
    QWidget,
)

from mobian.core.models import TextCandidate

MAX_CANDIDATES = 3
MAX_HEIGHT = 260
MIN_HEIGHT = 80
EMPTY_CANDIDATES_NOTICE = "无本地候选，请手动输入"
IDLE_PLACEHOLDER = "写一个字或词，显示本地候选"
RECOGNIZING_PLACEHOLDER = "识别中…"
FAILED_PLACEHOLDER = "识别失败，请重写"


class CandidatePanelState(Enum):
    IDLE = "idle"
    RECOGNIZING = "recognizing"
    READY = "ready"
    FAILED = "failed"


# READY is intentionally absent: it is entered only through set_text_candidates.
STATE_PLACEHOLDERS: dict[CandidatePanelState, str] = {
    CandidatePanelState.IDLE: IDLE_PLACEHOLDER,
    CandidatePanelState.RECOGNIZING: RECOGNIZING_PLACEHOLDER,
    CandidatePanelState.FAILED: FAILED_PLACEHOLDER,
}


class TextCandidateGroupWidget(QWidget):
    candidateSelected = Signal(str)
    manualSubmitted = Signal(str)

    def __init__(
        self,
        candidates: tuple[TextCandidate, ...] = (),
        warning: str | None = None,
        parent: QWidget | None = None,
    ) -> None:
        super().__init__(parent)
        self._busy = False
        self.candidate_buttons: list[QPushButton] = []
        self.manual_inputs: list[QLineEdit] = []

        layout = QVBoxLayout(self)
        layout.setContentsMargins(0, 0, 0, 0)

        self._candidates_layout = QVBoxLayout()
        layout.addLayout(self._candidates_layout)

        self.empty_label = QLabel("")
        self.empty_label.setWordWrap(True)
        layout.addWidget(self.empty_label)

        manual_row = QHBoxLayout()
        manual_row.addWidget(QLabel("都不是，手动输入一个字或词："))
        self.manual_input = QLineEdit()
        self.manual_input.setPlaceholderText("输入一个字或词")
        self.manual_input.returnPressed.connect(self._submit_manual)
        self.manual_inputs.append(self.manual_input)
        self.manual_button = QPushButton("查询")
        self.manual_button.clicked.connect(self._submit_manual)
        manual_row.addWidget(self.manual_input)
        manual_row.addWidget(self.manual_button)
        layout.addLayout(manual_row)

        self.set_candidates(candidates, warning)

    def set_candidates(
        self,
        candidates: tuple[TextCandidate, ...],
        warning: str | None = None,
    ) -> None:
        self._clear_candidates()
        for candidate in candidates[:MAX_CANDIDATES]:
            button = QPushButton(candidate.text)
            button.setToolTip(candidate.text)
            button.clicked.connect(
                lambda _checked=False, text=candidate.text: self.candidateSelected.emit(text)
            )
            button.setEnabled(not self._busy)
            self.candidate_buttons.append(button)
            self._candidates_layout.addWidget(button)
        self.empty_label.setText(
            "" if self.candidate_buttons else (warning or EMPTY_CANDIDATES_NOTICE)
        )

    def set_busy(self, busy: bool) -> None:
        self._busy = busy
        for button in self.candidate_buttons:
            button.setEnabled(not busy)
        self.manual_input.setEnabled(not busy)
        self.manual_button.setEnabled(not busy)

    def clear(self) -> None:
        self._clear_candidates()
        self.manual_input.clear()
        self.empty_label.clear()

    def _clear_candidates(self) -> None:
        while self._candidates_layout.count():
            item = self._candidates_layout.takeAt(0)
            widget = item.widget() if item is not None else None
            if widget is not None:
                widget.deleteLater()
        self.candidate_buttons = []

    def _submit_manual(self) -> None:
        text = self.manual_input.text().strip()
        if text:
            self.manualSubmitted.emit(text)


class CandidatePanel(QWidget):
    textCandidateSelected = Signal(str)
    textManualSubmitted = Signal(str)

    def __init__(self, parent: QWidget | None = None) -> None:
        super().__init__(parent)
        self._busy = False
        self._state = CandidatePanelState.IDLE
        self._text_group: TextCandidateGroupWidget | None = None

        layout = QVBoxLayout(self)
        self._header = QLabel("识别候选")
        layout.addWidget(self._header)

        self._placeholder_label = QLabel(IDLE_PLACEHOLDER)
        self._placeholder_label.setWordWrap(True)
        layout.addWidget(self._placeholder_label)

        self._scroll = QScrollArea()
        self._scroll.setWidgetResizable(True)
        self._scroll.setFrameShape(QFrame.Shape.NoFrame)
        self._scroll.setMaximumHeight(MAX_HEIGHT)
        self._scroll.setSizePolicy(
            QSizePolicy.Policy.Preferred,
            QSizePolicy.Policy.Maximum,
        )
        self._groups_container = QWidget()
        self._groups_layout = QVBoxLayout(self._groups_container)
        self._scroll.setWidget(self._groups_container)
        layout.addWidget(self._scroll)

        self.setMinimumHeight(MIN_HEIGHT)
        self.setMaximumHeight(MAX_HEIGHT)
        self._refresh_geometry()

    @property
    def state(self) -> CandidatePanelState:
        return self._state

    @property
    def placeholder(self) -> QLabel:
        return self._placeholder_label

    @property
    def placeholder_text(self) -> str:
        return self._placeholder_label.text()

    @property
    def text_group(self) -> TextCandidateGroupWidget | None:
        return self._text_group

    @property
    def candidate_buttons(self) -> list[QPushButton]:
        if self._text_group is None:
            return []
        return self._text_group.candidate_buttons

    @property
    def manual_inputs(self) -> list[QLineEdit]:
        if self._text_group is None:
            return []
        return self._text_group.manual_inputs

    @property
    def manual_input(self) -> QLineEdit | None:
        if self._text_group is None:
            return None
        return self._text_group.manual_input

    @property
    def manual_button(self) -> QPushButton | None:
        if self._text_group is None:
            return None
        return self._text_group.manual_button

    def set_text_candidates(
        self,
        candidates: list[TextCandidate],
        warning: str | None = None,
    ) -> None:
        self._clear_content()
        self._text_group = TextCandidateGroupWidget(tuple(candidates), warning)
        self._text_group.candidateSelected.connect(self.textCandidateSelected)
        self._text_group.manualSubmitted.connect(self.textManualSubmitted)
        self._text_group.set_busy(self._busy)
        self._groups_layout.addWidget(self._text_group)
        self._groups_layout.addStretch(1)
        self._state = CandidatePanelState.READY
        self._refresh_geometry()

    def set_state(
        self,
        state: CandidatePanelState,
        message: str | None = None,
    ) -> None:
        """Set a non-READY state, replacing any candidates."""
        try:
            default_text = STATE_PLACEHOLDERS[state]
        except (KeyError, TypeError):
            raise ValueError(f"Unsupported candidate panel state: {state!r}") from None
        self._busy = False
        self._clear_content()
        self._state = state
        self._placeholder_label.setText(message if message is not None else default_text)
        self._refresh_geometry()

    def set_busy(self, busy: bool) -> None:
        self._busy = busy
        if self._text_group is not None:
            self._text_group.set_busy(busy)

    def clear(self) -> None:
        self.set_state(CandidatePanelState.IDLE)

    def sizeHint(self) -> QSize:
        hint = super().sizeHint()
        if self._state is CandidatePanelState.READY:
            content_height = min(self._content_height(), self._max_content_height())
        else:
            content_height = min(
                self._placeholder_label.sizeHint().height(),
                self._max_content_height(),
            )
        height = self._header.sizeHint().height() + content_height + self._chrome_height()
        return QSize(hint.width(), max(MIN_HEIGHT, min(MAX_HEIGHT, height)))

    def _chrome_height(self) -> int:
        layout = self.layout()
        if layout is None:
            return 0
        margins = layout.contentsMargins()
        spacing = layout.spacing()
        if spacing < 0:
            spacing = self.style().pixelMetric(
                QStyle.PixelMetric.PM_LayoutVerticalSpacing,
                None,
                self,
            )
        return margins.top() + margins.bottom() + spacing

    def _max_content_height(self) -> int:
        return max(
            0,
            MAX_HEIGHT - self._header.sizeHint().height() - self._chrome_height(),
        )

    def _content_height(self) -> int:
        if self._state is not CandidatePanelState.READY:
            return 0
        margins = self._groups_layout.contentsMargins()
        spacing = self._groups_layout.spacing()
        if spacing < 0:
            spacing = self.style().pixelMetric(
                QStyle.PixelMetric.PM_LayoutVerticalSpacing,
                None,
                self,
            )
        height = margins.top() + margins.bottom()
        if self._text_group is not None:
            height += self._text_group.sizeHint().height()
        return max(0, height)

    def _refresh_geometry(self) -> None:
        if self._state is CandidatePanelState.READY:
            self._scroll.setFixedHeight(min(self._content_height(), self._max_content_height()))
            self._placeholder_label.hide()
            self._scroll.show()
        else:
            self._scroll.setFixedHeight(0)
            self._placeholder_label.setMaximumHeight(self._max_content_height())
            self._placeholder_label.show()
            self._scroll.hide()
        self.updateGeometry()

    def _clear_content(self) -> None:
        # The text group lives in the same layout as the stretch; drain both.
        self._text_group = None
        while self._groups_layout.count():
            item = self._groups_layout.takeAt(0)
            widget = item.widget() if item is not None else None
            if widget is not None:
                widget.deleteLater()
