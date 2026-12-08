# WhatsApp Bulk Sender

Local control panels for sending individual, non-forwarded messages through WhatsApp Web using Python and Playwright. Two front ends share the same sending core:

- **Qt desktop app** (`qt-app/`) - PySide6 + QML, no HTML/CSS/JS, macOS and Windows
- **Browser UI** (`whatsapp_bulk_sender_web.py`) - FastAPI page at `http://127.0.0.1:8765`

To launch the packaged Qt app, unzip the desktop archive and double-click **WhatsApp Sender.app** on macOS or **WhatsAppSenderDesktop.exe** inside the extracted Windows folder. The desktop package includes Python, Qt and Chromium. See the [desktop build instructions](qt-app/README.md#packaged-desktop-app).

> [!WARNING]
> This is unofficial browser automation. WhatsApp may restrict or ban accounts that use it. Only contact recipients who explicitly opted in, keep volume low, and follow WhatsApp's Terms plus applicable privacy and anti-spam laws. Use the official WhatsApp Business Platform for production messaging.

## How it works

- `whatsapp_bulk_sender.py` contains the shared Playwright automation, CSV report writer and validation logic.
- The Qt desktop app drives that core directly through a background worker thread.
- The browser UI runs a local FastAPI server at `http://127.0.0.1:8765` that tracks one active job at a time.
- Playwright opens a separate, visible Chromium window for WhatsApp Web login and sending.
- Neither front end sends messages itself; it only controls the Chromium window.

## Features

- Paste numbers or import a `.txt` recipient list
- Normalize international numbers to digits only
- Validate and deduplicate contacts; display ignored values
- Delay bounded to 1-10 seconds
- Send images, videos, or other file attachments for live sends
- Preview selected media and the caption before starting a job
- Dry-run mode enabled by default
- Explicit recipient-consent confirmation before live sending (browser UI; the Qt app sends live directly)
- Start, pause, resume, and stop controls
- Live progress and logs via local status polling
- CSV report displayed in the page, including the message/caption column
- CSV report download after each run
- Reusable login state saved in `whatsapp_session.json` and a private persistent Chromium profile
- Failure screenshots and reports saved under `artifacts/`
- Light and dark appearance based on the operating-system preference
- Native desktop app (PySide6 + QML) with the same features and no browser UI
- In-app CSV report viewer with the message/caption column, plus CSV export

## 快速開始（macOS）

以下指令適用於 Apple Silicon 及 Intel Mac。請在 Terminal 逐行執行：

```bash
cd /Users/wici/Documents/GitHub
git clone https://github.com/wici-kt/whatsapp-bulk-sender.git
cd whatsapp-bulk-sender

/usr/bin/python3 -m venv .venv
source .venv/bin/activate
python -m pip install --upgrade pip
python -m pip install -r requirements.txt
python -m playwright install chromium
python whatsapp_bulk_sender_web.py
```

> 如果之前已經 clone，毋須再 clone。進入專案後執行 `git pull`，再由 `source .venv/bin/activate` 繼續。

啟動後，控制介面會自動在預設瀏覽器開啟：

```text
http://127.0.0.1:8765
```

這個頁面只是本機控制台；真正的 WhatsApp Web 會在另一個可見 Chromium 視窗中運作。保持 Terminal 及 Chromium 視窗開啟。完成後在 Terminal 按 `Ctrl+C` 關閉伺服器。

### 日後再次啟動

```bash
cd /Users/wici/Documents/GitHub/whatsapp-bulk-sender
source .venv/bin/activate
python whatsapp_bulk_sender_web.py
```

或者毋須先 activate：

```bash
cd /Users/wici/Documents/GitHub/whatsapp-bulk-sender
.venv/bin/python whatsapp_bulk_sender_web.py
```

## 使用方法

1. 在 **Recipients** 每行貼上一個連國際區號的電話號碼，或匯入 `.txt` 檔案。
2. 按 **Validate**；程式會正規化、去除重複號碼，並列出無效項目。
3. 輸入訊息或 caption，並設定 1–10 秒延遲；如要附加檔案，按 **Choose files** 選取圖片、影片或文件。
4. 第一次測試請保持 **Dry run** 開啟。Dry run 只會檢查及開啟對話，不會輸入或發送訊息。
5. 如選了圖片或影片，下方 **Preview** 會顯示縮圖；確認 caption 和附件沒問題後，按 **Start dry run**。如 Chromium 顯示 QR code，使用手機 WhatsApp 的「已連結裝置」掃描。
6. 執行期間可 Pause、Resume 或 Stop，並可在控制台查看進度及 logs。
7. 完成後頁面會直接顯示 CSV 報告，也可下載；報告及失敗 screenshots 位於 `artifacts/`。

正式發送前，請先關閉 Dry run、確認所有收件人已授權接收訊息，並勾選明確同意選項。建議先只用自己的號碼測試。

### Qt 桌面版（PySide6）

除了瀏覽器介面，專案亦提供一個 Qt 桌面版，功能相同但不需要瀏覽器控制台：

```bash
cd /Users/wici/Documents/GitHub/whatsapp-bulk-sender
source .venv/bin/activate
python -m pip install -r qt-app/requirements.txt

cd qt-app
python -m app.main
```

Qt 版介面包含 recipients、message/caption、附件預覽（圖片及影片縮圖）、1–10 秒延遲、Dry run、Pause/Resume/Stop、即時進度與 logs，以及內嵌的 CSV 報告表格（含 message 欄）和 CSV 匯出。影片縮圖需要系統安裝 `ffmpeg`；沒有 `ffmpeg` 時影片會顯示為檔案圖示。詳情見 `qt-app/README.md`。

## WhatsApp 登入保存

正常情況只需在第一次使用時掃描 QR code。程式會在專案目錄保存：

```text
.whatsapp_browser_profile/
whatsapp_session.json
```

日後從**同一個專案目錄**啟動時，程式會重用登入狀態。請勿刪除、搬移、上載或分享這兩個位置；它們已加入 `.gitignore`，不會提交到 GitHub。

以下情況仍可能需要重新掃描：

- 在 WhatsApp Web 登出；
- 手機 WhatsApp 解除連結該裝置；
- 刪除或清理上述登入檔案；
- 改用另一份 project copy、macOS 帳戶或電腦；
- WhatsApp 使已連結 session 失效。

## 常見問題

### `ModuleNotFoundError: No module named 'uvicorn'`

代表沒有使用安裝了 dependencies 的 virtual environment：

```bash
cd /Users/wici/Documents/GitHub/whatsapp-bulk-sender
source .venv/bin/activate
python -m pip install -r requirements.txt
python whatsapp_bulk_sender_web.py
```

### `TypeError: unsupported operand type(s) for |`

先更新 repository；這個 Python 3.9 相容問題已修正：

```bash
git pull
source .venv/bin/activate
python whatsapp_bulk_sender_web.py
```

### 網頁沒有自動開啟

手動前往 <http://127.0.0.1:8765>。如果顯示連線失敗，檢查 Terminal 是否仍然顯示 Uvicorn 正在運行。

## Requirements

- Python 3.9+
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

## Install and run a packaged desktop app (PyInstaller)

For a prebuilt web control panel, open **Actions → Package web control panel**, select a successful run, and download the macOS Apple silicon or Windows x64 archive under **Artifacts**. Extract the whole archive to a writable folder and keep `_internal` beside the executable.

Before the first send, run these commands from the extracted `WhatsAppSender` folder in a Python environment on the target machine. The version in the archive selects the Chromium build expected by its Playwright driver.

```bash
python -m pip install -r browser-requirements.txt
python -m playwright install chromium
```

To build the web control panel locally, use the packaging files in `pyinstaller/`.

macOS or Linux:

```bash
./pyinstaller/build.sh
```

Windows:

```bat
pyinstaller\build.bat
```

The packaged app is written to `dist/WhatsAppSender/`. Launch the `WhatsAppSender` executable from there. It starts the same local server and opens the control panel at `http://127.0.0.1:8765`.

The current PyInstaller bundle packages the Python code and Playwright driver, but it does not copy the Playwright Chromium browser into the app. The target machine still needs Playwright Chromium installed, for example by running:

```bash
python -m playwright install chromium
```

See `pyinstaller/README.md` for platform-specific build notes and the remaining limitation.

## Run the Qt desktop app

`qt-app/` contains the PySide6 + QML desktop client for the same sending core. It has no HTML/CSS/JS UI: the control panel, attachment previews and CSV report viewer are all inside the Qt window, and WhatsApp Web still opens in its own Chromium window.

```bash
cd qt-app
python -m app.main
```

Run it from the `qt-app` directory (or set `PYTHONPATH` to the repository root and `qt-app`). Video thumbnails need `ffmpeg` on `PATH`; images preview without it. Force a theme with `WHATSAPP_SENDER_THEME=dark` or `light`.

See `qt-app/README.md` for usage, the offscreen UI preview tool and the test command.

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
| `POST` | `/api/upload` | Upload attachments before starting a job |
| `POST` | `/api/start` | Start one job |
| `POST` | `/api/pause` | Pause between operations |
| `POST` | `/api/resume` | Resume a paused job |
| `POST` | `/api/stop` | Request a stop |
| `GET` | `/api/status` | Progress, logs, errors, report state |
| `GET` | `/api/report` | Download the latest CSV report |
| `GET` | `/api/report/view` | Read the latest CSV report as JSON for the page |

The server binds to `127.0.0.1` only. It is not intended to be exposed to a network.

## Sensitive files

`whatsapp_session.json` and `.whatsapp_browser_profile/` contain reusable WhatsApp login state. The persistent Chromium profile also preserves browser-managed data such as IndexedDB, making repeat QR prompts less likely than storage-state cookies alone. On POSIX systems the app restricts the session file to `0600` and the profile directory to `0700`. Both locations and `artifacts/` are excluded from Git. Never share them.

Normally, you scan the QR code only on the first run. Later runs reuse the same profile. WhatsApp can still require a fresh scan if you log out, unlink the device in WhatsApp, clear/delete either saved-login location, change project copies, or WhatsApp expires the linked session.

## Tests

```bash
python3 -m py_compile whatsapp_bulk_sender.py whatsapp_bulk_sender_web.py test_whatsapp_bulk_sender.py test_whatsapp_bulk_sender_web.py
.venv/bin/python -m unittest discover -v
```

Qt desktop app tests (controller, services, bridge, QML layout):

```bash
cd qt-app
../.venv/bin/python -m unittest discover -s tests -v
```

## Limitations

- WhatsApp Web selectors may change and require updates.
- Delivery is not guaranteed and this is not an official delivery-receipt API.
- A visible browser and graphical desktop session are required.
- Pause takes effect between browser operations; it cannot interrupt an in-progress page navigation.
- High-volume or unsolicited messaging is not supported.

## License

MIT. See [LICENSE](LICENSE).
