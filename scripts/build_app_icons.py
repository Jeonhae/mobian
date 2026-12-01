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

PROJECT_ROOT = Path(__file__).resolve().parent.parent

NAVY = (26, 48, 82, 255)
GOLD = (201, 164, 92, 255)
NIB = (217, 181, 106, 255)
DARK_GOLD = (140, 107, 47, 255)
HIGHLIGHT = (240, 230, 200, 255)
TRANSPARENT = (0, 0, 0, 0)


def square_crop(image: Image.Image, *, margin: int = 20) -> Image.Image:
    if "A" not in image.getbands():
        raise ValueError("source image must have an alpha channel")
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


def _write_preview(master: Image.Image, simplified: Image.Image, path: Path) -> None:
    large = tuple(sorted(LARGE_SIZES, reverse=True))
    small = tuple(reversed(SIMPLIFIED_SIZES))
    pad = 16
    width = max(
        pad + sum(size + pad for size in large),
        pad + sum(size + pad for size in small),
    )
    height = pad + large[0] + pad + small[0] + pad
    sheet = Image.new("RGBA", (width, height), (245, 245, 245, 255))
    x = pad
    for size in large:
        thumb = master.resize((size, size), Image.Resampling.LANCZOS)
        sheet.alpha_composite(thumb, (x, pad))
        x += size + pad
    x = pad
    for size in small:
        thumb = simplified.resize((size, size), Image.Resampling.LANCZOS)
        sheet.alpha_composite(thumb, (x, pad + large[0] + pad))
        x += size + pad
    path.parent.mkdir(parents=True, exist_ok=True)
    sheet.save(path)


def build_icon_set(source: Path, output: Path, preview: Path) -> None:
    with Image.open(source) as opened:
        source_image = opened.convert("RGBA")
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
    parser.add_argument(
        "--output", default=PROJECT_ROOT / "src/mobian/assets", type=Path
    )
    parser.add_argument(
        "--preview", default=PROJECT_ROOT / "docs/assets/icon-preview.png", type=Path
    )
    args = parser.parse_args(argv)
    build_icon_set(args.input, args.output, args.preview)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
