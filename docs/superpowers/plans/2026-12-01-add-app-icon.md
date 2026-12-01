# Add App Icon Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** Give mobian a hybrid-size application icon for the title bar, taskbar, Alt+Tab, Explorer, and pinned shortcut, and make the taskbar identify the app as `mobian` instead of Python.

**Architecture:** A generator script crops the provided 1024 px emblem and produces a 512 px master, a simplified navy/gold pen-nib mark for 16–40 px, a full emblem for 48–256 px, and a mixed-size `mobian.ico`. A small QIcon loader reads the size-specific PNGs; `app.py` applies the icon and a stable AppUserModelID; PyInstaller embeds the ICO and packages the assets.

**Tech Stack:** Python 3.12, PySide6, Pillow, pytest + pytest-qt, PyInstaller, PowerShell.

**Design:** `docs/superpowers/specs/2026-12-01-add-app-icon-design.md`

**OpenSpec change:** `openspec/changes/add-app-icon/`

**Source image:** The controller supplies the provided 1024 px PNG through the `MOBIAN_ICON_SOURCE` environment variable at execution time. The original is never committed; only the cropped master and derived assets are.

**Execution note:** Work in a feature worktree. After each task, tick the matching items in `openspec/changes/add-app-icon/tasks.md` and include that file in the task commit.

---

## File Structure

Create:

- `scripts/build_app_icons.py` — crop, simplified mark, size set, preview, mixed ICO.
- `src/mobian/assets/` — generated `icon-master.png`, `icon-16.png` … `icon-256.png`, `mobian.ico`.
- `src/mobian/ui/icons.py` — `ICON_SIZES`, `assets_dir()`, `load_app_icon()`.
- `tests/scripts/test_build_app_icons.py` — generator tests.
- `tests/ui/test_app_icon.py` — QIcon loading and asset tests.
- `docs/assets/icon-preview.png` — generated review sheet (not packaged).

Modify:

- `src/mobian/app.py` — AUMID helper + QIcon wiring.
- `tests/test_app.py` — fake QApplication/Window `setWindowIcon`, icon assertions.
- `scripts/build.ps1` — `--icon` and `--add-data`.
- `openspec/changes/add-app-icon/tasks.md` — tick progress.

No new dependencies; Pillow and PySide6 already exist.

---

## Task 1: Icon Generator, Assets, and Preview

**Files:**
- Create: `scripts/build_app_icons.py`
- Create: `tests/scripts/test_build_app_icons.py`
- Generate: `src/mobian/assets/`, `docs/assets/icon-preview.png`

- [ ] **Step 1: Write the failing generator tests**

Create `tests/scripts/test_build_app_icons.py`:

```python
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
```

- [ ] **Step 2: Run the tests to verify they fail**

```powershell
uv run --no-sync pytest tests/scripts/test_build_app_icons.py -q
```

Expected: FAIL with `ModuleNotFoundError: No module named 'scripts.build_app_icons'`.

- [ ] **Step 3: Implement the generator**

Create `scripts/build_app_icons.py`:

```python
#!/usr/bin/env python
from __future__ import annotations

import argparse
import struct
from io import BytesIO
from pathlib import Path

from PIL import Image, ImageDraw

MASTER_SIZE = 512
SIMPLIFIED_SIZES = (16, 20, 24, 32, 40)
LARGE_SIZES = (48, 64, 128, 256)
ICO_SIZES = (*SIMPLIFIED_SIZES, *LARGE_SIZES)

NAVY = (26, 48, 82, 255)
GOLD = (201, 164, 92, 255)
NIB = (217, 181, 106, 255)
DARK_GOLD = (140, 107, 47, 255)
HIGHLIGHT = (240, 230, 200, 255)
TRANSPARENT = (0, 0, 0, 0)


def square_crop(image: Image.Image, *, margin: int = 20) -> Image.Image:
    alpha = image.getchannel("A")
    bbox = alpha.getbbox()
    if bbox is None:
        raise ValueError("source image has no opaque pixels")
    left, top, right, bottom = bbox
    center_x = (left + right) // 2
    center_y = (top + bottom) // 2
    side = max(right - left, bottom - top) + 2 * margin
    half = side // 2
    box = (
        center_x - half,
        center_y - half,
        center_x - half + side,
        center_y - half + side,
    )
    canvas = Image.new("RGBA", (side, side), TRANSPARENT)
    source_box = (
        max(0, box[0]),
        max(0, box[1]),
        min(image.width, box[2]),
        min(image.height, box[3]),
    )
    if source_box[2] > source_box[0] and source_box[3] > source_box[1]:
        canvas.paste(
            image.crop(source_box),
            (source_box[0] - box[0], source_box[1] - box[1]),
        )
    return canvas


def simplified_icon() -> Image.Image:
    image = Image.new("RGBA", (1024, 1024), TRANSPARENT)
    draw = ImageDraw.Draw(image)
    draw.ellipse((40, 40, 984, 984), fill=DARK_GOLD)
    draw.ellipse((48, 48, 976, 976), fill=GOLD)
    draw.ellipse((112, 112, 912, 912), fill=NAVY)

    nib = [(392, 300), (632, 300), (560, 540), (512, 790), (464, 540)]
    draw.polygon(nib, fill=NIB)
    draw.line(nib + [nib[0]], fill=DARK_GOLD, width=8)

    draw.polygon([(496, 390), (528, 390), (512, 740)], fill=NAVY)
    draw.ellipse((478, 360, 546, 428), fill=NAVY)
    draw.ellipse((486, 368, 538, 420), fill=GOLD)
    draw.ellipse((500, 382, 524, 406), fill=NAVY)
    draw.line([(420, 340), (470, 520), (500, 700)], fill=HIGHLIGHT, width=8)
    return image


def _save_png(image: Image.Image, path: Path) -> None:
    clean = image.copy()
    clean.info.clear()
    clean.save(path, format="PNG")


def _bmp_frame(image: Image.Image) -> bytes:
    image = image.convert("RGBA")
    width, height = image.size
    pixels = image.load()
    xor = bytearray()
    for y in range(height - 1, -1, -1):
        for x in range(width):
            red, green, blue, alpha = pixels[x, y]
            xor.extend((blue, green, red, alpha))
    mask_row_bytes = ((width + 31) // 32) * 4
    and_mask = bytearray()
    for y in range(height - 1, -1, -1):
        row = bytearray(mask_row_bytes)
        for x in range(width):
            if pixels[x, y][3] == 0:
                row[x // 8] |= 0x80 >> (x % 8)
        and_mask.extend(row)
    header = struct.pack(
        "<IiiHHIIiiII",
        40,
        width,
        height * 2,
        1,
        32,
        0,
        len(xor) + len(and_mask),
        0,
        0,
        0,
        0,
    )
    return header + bytes(xor) + bytes(and_mask)


def _png_frame(image: Image.Image) -> bytes:
    buffer = BytesIO()
    image.save(buffer, format="PNG")
    return buffer.getvalue()


def write_ico(path: Path, images: dict[int, Image.Image]) -> None:
    entries = bytearray()
    payloads = bytearray()
    offset = 6 + 16 * len(images)
    for size in sorted(images):
        image = images[size]
        payload = _png_frame(image) if size >= 128 else _bmp_frame(image)
        width_byte = 0 if size >= 256 else size
        entries.extend(
            struct.pack(
                "<BBBBHHII",
                width_byte,
                width_byte,
                0,
                0,
                1,
                32,
                len(payload),
                offset,
            )
        )
        payloads.extend(payload)
        offset += len(payload)
    header = struct.pack("<HHH", 0, 1, len(images))
    path.write_bytes(header + bytes(entries) + bytes(payloads))


def _write_preview(master: Image.Image, simplified: Image.Image, path: Path) -> None:
    large = (256, 128, 64, 48)
    small = (40, 32, 24, 20, 16)
    pad = 16
    width = max(
        pad + sum(size + pad for size in large),
        pad + sum(size + pad for size in small),
    )
    height = pad + 256 + pad + 40 + pad
    sheet = Image.new("RGBA", (width, height), (245, 245, 245, 255))
    x = pad
    for size in large:
        thumb = master.resize((size, size), Image.Resampling.LANCZOS)
        sheet.alpha_composite(thumb, (x, pad))
        x += size + pad
    x = pad
    for size in small:
        thumb = simplified.resize((size, size), Image.Resampling.LANCZOS)
        sheet.alpha_composite(thumb, (x, pad + 256 + pad))
        x += size + pad
    path.parent.mkdir(parents=True, exist_ok=True)
    sheet.save(path)


def build_icon_set(source: Path, output: Path, preview: Path) -> None:
    source_image = Image.open(source).convert("RGBA")
    master = square_crop(source_image).resize(
        (MASTER_SIZE, MASTER_SIZE), Image.Resampling.LANCZOS
    )
    simplified = simplified_icon()
    output.mkdir(parents=True, exist_ok=True)

    _save_png(master, output / "icon-master.png")
    images: dict[int, Image.Image] = {}
    for size in LARGE_SIZES:
        image = master.resize((size, size), Image.Resampling.LANCZOS)
        _save_png(image, output / f"icon-{size}.png")
        images[size] = image
    for size in SIMPLIFIED_SIZES:
        image = simplified.resize((size, size), Image.Resampling.LANCZOS)
        _save_png(image, output / f"icon-{size}.png")
        images[size] = image

    write_ico(output / "mobian.ico", {size: images[size] for size in ICO_SIZES})
    _write_preview(master, simplified, preview)


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--input", required=True, type=Path)
    parser.add_argument("--output", default=Path("src/mobian/assets"), type=Path)
    parser.add_argument(
        "--preview", default=Path("docs/assets/icon-preview.png"), type=Path
    )
    args = parser.parse_args(argv)
    build_icon_set(args.input, args.output, args.preview)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
```

- [ ] **Step 4: Run the generator tests to verify they pass**

```powershell
uv run --no-sync pytest tests/scripts/test_build_app_icons.py -q
```

Expected: 4 passed.

- [ ] **Step 5: Generate the real assets**

The controller sets `MOBIAN_ICON_SOURCE` to the provided 1024 px PNG. Run:

```powershell
uv run --no-sync python scripts/build_app_icons.py --input $env:MOBIAN_ICON_SOURCE
```

Verify:

```powershell
uv run --no-sync python -c "from pathlib import Path; from PIL import Image; d=Path('src/mobian/assets'); print(sorted(p.name for p in d.iterdir())); print(Image.open(d/'icon-master.png').size); print(sorted(Image.open(d/'mobian.ico').info['sizes']))"
```

Expected: master 512x512; icons 16–256; ICO lists all 9 sizes; `docs/assets/icon-preview.png` exists.

- [ ] **Step 6: Inspect the preview and run generator checks**

Open `docs/assets/icon-preview.png` and confirm: the 48–256 row keeps the full emblem; the 16–40 row shows a navy circle, gold ring, and recognizable gold nib; no text or unexpected background.

Then run:

```powershell
uv run --no-sync ruff check scripts/build_app_icons.py tests/scripts/test_build_app_icons.py
uv run --no-sync mypy src
```

- [ ] **Step 7: Commit**

```powershell
git add scripts/build_app_icons.py tests/scripts/test_build_app_icons.py src/mobian/assets docs/assets/icon-preview.png openspec/changes/add-app-icon/tasks.md
git commit -m "feat: add hybrid app icon assets"
```

Tick OpenSpec tasks `1.1`–`1.4` in `openspec/changes/add-app-icon/tasks.md` before committing.

### Review hardening (Task 1)

The committed test and generator code is authoritative; this subsection records the review changes that strengthened it beyond the original blocks above.

**Added generator tests** in `tests/scripts/test_build_app_icons.py`:

- `_ico_entries()` parses the hand-rolled ICO directory with `struct.unpack_from`.
- `test_ico_uses_dib_below_128_and_png_at_128_and_256` checks the width bytes
  `{16, 128, 0}` (256 is encoded as 0), verifies a 32-bpp DIB header and BGRA
  bottom-up first pixel for the 16 px frame, and asserts the PNG signature for the
  128 and 256 frames.
- `test_square_crop_keeps_margin_around_subject` asserts at least the requested
  margin on all four sides.
- `test_square_crop_clips_source_at_corner` asserts a source clipped at the canvas
  corner yields a 51 x 51 result with alpha bbox `(20, 20, 31, 31)` (PIL rectangle
  bounds are inclusive, so the subject spans 11 px).
- `test_square_crop_rejects_fully_transparent_image` asserts `ValueError`.
- The centered-crop test derives its expected side from the source alpha bbox.
- The build test asserts RGBA mode, a transparent top-left corner, and empty PNG
  metadata for the master and every size PNG, plus PNG format for the preview.

**Generator hardening** in `scripts/build_app_icons.py`:

- `PROJECT_ROOT` resolves the default `--output` and `--preview` paths independently
  of the current working directory.
- `square_crop` rejects images without an alpha channel before reading it.
- `_png_frame` strips metadata before encoding ICO PNG frames, so source AIGC chunks
  cannot leak into the ICO.
- `build_icon_set` opens the source image with a context manager.
- `write_ico` rejects sizes above 256 and frames whose pixel dimensions do not match
  their directory size.
- Preview rows are derived from `LARGE_SIZES` and `SIMPLIFIED_SIZES`.

Task 1 now has 8 generator tests (4 original + 4 added).

---

## Task 2: Runtime QIcon Loader

**Files:**
- Create: `src/mobian/ui/icons.py`
- Create: `tests/ui/test_app_icon.py`

- [ ] **Step 1: Write the failing loader tests**

Create `tests/ui/test_app_icon.py`:

```python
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
```

- [ ] **Step 2: Run the tests to verify they fail**

```powershell
uv run --no-sync pytest tests/ui/test_app_icon.py -q
```

Expected: FAIL with `ModuleNotFoundError: No module named 'mobian.ui.icons'`.

- [ ] **Step 3: Implement the loader**

Create `src/mobian/ui/icons.py`:

```python
from pathlib import Path

from PySide6.QtCore import QSize
from PySide6.QtGui import QIcon

ICON_SIZES = (16, 20, 24, 32, 40, 48, 64, 128, 256)


def assets_dir() -> Path:
    return Path(__file__).resolve().parent.parent / "assets"


def load_app_icon(directory: Path | None = None) -> QIcon:
    icon = QIcon()
    root = directory or assets_dir()
    for size in ICON_SIZES:
        path = root / f"icon-{size}.png"
        if path.is_file():
            icon.addFile(str(path), QSize(size, size))
    return icon
```

- [ ] **Step 4: Run the loader tests to verify they pass**

```powershell
uv run --no-sync pytest tests/ui/test_app_icon.py -q
```

Expected: 3 passed.

- [ ] **Step 5: Lint and type-check**

```powershell
uv run --no-sync ruff check src/mobian/ui/icons.py tests/ui/test_app_icon.py
uv run --no-sync mypy src
```

- [ ] **Step 6: Commit**

```powershell
git add src/mobian/ui/icons.py tests/ui/test_app_icon.py openspec/changes/add-app-icon/tasks.md
git commit -m "feat: load multi-size app icon"
```

Tick OpenSpec tasks `2.1`–`2.2` and include `openspec/changes/add-app-icon/tasks.md` in the commit.

### Review hardening (Task 2)

The committed test and loader code is authoritative; this subsection records the review changes that strengthened it beyond the original blocks above.

**Test hardening** in `tests/ui/test_app_icon.py`:

- `test_assets_cover_all_sizes` opens each PNG with a context manager and calls
  `image.load()`, forcing pixel decoding and closing the file handle.
- `test_load_app_icon_has_expected_sizes` asserts the exact set of `ICON_SIZES`
  entries instead of a subset, so a loader that registers missing or extra sizes
  fails.
- `test_load_app_icon_returns_null_when_no_assets` locks the documented
  empty-directory contract (`QIcon.isNull()`).
- `test_assets_dir_points_to_package_assets` locks the path shape: the directory
  is named `assets` inside the `mobian` package.

**Loader hardening** in `src/mobian/ui/icons.py`:

- `load_app_icon` uses `directory if directory is not None else assets_dir()`,
  so only an omitted argument falls back to the packaged assets.

Task 2 now has 5 loader tests (3 original + 2 added).

---

## Task 3: Apply Icon and AppUserModelID

**Files:**
- Modify: `src/mobian/app.py`
- Modify: `tests/test_app.py`

- [ ] **Step 1: Write the failing app tests**

In `tests/test_app.py::_install_fakes`, add `setWindowIcon` to the fakes and capture the icon:

```python
    class FakeQApplication:
        def __init__(self, argv):
            pass

        def setApplicationName(self, name):
            pass

        def setWindowIcon(self, icon):
            captured["app_icon"] = icon

        def processEvents(self):
            pass

        def exec(self):
            return 0
```

In `FakeWindow`, add:

```python
        def setWindowIcon(self, icon):
            captured["window_icon"] = icon
```

At the end of `_install_fakes`, add:

```python
    monkeypatch.setattr(app, "load_app_icon", lambda: object())
    monkeypatch.setattr(app, "set_app_user_model_id", lambda: None)
```

Then add:

```python
def test_main_sets_application_and_window_icon(monkeypatch):
    captured = {}
    _install_fakes(monkeypatch, captured)

    assert app.main([]) == 0
    assert captured["app_icon"] is not None
    assert captured["app_icon"] is captured["window_icon"]


def test_set_app_user_model_id_is_safe():
    app.set_app_user_model_id()
```

- [ ] **Step 2: Run the tests to verify they fail**

```powershell
uv run --no-sync pytest tests/test_app.py -q
```

Expected: FAIL because `main` does not set an icon and `set_app_user_model_id` is missing.

- [ ] **Step 3: Implement the AUMID helper and wiring**

In `src/mobian/app.py`, add imports:

```python
import ctypes
import sys
```

Add the import:

```python
from mobian.ui.icons import load_app_icon
```

Add the helper near `config_dir`:

```python
def set_app_user_model_id(app_id: str = "mobian") -> None:
    if sys.platform != "win32":
        return
    try:
        ctypes.windll.shell32.SetCurrentProcessExplicitAppUserModelID(app_id)
    except Exception:
        pass
```

In `main`, after `qt_app.setApplicationName("mobian")`:

```python
    set_app_user_model_id()
    app_icon = load_app_icon()
    qt_app.setWindowIcon(app_icon)
```

After `window = MainWindow(...)`:

```python
    window.setWindowIcon(app_icon)
```

- [ ] **Step 4: Run the app and icon tests to verify they pass**

```powershell
uv run --no-sync pytest tests/test_app.py tests/ui/test_app_icon.py -q
```

Expected: all pass.

- [ ] **Step 5: Run from a different working directory**

```powershell
$repo = (Get-Location).Path
Push-Location $env:TEMP
$env:MOBIAN_SMOKE_TEST = "1"
& "$repo\.venv\Scripts\python.exe" -m mobian
"exit=$LASTEXITCODE"
Remove-Item Env:MOBIAN_SMOKE_TEST
Pop-Location
```

Expected: exit 0; the icon assets load from the package path, not the current directory.

- [ ] **Step 6: Lint and type-check**

```powershell
uv run --no-sync ruff check src/mobian/app.py tests/test_app.py
uv run --no-sync mypy src
```

- [ ] **Step 7: Commit**

```powershell
git add src/mobian/app.py tests/test_app.py openspec/changes/add-app-icon/tasks.md
git commit -m "feat: apply app icon and app user model id"
```

Tick OpenSpec tasks `2.3`–`2.4` before committing.

### Review hardening (Task 3)

The committed test and app code is authoritative; this subsection records the
review changes that strengthened it beyond the original blocks above.

**Production hardening** in `src/mobian/app.py`:

- `APP_USER_MODEL_ID = "mobian"` is a module constant shared by the AUMID call
  and `setApplicationName`.
- `_set_windows_app_user_model_id()` is a testable seam that declares
  `argtypes = [ctypes.c_wchar_p]` and `restype = ctypes.c_long`, then returns the
  HRESULT.
- `set_app_user_model_id()` returns early on non-Windows, logs exceptions at
  debug level, and logs a non-zero HRESULT instead of silently ignoring it.
- The AUMID is set at the top of `main`, before `QApplication` is created; the
  icon is still loaded after `QApplication` exists.

**Test hardening** in `tests/test_app.py`:

- `test_main_sets_aumid_before_qapplication_and_window` records `aumid`, `app`,
  and `window` construction events and asserts the order.
- Seam tests cover the win32 call path, the non-Windows skip, and an exception
  from the seam.
- `test_set_app_user_model_id_sets_windows_identity` runs a subprocess and reads
  the identity back with `GetCurrentProcessExplicitAppUserModelID` to confirm it
  is exactly `mobian`.
- The `is_safe` smoke test, which asserted nothing, was removed.

**CWD smoke:** after the `python -m mobian` smoke, load the icon from `%TEMP%`
and assert `not icon.isNull()`, proving the packaged assets resolve independently
of the working directory.

**Pinning caveat:** the spec's pinning scenario now pins from the running
application's taskbar button. Design risks note that an Explorer-pinned
`mobian.exe` shortcut carries no `System.AppUserModel.ID` and may need one
stamped to avoid a second taskbar button.

---

## Task 4: Build Packaging and Exe Icon

**Files:**
- Modify: `scripts/build.ps1`

- [ ] **Step 1: Update the build script**

Replace the PyInstaller line with:

```powershell
uv run pyinstaller --noconfirm --clean --onedir --windowed --name mobian --icon src/mobian/assets/mobian.ico --add-data "src/mobian/assets;mobian/assets" --paths src --collect-data mobian --collect-all PySide6 --collect-all winrt src/mobian/__main__.py
```

- [ ] **Step 2: Build and verify assets in the bundle**

```powershell
$env:UV_OFFLINE = "1"
powershell -ExecutionPolicy Bypass -File scripts/build.ps1
Get-ChildItem dist/mobian/_internal/mobian/assets | Select-Object Name,Length
```

Expected: `icon-16.png` … `icon-256.png`, `icon-master.png`, and `mobian.ico` are present.

- [ ] **Step 3: Extract and inspect the exe icon**

```powershell
Add-Type -AssemblyName System.Drawing
$icon = [System.Drawing.Icon]::ExtractAssociatedIcon((Resolve-Path "dist\mobian\mobian.exe"))
$bmp = $icon.ToBitmap()
$out = Join-Path $env:TEMP "mobian-exe-icon.png"
$bmp.Save($out, [System.Drawing.Imaging.ImageFormat]::Png)
$bmp.Dispose()
"icon=$out"
```

Open the saved PNG and confirm it is the app icon, not the PyInstaller default.

- [ ] **Step 4: Run the packaged smoke**

```powershell
$smoke = Join-Path $env:TEMP ("mobian-icon-" + [guid]::NewGuid().ToString("N"))
New-Item -ItemType Directory -Path $smoke | Out-Null
$oldAppData = $env:APPDATA
$oldSmoke = $env:MOBIAN_SMOKE_TEST
$env:APPDATA = $smoke
$env:MOBIAN_SMOKE_TEST = "1"
$p = Start-Process -FilePath ".\dist\mobian\mobian.exe" -Wait -PassThru
"smoke_exit=$($p.ExitCode)"
$env:APPDATA = $oldAppData
$env:MOBIAN_SMOKE_TEST = $oldSmoke
Remove-Item -LiteralPath "mobian.spec" -ErrorAction SilentlyContinue
```

Expected: `smoke_exit=0` and no `mobian.spec`.

- [ ] **Step 5: Commit**

```powershell
git add scripts/build.ps1 openspec/changes/add-app-icon/tasks.md
git commit -m "build: embed app icon"
```

Tick OpenSpec tasks `3.1`–`3.3` before committing.

### Review hardening (Task 4)

The committed `scripts/build.ps1` is authoritative; this subsection records the build hardening that followed the original Task 4 steps.

- The script `Push-Location`s to the repository root and runs `uv sync --frozen --extra dev`, checking `$LASTEXITCODE` after both native commands.
- It creates `build/` and passes `--specpath build`.
- It resolves `--icon` and `--add-data` to absolute paths because PyInstaller resolves relative sources against the spec directory, not the working directory.
- The generated spec is `build/mobian.spec`, covered by the existing `build/` and `*.spec` ignores; no root `mobian.spec` is produced.

---

## Task 5: Full Verification and Manual Taskbar Check

**Files:**
- Modify: `openspec/changes/add-app-icon/tasks.md`

- [ ] **Step 1: Run the full quality gate**

```powershell
uv run --no-sync pytest
uv run --no-sync ruff check .
uv run --no-sync mypy src
git diff --check
```

Expected: all tests pass, ruff/mypy/diff-check clean.

- [ ] **Step 2: Validate the OpenSpec change**

```powershell
openspec validate --all --strict
```

Expected: 6 specs plus `add-app-icon` pass.

- [ ] **Step 3: Manual verification (user check)**

Launch `dist/mobian/mobian.exe` and check:

- Explorer shows the custom icon on `mobian.exe`;
- title bar shows the icon at 100% and 150%;
- taskbar button shows the icon;
- pin from the running application's taskbar button, launch, and confirm the icon and grouping (do not pin `mobian.exe` from Explorer; that shortcut has no `System.AppUserModel.ID` and may create a second taskbar button);
- Alt+Tab shows the icon;
- at 200% scaling the taskbar icon is not a blurred 16 px image;
- launch from source with `python -m mobian` and check taskbar grouping (the packaged exe remains the primary acceptance target).

If Windows shows a stale icon, unpin/repin or restart Explorer and recheck.

- [ ] **Step 4: Commit verification**

After tasks 4.1/4.2 pass, tick them. Leave `4.3` unticked until the user confirms the manual check.

```powershell
git add openspec/changes/add-app-icon/tasks.md
git commit -m "docs: mark app icon verification"
```

## Workflow Follow-up

- After the user confirms the taskbar/title bar checks, tick `4.3`, archive `add-app-icon`, and sync the main `app-icon` spec.
- Push the branch to GitHub `origin` and Gitee `gitee` after review.
- If the 16 px preview is not legible, adjust the nib geometry in `scripts/build_app_icons.py` and regenerate before merging.
- The onedir bundle is ~742 MB because the existing build uses `--collect-all PySide6` (WebEngine, PDF, QML, translations). This predates the icon change; consider slimming Qt collection in a separate change.
