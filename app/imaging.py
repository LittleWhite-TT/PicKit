"""Image decoding, resizing, re-encoding.

Only this module imports Pillow, so the window can appear before Pillow is loaded.
"""
from __future__ import annotations

import io
import os
import threading
import time
from dataclasses import dataclass
from pathlib import Path

from PIL import Image, ImageOps

Image.MAX_IMAGE_PIXELS = 600_000_000

# key -> (Pillow format name, preferred extension)
FORMATS: dict[str, tuple[str, str]] = {
    "jpg": ("JPEG", ".jpg"),
    "png": ("PNG", ".png"),
    "webp": ("WEBP", ".webp"),
    "avif": ("AVIF", ".avif"),
    "bmp": ("BMP", ".bmp"),
    "tiff": ("TIFF", ".tiff"),
}

SOURCE_EXT = {
    "JPEG": ".jpg", "MPO": ".jpg", "PNG": ".png", "WEBP": ".webp",
    "AVIF": ".avif", "BMP": ".bmp", "TIFF": ".tiff", "GIF": ".gif",
    "ICO": ".ico", "JPEG2000": ".jp2", "PPM": ".ppm", "TGA": ".tga",
    "DDS": ".dds", "PCX": ".pcx", "HEIF": ".heic", "HEIC": ".heic",
}

# formats that can be written back when the user keeps the source format
KEEP_SAFE = {"JPEG", "PNG", "WEBP", "BMP", "TIFF"}

_registered = False
_lock = threading.Lock()


def _register_plugins() -> None:
    global _registered
    with _lock:
        if _registered:
            return
        _registered = True
    try:
        import pillow_heif

        pillow_heif.register_heif_opener()
    except Exception:
        pass


def formats_available() -> dict[str, str]:
    """Return the writable formats actually supported by this Pillow build."""
    _register_plugins()
    try:
        Image.init()
    except Exception:
        pass
    out = {}
    for key, (fmt, _ext) in FORMATS.items():
        if fmt in Image.SAVE:
            out[key] = fmt
    return out


def target_format(choice: str, source_format: str, has_alpha: bool,
                  available: dict[str, str] | None = None) -> str:
    """Resolve the requested output format key."""
    available = available or formats_available()
    if choice in available:
        return choice
    source_format = (source_format or "").upper()
    if source_format in KEEP_SAFE:
        key = {"JPEG": "jpg", "PNG": "png", "WEBP": "webp",
               "BMP": "bmp", "TIFF": "tiff"}[source_format]
        if key in available:
            return key
    # Unknown/animated/16-bit sources fall back to a lossless-friendly target.
    if has_alpha and "png" in available:
        return "png"
    return "jpg" if "jpg" in available else "png"


@dataclass
class JobOptions:
    out_format: str = "keep"
    quality: int = 82
    target_kb: int = 0
    png_quantize: bool = False
    width: int = 0
    height: int = 0
    size_mode: str = "keep"
    no_upscale: bool = True
    bg: tuple[int, int, int] = (255, 255, 255)
    keep_exif: bool = False

    def target_size(self, w0: int, h0: int) -> tuple[int, int]:
        w0 = max(1, int(w0))
        h0 = max(1, int(h0))
        want_w = max(0, int(self.width or 0))
        want_h = max(0, int(self.height or 0))
        if want_w == 0 and want_h == 0:
            return w0, h0
        if want_w > 0 and want_h == 0:
            tw, th = want_w, max(1, round(h0 * want_w / w0))
        elif want_w == 0 and want_h > 0:
            tw, th = max(1, round(w0 * want_h / h0)), want_h
        elif self.size_mode in ("stretch", "fill"):
            # stretch: exact box; fill: exact box, then cover-crop
            tw, th = want_w, want_h
        else:
            scale = min(want_w / w0, want_h / h0)
            tw, th = max(1, round(w0 * scale)), max(1, round(h0 * scale))
        if self.no_upscale and (tw > w0 or th > h0):
            scale = min(w0 / tw, h0 / th, 1.0)
            tw, th = max(1, round(tw * scale)), max(1, round(th * scale))
        return tw, th


def probe(path: str | Path) -> dict:
    """Read header info without decoding pixels."""
    _register_plugins()
    with Image.open(path) as im:
        mode = im.mode
        alpha = mode in ("RGBA", "LA", "PA") or (mode == "P" and "transparency" in im.info)
        return {
            "width": im.width,
            "height": im.height,
            "format": (im.format or "").upper(),
            "alpha": alpha,
        }


def _resize(im: Image.Image, tw: int, th: int, mode: str) -> Image.Image:
    if mode == "fill":
        scale = max(tw / im.width, th / im.height)
        nw = max(tw, round(im.width * scale))
        nh = max(th, round(im.height * scale))
        im = im.resize((nw, nh), Image.Resampling.LANCZOS)
        left = (nw - tw) // 2
        top = (nh - th) // 2
        return im.crop((left, top, left + tw, top + th))
    return im.resize((tw, th), Image.Resampling.LANCZOS)


def _prepare_mode(im: Image.Image, fmt: str, bg: tuple[int, int, int]) -> Image.Image:
    has_alpha = im.mode in ("RGBA", "LA", "PA") or (im.mode == "P" and "transparency" in im.info)
    if im.mode in ("I;16", "I;16B", "I;16L", "I", "F"):
        im = im.convert("L")
        has_alpha = False
    if im.mode == "CMYK":
        im = im.convert("RGB")
        has_alpha = False
    if has_alpha:
        rgba = im.convert("RGBA")
        if fmt in ("JPEG", "BMP"):
            base = Image.new("RGB", rgba.size, bg)
            base.paste(rgba, mask=rgba.getchannel("A"))
            return base
        return rgba
    if im.mode == "L" and fmt in ("PNG", "TIFF"):
        return im
    return im.convert("RGB")


def _exif_payload(raw: bytes | None) -> bytes | None:
    if not raw:
        return None
    try:
        exif = Image.Exif()
        exif.load(raw)
        if 274 in exif:
            del exif[274]  # orientation already applied
        return exif.tobytes()
    except Exception:
        return None


def _encode(im: Image.Image, fmt: str, opts: JobOptions,
            icc: bytes | None, exif: bytes | None) -> tuple[bytes, int, int]:
    quality = max(1, min(100, int(opts.quality)))
    kwargs: dict = {}
    work = im
    if fmt == "JPEG":
        kwargs = dict(quality=quality, optimize=True, progressive=True,
                      subsampling=0 if quality >= 90 else 2)
    elif fmt == "WEBP":
        kwargs = dict(quality=quality, method=6)
    elif fmt == "PNG":
        kwargs = dict(optimize=True, compress_level=9)
        if opts.png_quantize:
            colors = max(16, min(256, round(quality * 2.56)))
            work = im.convert("RGBA" if im.mode == "RGBA" else "RGB")
            work = work.quantize(colors=colors, method=Image.Quantize.FASTOCTREE,
                                 dither=Image.Dither.FLOYDSTEINBERG)
            kwargs = dict(optimize=True)
    elif fmt == "AVIF":
        kwargs = dict(quality=quality, speed=6)
    elif fmt == "TIFF":
        kwargs = dict(compression="tiff_lzw")
    elif fmt == "BMP":
        kwargs = {}

    if icc and fmt in ("JPEG", "PNG", "WEBP", "AVIF", "TIFF"):
        kwargs["icc_profile"] = icc
    if exif and fmt in ("JPEG", "WEBP", "AVIF"):
        kwargs["exif"] = exif

    if opts.target_kb and fmt in ("JPEG", "WEBP", "AVIF"):
        limit = int(opts.target_kb) * 1024
        q = quality
        data = b""
        while True:
            buf = io.BytesIO()
            work.save(buf, format=fmt, **{**kwargs, "quality": q})
            data = buf.getvalue()
            if len(data) <= limit or q <= 20:
                break
            q = max(20, q - 6)
        quality = q
    else:
        buf = io.BytesIO()
        work.save(buf, format=fmt, **kwargs)
        data = buf.getvalue()
    return data, work.width, work.height


def _atomic_write(dst: Path, data: bytes) -> None:
    dst.parent.mkdir(parents=True, exist_ok=True)
    tmp = dst.with_name(f".{dst.name}.{os.getpid()}.{threading.get_ident()}.tmp")
    last_error: Exception | None = None
    for attempt in range(3):
        try:
            with open(tmp, "wb") as fh:
                fh.write(data)
            os.replace(tmp, dst)
            return
        except PermissionError as exc:  # antivirus / preview handler holding the file
            last_error = exc
            time.sleep(0.15 * (attempt + 1))
        finally:
            if tmp.exists():
                try:
                    tmp.unlink()
                except OSError:
                    pass
    if last_error is not None:
        raise last_error


def convert(src: str | Path, dst: str | Path, fmt_key: str, opts: JobOptions) -> dict:
    """Convert one image. Returns a result dict; raises on failure."""
    _register_plugins()
    src = Path(src)
    dst = Path(dst)
    started = time.perf_counter()
    with Image.open(src) as opened:
        opened.load()
        source_format = (opened.format or "").upper()
        icc = opened.info.get("icc_profile")
        raw_exif = opened.info.get("exif") if opts.keep_exif else None
        im = ImageOps.exif_transpose(opened)
        im.load()
    fmt = FORMATS[fmt_key][0]
    w0, h0 = im.size
    tw, th = opts.target_size(w0, h0)
    if (tw, th) != (w0, h0):
        im = _resize(im, tw, th, opts.size_mode)
    im = _prepare_mode(im, fmt, opts.bg)
    data, out_w, out_h = _encode(im, fmt, opts, icc, _exif_payload(raw_exif))
    _atomic_write(dst, data)
    return {
        "path": str(dst),
        "width": out_w,
        "height": out_h,
        "bytes": len(data),
        "format": fmt,
        "source_format": source_format,
        "elapsed": time.perf_counter() - started,
    }
