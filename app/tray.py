"""Optional system-tray icon; falls back to a hidden window when unavailable."""
from __future__ import annotations

import threading


class Tray:
    def __init__(self, app):
        self.app = app
        self.icon = None
        self._lock = threading.Lock()

    def available(self) -> bool:
        try:
            import pystray  # noqa: F401
            return True
        except Exception:
            return False

    def start(self) -> bool:
        if not self.available():
            return False
        with self._lock:
            if self.icon is not None:
                return True
            try:
                import pystray
                from .icon import make_icon

                menu = pystray.Menu(
                    pystray.MenuItem("打开 PicKit", lambda *_: self.app.post("tray_show"),
                                     default=True),
                    pystray.MenuItem("开始处理", lambda *_: self.app.post("tray_process")),
                    pystray.Menu.SEPARATOR,
                    pystray.MenuItem(
                        "开机自启动",
                        lambda *_: self.app.post("tray_autostart"),
                        checked=lambda item: self.app.settings.autostart,
                    ),
                    pystray.MenuItem("退出", lambda *_: self.app.post("tray_quit")),
                )
                icon = pystray.Icon("PicKit", make_icon(64), "PicKit · 图片批处理", menu)
                threading.Thread(target=icon.run, daemon=True, name="pickit-tray").start()
                self.icon = icon
                return True
            except Exception:
                self.icon = None
                return False

    def stop(self) -> None:
        with self._lock:
            icon, self.icon = self.icon, None
        if icon is not None:
            try:
                icon.stop()
            except Exception:
                pass
