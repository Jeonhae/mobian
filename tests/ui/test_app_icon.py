from PIL import Image

from mobian.ui.icons import ICON_SIZES, assets_dir, load_app_icon


def test_assets_cover_all_sizes():
    for size in ICON_SIZES:
        path = assets_dir() / f"icon-{size}.png"
        assert path.is_file()
        assert Image.open(path).size == (size, size)


def test_load_app_icon_has_expected_sizes(qapp):
    icon = load_app_icon()

    assert not icon.isNull()
    sizes = {(item.width(), item.height()) for item in icon.availableSizes()}
    assert {(16, 16), (32, 32), (48, 48), (256, 256)} <= sizes


def test_load_app_icon_skips_missing_sizes(qapp, tmp_path):
    (tmp_path / "icon-32.png").write_bytes(
        (assets_dir() / "icon-32.png").read_bytes()
    )

    icon = load_app_icon(tmp_path)

    assert not icon.isNull()
    assert {(item.width(), item.height()) for item in icon.availableSizes()} == {
        (32, 32)
    }
