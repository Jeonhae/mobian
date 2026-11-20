from PySide6.QtCore import QPoint, Qt

from mobian.ui.canvas import Canvas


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


def test_render_png_is_decodable(qtbot):
    import io

    from PIL import Image

    canvas = Canvas()
    qtbot.addWidget(canvas)
    canvas.resize(100, 100)
    canvas.begin_stroke(10, 10, 1.0)
    canvas.extend_stroke(40, 40, 1.0)
    canvas.end_stroke()
    png = canvas.render_png()
    assert Image.open(io.BytesIO(png)).format == "PNG"
