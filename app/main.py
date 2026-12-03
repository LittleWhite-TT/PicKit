"""Entry point."""
from __future__ import annotations

import argparse
import os
import sys
import traceback


def parse_args(argv: list[str]) -> argparse.Namespace:
    parser = argparse.ArgumentParser(prog="PicKit", description="Lightweight batch image toolkit")
    parser.add_argument("files", nargs="*", help="images or folders to add on start")
    parser.add_argument("--minimized", action="store_true", help="start hidden in the tray")
    parser.add_argument("--selftest", action="store_true", help="run a headless encode check")
    return parser.parse_args(argv)


def run_selftest() -> int:
    """Encode one image per format; useful to verify a frozen build."""
    import tempfile
    from pathlib import Path

    from . import imaging
    from .settings import appdata_dir

    lines: list[str] = []
    ok = True
    try:
        import shutil

        base = appdata_dir() / "selftest"
        shutil.rmtree(base, ignore_errors=True)
        base.mkdir(parents=True, exist_ok=True)
        source = base / "source.png"
        imaging.Image.new("RGBA", (640, 360), (20, 90, 200, 255)).save(source)
        lines.append("formats: " + ", ".join(sorted(imaging.formats_available())))
        for key in ("jpg", "png", "webp", "avif", "bmp", "tiff"):
            if key not in imaging.formats_available():
                lines.append(f"{key}: unavailable")
                continue
            target = base / f"out-{key}.{key}"
            result = imaging.convert(source, target, key,
                                     imaging.JobOptions(width=320, quality=80))
            lines.append(f"{key}: {result['width']}x{result['height']} {result['bytes']} bytes")
    except Exception as exc:
        ok = False
        lines.append(f"FAILED: {exc}")
        lines.append(traceback.format_exc())
    try:
        (appdata_dir() / "selftest.log").write_text("\n".join(lines), encoding="utf-8")
    except OSError:
        pass
    return 0 if ok else 1


def _log_crash(exc_type, exc, tb) -> None:
    try:
        from .settings import appdata_dir

        with open(appdata_dir() / "error.log", "a", encoding="utf-8") as fh:
            fh.write("\n--- crash ---\n")
            traceback.print_exception(exc_type, exc, tb, file=fh)
    except Exception:
        pass


def main(argv: list[str] | None = None) -> int:
    sys.excepthook = _log_crash
    args = parse_args(list(argv if argv is not None else sys.argv[1:]))
    if args.selftest:
        return run_selftest()

    from . import winapi

    winapi.enable_dpi_awareness()

    from .settings import Settings

    settings = Settings.load()
    if settings.autostart != winapi.is_autostart_enabled():
        settings.autostart = winapi.is_autostart_enabled()

    instance = winapi.SingleInstance()
    files = [os.path.abspath(p) for p in args.files]
    if not instance.primary:
        payload = {"cmd": "add", "files": files} if files else {"cmd": "show"}
        if instance.notify_existing(payload):
            return 0

    from .ui import PicKitApp

    app = PicKitApp(settings, start_minimized=args.minimized)
    app.single_instance = instance
    instance.start_server(app.handle_ipc)
    if files:
        app.root.after(400, lambda: app.add_paths(files))
        if args.minimized:
            app.root.after(600, app.show_window)
    return app.run()


if __name__ == "__main__":
    raise SystemExit(main())
