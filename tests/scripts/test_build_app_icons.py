import struct
from pathlib import Path

import pytest
from PIL import Image, ImageChops, ImageDraw

from scripts.build_app_icons import (
    LARGE_SIZES,
    SIMPLIFIED_SIZES,
    build_icon_set,
    simplified_icon,
    square_crop,
    write_ico,
)


def make_source(tmp_path: Path) -> Path:
    image = Image.new("RGBA", (200, 200), (0, 0, 0, 0))
    draw = ImageDraw.Draw(image)
    draw.rectangle((40, 60, 160, 140), fill=(200, 100, 50, 255))
    path = tmp_path / "source.png"
    image.save(path)
    return path


def _ico_entries(path: Path) -> tuple[bytes, list[tuple[int, int, int, int, int]]]:
    data = path.read_bytes()
    reserved, kind, count = struct.unpack_from("<HHH", data, 0)
    assert (reserved, kind) == (0, 1)
    entries = []
    for index in range(count):
        width, height, _colors, _reserved, _planes, bpp, size, offset = (
            struct.unpack_from("<BBBBHHII", data, 6 + index * 16)
        )
        entries.append((width, height, bpp, size, offset))
    return data, entries


def test_square_crop_returns_centered_square():
    image = Image.new("RGBA", (200, 200), (0, 0, 0, 0))
    ImageDraw.Draw(image).rectangle((40, 60, 160, 140), fill=(1, 2, 3, 255))

    crop = square_crop(image, margin=10)

    assert crop.width == crop.height
    bbox = image.getchannel("A").getbbox()
    assert bbox is not None
    expected = max(bbox[2] - bbox[0], bbox[3] - bbox[1]) + 20
    assert crop.width == expected
    assert crop.getchannel("A").getbbox() is not None


def test_square_crop_keeps_margin_around_subject():
    image = Image.new("RGBA", (200, 200), (0, 0, 0, 0))
    ImageDraw.Draw(image).rectangle((40, 60, 160, 140), fill=(1, 2, 3, 255))

    crop = square_crop(image, margin=10)
    bbox = crop.getchannel("A").getbbox()

    assert bbox is not None
    left, top, right, bottom = bbox
    assert left >= 10
    assert top >= 10
    assert crop.width - right >= 10
    assert crop.height - bottom >= 10


def test_square_crop_clips_source_at_corner():
    image = Image.new("RGBA", (40, 40), (0, 0, 0, 0))
    ImageDraw.Draw(image).rectangle((0, 0, 10, 10), fill=(1, 2, 3, 255))

    crop = square_crop(image, margin=20)
    bbox = crop.getchannel("A").getbbox()

    assert crop.size == (51, 51)
    assert bbox == (20, 20, 31, 31)


def test_square_crop_rejects_fully_transparent_image():
    image = Image.new("RGBA", (10, 10), (0, 0, 0, 0))

    with pytest.raises(ValueError):
        square_crop(image)


def test_simplified_icon_is_transparent_at_corners():
    icon = simplified_icon()

    assert icon.size == (1024, 1024)
    assert icon.mode == "RGBA"
    assert icon.getpixel((0, 0))[3] == 0
    assert icon.getpixel((512, 512))[3] == 255


def test_write_ico_contains_all_requested_sizes(tmp_path):
    images = {
        16: Image.new("RGBA", (16, 16), (26, 48, 82, 255)),
        32: Image.new("RGBA", (32, 32), (26, 48, 82, 255)),
        256: Image.new("RGBA", (256, 256), (26, 48, 82, 255)),
    }
    path = tmp_path / "test.ico"

    write_ico(path, images)

    assert set(Image.open(path).info["sizes"]) == {(16, 16), (32, 32), (256, 256)}


def test_ico_uses_dib_below_128_and_png_at_128_and_256(tmp_path):
    images = {
        16: Image.new("RGBA", (16, 16), (10, 20, 30, 255)),
        128: Image.new("RGBA", (128, 128), (40, 50, 60, 255)),
        256: Image.new("RGBA", (256, 256), (70, 80, 90, 255)),
    }
    path = tmp_path / "test.ico"
    write_ico(path, images)

    data, entries = _ico_entries(path)
    assert len(entries) == 3
    by_width = {entry[0]: entry for entry in entries}
    assert set(by_width) == {16, 128, 0}  # 256 is encoded as width byte 0

    width, height, bpp, size, offset = by_width[16]
    assert (width, height, bpp) == (16, 16, 32)
    payload = data[offset : offset + size]
    header = struct.unpack_from("<IiiHHIIiiII", payload, 0)
    assert header[0] == 40
    assert header[1] == 16
    assert header[2] == 32
    assert header[4] == 32
    assert payload[40:44] == bytes((30, 20, 10, 255))

    for width_byte, expected_size in ((128, 128), (0, 256)):
        _, _, _, size, offset = by_width[width_byte]
        assert data[offset : offset + 8] == b"\x89PNG\r\n\x1a\n"
        assert size > 8
        png_width, png_height = struct.unpack_from(">II", data, offset + 16)
        assert (png_width, png_height) == (expected_size, expected_size)


def test_build_icon_set_writes_master_sizes_ico_and_preview(tmp_path):
    source = make_source(tmp_path)
    output = tmp_path / "assets"
    preview = tmp_path / "preview.png"

    build_icon_set(source, output, preview)

    assert Image.open(output / "icon-master.png").size == (512, 512)
    for size in (*SIMPLIFIED_SIZES, *LARGE_SIZES):
        assert Image.open(output / f"icon-{size}.png").size == (size, size)
    assert set(Image.open(output / "mobian.ico").info["sizes"]) == {
        (size, size) for size in (*SIMPLIFIED_SIZES, *LARGE_SIZES)
    }
    assert preview.is_file()

    for name in [
        "icon-master.png",
        *(f"icon-{size}.png" for size in (*SIMPLIFIED_SIZES, *LARGE_SIZES)),
    ]:
        with Image.open(output / name) as image:
            assert image.mode == "RGBA"
            assert image.getpixel((0, 0))[3] == 0
            assert not image.info

    with Image.open(preview) as image:
        assert image.format == "PNG"


def test_small_and_large_sizes_use_expected_artwork(tmp_path):
    source = make_source(tmp_path)
    output = tmp_path / "assets"
    preview = tmp_path / "preview.png"

    build_icon_set(source, output, preview)

    with Image.open(source) as opened:
        expected_master = square_crop(opened.convert("RGBA")).resize(
            (512, 512), Image.Resampling.LANCZOS
        )
    with Image.open(output / "icon-master.png") as master:
        assert ImageChops.difference(master, expected_master).getbbox() is None
        master_image = master.copy()

    simplified = simplified_icon()
    for size in SIMPLIFIED_SIZES:
        expected = simplified.resize((size, size), Image.Resampling.LANCZOS)
        with Image.open(output / f"icon-{size}.png") as actual:
            assert ImageChops.difference(actual, expected).getbbox() is None

    for size in LARGE_SIZES:
        expected = master_image.resize((size, size), Image.Resampling.LANCZOS)
        with Image.open(output / f"icon-{size}.png") as actual:
            assert ImageChops.difference(actual, expected).getbbox() is None
