"""Render assets/app.ico from the Pillow drawing in app/icon.py."""
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))
sys.path.insert(0, str(ROOT / "vendor"))

from app.icon import save_ico  # noqa: E402

target = ROOT / "assets" / "app.ico"
save_ico(target)
print("wrote", target, target.stat().st_size, "bytes")
