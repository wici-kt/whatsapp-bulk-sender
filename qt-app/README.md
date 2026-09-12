# Qt Desktop App

PySide6 + QML desktop client for the same sending core as the FastAPI version.
WhatsApp Web still runs in Playwright; the Qt window is the control panel and the
CSV report viewer. No HTML/CSS/JS UI is used.

## Layout

- `app/main.py` - Qt entry point, sets the Material style and loads the QML UI
- `app/worker.py` - background worker that runs Playwright and emits Qt signals
- `app/controller.py` - validation, job state, pause/resume/stop
- `app/state.py` - thread-safe state with callbacks
- `app/bridge.py` - QML bridge (file dialogs, previews, report model)
- `app/services.py` - contact parsing, attachment previews, CSV read/export
- `app/qml/Main.qml` - main window
- `app/qml/Panel.qml`, `StyledButton.qml`, `HintArea.qml` - shared widgets
- `tools/render_preview.py` - dev tool that renders the UI to a PNG offscreen
- `tests/` - controller, service, bridge and QML layout tests

## Requirements

- Python 3.9 or newer, plus `pip install -r qt-app/requirements.txt`
- Playwright with Chromium: `python -m playwright install chromium`
- ffmpeg (optional) - only needed for video thumbnails in the attachment strip.
  Without it, videos show a `FILE` chip instead of a still frame.

## Run

```bash
cd /Users/wici/Documents/GitHub/whatsapp-bulk-sender
source .venv/bin/activate
python -m pip install -r qt-app/requirements.txt

cd qt-app
python -m app.main
```

The working directory must be `qt-app/` (or set `PYTHONPATH` to both the repository
root and `qt-app/`).

Windows PowerShell:

```powershell
cd C:\path\to\whatsapp-bulk-sender
.\.venv\Scripts\Activate.ps1
python -m pip install -r qt-app\requirements.txt
cd qt-app
python -m app.main
```

## Use

1. Paste recipients into `Recipients` (one international number per line) or use
   `Import .txt`, then press `Validate`.
2. Optionally write a `Message or caption`. A caption is optional when attachments
   are selected; otherwise the message itself is required.
3. Press `Choose files` to attach images, videos or other files. Thumbnails appear
   below; click a thumbnail to open the file.
4. Set `Delay in seconds` (1-10) between recipients.
5. Choose the run mode with `Dry run`:
   - On: `Start dry run` validates everything without sending.
   - Off: the button becomes `Start live send`. Live send requires no separate
     consent checkbox.
6. `Pause`, `Resume` and `Stop` control a running job. WhatsApp opens in its own
   Chromium window; the app leaves that window open when the run finishes.
7. When a run finishes, `CSV report` shows the rows (`phone, status, reason,
   message, timestamp`) inside the app. Click a cell for the full text, drag
   sideways for the `message` column, or use `Export CSV` / `Open`.

## Theme

The UI follows the system light/dark appearance. Force a theme for testing or
screenshots:

```bash
WHATSAPP_SENDER_THEME=dark python -m app.main    # or light
```

## Preview the UI without clicking through it

```bash
cd /Users/wici/Documents/GitHub/whatsapp-bulk-sender
.venv/bin/python qt-app/tools/render_preview.py --out /tmp/ui.png --theme dark --fill --attachments
```

Useful flags: `--theme light|dark|system`, `--width`, `--height`, `--fill`
(populated progress/log/report state), `--attachments` (sample attachment strip).
The renderer runs offscreen and exits, so it is safe to run while developing.

## Test

```bash
cd qt-app
../.venv/bin/python -m unittest discover -s tests -v
```

`tests/test_bridge.py` includes a QML smoke test and a layout test that fails if a
field label ever overlaps its input box again.

## Notes

- The Qt app uses the same `whatsapp_bulk_sender` module as the FastAPI version;
  the web UI in the repository root is untouched.
- Attachments are sent through WhatsApp's `Photos & videos` picker for media and
  `Document` for everything else, waiting for uploads to finish before sending.
- Video thumbnails need ffmpeg on `PATH`.
