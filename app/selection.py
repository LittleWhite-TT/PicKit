"""Grab the files selected in Explorer (or any file manager) via Ctrl+C."""
from __future__ import annotations

import time
from pathlib import Path

from . import winapi

IMAGE_EXT = {
    ".jpg", ".jpeg", ".jpe", ".jfif", ".png", ".webp", ".bmp", ".gif",
    ".tif", ".tiff", ".avif", ".heic", ".heif", ".ico", ".jp2", ".j2k",
    ".ppm", ".pgm", ".pbm", ".tga", ".dds", ".pcx", ".psd",
}


def is_image(path: str) -> bool:
    return Path(path).suffix.lower() in IMAGE_EXT


def _log(line: str) -> None:
    try:
        from .settings import appdata_dir

        path = appdata_dir() / "grab.log"
        if path.exists() and path.stat().st_size > 200_000:
            path.write_text("", encoding="utf-8")
        with open(path, "a", encoding="utf-8") as fh:
            fh.write(time.strftime("%Y-%m-%d %H:%M:%S ") + line + "\n")
    except Exception:
        pass


def log_line(line: str) -> None:
    _log(line)


def _poll(snapshot: winapi.ClipSnapshot, timeout: float) -> list[str]:
    deadline = time.time() + timeout
    while time.time() < deadline:
        time.sleep(0.04)
        if int(winapi.user32.GetClipboardSequenceNumber()) != snapshot.seq:
            files = winapi.read_clipboard_files()
            if files:
                return files
    return []


def begin_grab() -> winapi.ClipSnapshot:
    """Snapshot the clipboard and ask the focused window to copy its selection."""
    snapshot = winapi.snapshot_clipboard()
    released = winapi.wait_modifiers_up(0.45)
    if not released:
        winapi.force_release_modifiers()
        time.sleep(0.03)
    time.sleep(0.015)
    winapi.send_copy_shortcut()
    _log(f"copy sent (modifiers released early={released}, fg_pid={winapi.foreground_pid()})")
    return snapshot


def finish_grab(snapshot: winapi.ClipSnapshot, timeout: float = 2.0) -> tuple[list[str], str]:
    """Wait for the copy to land, read the file list, then restore the clipboard."""
    files: list[str] = []
    try:
        files = _poll(snapshot, timeout)
        if not files:
            # one retry: the first Ctrl+C can be swallowed while the hotkey is released
            winapi.send_copy_shortcut()
            files = _poll(snapshot, 1.2)
        if not files and snapshot.files:
            # the user had already copied files before pressing the hotkey
            files = list(snapshot.files)
            _log(f"used pre-copied clipboard files ({len(files)})")
    finally:
        winapi.restore_clipboard(snapshot)
    if not files:
        _log("grab failed: no files on clipboard")
        return [], "没读到选中的文件。请确认资源管理器窗口是激活状态、已选中图片，再按快捷键。"
    _log(f"grabbed {len(files)} files")
    return files, ""


def grab_selection(timeout: float = 2.0) -> tuple[list[str], str]:
    snapshot = begin_grab()
    return finish_grab(snapshot, timeout)
