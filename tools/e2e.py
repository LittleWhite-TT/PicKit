"""End-to-end check of the worker (no GUI): convert + resize + rename + output."""
from __future__ import annotations

import queue
import shutil
import sys
import threading
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))
sys.path.insert(0, str(ROOT / "vendor"))

from app import imaging  # noqa: E402
from app.settings import Settings  # noqa: E402
from app.worker import BatchItem, run_batch  # noqa: E402

SAMPLES = ROOT / "_test_out" / "samples"
OUT = ROOT / "_test_out" / "e2e_out"

failures: list[str] = []


def check(condition: bool, message: str) -> None:
    print(("  ok   " if condition else "  FAIL ") + message)
    if not condition:
        failures.append(message)


def main() -> int:
    if OUT.exists():
        shutil.rmtree(OUT, ignore_errors=True)
    files = sorted(p for p in SAMPLES.iterdir() if p.is_file())
    items = []
    for path in files:
        info = imaging.probe(path)
        items.append(BatchItem(path=path, width=info["width"], height=info["height"],
                               fmt=info["format"], alpha=info["alpha"],
                               size=path.stat().st_size))

    settings = Settings()
    settings.out_format = "webp"
    settings.quality = 70
    settings.width = "800"
    settings.height = ""
    settings.size_mode = "keep"
    settings.no_upscale = True
    settings.rename_enabled = True
    settings.rename_template = "{name}_web_{index}"
    settings.rename_start = 1
    settings.rename_padding = 2
    settings.output_mode = "folder"
    settings.output_dir = str(OUT)
    settings.preserve_tree = True

    events = queue.Queue()
    cancel = threading.Event()
    run_batch(items, settings, events, cancel)

    results = []
    while True:
        try:
            event = events.get_nowait()
        except queue.Empty:
            break
        results.append(event)

    done = [e for e in results if e.get("type") == "done"]
    check(bool(done), "batch finished")
    if done:
        check(done[-1]["failed"] == 0, f"no failures ({done[-1]})")

    produced = sorted(OUT.glob("*.webp"))
    check(len(produced) == len(files), f"{len(produced)} output files")
    for index, path in enumerate(produced, start=1):
        with imaging.Image.open(path) as im:
            check(im.format == "WEBP", f"{path.name} is webp")
            check(im.width == 800, f"{path.name} width 800 (is {im.width})")
            aspect = im.width / im.height
            check(abs(aspect - 16 / 9) < 0.02 or abs(aspect - 1.0) < 0.02
                  or abs(aspect - 1.5) < 0.02 or abs(aspect - 1.6) < 0.03
                  or abs(aspect - 1.6) < 0.03 or abs(aspect - 1.333) < 0.02,
                  f"{path.name} keeps aspect ({im.width}x{im.height})")
        check("_web_" in path.name, f"{path.name} uses rename template")

    print("overwrite mode")
    work = ROOT / "_test_out" / "e2e_overwrite"
    if work.exists():
        shutil.rmtree(work, ignore_errors=True)
    work.mkdir(parents=True)
    copies = []
    for path in files[:2]:
        target = work / path.name
        shutil.copy2(path, target)
        info = imaging.probe(target)
        copies.append(BatchItem(path=target, width=info["width"], height=info["height"],
                                fmt=info["format"], alpha=info["alpha"],
                                size=target.stat().st_size))

    settings2 = Settings()
    settings2.output_mode = "overwrite"
    settings2.out_format = "png"
    settings2.width = "500"
    settings2.height = "500"
    settings2.size_mode = "fill"
    settings2.no_upscale = False
    settings2.preserve_tree = False
    events2 = queue.Queue()
    run_batch(copies, settings2, events2, threading.Event())
    done2 = []
    while True:
        try:
            done2.append(events2.get_nowait())
        except queue.Empty:
            break
    summary = [e for e in done2 if e.get("type") == "done"]
    check(bool(summary) and summary[-1]["failed"] == 0, f"overwrite run finished ({summary})")
    produced = sorted(work.glob("*.png"))
    check(len(produced) == len(copies), f"overwrite produced {len(produced)} png files")
    check(not list(work.glob("*.jpg")), "original jpg files were removed")
    for path in produced:
        with imaging.Image.open(path) as im:
            check(im.size == (500, 500), f"{path.name} cropped to 500x500 ({im.size})")

    print()
    if failures:
        print(f"{len(failures)} failure(s)")
        return 1
    print("e2e ok, outputs in", OUT)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
