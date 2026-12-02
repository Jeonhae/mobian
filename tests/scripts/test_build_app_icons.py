import struct
from pathlib import Path

from PIL import Image, ImageChops

from scripts.build_app_icons import (
    SIMPLIFIED_SIZES,
    build_icon_set,
    simplified_icon,
    write_ico,
)

PROJECT_ROOT = Path(__file__).resolve().parents[2]
ASSETS = PROJECT_ROOT / "src" / "mobian" / "assets"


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


def test_sizes_cover_required_set():
    assert SIMPLIFIED_SIZES == (16, 20, 24, 32, 40, 48, 64, 128, 256)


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

    with Image.open(path) as ico:
        assert set(ico.info["sizes"]) == {(16, 16), (32, 32), (256, 256)}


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
    assert set(by_width) == {16, 128, 0}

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


def test_build_icon_set_writes_all_sizes_ico_and_preview(tmp_path):
    output = tmp_path / "assets"
    preview = tmp_path / "preview.png"

    output.mkdir()
    (output / "icon-master.png").write_bytes(b"stale")
    build_icon_set(output, preview)

    for size in SIMPLIFIED_SIZES:
        with Image.open(output / f"icon-{size}.png") as image:
            assert image.size == (size, size)
            assert image.mode == "RGBA"
            assert image.getpixel((0, 0))[3] == 0
            assert not image.info

    with Image.open(output / "mobian.ico") as ico:
        assert set(ico.info["sizes"]) == {
            (size, size) for size in SIMPLIFIED_SIZES
        }
    assert not (output / "icon-master.png").exists()
    assert preview.is_file()
    with Image.open(preview) as image:
        assert image.format == "PNG"


def test_all_sizes_use_simplified_artwork(tmp_path):
    output = tmp_path / "assets"
    preview = tmp_path / "preview.png"

    build_icon_set(output, preview)

    simplified = simplified_icon()
    for size in SIMPLIFIED_SIZES:
        expected = simplified.resize((size, size), Image.Resampling.LANCZOS)
        with Image.open(output / f"icon-{size}.png") as actual:
            assert ImageChops.difference(actual, expected).getbbox(alpha_only=False) is None


def test_ico_frames_match_exported_pngs(tmp_path):
    output = tmp_path / "assets"
    preview = tmp_path / "preview.png"

    build_icon_set(output, preview)

    with Image.open(output / "mobian.ico") as ico:
        for size in SIMPLIFIED_SIZES:
            frame = ico.ico.getimage((size, size)).convert("RGBA")
            with Image.open(output / f"icon-{size}.png") as png:
                assert (
                    ImageChops.difference(frame, png).getbbox(alpha_only=False)
                    is None
                )


def test_committed_assets_match_simplified_artwork():
    pngs = sorted(ASSETS.glob("icon-*.png"))
    assert {path.name for path in pngs} == {
        f"icon-{size}.png" for size in SIMPLIFIED_SIZES
    }
    assert (ASSETS / "mobian.ico").is_file()
    assert not (ASSETS / "icon-master.png").exists()

    simplified = simplified_icon()
    for size in SIMPLIFIED_SIZES:
        expected = simplified.resize((size, size), Image.Resampling.LANCZOS)
        with Image.open(ASSETS / f"icon-{size}.png") as actual:
            assert ImageChops.difference(actual, expected).getbbox(alpha_only=False) is None

    with Image.open(ASSETS / "mobian.ico") as ico:
        for size in SIMPLIFIED_SIZES:
            frame = ico.ico.getimage((size, size)).convert("RGBA")
            expected = simplified.resize(
                (size, size), Image.Resampling.LANCZOS
            )
            assert (
                ImageChops.difference(frame, expected).getbbox(alpha_only=False)
                is None
            )
