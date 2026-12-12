import math

from PySide6.QtCore import QEvent, QPointF, Qt, Signal
from PySide6.QtGui import QMouseEvent, QPainter, QPaintEvent, QPen, QTabletEvent
from PySide6.QtWidgets import QWidget

from mobian.core.models import Stroke
from mobian.infra.image_renderer import render_strokes


class Canvas(QWidget):
    strokesChanged = Signal()

    def __init__(self, parent: QWidget | None = None) -> None:
        super().__init__(parent)
        self._strokes: list[Stroke] = []
        self._current: Stroke | None = None
        self._last_point = QPointF()
        self.setFocusPolicy(Qt.FocusPolicy.StrongFocus)
        self.setCursor(Qt.CursorShape.CrossCursor)
        self.setStyleSheet("background: white;")

    @property
    def strokes(self) -> list[Stroke]:
        return self._strokes

    def is_empty(self) -> bool:
        return not self._strokes

    def clear(self) -> None:
        self._strokes.clear()
        self._current = None
        self.update()
        self.strokesChanged.emit()

    def undo_last_stroke(self) -> bool:
        if not self._strokes:
            return False
        self._strokes.pop()
        self.update()
        self.strokesChanged.emit()
        return True

    def begin_stroke(self, x: float, y: float, pressure: float) -> None:
        self._current = [(x, y, pressure)]
        self._last_point = QPointF(x, y)
        self.update()

    def extend_stroke(self, x: float, y: float, pressure: float) -> None:
        if self._current is None:
            self.begin_stroke(x, y, pressure)
            return
        self._current.append((x, y, pressure))
        self._last_point = QPointF(x, y)
        self.update()

    def end_stroke(self) -> None:
        if self._current:
            self._strokes.append(self._current)
            self._current = None
            self.strokesChanged.emit()
            self.update()

    def render_png(self) -> bytes:
        if not self._strokes:
            return b""
        xs = [point[0] for stroke in self._strokes for point in stroke]
        ys = [point[1] for stroke in self._strokes for point in stroke]
        if not xs:
            return b""
        left = math.floor(min(xs))
        top = math.floor(min(ys))
        right = math.ceil(max(xs))
        bottom = math.ceil(max(ys))
        size = (max(1, right - left), max(1, bottom - top))
        return render_strokes(
            self._strokes,
            size,
            origin=(float(left), float(top)),
        )

    def paintEvent(self, event: QPaintEvent) -> None:
        painter = QPainter(self)
        painter.fillRect(self.rect(), Qt.GlobalColor.white)
        pen = QPen(
            Qt.GlobalColor.black,
            3,
            Qt.PenStyle.SolidLine,
            Qt.PenCapStyle.RoundCap,
            Qt.PenJoinStyle.RoundJoin,
        )
        painter.setPen(pen)
        for stroke in self._strokes + ([self._current] if self._current else []):
            for (x1, y1, _), (x2, y2, _) in zip(stroke, stroke[1:], strict=False):
                painter.drawLine(QPointF(x1, y1), QPointF(x2, y2))
        painter.end()

    def mousePressEvent(self, event: QMouseEvent) -> None:
        if event.button() == Qt.MouseButton.LeftButton:
            self.begin_stroke(event.position().x(), event.position().y(), 0.5)

    def mouseMoveEvent(self, event: QMouseEvent) -> None:
        if self._current is not None:
            self.extend_stroke(event.position().x(), event.position().y(), 0.5)

    def mouseReleaseEvent(self, event: QMouseEvent) -> None:
        if event.button() == Qt.MouseButton.LeftButton:
            self.end_stroke()

    def tabletEvent(self, event: QTabletEvent) -> None:
        pressure = event.pressure()
        position = event.position()
        if event.type() == QEvent.Type.TabletPress:
            self.begin_stroke(position.x(), position.y(), pressure)
        elif event.type() == QEvent.Type.TabletMove and self._current is not None:
            self.extend_stroke(position.x(), position.y(), pressure)
        elif event.type() == QEvent.Type.TabletRelease:
            self.end_stroke()
        event.accept()
