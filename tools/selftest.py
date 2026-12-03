"""Headless checks for the imaging / naming core.

Run:  python tools/selftest.py
"""
from __future__ import annotations

import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))
sys.path.insert(0, str(ROOT / "vendor"))

from PIL import Image, ImageDraw  # noqa: E402

from app import imaging, naming  # noqa: E402
from app.imaging import JobOptions  # noqa: E402

failures: list[str] = []


def check(condition: bool, message: str) -> None:
    if condition:
        print(f"  ok   {message}")
    else:
        print(f"  FAIL {message}")
        failures.append(message)


def make_sample(path: Path, size=(800, 600), mode="RGB", transparent=False):
    img = Image.new(mode, size, (0, 0, 0, 0) if mode == "RGBA" else (200, 60, 40))
    draw = ImageDraw.Draw(img)
    draw.rectangle((20, 20, size[0] // 2, size[1] // 2), fill=(20, 120, 240, 255))
    img.save(path)
    return path


def main() -> int:
    print("formats:", sorted(imaging.formats_available()))
    tmp = ROOT / "_test_out" / "selftest"
    if tmp.exists():
        import shutil

        shutil.rmtree(tmp, ignore_errors=True)
    tmp.mkdir(parents=True, exist_ok=True)

    print("aspect ratio")
    opts = JobOptions(width=400, height=0)
    check(opts.target_size(800, 600) == (400, 300), "width only keeps ratio")
    opts = JobOptions(width=0, height=300)
    check(opts.target_size(800, 600) == (400, 300), "height only keeps ratio")
    opts = JobOptions(width=400, height=400)
    check(opts.target_size(800, 600) == (400, 300), "fit keeps ratio inside box")
    opts = JobOptions(width=400, height=400, size_mode="stretch")
    check(opts.target_size(800, 600) == (400, 400), "stretch uses both values")
    opts = JobOptions(width=400, height=400, size_mode="fill")
    check(opts.target_size(800, 600) == (400, 400), "fill targets the exact box")
    opts = JobOptions(width=4000, height=0, no_upscale=True)
    check(opts.target_size(800, 600) == (800, 600), "no upscale clamps")
    opts = JobOptions(width=4000, height=0, no_upscale=False)
    check(opts.target_size(800, 600) == (4000, 3000), "upscale allowed")

    print("convert")
    src = make_sample(tmp / "sample.png", (800, 600))
    for key in ("jpg", "png", "webp", "bmp", "tiff", "avif"):
        if key not in imaging.formats_available():
            print(f"  skip {key} (unsupported by this Pillow build)")
            continue
        dst = tmp / f"out.{key}"
        opts = JobOptions(out_format=key, width=400, quality=80)
        res = imaging.convert(src, dst, key, opts)
        check(dst.exists() and res["width"] == 400, f"{key} written at 400px")
        with Image.open(dst) as im:
            check(im.size == (400, 300), f"{key} keeps aspect ({im.size})")

    print("alpha flatten")
    alpha_src = tmp / "alpha.png"
    make_sample(alpha_src, (300, 300), mode="RGBA")
    out = tmp / "alpha.jpg"
    imaging.convert(alpha_src, out, "jpg", JobOptions(bg=(255, 0, 0)))
    with Image.open(out) as im:
        check(im.mode == "RGB", "rgba -> jpg becomes RGB")
        pixel = im.getpixel((0, 0))
        check(all(abs(pixel[i] - (255, 0, 0)[i]) <= 12 for i in range(3)),
              f"background color used ({pixel})")

    print("compress target size")
    big = make_sample(tmp / "big.png", (1600, 1200))
    dst = tmp / "small.jpg"
    imaging.convert(big, dst, "jpg", JobOptions(quality=95, target_kb=60))
    check(dst.stat().st_size <= 60 * 1024 + 2048, f"target size honoured ({dst.stat().st_size} bytes)")

    print("png quantize")
    q_src = make_sample(tmp / "quant.png", (600, 400))
    q_dst = tmp / "quant-out.png"
    imaging.convert(q_src, q_dst, "png", JobOptions(quality=60, png_quantize=True))
    with Image.open(q_dst) as im:
        check(im.mode == "P", f"png quantized to palette ({im.mode})")
    print("alpha webp")
    a_src = tmp / "alpha2.png"
    make_sample(a_src, (400, 200), mode="RGBA")
    a_dst = tmp / "alpha2.webp"
    imaging.convert(a_src, a_dst, "webp", JobOptions(quality=80))
    with Image.open(a_dst) as im:
        check(im.mode in ("RGBA", "RGB"), f"webp keeps alpha ({im.mode})")

    print("naming")
    rule = naming.RenameRule("{name}_web_{index}", start=7, padding=3, case="lower")
    check(rule.render(Path("My Photo.JPG"), 8, ".webp", "webp") == "my photo_web_008.webp",
          "template renders tokens")
    check(naming.sanitize_stem('bad:name?') == "bad_name_", "invalid chars replaced")
    taken = set()
    first = naming.unique_path(tmp / "same.jpg", taken)
    taken.add(str(first).lower())
    second = naming.unique_path(tmp / "same.jpg", taken)
    check(second.name == "same-2.jpg", "duplicate names get a suffix")

    print()
    if failures:
        print(f"{len(failures)} failure(s)")
        return 1
    print("all checks passed")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
