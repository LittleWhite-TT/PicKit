"""Download and unpack wheels into ./vendor without pip's temp-rename dance.

The DSH workspace ACL denies DELETE on files, which breaks pip's wheel unpacking.
This script fetches wheels straight from PyPI and extracts them with zipfile.
"""
import json
import os
import re
import sys
import urllib.request
import zipfile
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
VENDOR = ROOT / "vendor"
WHEELHOUSE = ROOT / ".wheels"

# Most-preferred first.  cp313 = CPython 3.13 on this machine.
TAG_ORDER = [
    "cp313-cp313-win_amd64",
    "cp313-abi3-win_amd64",
    "cp312-abi3-win_amd64",
    "py3-none-win_amd64",
    "py3-none-any",
    "py2.py3-none-any",
]

SKIP_MARKERS = (
    "extra ==",
    "darwin",
    "posix",
    "linux",
    "platform_system != " + '"Windows"',
    "platform_machine != " + '"AMD64"',
)


def api(name: str) -> dict:
    url = "https://pypi.org/pypi/%s/json" % name
    with urllib.request.urlopen(url, timeout=30) as resp:
        return json.load(resp)


def wheel_tags(filename: str):
    stem = filename[: -len(".whl")]
    parts = stem.split("-")
    return "-".join(parts[-3:])


def pick_wheel(name: str):
    data = api(name)
    version = data["info"]["version"]
    files = [f for f in data["urls"] if f["filename"].endswith(".whl")]
    if not files:
        raise SystemExit("no wheel for %s" % name)
    by_tag = {}
    for f in files:
        try:
            by_tag.setdefault(wheel_tags(f["filename"]), f)
        except Exception:
            continue
    for tag in TAG_ORDER:
        if tag in by_tag:
            return version, by_tag[tag]
    raise SystemExit("no compatible wheel for %s %s (have %s)" % (name, version, list(by_tag)))


def requires(meta_text: str):
    out = []
    for line in meta_text.splitlines():
        if line.startswith("Requires-Dist:"):
            spec = line.split(":", 1)[1].strip()
            name = re.split(r"[\s;<>=!~(\[]", spec, 1)[0]
            marker = spec.split(";", 1)[1].strip() if ";" in spec else ""
            if any(s in marker for s in SKIP_MARKERS):
                continue
            if name:
                out.append(name.lower())
    return out


def fetch(name: str, seen: set):
    key = name.lower().replace("-", "_")
    if key in seen:
        return
    seen.add(key)
    try:
        version, file = pick_wheel(name)
    except SystemExit as exc:
        print("!! skipped %s: %s" % (name, exc))
        return
    dest = WHEELHOUSE / file["filename"]
    print("==> %s %s  (%s)" % (name, version, file["filename"]))
    if not dest.exists():
        WHEELHOUSE.mkdir(parents=True, exist_ok=True)
        with urllib.request.urlopen(file["url"], timeout=120) as resp, open(dest, "wb") as fh:
            while True:
                chunk = resp.read(1 << 16)
                if not chunk:
                    break
                fh.write(chunk)
    with zipfile.ZipFile(dest) as zf:
        meta_name = next((n for n in zf.namelist() if n.endswith(".dist-info/METADATA")), None)
        meta = zf.read(meta_name).decode("utf-8", "replace") if meta_name else ""
    VENDOR.mkdir(parents=True, exist_ok=True)
    with zipfile.ZipFile(dest) as zf:
        for info in zf.infolist():
            target = info.filename
            if ".data/" in target:
                continue  # no console scripts needed
            zf.extract(info, VENDOR)
    for dep in requires(meta):
        fetch(dep, seen)


def main():
    requested = sys.argv[1:] or ["pillow", "tkinterdnd2", "pystray", "pillow-heif"]
    seen = set()
    for name in requested:
        fetch(name, seen)
    print("done ->", VENDOR)


if __name__ == "__main__":
    main()
