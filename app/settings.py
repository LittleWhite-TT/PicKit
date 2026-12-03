"""Persisted user preferences."""
from __future__ import annotations

import json
import os
import sys
from dataclasses import dataclass, asdict, fields
from pathlib import Path

APP_NAME = "PicKit"
APP_TITLE = "PicKit · 图片批处理"
RUN_VALUE_NAME = "PicKit"


def app_root() -> Path:
    """Folder that contains the running program (frozen exe or source tree)."""
    if getattr(sys, "frozen", False):
        return Path(sys.executable).resolve().parent
    return Path(__file__).resolve().parent.parent


def resource_path(*parts: str) -> Path:
    """Resolve a bundled resource (works from source and from a PyInstaller build)."""
    base = getattr(sys, "_MEIPASS", None)
    if base:
        candidate = Path(base).joinpath(*parts)
        if candidate.exists():
            return candidate
    return app_root().joinpath(*parts)


def appdata_dir() -> Path:
    """Writable data folder: %APPDATA%\\PicKit, else next to the program, else temp."""
    candidates: list[Path] = []
    base = os.environ.get("APPDATA")
    if base:
        candidates.append(Path(base) / APP_NAME)
    candidates.append(app_root() / "data")
    temp = os.environ.get("TEMP") or os.environ.get("TMP")
    if temp:
        candidates.append(Path(temp) / APP_NAME)
    for folder in candidates:
        try:
            folder.mkdir(parents=True, exist_ok=True)
            probe = folder / ".write-test"
            probe.write_text("ok", encoding="utf-8")
            probe.unlink()
            return folder
        except OSError:
            continue
    return Path(".")


SETTINGS_PATH = appdata_dir() / "settings.json"


@dataclass
class Settings:
    # --- output format / compression ---
    out_format: str = "keep"          # keep | jpg | png | webp | avif | bmp | tiff
    quality: int = 82                 # 1-100, JPEG/WebP/AVIF
    target_kb: int = 0                # 0 = unlimited
    png_quantize: bool = False
    # --- resize ---
    width: str = ""
    height: str = ""
    size_mode: str = "keep"           # keep | stretch | fill
    no_upscale: bool = True
    bg_color: str = "#FFFFFF"
    keep_exif: bool = False
    # --- rename ---
    rename_enabled: bool = False
    rename_template: str = "{name}"
    rename_start: int = 1
    rename_padding: int = 3
    rename_case: str = "none"         # none | lower | upper
    find_text: str = ""
    replace_text: str = ""
    # --- output ---
    output_mode: str = "folder"       # folder | overwrite
    output_dir: str = ""
    preserve_tree: bool = True
    # --- app behaviour ---
    autostart: bool = False
    hotkey: str = "ctrl+alt+i"
    minimize_to_tray: bool = True
    start_minimized: bool = True
    geometry: str = ""
    last_input_dir: str = ""
    onboarded: bool = False

    # ---------------------------------------------------------------- load/save
    @classmethod
    def load(cls) -> "Settings":
        data = {}
        try:
            data = json.loads(SETTINGS_PATH.read_text(encoding="utf-8-sig"))
        except Exception:
            data = {}
        default = cls()
        for f in fields(cls):
            if f.name in data:
                value = data[f.name]
                current = getattr(default, f.name)
                if isinstance(current, bool):
                    value = bool(value)
                elif isinstance(current, int):
                    try:
                        value = int(value)
                    except (TypeError, ValueError):
                        value = current
                elif isinstance(current, str):
                    value = str(value)
                setattr(default, f.name, value)
        default.quality = max(1, min(100, default.quality))
        default.rename_padding = max(1, min(8, default.rename_padding))
        default.target_kb = max(0, default.target_kb)
        if default.out_format not in ("keep", "jpg", "png", "webp", "avif", "bmp", "tiff"):
            default.out_format = "keep"
        if default.size_mode not in ("keep", "stretch", "fill"):
            default.size_mode = "keep"
        if default.output_mode not in ("folder", "overwrite"):
            default.output_mode = "folder"
        if default.rename_case not in ("none", "lower", "upper"):
            default.rename_case = "none"
        return default

    def save(self) -> None:
        try:
            tmp = SETTINGS_PATH.with_suffix(".json.tmp")
            tmp.write_text(json.dumps(asdict(self), ensure_ascii=False, indent=2), encoding="utf-8")
            os.replace(tmp, SETTINGS_PATH)
        except Exception:
            pass

    def copy_for_job(self) -> "Settings":
        return Settings(**asdict(self))
