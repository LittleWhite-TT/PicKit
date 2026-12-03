"""Batch rename / output path planning."""
from __future__ import annotations

import re
from dataclasses import dataclass
from datetime import datetime
from pathlib import Path

INVALID_CHARS = '<>:"/\\|?*'
RESERVED = {
    "CON", "PRN", "AUX", "NUL",
    *(f"COM{i}" for i in range(1, 10)),
    *(f"LPT{i}" for i in range(1, 10)),
}

TOKEN_RE = re.compile(r"\{(\w+)\}")


def sanitize_stem(stem: str) -> str:
    text = "".join("_" if (ch in INVALID_CHARS or ord(ch) < 32) else ch for ch in stem)
    text = text.strip().rstrip(". ")
    if not text:
        text = "image"
    if text.split(".")[0].upper() in RESERVED:
        text = "_" + text
    return text[:150]


@dataclass
class RenameRule:
    template: str = "{name}"
    start: int = 1
    padding: int = 3
    case: str = "none"
    find: str = ""
    replace: str = ""

    def index_text(self, index: int) -> str:
        return str(index).zfill(max(1, self.padding))

    def render(self, source: Path, index: int, ext: str, fmt_key: str) -> str:
        now = datetime.now()
        mapping = {
            "name": source.stem,
            "index": self.index_text(index),
            "date": now.strftime("%Y%m%d"),
            "time": now.strftime("%H%M%S"),
            "format": fmt_key,
            "ext": source.suffix.lstrip(".").lower(),
            "folder": source.parent.name,
        }
        template = self.template.strip() or "{name}"

        def swap(match: "re.Match[str]") -> str:
            key = match.group(1).lower()
            return mapping.get(key, match.group(0))

        stem = TOKEN_RE.sub(swap, template)
        if self.find:
            stem = stem.replace(self.find, self.replace)
        stem = sanitize_stem(stem)
        if self.case == "lower":
            stem = stem.lower()
        elif self.case == "upper":
            stem = stem.upper()
        return stem + ext


def unique_path(path: Path, taken: set[str] | None = None) -> Path:
    """Return a path that does not exist yet and is not in *taken*."""
    taken = taken if taken is not None else set()
    key = str(path).lower()
    if key not in taken and not path.exists():
        return path
    counter = 2
    while True:
        candidate = path.with_name(f"{path.stem}-{counter}{path.suffix}")
        ckey = str(candidate).lower()
        if ckey not in taken and not candidate.exists():
            return candidate
        counter += 1
        if counter > 9999:
            return candidate


def preview_name(rule: RenameRule, enabled: bool, source: Path, index: int,
                 ext: str, fmt_key: str) -> str:
    if not enabled:
        return source.name
    return rule.render(source, index, ext, fmt_key)
