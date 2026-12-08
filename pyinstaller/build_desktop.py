"""Build the native Qt app with its matching Playwright Chromium browser."""

import os
from pathlib import Path
import shutil
import subprocess
import sys


def main():
    if sys.platform not in {"darwin", "win32"}:
        raise SystemExit("Build on macOS for a .app or on Windows for an .exe.")

    root = Path(__file__).resolve().parents[1]
    subprocess.run(
        [sys.executable, "-m", "PyInstaller", "--noconfirm", "--clean",
         "pyinstaller/whatsapp_sender_desktop.spec"],
        cwd=root, check=True,
    )
    if sys.platform == "darwin":
        app = root / "dist" / "WhatsApp Sender.app"
        browsers = app / "Contents" / "Resources" / "browsers"
    else:
        browsers = root / "dist" / "WhatsAppSenderDesktop" / "_internal" / "browsers"

    subprocess.run(
        [sys.executable, "-m", "playwright", "install", "--no-shell", "chromium"],
        env={**os.environ, "PLAYWRIGHT_BROWSERS_PATH": str(browsers)}, check=True,
    )
    # The browser installer records the build machine's package path here.
    links = browsers / ".links"
    if links.is_dir():
        shutil.rmtree(links)
    if sys.platform == "darwin":
        subprocess.run(["codesign", "--force", "--sign", "-", str(app)], check=True)


if __name__ == "__main__":
    main()
