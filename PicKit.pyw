"""PicKit launcher - run with pythonw.exe (no console window)."""
import os
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
VENDOR = os.path.join(HERE, "vendor")
if os.path.isdir(VENDOR) and VENDOR not in sys.path:
    sys.path.insert(0, VENDOR)

from app.main import main  # noqa: E402

if __name__ == "__main__":
    sys.exit(main())
