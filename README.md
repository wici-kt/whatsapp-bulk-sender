# WhatsApp Bulk Sender

A small desktop GUI that sends **individual (non-forwarded) messages** through WhatsApp Web using Python, Tkinter, and Playwright.

> [!WARNING]
> This is an unofficial browser-automation tool. WhatsApp may restrict or ban accounts that use automation. Use it only with recipients who have explicitly opted in, keep sending volumes low, and comply with WhatsApp's Terms and applicable anti-spam/privacy laws. For production messaging, use the official WhatsApp Business Platform.

## Features

- Paste phone numbers directly or import a text file
- Sends a separate message to each recipient
- Configurable delay between messages
- Pause, resume, and stop controls
- Progress and activity log
- Saves WhatsApp Web login cookies locally for reuse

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

## Usage

```bash
source .venv/bin/activate
python whatsapp_bulk_sender.py
```

1. Enter one international phone number per line, including country code (for example, `+85291234567`).
2. Click **套用** (Apply), or load a `.txt` list.
3. Enter the message and choose a delay.
4. Click **開始發送** (Start sending).
5. Scan the WhatsApp Web QR code if prompted.

The local login state is stored in `whatsapp_session.json`. It contains sensitive authentication data and is excluded from Git—never share or commit it.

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
