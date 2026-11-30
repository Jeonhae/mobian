import io

from PIL import Image

from mobian.infra.image_renderer import render_strokes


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


def _size(png):
    return Image.open(io.BytesIO(png)).size


def test_render_strokes_does_not_pre_shrink():
    png = render_strokes([[(10.0, 10.0, 1.0), (40.0, 40.0, 1.0)]], (900, 700))
    assert _size(png) == (1848, 1448)
