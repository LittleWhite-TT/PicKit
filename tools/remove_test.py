"""Verify the per-row X cell removes exactly that row."""
from __future__ import annotations

import sys
import time
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))
sys.path.insert(0, str(ROOT / "vendor"))

from tkinter import messagebox  # noqa: E402

from app.settings import Settings  # noqa: E402
from app.ui import PicKitApp  # noqa: E402

messagebox.showwarning = lambda *a, **k: None

SAMPLES = ROOT / "_test_out" / "samples"
settings = Settings()
settings.minimize_to_tray = False
app = PicKitApp(settings)

ok = {"value": False}


def step_check() -> None:
    if len(app.items) < 3:
        app.root.after(300, step_check)
        return
    first = app.items[0]
    iid = first.iid
    app.root.update_idletasks()
    box = app.tree.bbox(iid, "op")
    print("row box:", box)
    if not box:
        print("FAIL no bbox")
        app.quit()
        return

    class Click:
        pass

    event = Click()
    event.x = box[0] + box[2] // 2
    event.y = box[1] + box[3] // 2
    app._on_tree_click(event)
    app.root.update_idletasks()

    removed = iid not in app.tree.get_children("")
    count_ok = len(app.items) == 4
    print("removed row:", removed, "items:", len(app.items))
    ok["value"] = removed and count_ok
    app.root.after(300, app.quit)


def step_add() -> None:
    app.add_paths([str(SAMPLES)])
    app.root.after(400, step_check)


app.root.after(400, step_add)
app.root.after(8000, app.quit)
app.run()
print("PASS" if ok["value"] else "FAIL")
raise SystemExit(0 if ok["value"] else 1)
