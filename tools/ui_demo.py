"""Populate the window, run one batch, then hold it open for a screenshot."""
from __future__ import annotations

import shutil
import sys
import time
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))
sys.path.insert(0, str(ROOT / "vendor"))

from tkinter import messagebox  # noqa: E402

from app.settings import Settings  # noqa: E402
from app.ui import PicKitApp  # noqa: E402

messagebox.showwarning = lambda *a, **k: print("WARN:", a)
messagebox.showerror = lambda *a, **k: print("ERROR:", a)
messagebox.askyesno = lambda *a, **k: True

SAMPLES = ROOT / "_test_out" / "samples"
OUT = ROOT / "_test_out" / "demo_out"
if OUT.exists():
    shutil.rmtree(OUT, ignore_errors=True)

settings = Settings()
settings.output_mode = "folder"
settings.output_dir = str(OUT)
settings.out_format = "webp"
settings.quality = 72
settings.width = "640"
settings.rename_enabled = True
settings.rename_template = "{name}-web-{index}"
settings.rename_padding = 2

app = PicKitApp(settings)
started = time.time()


def step_add() -> None:
    app.add_paths([str(SAMPLES)])
    app.root.after(1200, step_run)


def step_run() -> None:
    app.var_format.set("WebP")
    app.var_rename.set(True)
    app.var_template.set("{name}-web-{index}")
    app.var_width.set("640")
    app.var_outdir.set(str(OUT))
    app.start_processing()
    app.root.after(400, poll)


def poll() -> None:
    if app.running:
        app.root.after(250, poll)
        return
    print("done in %.2fs" % (time.time() - started), flush=True)
    for item in app.items:
        print(item.status, item.path.name, "->", item.out_name,
              f"{item.width}x{item.height} -> {item.new_width}x{item.new_height}",
              f"{item.size} -> {item.new_bytes}", item.new_fmt, flush=True)
    app.root.after(12000, app.quit)


app.root.after(300, step_add)
app.run()
