# WhatsApp Bulk Sender

A local browser control panel for sending individual, non-forwarded messages through WhatsApp Web using Python, FastAPI, and Playwright.

> [!WARNING]
> This is unofficial browser automation. WhatsApp may restrict or ban accounts that use it. Only contact recipients who explicitly opted in, keep volume low, and follow WhatsApp's Terms plus applicable privacy and anti-spam laws. Use the official WhatsApp Business Platform for production messaging.

## How it works

- The control panel runs locally at `http://127.0.0.1:8765`.
- FastAPI receives commands and tracks one active job at a time.
- Playwright opens a separate, visible Chromium window for WhatsApp Web login and sending.
- The frontend never sends messages itself.

## Features

- Paste numbers or import a `.txt` recipient list
- Normalize international numbers to digits only
- Validate and deduplicate contacts; display ignored values
- Delay bounded to 5-120 seconds
- Dry-run mode enabled by default
- Explicit recipient-consent confirmation before live sending
- Start, pause, resume, and stop controls
- Live progress and logs via local status polling
- CSV report download after each run
- Reusable login state saved in `whatsapp_session.json` and a private persistent Chromium profile
- Failure screenshots and reports saved under `artifacts/`
- Light and dark appearance based on the operating-system preference

## Requirements

- Python 3.10+
- A graphical desktop session
- Chromium installed by Playwright

## Installation

```bash
git clone https://github.com/wici-kt/whatsapp-bulk-sender.git
cd whatsapp-bulk-sender
python3 -m venv .venv
source .venv/bin/activate
python -m pip install -r requirements.txt
python -m playwright install chromium
```

On Windows PowerShell, activate with:

```powershell
.\.venv\Scripts\Activate.ps1
```

If Playwright reports missing Linux system libraries:

```bash
sudo .venv/bin/playwright install-deps chromium
```

## Run the browser UI

```bash
source .venv/bin/activate
python whatsapp_bulk_sender_web.py
```

The default browser opens automatically at:

```text
http://127.0.0.1:8765
```

If it does not open, visit that address manually. Keep the terminal window running while using the app. Press `Ctrl+C` to stop the local server.

## Safe first test

1. Paste only your own WhatsApp number, including country code.
2. Leave **Dry run** enabled.
3. Click **Validate**, then **Start dry run**.
4. Scan the QR code in the separate Chromium window if requested.
5. Confirm the chat opens but no message is typed or sent.
6. Download the CSV report from the activity panel.

For a live test, enter a message, disable Dry run, tick the consent confirmation, and send only to your own number first.

## Recipient format

One contact per line is recommended:

```text
+852 9123 4567
+44 7700 900123
```

The backend converts accepted contacts to digits only, removes duplicates, and rejects malformed values. `recipients.example.txt` contains placeholders only.

## API

| Method | Path | Purpose |
|---|---|---|
| `GET` | `/` | Browser UI |
| `POST` | `/api/parse-contacts` | Validate and normalize contacts |
| `POST` | `/api/start` | Start one job |
| `POST` | `/api/pause` | Pause between operations |
| `POST` | `/api/resume` | Resume a paused job |
| `POST` | `/api/stop` | Request a stop |
| `GET` | `/api/status` | Progress, logs, errors, report state |
| `GET` | `/api/report` | Download the latest CSV report |

The server binds to `127.0.0.1` only. It is not intended to be exposed to a network.

## Sensitive files

`whatsapp_session.json` and `.whatsapp_browser_profile/` contain reusable WhatsApp login state. The persistent Chromium profile also preserves browser-managed data such as IndexedDB, making repeat QR prompts less likely than storage-state cookies alone. On POSIX systems the app restricts the session file to `0600` and the profile directory to `0700`. Both locations and `artifacts/` are excluded from Git. Never share them.

Normally, you scan the QR code only on the first run. Later runs reuse the same profile. WhatsApp can still require a fresh scan if you log out, unlink the device in WhatsApp, clear/delete either saved-login location, change project copies, or WhatsApp expires the linked session.

## Tests

```bash
python3 -m py_compile whatsapp_bulk_sender.py whatsapp_bulk_sender_web.py test_whatsapp_bulk_sender.py test_whatsapp_bulk_sender_web.py
python3 -m unittest -v
```

## Limitations

- WhatsApp Web selectors may change and require updates.
- Delivery is not guaranteed and this is not an official delivery-receipt API.
- A visible browser and graphical desktop session are required.
- Pause takes effect between browser operations; it cannot interrupt an in-progress page navigation.
- High-volume or unsolicited messaging is not supported.

## License

MIT. See [LICENSE](LICENSE).
