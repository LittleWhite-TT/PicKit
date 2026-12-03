"""Report hotkey / autostart / DPI / layout state without running a batch."""
from __future__ import annotations

import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))
sys.path.insert(0, str(ROOT / "vendor"))

from app import winapi  # noqa: E402
from app.settings import Settings, appdata_dir  # noqa: E402
from app.ui import PicKitApp  # noqa: E402

winapi.enable_dpi_awareness()
settings = Settings()
settings.minimize_to_tray = False
app = PicKitApp(settings)
app.root.withdraw()


def report() -> None:
    print("data dir:", appdata_dir())
    print("hotkey spec:", settings.hotkey, "->", winapi.format_hotkey(settings.hotkey))
    print("hotkey registered:", app.hotkey.ok, "error:", app.hotkey.error or "-")
    print("autostart currently:", winapi.is_autostart_enabled())
    print("autostart command:", winapi.autostart_command())
    print("dpi:", app.root.winfo_fpixels("1i"))
    print("geometry:", app.root.geometry())
    print("panel needs", app.panel_inner.winfo_reqheight(), "canvas", app.panel_canvas.winfo_height())
    print("tray available:", app.tray.available() if app.tray else "not created")
    app.quit()


app.root.after(700, report)
app.run()
