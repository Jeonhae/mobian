from pathlib import Path

from PIL import Image, ImageDraw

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


def test_square_crop_returns_centered_square():
    image = Image.new("RGBA", (200, 200), (0, 0, 0, 0))
    ImageDraw.Draw(image).rectangle((40, 60, 160, 140), fill=(1, 2, 3, 255))

    crop = square_crop(image, margin=10)

    assert crop.width == crop.height
    assert crop.width == max(121, 81) + 20
    assert crop.getchannel("A").getbbox() is not None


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
