import io
from dataclasses import dataclass

import numpy as np
from PIL import Image, ImageDraw

from mobian.core.models import Stroke

MAX_SIDE = 1024


@dataclass
class SegmentationResult:
    segments: list[bytes]
    excessive: bool


def _stroke_width(pressure: float, scale: float) -> int:
    return max(1, round((1.5 + 2.5 * max(0.0, min(1.0, pressure))) * scale))


def render_strokes(
    strokes: list[Stroke],
    size: tuple[int, int],
    *,
    scale: float = 2.0,
    padding: int = 24,
) -> bytes:
    width = round(size[0] * scale) + 2 * padding
    height = round(size[1] * scale) + 2 * padding
    image = Image.new("RGB", (width, height), "white")
    draw = ImageDraw.Draw(image)
    for stroke in strokes:
        if not stroke:
            continue
        if len(stroke) == 1:
            x, y, pressure = stroke[0]
            radius = _stroke_width(pressure, scale) / 2
            cx, cy = x * scale + padding, y * scale + padding
            draw.ellipse([cx - radius, cy - radius, cx + radius, cy + radius], fill="black")
            continue
        points = [(x * scale + padding, y * scale + padding) for x, y, _ in stroke]
        draw.line(points, fill="black", width=_stroke_width(stroke[-1][2], scale), joint="curve")
    buffer = io.BytesIO()
    image.save(buffer, format="PNG")
    return buffer.getvalue()


def _encode_segment(image: Image.Image) -> bytes:
    buffer = io.BytesIO()
    image.save(buffer, format="PNG")
    return buffer.getvalue()


def prepare_for_model(
    png: bytes,
    *,
    padding: int = 32,
    min_short_side: int = 256,
    max_side: int = MAX_SIDE,
) -> bytes:
    image = Image.open(io.BytesIO(png)).convert("L")
    ink = np.asarray(image) < 200
    ys, xs = np.where(ink)
    if len(xs) == 0:
        return png
    left = max(0, int(xs.min()) - padding)
    top = max(0, int(ys.min()) - padding)
    right = min(image.width, int(xs.max()) + 1 + padding)
    bottom = min(image.height, int(ys.max()) + 1 + padding)
    crop = image.crop((left, top, right, bottom)).convert("RGB")
    short = min(crop.size)
    long = max(crop.size)
    scale = max(1.0, min_short_side / short)
    if long * scale > max_side:
        scale = max_side / long
    if scale != 1.0:
        crop = crop.resize(
            (max(1, round(crop.width * scale)), max(1, round(crop.height * scale))),
            Image.Resampling.LANCZOS,
        )
    buffer = io.BytesIO()
    crop.save(buffer, format="PNG")
    return buffer.getvalue()


def segment_png(
    png: bytes,
    *,
    max_segments: int = 12,
    min_gap_ratio: float = 0.02,
    min_width_ratio: float = 0.02,
) -> SegmentationResult:
    image = Image.open(io.BytesIO(png)).convert("L")
    ink = np.asarray(image) < 200
    column_ink = ink.sum(axis=0)
    width = image.width
    min_gap = max(2, round(width * min_gap_ratio))
    min_width = max(2, round(width * min_width_ratio))

    ranges: list[tuple[int, int]] = []
    run_start: int | None = None
    gap = 0
    for x, count in enumerate(column_ink):
        if count > 0:
            if run_start is None:
                run_start = x
            gap = 0
        elif run_start is not None:
            gap += 1
            if gap >= min_gap:
                ranges.append((run_start, x - gap + 1))
                run_start = None
                gap = 0
    if run_start is not None:
        ranges.append((run_start, width))

    ranges = [(start, end) for start, end in ranges if end - start >= min_width]
    segments = [
        _encode_segment(image.crop((max(0, start - 8), 0, min(width, end + 8), image.height)))
        for start, end in ranges
    ]
    return SegmentationResult(segments=segments, excessive=len(segments) > max_segments)
