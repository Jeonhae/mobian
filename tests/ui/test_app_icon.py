from PIL import Image

from mobian.ui.icons import ICON_SIZES, assets_dir, load_app_icon
from scripts.build_app_icons import SIMPLIFIED_SIZES


def test_assets_cover_all_sizes():
    for size in ICON_SIZES:
        path = assets_dir() / f"icon-{size}.png"
        assert path.is_file()
        with Image.open(path) as image:
            image.load()
            assert image.size == (size, size)


def test_load_app_icon_has_expected_sizes(qapp):
    icon = load_app_icon()

    assert not icon.isNull()
    assert {(item.width(), item.height()) for item in icon.availableSizes()} == {
        (size, size) for size in ICON_SIZES
    }


def test_load_app_icon_skips_missing_sizes(qapp, tmp_path):
    (tmp_path / "icon-32.png").write_bytes(
        (assets_dir() / "icon-32.png").read_bytes()
    )

    icon = load_app_icon(tmp_path)

    assert not icon.isNull()
    assert {(item.width(), item.height()) for item in icon.availableSizes()} == {
        (32, 32)
    }


def test_load_app_icon_returns_null_when_no_assets(qapp, tmp_path):
    icon = load_app_icon(tmp_path)

    assert icon.isNull()


def test_assets_dir_points_to_package_assets():
    directory = assets_dir()

    assert directory.name == "assets"
    assert directory.parent.name == "mobian"


def test_generator_sizes_match_runtime_sizes():
    assert SIMPLIFIED_SIZES == ICON_SIZES
