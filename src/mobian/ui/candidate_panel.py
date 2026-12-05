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
FAILED_PLACEHOLDER = "识别失败，请重写"
EMPTY_SLOT_TEXT = "空槽"
EMPTY_SLOT_TOOLTIP = "暂无候选"


class CandidatePanelState(Enum):
    IDLE = "idle"
    RECOGNIZING = "recognizing"
    READY = "ready"
    FAILED = "failed"


class TextCandidateGroupWidget(QWidget):
    candidateSelected = Signal(str)
    manualSubmitted = Signal(str)

    def __init__(self, parent: QWidget | None = None) -> None:
        super().__init__(parent)
        self._busy = False
        self._candidate_texts: list[str] = []
        self.candidate_slots: list[QPushButton] = []
        self.candidate_buttons: list[QPushButton] = []
        self.manual_inputs: list[QLineEdit] = []

        layout = QVBoxLayout(self)
        layout.setContentsMargins(0, 0, 0, 0)

        self._candidates_layout = QVBoxLayout()
        layout.addLayout(self._candidates_layout)
        for index in range(MAX_CANDIDATES):
            slot = QPushButton(EMPTY_SLOT_TEXT)
            slot.setEnabled(False)
            slot.setToolTip(EMPTY_SLOT_TOOLTIP)
            slot.clicked.connect(
                lambda _checked=False, i=index: self._select_slot(i)
            )
            self._candidates_layout.addWidget(slot)
            self.candidate_slots.append(slot)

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

        self.set_candidates(())

    def set_candidates(self, candidates: tuple[TextCandidate, ...]) -> None:
        self._candidate_texts = [
            candidate.text for candidate in candidates[:MAX_CANDIDATES]
        ]
        self.candidate_buttons = []
        for index, slot in enumerate(self.candidate_slots):
            if index < len(self._candidate_texts):
                text = self._candidate_texts[index]
                slot.setText(text)
                slot.setToolTip(text)
                slot.setEnabled(not self._busy)
                self.candidate_buttons.append(slot)
            else:
                slot.setText(EMPTY_SLOT_TEXT)
                slot.setToolTip(EMPTY_SLOT_TOOLTIP)
                slot.setEnabled(False)

    def set_busy(self, busy: bool) -> None:
        self._busy = busy
        for index, slot in enumerate(self.candidate_slots):
            slot.setEnabled(
                not busy and index < len(self._candidate_texts)
            )
        self.manual_input.setEnabled(not busy)
        self.manual_button.setEnabled(not busy)

    def clear(self) -> None:
        self.set_candidates(())
        self.manual_input.clear()

    def _select_slot(self, index: int) -> None:
        if index < len(self._candidate_texts):
            self.candidateSelected.emit(self._candidate_texts[index])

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

        layout = QVBoxLayout(self)
        self._header = QLabel("识别候选")
        layout.addWidget(self._header)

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
        self._text_group = TextCandidateGroupWidget()
        self._text_group.candidateSelected.connect(self.textCandidateSelected)
        self._text_group.manualSubmitted.connect(self.textManualSubmitted)
        self._groups_layout.addWidget(self._text_group)
        self._groups_layout.addStretch(1)
        self._scroll.setWidget(self._groups_container)
        layout.addWidget(self._scroll)

        self.setMinimumHeight(MIN_HEIGHT)
        self.setMaximumHeight(MAX_HEIGHT)
        self.set_state(CandidatePanelState.IDLE)

    @property
    def state(self) -> CandidatePanelState:
        return self._state

    @property
    def text_group(self) -> TextCandidateGroupWidget | None:
        if self._state is CandidatePanelState.READY:
            return self._text_group
        return None

    @property
    def candidate_slots(self) -> list[QPushButton]:
        return self._text_group.candidate_slots

    @property
    def candidate_buttons(self) -> list[QPushButton]:
        if self._state is CandidatePanelState.READY:
            return self._text_group.candidate_buttons
        return []

    @property
    def manual_inputs(self) -> list[QLineEdit]:
        return self._text_group.manual_inputs

    @property
    def manual_input(self) -> QLineEdit:
        return self._text_group.manual_input

    @property
    def manual_button(self) -> QPushButton:
        return self._text_group.manual_button

    def set_text_candidates(
        self,
        candidates: list[TextCandidate],
    ) -> None:
        self._state = CandidatePanelState.READY
        self._busy = False
        self._text_group.set_busy(False)
        self._text_group.set_candidates(tuple(candidates))
        self._text_group.manual_input.clear()
        self._refresh_geometry()

    def set_state(self, state: CandidatePanelState) -> None:
        if state is CandidatePanelState.READY or not isinstance(
            state, CandidatePanelState
        ):
            raise ValueError(f"Unsupported candidate panel state: {state!r}")
        self._state = state
        self._busy = state is CandidatePanelState.RECOGNIZING
        self._text_group.set_candidates(())
        self._text_group.set_busy(self._busy)
        self._text_group.manual_input.clear()
        self._refresh_geometry()

    def set_busy(self, busy: bool) -> None:
        self._busy = busy
        self._text_group.set_busy(busy)

    def clear(self) -> None:
        self.set_state(CandidatePanelState.IDLE)
        self._text_group.manual_input.clear()

    def sizeHint(self) -> QSize:
        hint = super().sizeHint()
        content_height = min(
            self._content_height(), self._max_content_height()
        )
        height = (
            self._header.sizeHint().height()
            + content_height
            + self._chrome_height()
        )
        return QSize(
            hint.width(), max(MIN_HEIGHT, min(MAX_HEIGHT, height))
        )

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
            MAX_HEIGHT
            - self._header.sizeHint().height()
            - self._chrome_height(),
        )

    def _content_height(self) -> int:
        margins = self._groups_layout.contentsMargins()
        spacing = self._groups_layout.spacing()
        if spacing < 0:
            spacing = self.style().pixelMetric(
                QStyle.PixelMetric.PM_LayoutVerticalSpacing,
                None,
                self,
            )
        return max(
            0,
            margins.top()
            + margins.bottom()
            + spacing
            + self._text_group.sizeHint().height(),
        )

    def _refresh_geometry(self) -> None:
        self._scroll.setFixedHeight(
            min(self._content_height(), self._max_content_height())
        )
        self._scroll.show()
        self.updateGeometry()
