# Unify App Icon Artwork Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** Make every application icon size (16–256 px) use the same simplified navy/gold pen-nib artwork, so the title bar, taskbar, Alt+Tab, Explorer, and pinned shortcut no longer show different marks at 150%/200% scaling.

**Architecture:** The icon generator stops cropping the provided 1024 px emblem and drops the 512 master. It draws `simplified_icon()` and resizes it to all nine sizes, writes the PNG set and mixed-size ICO, and generates the preview. The runtime QIcon loader, build flags, and application behavior stay unchanged. A spec delta replaces the hybrid-size requirement with a unified-simplified requirement.

**Tech Stack:** Python 3.12, Pillow, PyInstaller, PowerShell, pytest.

**Design:** `docs/superpowers/specs/2026-12-02-unify-app-icon-artwork-design.md`

**OpenSpec change:** `openspec/changes/archive/2026-12-02-unify-app-icon-artwork/`

**Execution note:** Work in a feature worktree. After each task, tick the matching items in `openspec/changes/unify-app-icon-artwork/tasks.md` and include that file in the task commit.

---

## File Structure

Modify:

- `scripts/build_app_icons.py` — all sizes from `simplified_icon`; remove source crop/master/`--input`.
- `tests/scripts/test_build_app_icons.py` — remove crop/master tests; assert all sizes are simplified.
- `src/mobian/assets/` — regenerate 9 PNGs + `mobian.ico`; delete `icon-master.png`.
- `docs/assets/icon-preview.png` — regenerate all-simplified preview.
- `README.md` — only if it contains icon-art wording (currently it does not).
- `openspec/changes/unify-app-icon-artwork/tasks.md` — tick progress.
- `openspec/specs/app-icon/spec.md` — Purpose update at archive.

Unchanged:

- `src/mobian/ui/icons.py` (`ICON_SIZES` still 16–256).
- `src/mobian/app.py`, `scripts/build.ps1`, dependencies, build flags.
- Query, handwriting, notebook, and other user behavior.

---

## Task 1: Simplify the Icon Generator, Tests, and Assets

**Files:**
- Modify: `scripts/build_app_icons.py`
- Modify: `tests/scripts/test_build_app_icons.py`
- Generate: `src/mobian/assets/`, `docs/assets/icon-preview.png`
- Modify: `openspec/changes/unify-app-icon-artwork/tasks.md`

- [ ] **Step 1: Write the updated failing tests**

Replace `tests/scripts/test_build_app_icons.py` with:

```python
import struct
from pathlib import Path

from PIL import Image, ImageChops

from scripts.build_app_icons import (
    SIMPLIFIED_SIZES,
    build_icon_set,
    simplified_icon,
    write_ico,
)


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
            assert ImageChops.difference(actual, expected).getbbox() is None
```

- [ ] **Step 2: Run the tests to verify they fail**

```powershell
uv run --no-sync pytest tests/scripts/test_build_app_icons.py -q
```

Expected: FAIL because the current `build_icon_set` requires a source path and writes `icon-master.png`.

- [ ] **Step 3: Replace the generator**

Replace `scripts/build_app_icons.py` with:

```python
#!/usr/bin/env python
from __future__ import annotations

import argparse
import struct
from io import BytesIO
from pathlib import Path

from PIL import Image, ImageDraw

SIMPLIFIED_SIZES = (16, 20, 24, 32, 40, 48, 64, 128, 256)
ICO_SIZES = SIMPLIFIED_SIZES

PROJECT_ROOT = Path(__file__).resolve().parent.parent

NAVY = (26, 48, 82, 255)
GOLD = (201, 164, 92, 255)
NIB = (217, 181, 106, 255)
DARK_GOLD = (140, 107, 47, 255)
HIGHLIGHT = (240, 230, 200, 255)
TRANSPARENT = (0, 0, 0, 0)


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
    clean = image.copy()
    clean.info.clear()
    buffer = BytesIO()
    clean.save(buffer, format="PNG")
    return buffer.getvalue()


def write_ico(path: Path, images: dict[int, Image.Image]) -> None:
    entries = bytearray()
    payloads = bytearray()
    offset = 6 + 16 * len(images)
    for size in sorted(images):
        image = images[size]
        if size > 256:
            raise ValueError(f"ICO size {size} exceeds 256")
        if image.size != (size, size):
            raise ValueError(f"ICO frame {size} has size {image.size}")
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


def _write_preview(simplified: Image.Image, path: Path) -> None:
    sizes = tuple(reversed(SIMPLIFIED_SIZES))
    pad = 16
    width = pad + sum(size + pad for size in sizes)
    height = pad + sizes[0] + pad
    sheet = Image.new("RGBA", (width, height), (245, 245, 245, 255))
    x = pad
    for size in sizes:
        thumb = simplified.resize((size, size), Image.Resampling.LANCZOS)
        sheet.alpha_composite(thumb, (x, pad + (sizes[0] - size) // 2))
        x += size + pad
    path.parent.mkdir(parents=True, exist_ok=True)
    sheet.save(path)


def build_icon_set(output: Path, preview: Path) -> None:
    simplified = simplified_icon()
    output.mkdir(parents=True, exist_ok=True)
    images: dict[int, Image.Image] = {}
    for size in SIMPLIFIED_SIZES:
        image = simplified.resize((size, size), Image.Resampling.LANCZOS)
        _save_png(image, output / f"icon-{size}.png")
        images[size] = image

    write_ico(output / "mobian.ico", images)
    _write_preview(simplified, preview)


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument(
        "--output", default=PROJECT_ROOT / "src/mobian/assets", type=Path
    )
    parser.add_argument(
        "--preview", default=PROJECT_ROOT / "docs/assets/icon-preview.png", type=Path
    )
    args = parser.parse_args(argv)
    build_icon_set(args.output, args.preview)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
```

- [ ] **Step 4: Run generator tests**

```powershell
uv run --no-sync pytest tests/scripts/test_build_app_icons.py -q
```

Expected: 6 passed.

- [ ] **Step 5: Regenerate the assets and remove the old master**

```powershell
uv run --no-sync python scripts/build_app_icons.py
Remove-Item -LiteralPath "src/mobian/assets/icon-master.png" -ErrorAction SilentlyContinue
Get-ChildItem src/mobian/assets | Select-Object Name,Length
```

Expected: exactly 10 files — `icon-16/20/24/32/40/48/64/128/256.png` and `mobian.ico`; no `icon-master.png`.

- [ ] **Step 6: Inspect the preview and run the mapping check**

Open `docs/assets/icon-preview.png` and confirm every thumbnail is the same simplified mark at increasing sizes; no original emblem remains.

```powershell
uv run --no-sync pytest tests/scripts/test_build_app_icons.py -q
uv run --no-sync ruff check scripts/build_app_icons.py tests/scripts/test_build_app_icons.py
uv run --no-sync mypy src
```

Expected: 6 passed; ruff/mypy clean.

- [ ] **Step 7: Commit**

Tick OpenSpec tasks `1.1`, `1.2`, and `2.2` (preview/README check; README currently has no icon-art wording) before committing.

```powershell
git add scripts/build_app_icons.py tests/scripts/test_build_app_icons.py src/mobian/assets docs/assets/icon-preview.png openspec/changes/unify-app-icon-artwork/tasks.md
git commit -m "feat: unify app icon artwork"
```

---

## Review hardening (Task 1)

Code-quality review found no correctness defects; three hardening items were applied:

- `ICO_SIZES` is now used to build the ICO image map instead of passing the full image dict.
- `build_icon_set` removes a stale `icon-master.png` (`unlink(missing_ok=True)`), so regeneration is idempotent even if the output directory still holds an old master.
- Added an ICO-frame↔PNG parity test (`test_ico_frames_match_exported_pngs`), and the write test now pre-creates a stale master to exercise cleanup; generator tests are now 7.
- Assets stayed byte-identical. Committed code is authoritative.
- 资产测试使用 `getbbox(alpha_only=False)`，并解码 committed `mobian.ico` 的每个帧与 `simplified_icon()` 比较，避免 RGB-only 变化或旧 ICO 漏检。

---

## Task 2: Build the Exe and Verify Title Bar / Taskbar Consistency

**Files:**
- Modify: `openspec/changes/unify-app-icon-artwork/tasks.md`

- [ ] **Step 1: Stop the running app and rebuild**

```powershell
Get-Process mobian -ErrorAction SilentlyContinue | Stop-Process -Force
$env:UV_OFFLINE = "1"
powershell -ExecutionPolicy Bypass -File scripts/build.ps1
"build_exit=$LASTEXITCODE"
```

Expected: `build_exit=0`.

- [ ] **Step 2: Verify bundle assets and exe icon**

```powershell
$root = "dist/mobian"
"assets=" + ((Get-ChildItem "$root\_internal\mobian\assets" | Measure-Object).Count)
"master=" + (Test-Path "$root\_internal\mobian\assets\icon-master.png")
Add-Type -AssemblyName System.Drawing
$icon = [System.Drawing.Icon]::ExtractAssociatedIcon((Resolve-Path "dist\mobian\mobian.exe"))
$bmp = $icon.ToBitmap()
$out = Join-Path $env:TEMP "mobian-unified-icon.png"
$bmp.Save($out, [System.Drawing.Imaging.ImageFormat]::Png)
$bmp.Dispose()
"icon=$out"
```

Expected: `assets=10`, `master=False`; open the icon PNG and confirm simplified nib.

- [ ] **Step 3: Read the actual window small/big icons**

```powershell
$p = Start-Process -FilePath ".\dist\mobian\mobian.exe" -PassThru
"pid=$($p.Id)"
Start-Sleep -Seconds 2
Add-Type @"
using System;
using System.Runtime.InteropServices;
public class IconProbe2 {
  [DllImport("user32.dll")] public static extern IntPtr SendMessage(IntPtr hWnd, int msg, IntPtr wParam, IntPtr lParam);
}
"@
Add-Type -AssemblyName System.Drawing
$h = $p.MainWindowHandle
foreach ($pair in @(@{name='small'; wp=0}, @{name='big'; wp=1})) {
  $hicon = [IconProbe2]::SendMessage($h, 0x007F, [IntPtr]$pair.wp, [IntPtr]::Zero)
  if ($hicon -ne [IntPtr]::Zero) {
    $ico = [System.Drawing.Icon]::FromHandle($hicon)
    $b = $ico.ToBitmap()
    $o = Join-Path $env:TEMP ("mobian-unified-" + $pair.name + ".png")
    $b.Save($o, [System.Drawing.Imaging.ImageFormat]::Png)
    "$($pair.name)=$o size=$($b.Width)x$($b.Height)"
    $b.Dispose(); $ico.Dispose()
  }
}
```

Expected: both small and big icons show the same simplified navy/gold nib (at 150% the small is 36x36, big 72x72). If either shows the original emblem, stop and inspect the asset/build.

- [ ] **Step 4: Manual desktop check**

Hand off to the user:

1. 标题栏与任务栏图标一致；
2. 100% / 150% / 200% 缩放均一致；
3. Explorer 中 `mobian.exe` 的 128/256 大图标是简化笔尖；
4. 从运行中的任务栏按钮固定后，固定项和重启后一致；
5. Alt+Tab 图标一致；
6. 如出现旧图标，取消固定/重新固定或重启 Explorer 后重试。

Do **not** tick `2.1` until the user confirms.

- [ ] **Step 5: Commit after confirmation**

```powershell
git add openspec/changes/unify-app-icon-artwork/tasks.md
git commit -m "docs: mark unified app icon verified"
```

Tick `2.1` before committing.

---

## Task 3: Full Gate, Archive, and Spec Purpose Update

**Files:**
- Modify: `openspec/changes/unify-app-icon-artwork/tasks.md`
- Modify: `openspec/specs/app-icon/spec.md` (Purpose only, after archive)

- [ ] **Step 1: Run the full quality gate**

```powershell
uv run --no-sync pytest
uv run --no-sync ruff check .
uv run --no-sync mypy src
git diff --check
```

Expected: all tests pass; ruff/mypy/diff-check clean.

- [ ] **Step 2: Archive the change**

```powershell
openspec archive "unify-app-icon-artwork" --yes
```

Expected: task complete; the old `多尺寸窗口图标` requirement removed; `统一简化窗口图标` added; no active changes.

- [ ] **Step 3: Update the main spec Purpose**

Edit `openspec/specs/app-icon/spec.md` Purpose to:

```markdown
为桌面程序提供统一的窗口、任务栏和可执行文件图标，所有尺寸使用简化的深蓝金色笔尖图形，保证不同 DPI 下应用身份一致。
```

- [ ] **Step 4: Validate and commit**

```powershell
openspec validate --all --strict
git add -A openspec/changes/unify-app-icon-artwork openspec/changes/archive/2026-12-02-unify-app-icon-artwork openspec/specs/app-icon/spec.md
git commit -m "docs(openspec): archive unify-app-icon-artwork"
```

Expected: 7 specs pass; working tree clean.

- [ ] **Step 5: Rebuild and smoke on the final tree**

```powershell
Get-Process mobian -ErrorAction SilentlyContinue | Stop-Process -Force
$env:UV_OFFLINE = "1"
powershell -ExecutionPolicy Bypass -File scripts/build.ps1
$smoke = Join-Path $env:TEMP ("mobian-unified-" + [guid]::NewGuid().ToString("N"))
New-Item -ItemType Directory -Path $smoke | Out-Null
$oldA = $env:APPDATA
$oldS = $env:MOBIAN_SMOKE_TEST
$env:APPDATA = $smoke
$env:MOBIAN_SMOKE_TEST = "1"
$p = Start-Process -FilePath ".\dist\mobian\mobian.exe" -Wait -PassThru
"smoke_exit=$($p.ExitCode)"
$env:APPDATA = $oldA
$env:MOBIAN_SMOKE_TEST = $oldS
```

Expected: build success; `smoke_exit=0`.

## Workflow Follow-up

- After merge, push to GitHub `origin` and Gitee `gitee`; rebuild the exe on `main` and confirm assets 10 / no master.
- If Windows caches the old icon, unpin/repin or restart Explorer.
- If a future design needs detailed large icons, open a separate “unified flat emblem” change instead of reintroducing the hybrid threshold.
