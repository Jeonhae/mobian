from pathlib import Path

from PySide6.QtCore import QSize
from PySide6.QtGui import QIcon

ICON_SIZES = (16, 20, 24, 32, 40, 48, 64, 128, 256)


def assets_dir() -> Path:
    return Path(__file__).resolve().parent.parent / "assets"


def load_app_icon(directory: Path | None = None) -> QIcon:
    icon = QIcon()
    root = directory if directory is not None else assets_dir()
    for size in ICON_SIZES:
        path = root / f"icon-{size}.png"
        if path.is_file():
            icon.addFile(str(path), QSize(size, size))
    return icon
