import io
from collections.abc import Sequence
from dataclasses import dataclass

import numpy as np
from PIL import Image, ImageDraw

from mobian.core.models import Stroke

MAX_SIDE = 1024
DEFAULT_SCALE = 2.0
DEFAULT_PADDING = 24
SEGMENT_MARGIN = 8
CONTENT_PADDING = 16


@dataclass
class SegmentationResult:
    segments: list[bytes]
    excessive: bool


@dataclass(frozen=True)
class StrokeSegment:
    strokes: tuple[Stroke, ...]
    png: bytes


@dataclass
class StrokeSegmentationResult:
    segments: list[StrokeSegment]
    excessive: bool


class StrokeSegmentationError(RuntimeError):
    pass


def _stroke_width(pressure: float, scale: float) -> int:
    return max(1, round((1.5 + 2.5 * max(0.0, min(1.0, pressure))) * scale))


def render_strokes(
    strokes: list[Stroke],
    size: tuple[int, int],
    *,
    scale: float = DEFAULT_SCALE,
    padding: int = DEFAULT_PADDING,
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


def _content_bbox(
    image: Image.Image, padding: int = CONTENT_PADDING
) -> tuple[int, int, int, int] | None:
    ink = np.asarray(image.convert("L")) < 200
    ys, xs = np.where(ink)
    if len(xs) == 0:
        return None
    left = max(0, int(xs.min()) - padding)
    top = max(0, int(ys.min()) - padding)
    right = min(image.width, int(xs.max()) + padding)
    bottom = min(image.height, int(ys.max()) + padding)
    return left, top, right, bottom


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


def _column_ranges(
    image: Image.Image,
    *,
    min_gap_ratio: float = 0.02,
    min_width_ratio: float = 0.02,
) -> list[tuple[int, int]]:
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

    return [(start, end) for start, end in ranges if end - start >= min_width]


def _crop_segment(
    image: Image.Image,
    start: int,
    end: int,
    *,
    prev_end: int = 0,
    next_start: int | None = None,
) -> bytes:
    left = max(0, prev_end, start - SEGMENT_MARGIN)
    right = min(image.width, end + SEGMENT_MARGIN)
    if next_start is not None:
        right = min(right, next_start)
    return _encode_segment(image.crop((left, 0, right, image.height)))


def _crop_ranges(image: Image.Image, ranges: Sequence[tuple[int, int]]) -> list[bytes]:
    crops: list[bytes] = []
    for index, (start, end) in enumerate(ranges):
        prev_end = ranges[index - 1][1] if index > 0 else 0
        next_start = ranges[index + 1][0] if index + 1 < len(ranges) else None
        crops.append(
            _crop_segment(
                image,
                start,
                end,
                prev_end=prev_end,
                next_start=next_start,
            )
        )
    return crops


def _assign_range(
    low: float, high: float, ranges: Sequence[tuple[int, int]]
) -> int | None:
    best_index: int | None = None
    best_overlap = 0.0
    for index, (start, end) in enumerate(ranges):
        overlap = min(high, end) - max(low, start)
        if overlap > best_overlap:
            best_overlap = overlap
            best_index = index
    return best_index


def segment_png(
    png: bytes,
    *,
    max_segments: int = 12,
    min_gap_ratio: float = 0.02,
    min_width_ratio: float = 0.02,
) -> SegmentationResult:
    image = Image.open(io.BytesIO(png)).convert("L")
    bbox = _content_bbox(image)
    if bbox is None:
        return SegmentationResult(segments=[], excessive=False)
    content = image.crop(bbox)
    ranges = _column_ranges(
        content, min_gap_ratio=min_gap_ratio, min_width_ratio=min_width_ratio
    )
    segments = _crop_ranges(content, ranges)
    return SegmentationResult(segments=segments, excessive=len(segments) > max_segments)


def segment_strokes(
    strokes: Sequence[Stroke],
    size: tuple[int, int],
    *,
    max_segments: int = 12,
) -> StrokeSegmentationResult:
    stroke_list = list(strokes)
    if not any(stroke_list):
        return StrokeSegmentationResult(segments=[], excessive=False)

    for stroke in stroke_list:
        for x, y, _ in stroke:
            if x < 0 or y < 0 or x > size[0] or y > size[1]:
                raise StrokeSegmentationError(f"stroke point ({x}, {y}) outside canvas {size}")

    png = render_strokes(stroke_list, size)
    image = Image.open(io.BytesIO(png)).convert("L")
    bbox = _content_bbox(image)
    if bbox is None:
        raise StrokeSegmentationError("no content bbox found for non-empty strokes")
    content = image.crop(bbox)
    content_left = bbox[0]
    ranges = _column_ranges(content)
    if not ranges:
        raise StrokeSegmentationError("no column ranges found for non-empty strokes")

    groups: list[list[Stroke]] = [[] for _ in ranges]
    for stroke in stroke_list:
        if not stroke:
            continue
        xs = [
            x * DEFAULT_SCALE + DEFAULT_PADDING - content_left for x, _, _ in stroke
        ]
        half_width = _stroke_width(stroke[-1][2], DEFAULT_SCALE) / 2
        index = _assign_range(min(xs) - half_width, max(xs) + half_width, ranges)
        if index is None:
            raise StrokeSegmentationError("stroke does not overlap any column range")
        groups[index].append(stroke)

    if any(not group for group in groups):
        raise StrokeSegmentationError("column range has no assigned strokes")

    crops = _crop_ranges(content, ranges)
    segments = [
        StrokeSegment(strokes=tuple(group), png=png)
        for group, png in zip(groups, crops, strict=True)
    ]
    return StrokeSegmentationResult(
        segments=segments, excessive=len(segments) > max_segments
    )
