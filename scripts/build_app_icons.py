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
    (output / "icon-master.png").unlink(missing_ok=True)
    images: dict[int, Image.Image] = {}
    for size in SIMPLIFIED_SIZES:
        image = simplified.resize((size, size), Image.Resampling.LANCZOS)
        _save_png(image, output / f"icon-{size}.png")
        images[size] = image

    write_ico(
        output / "mobian.ico",
        {size: images[size] for size in ICO_SIZES},
    )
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
