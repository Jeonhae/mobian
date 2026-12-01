import io

from PIL import Image, ImageDraw

from mobian.core.models import Stroke

DEFAULT_SCALE = 2.0
DEFAULT_PADDING = 24


def _stroke_width(pressure: float, scale: float) -> int:
    return max(1, round((1.5 + 2.5 * max(0.0, min(1.0, pressure))) * scale))


def render_strokes(
    strokes: list[Stroke],
    size: tuple[int, int],
    *,
    scale: float = DEFAULT_SCALE,
    padding: int = DEFAULT_PADDING,
    origin: tuple[float, float] = (0.0, 0.0),
) -> bytes:
    width = round(size[0] * scale) + 2 * padding
    height = round(size[1] * scale) + 2 * padding
    image = Image.new("RGB", (width, height), "white")
    draw = ImageDraw.Draw(image)
    # origin is in stroke coordinates and is applied before scaling.
    origin_x, origin_y = origin
    for stroke in strokes:
        if not stroke:
            continue
        if len(stroke) == 1:
            x, y, pressure = stroke[0]
            radius = _stroke_width(pressure, scale) / 2
            cx = (x - origin_x) * scale + padding
            cy = (y - origin_y) * scale + padding
            draw.ellipse(
                [cx - radius, cy - radius, cx + radius, cy + radius],
                fill="black",
            )
            continue
        points = [
            ((x - origin_x) * scale + padding, (y - origin_y) * scale + padding)
            for x, y, _ in stroke
        ]
        draw.line(
            points,
            fill="black",
            width=_stroke_width(stroke[-1][2], scale),
            joint="curve",
        )
    buffer = io.BytesIO()
    image.save(buffer, format="PNG")
    return buffer.getvalue()
