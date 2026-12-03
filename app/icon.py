"""Program icon drawn with Pillow (also used for the tray)."""
from __future__ import annotations

from pathlib import Path


def make_icon(size: int = 256):
    from PIL import Image, ImageDraw

    img = Image.new("RGBA", (size, size), (0, 0, 0, 0))
    draw = ImageDraw.Draw(img)
    pad = max(1, round(size * 0.02))
    draw.rounded_rectangle((pad, pad, size - pad, size - pad), radius=size * 0.23,
                           fill=(47, 111, 237, 255))
    # inner picture frame
    left = size * 0.24
    right = size * 0.76
    top = size * 0.27
    bottom = size * 0.73
    stroke = max(2, round(size * 0.045))
    draw.rounded_rectangle((left, top, right, bottom), radius=size * 0.05,
                           outline=(255, 255, 255, 255), width=stroke)
    # sun
    r = size * 0.045
    cx, cy = left + size * 0.13, top + size * 0.13
    draw.ellipse((cx - r, cy - r, cx + r, cy + r), fill=(255, 255, 255, 255))
    # mountains
    draw.polygon(
        [
            (left + size * 0.045, bottom - size * 0.04),
            (left + size * 0.20, top + size * 0.20),
            (left + size * 0.34, bottom - size * 0.04),
        ],
        fill=(255, 255, 255, 255),
    )
    draw.polygon(
        [
            (left + size * 0.24, bottom - size * 0.04),
            (left + size * 0.37, top + size * 0.28),
            (right - size * 0.045, bottom - size * 0.04),
        ],
        fill=(255, 255, 255, 235),
    )
    return img


def save_ico(path: Path) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    image = make_icon(256)
    image.save(path, format="ICO", sizes=[(16, 16), (24, 24), (32, 32), (48, 48), (64, 64),
                                          (128, 128), (256, 256)])
