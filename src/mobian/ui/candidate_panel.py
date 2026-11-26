from PySide6.QtCore import Signal
from PySide6.QtWidgets import (
    QHBoxLayout,
    QLabel,
    QLineEdit,
    QPushButton,
    QVBoxLayout,
    QWidget,
)

from mobian.core.models import Candidate
from mobian.core.validation import ModelOutputError, normalize_char


class CandidatePanel(QWidget):
    candidateSelected = Signal(str)
    manualSubmitted = Signal(str)
    modelRequested = Signal()

    def __init__(self, parent: QWidget | None = None) -> None:
        super().__init__(parent)
        self._busy = False
        self._model_pending = False
        self._model_available = False
        self.candidate_buttons: list[QPushButton] = []

        layout = QVBoxLayout(self)
        layout.addWidget(QLabel("识别候选"))
        self._candidates_layout = QHBoxLayout()
        layout.addLayout(self._candidates_layout)

        self.model_button = QPushButton("模型再找找")
        self.model_button.setToolTip("在现有候选基础上让模型再找找")
        self.model_button.clicked.connect(self.modelRequested.emit)
        model_row = QHBoxLayout()
        model_row.addWidget(self.model_button)
        model_row.addStretch()
        layout.addLayout(model_row)

        manual_row = QHBoxLayout()
        manual_row.addWidget(QLabel("都不是，手动输入："))
        self.manual_input = QLineEdit()
        self.manual_input.setPlaceholderText("输入一个字")
        self.manual_button = QPushButton("查释义")
        self.manual_button.clicked.connect(self._submit_manual)
        self.manual_input.returnPressed.connect(self._submit_manual)
        self.manual_input.textChanged.connect(self._clear_error)
        manual_row.addWidget(self.manual_input)
        manual_row.addWidget(self.manual_button)
        layout.addLayout(manual_row)

        self.error_label = QLabel("")
        self.error_label.setStyleSheet("color: #b00020;")
        self.error_label.setWordWrap(True)
        layout.addWidget(self.error_label)

        self._update_model_button()

    def set_candidates(self, candidates: list[Candidate]) -> None:
        self._clear_candidates()
        for candidate in candidates:
            if candidate.source == "local":
                text = f"{candidate.char} · 本地识别"
            else:
                text = f"{candidate.char} {candidate.confidence:.0%} · 模型识别"
            button = QPushButton(text)
            if candidate.evidence:
                button.setToolTip(candidate.evidence)
            char = candidate.char
            button.clicked.connect(lambda _checked=False, c=char: self.candidateSelected.emit(c))
            button.setEnabled(not self._busy)
            self.candidate_buttons.append(button)
            self._candidates_layout.addWidget(button)

    def set_busy(self, busy: bool) -> None:
        self._busy = busy
        for button in self.candidate_buttons:
            button.setEnabled(not busy)
        self.manual_input.setEnabled(not busy)
        self.manual_button.setEnabled(not busy)
        self._update_model_button()

    def set_model_available(self, available: bool) -> None:
        self._model_available = available
        self._update_model_button()

    def set_model_pending(self, pending: bool) -> None:
        self._model_pending = pending
        if pending:
            self.model_button.setText("取消模型补充")
        else:
            self.model_button.setText("模型再找找")
        self._update_model_button()

    def _update_model_button(self) -> None:
        self.model_button.setEnabled(self._model_available and not self._busy)
        if not self._model_available:
            self.model_button.setToolTip("请先在设置中配置模型")
        elif self._model_pending:
            self.model_button.setToolTip("停止等待后台模型结果")
        else:
            self.model_button.setToolTip("在现有候选基础上让模型再找找")

    def clear(self) -> None:
        self._clear_candidates()
        self.manual_input.clear()
        self.error_label.clear()

    def _clear_candidates(self) -> None:
        while self._candidates_layout.count():
            item = self._candidates_layout.takeAt(0)
            widget = item.widget() if item is not None else None
            if widget is not None:
                widget.deleteLater()
        self.candidate_buttons = []

    def _clear_error(self) -> None:
        self.error_label.clear()

    def _submit_manual(self) -> None:
        try:
            char = normalize_char(self.manual_input.text())
        except ModelOutputError as exc:
            self.error_label.setText(exc.message)
            return
        self.error_label.clear()
        self.manualSubmitted.emit(char)
