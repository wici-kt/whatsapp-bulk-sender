# WhatsApp Bulk Sender

A small desktop GUI that sends **individual (non-forwarded) messages** through WhatsApp Web using Python, Tkinter, and Playwright.

> [!WARNING]
> This is an unofficial browser-automation tool. WhatsApp may restrict or ban accounts that use automation. Use it only with recipients who have explicitly opted in, keep sending volumes low, and comply with WhatsApp's Terms and applicable anti-spam/privacy laws. For production messaging, use the official WhatsApp Business Platform.

## Features

- Starts with empty recipient/message fields to prevent accidental sends
- Normalizes international numbers to digits only, validates them, and removes duplicates
- Paste phone numbers directly or import a text file
- **Dry-run mode is enabled by default**: opens each chat without sending
- Live sending requires an explicit consent confirmation
- Configurable delay between messages
- Pause, resume, and stop controls
- Complete Playwright session state is saved locally for reuse
- Multiple WhatsApp Web selector fallbacks plus screenshots on failure
- CSV report containing phone, status, reason, and timestamp

## Requirements

- Python 3.10+
- Tkinter
- A graphical desktop environment
- Chromium (installed by Playwright)

On Ubuntu/Debian, install Tkinter if needed:

```bash
sudo apt update
sudo apt install python3-tk
```

## Installation

```bash
git clone https://github.com/wici-kt/whatsapp-bulk-sender.git
cd whatsapp-bulk-sender
python3 -m venv .venv
source .venv/bin/activate
python -m pip install -r requirements.txt
python -m playwright install chromium
```

If Playwright reports missing Linux libraries:

```bash
sudo .venv/bin/playwright install-deps chromium
```

### macOS Tk note

macOS may print this warning when using the system Python/Tk:

```text
DEPRECATION WARNING: The system version of Tk is deprecated...
```

The app suppresses that warning and forces a light Tk theme so the GUI remains visible on older macOS Tk builds. For the best long-term setup, use Python 3.10+ from python.org, Homebrew, pyenv, or conda instead of `/usr/bin/python3`.

## Usage

```bash
source .venv/bin/activate
python whatsapp_bulk_sender.py
```

1. Enter one international phone number per line, including country code (for example, `+852 9123 4567`). Numbers are normalized to digits only and duplicates/invalid entries are filtered.
2. Enter the message (not required for a dry run).
3. Keep **試運行** checked for the first test. This opens each valid chat but does not type or send the message.
4. Click **開始發送** (Start). Scan the WhatsApp Web QR code if prompted.
5. For a live send, uncheck **試運行**. The app asks you to confirm that all recipients consented before proceeding.
6. Review the CSV report in `artifacts/`. Browser-error screenshots are saved there too.

The local login state is stored in `whatsapp_session.json`. It includes cookies and origin/localStorage data, is excluded from Git, and must never be shared or committed. Runtime reports and screenshots under `artifacts/` are also excluded.

## Recipient file format

See `recipients.example.txt`:

```text
+85291234567
+85298765432
```

Only message people who have consented. Remove the example numbers before sending; they are placeholders.

## Limitations

- WhatsApp Web selectors can change and break automation.
- Delivery is not guaranteed, and this tool does not provide official API delivery receipts.
- The program requires a visible browser and desktop session.
- It is not intended for unsolicited marketing or high-volume campaigns.

## License

MIT — see [LICENSE](LICENSE).
