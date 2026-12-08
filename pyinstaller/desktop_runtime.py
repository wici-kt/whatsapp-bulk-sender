"""Use the browser shipped with the desktop app, including after relocation."""

import os
import sys
from pathlib import Path

if sys.platform == "darwin":
    payload = Path(sys.executable).resolve().parents[1] / "Resources"
else:
    payload = Path(sys._MEIPASS)
os.environ["PLAYWRIGHT_BROWSERS_PATH"] = str(payload / "browsers")
