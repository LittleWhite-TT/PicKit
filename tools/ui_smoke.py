"""Drive the real window: add files, set options, run the batch, report results."""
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
messagebox.showinfo = lambda *a, **k: print("INFO:", a)
messagebox.askyesno = lambda *a, **k: True

SAMPLES = ROOT / "_test_out" / "samples"
OUT = ROOT / "_test_out" / "ui_out"
if OUT.exists():
    shutil.rmtree(OUT, ignore_errors=True)

settings = Settings()
settings.output_mode = "folder"
settings.output_dir = str(OUT)
settings.out_format = "jpg"
settings.quality = 70
settings.width = "640"
settings.height = ""
settings.rename_enabled = True
settings.rename_template = "{name}-ui-{index}"
settings.rename_start = 1
settings.rename_padding = 3

app = PicKitApp(settings)
app.root.withdraw()
started = time.time()
exit_code = [0]


def step_add() -> None:
    app.add_paths([str(SAMPLES)])
    app.root.after(1200, step_run)


def step_run() -> None:
    print("items:", len(app.items))
    print("layout: panel needs", app.panel_inner.winfo_reqheight(),
          "canvas", app.panel_canvas.winfo_height(),
          "scroll", app.panel_scroll.winfo_ismapped())
    app.var_format.set("JPG")
    app.var_rename.set(True)
    app.var_template.set("{name}-ui-{index}")
    app.var_width.set("640")
    app.var_outdir.set(str(OUT))
    app.start_processing()
    app.root.after(400, poll)


def poll() -> None:
    if app.running:
        app.root.after(250, poll)
        return
    files = sorted(OUT.glob("*.jpg"))
    print("elapsed: %.2fs" % (time.time() - started))
    print("outputs:", [f.name for f in files])
    for item in app.items:
        print(" -", item.status, "|", item.out_name, "|", item.detail)
    if len(files) != len(app.items) or any(i.status != "完成" for i in app.items):
        exit_code[0] = 1
    app.quit()


def watchdog() -> None:
    print("TIMEOUT")
    exit_code[0] = 2
    app.quit()


app.root.after(300, step_add)
app.root.after(40000, watchdog)
app.run()
print("exit", exit_code[0])
raise SystemExit(exit_code[0])
