import io

from PIL import Image, ImageDraw

from mobian.infra.image_renderer import render_strokes, segment_png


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
