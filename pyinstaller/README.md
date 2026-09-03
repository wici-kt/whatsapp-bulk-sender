# PyInstaller packaging

This folder packages the existing `whatsapp_bulk_sender_web.py` entry point without changing the server or web UI source files.

## What you get

The build produces a local desktop app folder:

```text
dist/WhatsAppSender/
├── WhatsAppSender
└── _internal/
```

On macOS the executable is named `WhatsAppSender`. On Windows the equivalent executable name is `WhatsAppSender.exe`.

Launch that executable to start the same local server used by the source project. The app opens the control panel at <http://127.0.0.1:8765> and opens WhatsApp Web in a separate visible Chromium window when you start a job.

## Prerequisites

- Python 3.9+
- Project dependencies from `requirements.txt`
- PyInstaller
- Playwright Chromium installed in the default cache

```bash
python -m pip install pyinstaller
python -m playwright install chromium
```

For source-mode installation and daily use, see the main [README.md](../README.md). This PyInstaller folder is only for producing the packaged executable.

## Build on macOS or Linux

```bash
./pyinstaller/build.sh
```

## Build on Windows

```bat
pyinstaller\build.bat
```

The output is written to `dist/WhatsAppSender/`.

## Run the packaged app

macOS or Linux:

```bash
./dist/WhatsAppSender/WhatsAppSender
```

Windows:

```bat
dist\WhatsAppSender\WhatsAppSender.exe
```

The first time the packaged app runs on a new machine, Playwright still needs a Chromium installation available in its default cache. This is a current limitation and is separate from Python being installed. The package includes the Playwright driver, not the browser binary.

If the app cannot find Chromium, install it once on that machine with:

```bash
python -m playwright install chromium
```

## Important limitation

This spec bundles the Python packages and Playwright driver, but it does not copy the Playwright Chromium browser into the app bundle. The packaged app therefore expects a Playwright Chromium installation to be available on the target machine.

For a true single-folder distributable, the Chromium build should also be copied into the app and `PLAYWRIGHT_BROWSERS_PATH` must be configured accordingly.
