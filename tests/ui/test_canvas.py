import io

from PIL import Image, ImageOps
from PySide6.QtCore import QEvent, QPoint, QPointF, Qt

from mobian.ui.canvas import Canvas


class _FakeTabletEvent:
    def __init__(
        self, event_type: QEvent.Type, x: float, y: float, pressure: float = 1.0
    ) -> None:
        self._type = event_type
        self._position = QPointF(x, y)
        self._pressure = pressure
        self.accepted = False

    def type(self) -> QEvent.Type:
        return self._type

    def position(self) -> QPointF:
        return self._position

    def pressure(self) -> float:
        return self._pressure

    def accept(self) -> None:
        self.accepted = True


def test_mouse_stroke_is_recorded(qtbot):
    canvas = Canvas()
    qtbot.addWidget(canvas)
    canvas.resize(200, 200)

    qtbot.mousePress(canvas, Qt.LeftButton, pos=QPoint(10, 10))
    qtbot.mouseMove(canvas, pos=QPoint(30, 30))
    qtbot.mouseRelease(canvas, Qt.LeftButton, pos=QPoint(30, 30))

    assert not canvas.is_empty()
    assert len(canvas.strokes) == 1
    assert len(canvas.strokes[0]) >= 2


def test_clear_removes_strokes(qtbot):
    canvas = Canvas()
    qtbot.addWidget(canvas)
    canvas.begin_stroke(1, 1, 1.0)
    canvas.extend_stroke(2, 2, 1.0)
    canvas.end_stroke()
    canvas.clear()
    assert canvas.is_empty()


def _record_stroke(canvas, x1: float, y1: float, x2: float, y2: float) -> None:
    canvas.begin_stroke(x1, y1, 1.0)
    canvas.extend_stroke(x2, y2, 1.0)
    canvas.end_stroke()


def test_undo_last_stroke_removes_only_last_and_emits(qtbot):
    canvas = Canvas()
    qtbot.addWidget(canvas)
    _record_stroke(canvas, 1, 1, 2, 2)
    first_stroke = [tuple(point) for point in canvas.strokes[0]]
    _record_stroke(canvas, 3, 3, 4, 4)

    emitted: list[bool] = []
    canvas.strokesChanged.connect(lambda: emitted.append(True))

    assert canvas.undo_last_stroke() is True
    assert [
        [tuple(point) for point in stroke] for stroke in canvas.strokes
    ] == [first_stroke]
    assert emitted == [True]


def test_repeated_undo_empties_canvas_and_noops_when_empty(qtbot):
    canvas = Canvas()
    qtbot.addWidget(canvas)
    _record_stroke(canvas, 1, 1, 2, 2)
    _record_stroke(canvas, 3, 3, 4, 4)

    emitted: list[bool] = []
    canvas.strokesChanged.connect(lambda: emitted.append(True))

    assert canvas.undo_last_stroke() is True
    assert canvas.undo_last_stroke() is True
    assert canvas.is_empty()
    assert canvas.undo_last_stroke() is False
    assert emitted == [True, True]


def test_undo_preserves_active_stroke(qtbot):
    canvas = Canvas()
    qtbot.addWidget(canvas)
    _record_stroke(canvas, 1, 1, 2, 2)
    canvas.begin_stroke(5, 5, 1.0)
    canvas.extend_stroke(6, 6, 1.0)

    assert canvas.undo_last_stroke() is True
    assert canvas.is_empty()

    canvas.end_stroke()
    assert len(canvas.strokes) == 1
    assert [tuple(point) for point in canvas.strokes[0]] == [
        (5, 5, 1.0),
        (6, 6, 1.0),
    ]


def test_undo_empty_does_not_discard_active_stroke(qtbot):
    canvas = Canvas()
    qtbot.addWidget(canvas)
    canvas.begin_stroke(5, 5, 1.0)
    canvas.extend_stroke(6, 6, 1.0)

    assert canvas.undo_last_stroke() is False

    canvas.end_stroke()
    assert len(canvas.strokes) == 1
    assert [tuple(point) for point in canvas.strokes[0]] == [
        (5, 5, 1.0),
        (6, 6, 1.0),
    ]


def test_tablet_hover_does_not_draw_and_press_records_stroke(qtbot):
    canvas = Canvas()
    qtbot.addWidget(canvas)
    canvas.resize(100, 100)
    emitted: list[bool] = []
    canvas.strokesChanged.connect(lambda: emitted.append(True))

    canvas.tabletEvent(_FakeTabletEvent(QEvent.Type.TabletMove, 5, 5))
    canvas.tabletEvent(_FakeTabletEvent(QEvent.Type.TabletMove, 20, 20))

    image = canvas.grab().toImage()
    assert all(
        image.pixelColor(x, y).lightness() > 200
        for x in range(image.width())
        for y in range(image.height())
    )
    canvas.tabletEvent(_FakeTabletEvent(QEvent.Type.TabletRelease, 20, 20))
    assert canvas.is_empty()
    assert emitted == []

    canvas.tabletEvent(_FakeTabletEvent(QEvent.Type.TabletPress, 10, 10))
    canvas.tabletEvent(_FakeTabletEvent(QEvent.Type.TabletMove, 30, 30))
    canvas.tabletEvent(_FakeTabletEvent(QEvent.Type.TabletRelease, 30, 30))

    assert len(canvas.strokes) == 1
    assert len(canvas.strokes[0]) == 2
    assert emitted == [True]


def test_render_png_is_decodable(qtbot):
    canvas = Canvas()
    qtbot.addWidget(canvas)
    canvas.resize(100, 100)
    canvas.begin_stroke(10, 10, 1.0)
    canvas.extend_stroke(40, 40, 1.0)
    canvas.end_stroke()
    png = canvas.render_png()
    assert Image.open(io.BytesIO(png)).format == "PNG"


def _png_size(png: bytes) -> tuple[int, int]:
    return Image.open(io.BytesIO(png)).size


def _ink_bbox(png: bytes):
    image = Image.open(io.BytesIO(png)).convert("L")
    return ImageOps.invert(image).getbbox()


def test_render_png_empty_canvas_returns_empty(qtbot):
    canvas = Canvas()
    qtbot.addWidget(canvas)

    assert canvas.render_png() == b""


def test_render_png_uses_ink_bbox_size(qtbot):
    canvas = Canvas()
    qtbot.addWidget(canvas)
    canvas.resize(400, 400)
    canvas.begin_stroke(50, 60, 1.0)
    canvas.extend_stroke(150, 160, 1.0)
    canvas.end_stroke()

    png = canvas.render_png()

    assert _png_size(png) == (100 * 2 + 2 * 24, 100 * 2 + 2 * 24)


def test_render_png_single_point_uses_minimum_size(qtbot):
    canvas = Canvas()
    qtbot.addWidget(canvas)
    canvas.begin_stroke(10, 20, 1.0)
    canvas.end_stroke()

    png = canvas.render_png()

    assert _png_size(png) == (1 * 2 + 2 * 24, 1 * 2 + 2 * 24)
    assert _ink_bbox(png) is not None


def test_render_png_keeps_full_ink_after_canvas_shrinks(qtbot):
    canvas = Canvas()
    qtbot.addWidget(canvas)
    canvas.resize(400, 400)
    canvas.begin_stroke(50, 60, 1.0)
    canvas.extend_stroke(150, 380, 1.0)
    canvas.end_stroke()
    before = canvas.render_png()

    canvas.resize(200, 200)
    after = canvas.render_png()

    assert _png_size(after) == _png_size(before) == (100 * 2 + 2 * 24, 320 * 2 + 2 * 24)
    after_box = _ink_bbox(after)
    assert after_box is not None
    left, top, right, bottom = after_box
    assert right - left >= 100 * 2
    assert bottom - top >= 320 * 2
    assert before == after


def test_canvas_uses_crosshair_cursor(qtbot):
    canvas = Canvas()
    qtbot.addWidget(canvas)
    assert canvas.cursor().shape() == Qt.CursorShape.CrossCursor


def test_render_png_uses_floor_ceil_for_fractional_ink(qtbot):
    canvas = Canvas()
    qtbot.addWidget(canvas)
    canvas.begin_stroke(-10.5, 10.25, 1.0)
    canvas.extend_stroke(20.75, 30.5, 1.0)
    canvas.end_stroke()

    png = canvas.render_png()

    assert _png_size(png) == (32 * 2 + 2 * 24, 21 * 2 + 2 * 24)
