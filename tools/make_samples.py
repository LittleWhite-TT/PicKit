"""Create a handful of sample images for manual UI checks."""
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))
sys.path.insert(0, str(ROOT / "vendor"))

from PIL import Image, ImageDraw, ImageFont  # noqa: E402

out = ROOT / "_test_out" / "samples"
out.mkdir(parents=True, exist_ok=True)

specs = [
    ("led-wall-hero.jpg", (2400, 1350), "RGB"),
    ("control-room.png", (1600, 1000), "RGBA"),
    ("rental-cob.webp", (1920, 1080), "RGB"),
    ("matrix-500.bmp", (1200, 800), "RGB"),
    ("product-detail.tiff", (900, 900), "RGB"),
]

for index, (name, size, mode) in enumerate(specs):
    color = (20, 40, 90, 255) if mode == "RGBA" else [(28, 62, 120), (40, 120, 90),
                                                     (140, 60, 60), (60, 60, 60),
                                                     (90, 60, 140)][index]
    img = Image.new(mode, size, color)
    draw = ImageDraw.Draw(img)
    draw.ellipse((size[0] * 0.1, size[1] * 0.1, size[0] * 0.55, size[1] * 0.8),
                 fill=(240, 170, 40, 255) if mode == "RGBA" else (240, 170, 40))
    draw.rectangle((size[0] * 0.45, size[1] * 0.35, size[0] * 0.9, size[1] * 0.85),
                   outline=(255, 255, 255), width=max(2, size[0] // 200))
    try:
        font = ImageFont.truetype("C:/Windows/Fonts/arialbd.ttf", size[1] // 10)
    except Exception:
        font = None
    draw.text((size[0] * 0.08, size[1] * 0.04), f"Sample {index + 1}", fill=(255, 255, 255),
              font=font)
    img.save(out / name)
    print("wrote", out / name)
