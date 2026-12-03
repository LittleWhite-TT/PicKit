"""Test the grab pipeline: WM_HOTKEY -> copy -> clipboard read -> list.

The sandbox cannot hand focus to a window, so the Ctrl+C injection is replaced
by a stub that writes the same CF_HDROP payload a file manager would write.
Everything else (hotkey thread, snapshot, polling, restore, UI events) is real.
"""
from __future__ import annotations

import ctypes
import sys
import threading
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))
sys.path.insert(0, str(ROOT / "vendor"))

from app import winapi  # noqa: E402
from app.settings import Settings  # noqa: E402
from app.ui import PicKitApp  # noqa: E402

LOG = ROOT / "_test_out" / "grabtest.txt"
FILES = [str(p) for p in sorted((ROOT / "_test_out" / "samples").iterdir()) if p.is_file()]
open(LOG, "w", encoding="utf-8").close()
failures: list[str] = []


def log(text: str) -> None:
    with open(LOG, "a", encoding="utf-8") as fh:
        fh.write(text + "\n")
        fh.flush()
    print(text, flush=True)


def check(condition: bool, text: str) -> None:
    log(("  ok   " if condition else "  FAIL ") + text)
    if not condition:
        failures.append(text)


winapi.enable_dpi_awareness()

# --- unit: clipboard round trip + restore -----------------------------------
winapi._write_clipboard(FILES, None)
check(winapi.read_clipboard_files() == FILES, "clipboard round-trips file list")
snapshot = winapi.snapshot_clipboard()
check(snapshot.files == FILES, "snapshot sees files")
winapi._write_clipboard(None, "hello")
check(winapi.read_clipboard_text() == "hello", "clipboard text written")
winapi.restore_clipboard(snapshot)
check(winapi.read_clipboard_files() == FILES, "snapshot restore brings files back")
winapi._write_clipboard(None, "seed")

# --- app level --------------------------------------------------------------
copied = {"count": 0}


def fake_copy() -> None:
    copied["count"] += 1
    winapi._write_clipboard(FILES, None)


winapi.send_copy_shortcut = fake_copy

settings = Settings()
settings.minimize_to_tray = False
app = PicKitApp(settings)
app.root.withdraw()


def trigger() -> None:
    ok = winapi.user32.PostThreadMessageW(app.hotkey.thread_id, winapi.WM_HOTKEY, 1, 0)
    log(f"PostThreadMessageW -> {bool(ok)} err={ctypes.get_last_error()}")
    if not ok:
        log("falling back to direct callback invocation")
        threading.Thread(target=app.hotkey.on_hotkey, daemon=True).start()


def report() -> None:
    log(f"copy stubs called: {copied['count']}")
    check(copied["count"] == 1, "Ctrl+C would be sent once")
    check(len(app.items) == len(FILES), f"{len(app.items)} files imported")
    for item in app.items:
        log(f"  {item.path.name} {item.width}x{item.height} {item.fmt} status={item.status}")
    check(all(i.status == "待处理" for i in app.items), "all items probed")
    check(winapi.read_clipboard_text() == "seed", "previous clipboard restored")
    app.quit()


app.root.after(900, trigger)
app.root.after(4000, report)
app.run()

if failures:
    log(f"{len(failures)} failure(s)")
    raise SystemExit(1)
log("grab pipeline ok")
