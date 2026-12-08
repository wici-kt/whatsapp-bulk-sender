"""Launch an extracted bundle and check its local status endpoint."""

import json
import os
from pathlib import Path
import socket
import subprocess
import sys
import time
from urllib.error import URLError
from urllib.request import urlopen


def check_startup(bundle):
    executable = bundle / ("WhatsAppSender.exe" if os.name == "nt" else "WhatsAppSender")
    # The app has a fixed port. An existing server could mask a broken bundle.
    with socket.socket() as probe:
        probe.bind(("127.0.0.1", 8765))

    process = subprocess.Popen([executable], cwd=bundle)
    try:
        deadline = time.monotonic() + 60
        while time.monotonic() < deadline:
            if process.poll() is not None:
                raise RuntimeError(f"Packaged app exited with code {process.returncode}")
            try:
                with urlopen("http://127.0.0.1:8765/api/status", timeout=2) as response:
                    status = json.load(response)
            except URLError:
                time.sleep(0.5)
                continue
            if status["running"] is False and status["progress"]["total"] == 0:
                return
            raise RuntimeError("Packaged app returned an unexpected initial job state")
        raise TimeoutError("Packaged app did not respond within 60 seconds")
    finally:
        if process.poll() is None:
            process.kill()
        process.wait()


if __name__ == "__main__":
    check_startup(Path(sys.argv[1]).resolve())
