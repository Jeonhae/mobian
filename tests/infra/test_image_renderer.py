import io

import numpy as np
import pytest
from PIL import Image, ImageDraw

from mobian.infra.image_renderer import (
    CONTENT_PADDING,
    SEGMENT_MARGIN,
    StrokeSegmentationError,
    _content_bbox,
    prepare_for_model,
    render_strokes,
    segment_png,
    segment_strokes,
)


def test_render_strokes_white_background_black_ink():
    png = render_strokes([[(10.0, 10.0, 1.0), (40.0, 40.0, 1.0)]], (100, 100))
    image = Image.open(io.BytesIO(png)).convert("RGB")
    assert image.getpixel((0, 0)) == (255, 255, 255)
    colors = image.getcolors(maxcolors=100000)
    assert any(color == (0, 0, 0) for _, color in colors)


def test_render_size_includes_padding():
    png = render_strokes([[(5.0, 5.0, 1.0), (15.0, 15.0, 1.0)]], (50, 40), scale=2.0, padding=10)
    image = Image.open(io.BytesIO(png))
    assert image.size == (120, 100)


def _bars_png(widths, gap):
    image = Image.new("RGB", (sum(widths) + gap * (len(widths) - 1), 100), "white")
    draw = ImageDraw.Draw(image)
    x = 0
    for width in widths:
        draw.rectangle([x, 10, x + width, 90], fill="black")
        x += width + gap
    buffer = io.BytesIO()
    image.save(buffer, format="PNG")
    return buffer.getvalue()


def test_segments_two_characters_in_order():
    result = segment_png(_bars_png([30, 30], 30))
    assert len(result.segments) == 2
    assert result.excessive is False


def test_no_gap_returns_single_segment():
    result = segment_png(_bars_png([60], 0))
    assert len(result.segments) == 1


def test_many_segments_flagged_excessive():
    result = segment_png(_bars_png([10] * 13, 10))
    assert result.excessive is True
    assert len(result.segments) == 13

def _ink_png(width, height, box):
    image = Image.new("RGB", (width, height), "white")
    ImageDraw.Draw(image).rectangle(box, fill="black")
    buffer = io.BytesIO()
    image.save(buffer, format="PNG")
    return buffer.getvalue()


def _size(png):
    return Image.open(io.BytesIO(png)).size


def test_prepare_crops_to_ink_with_padding():
    png = _ink_png(200, 120, [50, 30, 79, 59])
    assert _size(prepare_for_model(png, padding=10, min_short_side=0)) == (50, 50)


def test_prepare_clamps_padding_at_edges():
    png = _ink_png(100, 100, [0, 0, 9, 9])
    assert _size(prepare_for_model(png, padding=10, min_short_side=0)) == (20, 20)


def test_prepare_upscales_small_ink_to_short_side():
    png = _ink_png(100, 100, [10, 10, 19, 19])
    assert _size(prepare_for_model(png, padding=0)) == (256, 256)


def test_prepare_downscales_long_side():
    png = _ink_png(2000, 1000, [0, 0, 1999, 999])
    assert _size(prepare_for_model(png, padding=0)) == (1024, 512)


def test_prepare_extreme_aspect_prioritizes_long_side():
    png = _ink_png(2000, 100, [0, 0, 1999, 99])
    width, height = _size(prepare_for_model(png, padding=0))
    assert width == 1024
    assert height < 256


def test_prepare_preserves_aspect_ratio():
    png = _ink_png(200, 100, [50, 25, 149, 74])
    assert _size(prepare_for_model(png, padding=0)) == (512, 256)


def test_prepare_no_ink_returns_original_bytes():
    image = Image.new("RGB", (100, 100), "white")
    buffer = io.BytesIO()
    image.save(buffer, format="PNG")
    png = buffer.getvalue()
    assert prepare_for_model(png, padding=10) == png


def test_render_strokes_does_not_pre_shrink():
    png = render_strokes([[(10.0, 10.0, 1.0), (40.0, 40.0, 1.0)]], (900, 700))
    assert _size(png) == (1848, 1448)


def test_segment_png_does_not_pre_shrink():
    image = Image.new("RGB", (100, 2000), "white")
    ImageDraw.Draw(image).rectangle([10, 10, 90, 1990], fill="black")
    buffer = io.BytesIO()
    image.save(buffer, format="PNG")
    result = segment_png(buffer.getvalue())
    assert max(_size(result.segments[0])) == 2000


def test_content_bbox_unions_ink_and_padding():
    image = Image.new("L", (200, 100), "white")
    draw = ImageDraw.Draw(image)
    draw.rectangle([50, 20, 80, 40], fill="black")
    draw.rectangle([120, 60, 140, 80], fill="black")
    assert _content_bbox(image) == (34, 4, 156, 96)


def test_content_bbox_returns_none_without_ink():
    assert _content_bbox(Image.new("L", (50, 50), "white")) is None


def test_content_bbox_clamps_padding_at_edges():
    image = Image.new("L", (100, 100), "white")
    ImageDraw.Draw(image).rectangle([0, 0, 99, 99], fill="black")
    assert _content_bbox(image) == (0, 0, 100, 100)


def test_content_padding_is_16():
    assert CONTENT_PADDING == 16


def test_segment_png_uses_content_width_for_centered_small_text():
    image = Image.new("RGB", (2000, 300), "white")
    draw = ImageDraw.Draw(image)
    draw.rectangle([800, 100, 840, 140], fill="black")
    draw.rectangle([860, 100, 900, 140], fill="black")
    buffer = io.BytesIO()
    image.save(buffer, format="PNG")
    result = segment_png(buffer.getvalue())
    assert len(result.segments) == 2
    for segment in result.segments:
        with Image.open(io.BytesIO(segment)) as crop:
            assert crop.width < 300


def test_segment_png_no_ink_returns_empty_result():
    image = Image.new("RGB", (100, 100), "white")
    buffer = io.BytesIO()
    image.save(buffer, format="PNG")
    result = segment_png(buffer.getvalue())
    assert result.segments == []
    assert result.excessive is False


def test_segment_strokes_preserves_order_and_source_png():
    strokes = [
        [(10, 20, 0.5), (40, 20, 0.5)],
        [(120, 20, 0.5), (150, 20, 0.5)],
    ]
    result = segment_strokes(strokes, (200, 100))
    assert len(result.segments) == 2
    assert result.excessive is False
    assert result.segments[0].strokes == (strokes[0],)
    assert result.segments[1].strokes == (strokes[1],)
    assert result.segments[0].png
    assert result.segments[1].png


def test_segment_strokes_keeps_multiple_strokes_in_one_group():
    strokes = [
        [(10, 20, 0.5), (40, 20, 0.5)],
        [(10, 40, 0.5), (40, 40, 0.5)],
    ]
    result = segment_strokes(strokes, (200, 100))
    assert len(result.segments) == 1
    assert result.segments[0].strokes == (strokes[0], strokes[1])


def test_segment_strokes_empty_returns_empty_result():
    result = segment_strokes([], (200, 100))
    assert result.segments == []
    assert result.excessive is False


def test_segment_strokes_flags_excessive_groups():
    strokes = [
        [(20 + i * 150, 20, 0.5), (80 + i * 150, 20, 0.5)]
        for i in range(13)
    ]
    result = segment_strokes(strokes, (2000, 100))
    assert len(result.segments) == 13
    assert result.excessive is True


def test_segment_strokes_out_of_bounds_raises():
    strokes = [[(500, 20, 0.5), (550, 20, 0.5)]]
    with pytest.raises(StrokeSegmentationError):
        segment_strokes(strokes, (200, 100))


def test_segment_strokes_thin_only_raises():
    strokes = [
        [(20, 10, 0.5), (20, 40, 0.5)],
        [(380, 10, 0.5), (380, 40, 0.5)],
    ]
    with pytest.raises(StrokeSegmentationError):
        segment_strokes(strokes, (400, 100))


def test_segment_strokes_thin_stroke_without_range_raises():
    strokes = [
        [(20, 10, 0.5), (20, 40, 0.5)],
        [(200, 20, 0.5), (500, 20, 0.5)],
    ]
    with pytest.raises(StrokeSegmentationError):
        segment_strokes(strokes, (600, 100))


def test_segment_strokes_normal_grouping_still_works():
    strokes = [
        [(10, 20, 0.5), (40, 20, 0.5)],
        [(120, 20, 0.5), (150, 20, 0.5)],
        [(120, 40, 0.5), (150, 40, 0.5)],
    ]
    result = segment_strokes(strokes, (200, 100))
    assert len(result.segments) == 2
    assert result.segments[0].strokes == (strokes[0],)
    assert result.segments[1].strokes == (strokes[1], strokes[2])
    assert result.excessive is False


def _ink_x_bounds(png):
    image = Image.open(io.BytesIO(png)).convert("L")
    ink = np.asarray(image) < 200
    _, xs = np.where(ink)
    return int(xs.min()), int(xs.max())


def _ink_column_runs(png):
    image = Image.open(io.BytesIO(png)).convert("L")
    has_ink = (np.asarray(image) < 200).any(axis=0)
    runs = int(has_ink[0])
    runs += int(np.sum(has_ink[1:] & ~has_ink[:-1]))
    return runs


def test_segment_strokes_png_matches_assigned_strokes_only():
    strokes = [
        [(10, 20, 0.5), (40, 20, 0.5)],
        [(100, 20, 0.5), (160, 20, 0.5)],
    ]
    result = segment_strokes(strokes, (200, 100))
    assert len(result.segments) == 2
    assert result.segments[0].strokes == (strokes[0],)
    assert result.segments[1].strokes == (strokes[1],)

    first_left, first_right = _ink_x_bounds(result.segments[0].png)
    second_left, second_right = _ink_x_bounds(result.segments[1].png)

    # Each crop holds only its own group's ink: it starts at the shared margin
    # and spans exactly the rendered width of that group (2x for scale=2).
    assert (first_left, first_right) == (SEGMENT_MARGIN, SEGMENT_MARGIN + 60)
    assert (second_left, second_right) == (SEGMENT_MARGIN, SEGMENT_MARGIN + 120)
    assert first_right - first_left < second_right - second_left


def test_segment_strokes_assigns_vertical_stroke_within_group():
    strokes = [
        [(200, 200, 0.5), (260, 200, 0.5)],
        [(230, 170, 0.5), (230, 230, 0.5)],
        [(400, 200, 0.5), (460, 200, 0.5)],
    ]
    result = segment_strokes(strokes, (480, 300))
    assert len(result.segments) == 2
    assert result.segments[0].strokes == (strokes[0], strokes[1])
    assert result.segments[1].strokes == (strokes[2],)


def test_segment_strokes_uses_content_crop_for_wide_canvas():
    strokes = [
        [(800, 100, 0.5), (840, 100, 0.5)],
        [(860, 100, 0.5), (900, 100, 0.5)],
    ]
    result = segment_strokes(strokes, (2000, 300))
    assert len(result.segments) == 2
    assert [len(segment.strokes) for segment in result.segments] == [1, 1]
    for segment in result.segments:
        with Image.open(io.BytesIO(segment.png)) as crop:
            assert crop.width < 300


def test_segment_strokes_wide_canvas_keeps_vertical_stroke_in_group():
    strokes = [
        [(800, 100, 0.5), (900, 100, 0.5)],
        [(850, 60, 0.5), (850, 140, 0.5)],
        [(1100, 100, 0.5), (1200, 100, 0.5)],
    ]
    result = segment_strokes(strokes, (2000, 300))
    assert len(result.segments) == 2
    assert result.segments[0].strokes == (strokes[0], strokes[1])
    assert result.segments[1].strokes == (strokes[2],)


def test_segment_strokes_wide_canvas_png_matches_assigned_strokes_only():
    strokes = [
        [(800, 100, 0.5), (850, 100, 0.5)],
        [(1100, 100, 0.5), (1200, 100, 0.5)],
    ]
    result = segment_strokes(strokes, (2000, 300))
    assert len(result.segments) == 2
    assert result.segments[0].strokes == (strokes[0],)
    assert result.segments[1].strokes == (strokes[1],)

    first_left, first_right = _ink_x_bounds(result.segments[0].png)
    second_left, second_right = _ink_x_bounds(result.segments[1].png)

    assert first_left == SEGMENT_MARGIN
    assert second_left == SEGMENT_MARGIN
    assert first_right - first_left == 100
    assert second_right - second_left == 200


def test_segment_png_close_gap_crops_do_not_include_neighbor_ink():
    result = segment_png(_bars_png([30, 30], 5))
    assert len(result.segments) == 2
    for segment in result.segments:
        assert _ink_column_runs(segment) == 1


def test_segment_strokes_close_gap_crops_do_not_include_neighbor_ink():
    strokes = [
        [(10, 20, 0.5), (30, 20, 0.5)],
        [(33, 20, 0.5), (53, 20, 0.5)],
    ]
    result = segment_strokes(strokes, (100, 100))
    assert len(result.segments) == 2
    assert result.segments[0].strokes == (strokes[0],)
    assert result.segments[1].strokes == (strokes[1],)
    for segment in result.segments:
        assert _ink_column_runs(segment.png) == 1


def test_segment_strokes_nonempty_without_content_bbox_raises(monkeypatch):
    monkeypatch.setattr(
        "mobian.infra.image_renderer._content_bbox",
        lambda image: None,
    )
    strokes = [[(10, 20, 0.5), (40, 20, 0.5)]]
    with pytest.raises(StrokeSegmentationError):
        segment_strokes(strokes, (200, 100))
