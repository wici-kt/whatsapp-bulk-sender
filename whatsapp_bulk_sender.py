#!/usr/bin/env python3
"""
WhatsApp Bulk Message Sender (GUI version)
===========================================
Sends individual messages via WhatsApp Web using Playwright + tkinter GUI.

⚠️  RISK: Automation of WhatsApp Web violates their ToS.
     Your account MAY be banned. Use at your own risk.
"""

import asyncio
import csv
import os
import random
import re
import threading
from dataclasses import dataclass
from datetime import datetime, timezone
from pathlib import Path
from urllib.parse import urlencode

os.environ.setdefault("TK_SILENCE_DEPRECATION", "1")

import tkinter as tk
from tkinter import filedialog, messagebox, ttk

# Try to import playwright — show error if missing
try:
    from playwright.async_api import async_playwright
except ImportError:
    HAS_PLAYWRIGHT = False
else:
    HAS_PLAYWRIGHT = True


WHATSAPP_URL = "https://web.whatsapp.com"
SESSION_FILE = os.path.join(os.path.dirname(os.path.abspath(__file__)), "whatsapp_session.json")
ARTIFACTS_DIR = Path(os.path.dirname(os.path.abspath(__file__))) / "artifacts"
REPORT_FIELDS = ["phone", "status", "reason", "timestamp"]


@dataclass(frozen=True)
class SendJob:
    contacts: tuple
    message: str
    delay_sec: int
    dry_run: bool

    @classmethod
    def from_values(cls, contacts, message, delay_sec, dry_run):
        return cls(tuple(contacts), str(message), parse_delay(delay_sec), bool(dry_run))


def parse_delay(value, minimum=5, maximum=120, default=20):
    """Return a bounded per-recipient delay in seconds."""
    try:
        delay = int(value)
    except (TypeError, ValueError, tk.TclError):
        return default
    return max(minimum, min(maximum, delay))


def ensure_private_file(path):
    """Restrict a sensitive file to its owner on POSIX systems."""
    path = Path(path)
    if os.name == "posix" and path.exists():
        path.chmod(0o600)


def normalize_phone(value: str):
    """Return an international phone number as digits only, or None if invalid."""
    candidate = value.strip().strip('"\'')
    if not candidate or re.search(r"[^\d+\s().-]", candidate):
        return None
    if candidate.count("+") > 1 or ("+" in candidate and not candidate.startswith("+")):
        return None
    if not re.fullmatch(r"\+?\d+(?:[\s.-]?\d+)*|\(\d+\)(?:[\s.-]?\d+)+", candidate):
        return None
    digits = re.sub(r"\D", "", candidate)
    if not 7 <= len(digits) <= 15 or digits.startswith("0"):
        return None
    return digits


def parse_contacts(raw: str):
    """Normalize and deduplicate one phone per line (comma/semicolon also accepted)."""
    valid, invalid, seen = [], [], set()
    for item in re.split(r"[\n,;]+", raw):
        item = item.strip()
        if not item:
            continue
        phone = normalize_phone(item)
        if phone is None:
            invalid.append(item)
        elif phone not in seen:
            seen.add(phone)
            valid.append(phone)
    return valid, invalid


def write_csv_report(rows, directory=None):
    """Write a UTF-8 CSV delivery report and return its path."""
    report_dir = Path(directory) if directory else ARTIFACTS_DIR
    report_dir.mkdir(parents=True, exist_ok=True)
    stamp = datetime.now().strftime("%Y%m%d-%H%M%S")
    path = report_dir / f"send-report-{stamp}.csv"
    with path.open("w", newline="", encoding="utf-8-sig") as handle:
        writer = csv.DictWriter(handle, fieldnames=REPORT_FIELDS)
        writer.writeheader()
        writer.writerows(rows)
    return str(path)


class WhatsAppBulkSender:
    def __init__(self):
        self.running = False
        self.paused = False
        self.browser = None
        self.context = None
        self.page = None
        self.playwright = None
        self.last_error = ""

    async def _first_visible(self, selectors, timeout=30000):
        """Return the first visible locator from a list of selector fallbacks."""
        deadline = asyncio.get_running_loop().time() + timeout / 1000
        while asyncio.get_running_loop().time() < deadline:
            for selector in selectors:
                locator = self.page.locator(selector).last
                try:
                    if await locator.is_visible():
                        return locator
                except Exception:
                    pass
            await asyncio.sleep(0.5)
        return None

    async def _save_failure_screenshot(self, phone: str):
        ARTIFACTS_DIR.mkdir(parents=True, exist_ok=True)
        stamp = datetime.now().strftime("%Y%m%d-%H%M%S")
        path = ARTIFACTS_DIR / f"error-{phone}-{stamp}.png"
        try:
            await self.page.screenshot(path=str(path), full_page=True)
            self.log(f"   📸 錯誤截圖: {path}")
        except Exception as exc:
            self.log(f"   ⚠️ 無法儲存錯誤截圖: {exc}")

    async def send_message(self, phone: str, message: str, dry_run=False):
        """Open a chat and optionally send one message. Returns (success, reason)."""
        normalized_phone = normalize_phone(phone)
        if normalized_phone is None:
            return False, "invalid phone number"
        phone = normalized_phone
        try:
            chat_url = f"https://web.whatsapp.com/send?{urlencode({'phone': phone})}"
            await self.page.goto(chat_url)
            self.log(f"   開啟對話 {phone}...")

            msg_box = await self._first_visible([
                'footer div[contenteditable="true"][role="textbox"]',
                'div[contenteditable="true"][data-tab="10"]',
                'div[contenteditable="true"][aria-placeholder]',
                'footer div[contenteditable="true"]',
            ])
            if msg_box is None:
                self.log(f"   ❌ 對話框載入失敗 — 跳過 {phone}")
                await self._save_failure_screenshot(phone)
                return False, "message box not found"

            if dry_run:
                self.log(f"   🧪 試運行成功：已開啟 {phone}，沒有發送")
                return True, "dry run - not sent"

            await asyncio.sleep(random.uniform(0.5, 1.5))
            await msg_box.click()
            try:
                await msg_box.fill(message)
            except Exception:
                await self.page.keyboard.insert_text(message)
            await asyncio.sleep(random.uniform(0.5, 1.0))

            send_button = await self._first_visible([
                'button:has(span[data-icon="send"])',
                'button[aria-label="Send"]',
                'button[aria-label="Send message"]',
                'button[aria-label="傳送"]',
                'button[aria-label="發送"]',
                'button[data-tab="11"]',
                'div[role="button"]:has(span[data-icon="send"])',
                'div[role="button"][aria-label="Send"]',
            ], timeout=5000)
            if send_button is None:
                self.log(f"   ❌ 找不到發送按鈕 — 未發送至 {phone}")
                await self._save_failure_screenshot(phone)
                return False, "send button not found"
            await send_button.click()

            await asyncio.sleep(2.0)
            self.log(f"   ✅ 已發送至 {phone}")
            return True, ""

        except Exception as e:
            self.log(f"   ❌ 發送失敗 {phone}: {e}")
            await self._save_failure_screenshot(phone)
            return False, str(e)

    def log(self, msg: str):
        """Thread-safe log to GUI."""
        if hasattr(self, 'gui') and self.gui:
            self.gui.after(0, self.gui.append_log, msg)

    async def _wait_for_login(self, gui):
        """Wait for authenticated WhatsApp UI; never infer login from a missing QR."""
        qr_selectors = [
            'canvas[aria-label*="QR"]',
            'canvas[aria-label*="二維碼"]',
            'div[data-ref] canvas',
        ]
        authenticated_selectors = [
            'div#pane-side',
            '[data-testid="chat-list"]',
            'header span[data-icon="menu"]',
        ]
        if await self._first_visible(authenticated_selectors, timeout=5000):
            gui.after(0, gui.append_log, "   ✅ 已登入（Session 有效）")
            return
        if await self._first_visible(qr_selectors, timeout=5000):
            gui.after(0, gui.append_log, "🔴 請用手機掃描 QR Code 登入...")
        else:
            gui.after(0, gui.append_log, "⏳ 正在確認 WhatsApp 登入狀態...")
        if not await self._first_visible(authenticated_selectors, timeout=120000):
            raise RuntimeError("無法確認 WhatsApp 登入狀態")
        gui.after(0, gui.append_log, "   ✅ 已登入！")

    async def run(self, gui, job):
        """Run a snapshotted job and always export a report if setup fails."""
        try:
            await self._run_job(gui, job)
        except Exception as exc:
            rows = [{
                "phone": phone,
                "status": "failed",
                "reason": f"run setup failed: {exc}",
                "timestamp": datetime.now(timezone.utc).isoformat(),
            } for phone in job.contacts]
            report_path = write_csv_report(rows)
            gui.after(0, gui.append_log, f"📊 失敗報告: {report_path}")
            raise

    async def _run_job(self, gui, job):
        self.gui = gui
        contacts = job.contacts
        message = job.message
        delay_sec = job.delay_sec
        dry_run = job.dry_run

        if not contacts:
            gui.after(0, gui.append_log, "❌ 沒有收件人，請先載入名單")
            gui.after(0, gui.set_stop)
            return

        if not dry_run and not message.strip():
            gui.after(0, gui.append_log, "❌ 訊息內容為空")
            gui.after(0, gui.set_stop)
            return

        total = len(contacts)
        success_count = 0
        fail_count = 0
        report_rows = []

        gui.after(0, gui.append_log, f"\n{'='*50}")
        mode_text = "試運行（不會發送）" if dry_run else "正式發送"
        gui.after(0, gui.append_log, f"  {mode_text}: {total} 個收件人...")
        gui.after(0, gui.append_log, f"  每則間隔: {delay_sec}秒")
        gui.after(0, gui.append_log, f"{'='*50}\n")

        async with async_playwright() as pw:
            self.playwright = pw
            self.browser = await pw.chromium.launch(
                headless=False,
                args=["--disable-blink-features=AutomationControlled"],
            )
            try:
                context_options = dict(
                    viewport={"width": 1280, "height": 720},
                    locale="zh-HK",
                )
                if os.path.exists(SESSION_FILE):
                    context_options["storage_state"] = SESSION_FILE

                try:
                    self.context = await self.browser.new_context(**context_options)
                    if "storage_state" in context_options:
                        gui.after(0, gui.append_log, "📂 已還原完整 Session")
                except Exception as exc:
                    gui.after(0, gui.append_log, f"⚠️ Session 無效，重新登入: {exc}")
                    context_options.pop("storage_state", None)
                    self.context = await self.browser.new_context(**context_options)

                self.page = await self.context.new_page()

                gui.after(0, gui.append_log, "🌐 開啟 WhatsApp Web...")
                await self.page.goto(WHATSAPP_URL)
                await self.page.wait_for_timeout(5000)
                await self._wait_for_login(gui)

                # Save complete state and enforce owner-only permissions on POSIX.
                await self.context.storage_state(path=SESSION_FILE)
                ensure_private_file(SESSION_FILE)
                gui.after(0, gui.append_log, "   💾 完整 Session 已儲存")

                # Send loop
                for i, phone in enumerate(contacts, 1):
                    if not self.running:
                        gui.after(0, gui.append_log, "\n⚠️  已中斷發送")
                        break

                    # Pause check
                    while self.paused and self.running:
                        await asyncio.sleep(0.5)

                    if not self.running:
                        break

                    gui.after(0, gui.append_log, f"[{i}/{total}] 📱 {phone}")
                    gui.after(0, gui.update_progress, i, total)

                    ok, reason = await self.send_message(phone, message, dry_run=dry_run)
                    report_rows.append({
                        "phone": phone,
                        "status": "dry-run" if ok and dry_run else ("success" if ok else "failed"),
                        "reason": reason,
                        "timestamp": datetime.now(timezone.utc).isoformat(),
                    })
                    if ok:
                        success_count += 1
                    else:
                        fail_count += 1

                    # Delay (except last)
                    if i < total and self.running:
                        gui.after(0, gui.append_log, f"⏳ 等待 {delay_sec} 秒...")
                        for _ in range(delay_sec):
                            await asyncio.sleep(1)
                            if not self.running or self.paused:
                                break
                        # Consume remaining pause after resume
                        if self.paused and self.running:
                            gui.after(0, gui.append_log, "⏸️ 已暫停")
                        while self.paused and self.running:
                            await asyncio.sleep(0.5)

                gui.after(0, gui.append_log, f"\n{'='*50}")
                gui.after(0, gui.append_log, f"  ✅ 完成！成功: {success_count}  失敗: {fail_count}  總計: {total}")
                gui.after(0, gui.append_log, f"{'='*50}")
                report_path = write_csv_report(report_rows)
                gui.after(0, gui.append_log, f"📊 CSV 報告: {report_path}")
                await asyncio.sleep(3)
            finally:
                if self.browser:
                    try:
                        await self.browser.close()
                    except Exception as exc:
                        gui.after(0, gui.append_log, f"⚠️ 關閉瀏覽器失敗: {exc}")
                self.browser = None
                self.context = None
                self.page = None
                self.running = False
                gui.after(0, gui.set_stop)

    def stop(self):
        self.running = False

    def pause(self):
        self.paused = not self.paused


class App(tk.Tk):
    def __init__(self):
        super().__init__()
        self.title("WhatsApp 群發工具 v1.0")
        self.geometry("800x700")
        self.minsize(700, 600)

        self.sender = WhatsAppBulkSender()
        self.contacts = []
        self.invalid_contacts = []
        self.send_thread = None

        self._build_ui()

        # Check playwright
        if not HAS_PLAYWRIGHT:
            messagebox.showerror(
                "缺少依賴",
                "未安裝 Playwright！\n請執行:\n"
                "  pip install playwright\n"
                "  python3 -m playwright install chromium"
            )

        self.protocol("WM_DELETE_WINDOW", self.on_close)

    def _build_ui(self):
        bg = "#f4f6f8"
        panel_bg = "#ffffff"
        text_fg = "#17212b"
        muted_fg = "#5f6b76"
        border = "#c8d0d8"
        self.configure(bg=bg)

        style = ttk.Style(self)
        try:
            style.theme_use("clam")
        except tk.TclError:
            pass
        style.configure(".", background=bg, foreground=text_fg, fieldbackground=panel_bg)
        style.configure("TFrame", background=bg)
        style.configure("TLabel", background=bg, foreground=text_fg)
        style.configure("Muted.TLabel", background=bg, foreground=muted_fg)
        style.configure("Count.TLabel", background=bg, foreground=muted_fg)
        style.configure("TButton", padding=(10, 4), background="#edf2f7", foreground=text_fg)
        style.map("TButton", background=[("active", "#e2e8f0"), ("disabled", "#edf2f7")])
        style.configure("Green.TButton", foreground="white", background="#128c7e")
        style.map("Green.TButton", background=[("active", "#0f766d"), ("disabled", "#94a3b8")])
        style.configure("TCheckbutton", background=bg, foreground=text_fg)
        style.configure("TSpinbox", fieldbackground=panel_bg, foreground=text_fg)
        style.configure("Horizontal.TProgressbar", troughcolor="#dbe3ea", background="#128c7e")
        style.configure("TLabelframe", background=bg, foreground=text_fg)
        style.configure("TLabelframe.Label", background=bg, foreground=text_fg)

        # ── Top frame: controls ──
        top_frame = ttk.Frame(self, padding=10)
        top_frame.pack(fill=tk.X)

        # Recipients header row
        header_row = ttk.Frame(top_frame)
        header_row.pack(fill=tk.X)
        ttk.Label(header_row, text="📋 收件人:", font=("Arial", 10, "bold")).pack(side=tk.LEFT)
        self.recipients_count = ttk.Label(header_row, text="0 人", style="Count.TLabel", font=("Arial", 9))
        self.recipients_count.pack(side=tk.LEFT, padx=10)
        ttk.Button(header_row, text="📂 載入名單...", command=self.load_contacts).pack(side=tk.RIGHT, padx=2)
        ttk.Button(header_row, text="✅ 套用", command=self.apply_contacts).pack(side=tk.RIGHT, padx=2)

        # Manual phone number entry (multi-line text box)
        contacts_box = tk.Frame(top_frame, bg=panel_bg, highlightbackground=border, highlightthickness=1, bd=0)
        contacts_box.pack(fill=tk.X, pady=3)
        self.contacts_text = tk.Text(
            contacts_box, height=4, wrap=tk.WORD, font=("Menlo", 11),
            bg=panel_bg, fg=text_fg, insertbackground=text_fg,
            relief=tk.FLAT, bd=6, highlightthickness=0,
        )
        contacts_scroll = tk.Scrollbar(contacts_box, orient=tk.VERTICAL, command=self.contacts_text.yview)
        self.contacts_text.configure(yscrollcommand=contacts_scroll.set)
        self.contacts_text.pack(side=tk.LEFT, fill=tk.BOTH, expand=True)
        contacts_scroll.pack(side=tk.RIGHT, fill=tk.Y)
        ttk.Label(top_frame, text="每行一個號碼（含區號 +852...），或按「載入名單」從檔案匯入",
                  style="Muted.TLabel", font=("Arial", 8)).pack(anchor=tk.W)

        # Preview (show first few parsed numbers)
        self.recipients_preview = ttk.Label(top_frame, text="", style="Muted.TLabel", font=("Arial", 8))
        self.recipients_preview.pack(anchor=tk.W, pady=2)

        # Delay
        delay_row = ttk.Frame(top_frame)
        delay_row.pack(fill=tk.X, pady=3)
        ttk.Label(delay_row, text="⏱ 間隔(秒):", font=("Arial", 10, "bold")).pack(side=tk.LEFT)
        self.delay_var = tk.IntVar(value=20)
        delay_spin = ttk.Spinbox(delay_row, from_=5, to=120, textvariable=self.delay_var, width=5)
        delay_spin.pack(side=tk.LEFT, padx=5)
        self.dry_run_var = tk.BooleanVar(value=True)
        ttk.Checkbutton(
            delay_row,
            text="🧪 試運行（只開啟聊天，不發送）",
            variable=self.dry_run_var,
        ).pack(side=tk.LEFT, padx=15)

        # ── Message input ──
        msg_frame = ttk.LabelFrame(self, text="📝 訊息內容", padding=5)
        msg_frame.pack(fill=tk.BOTH, expand=True, padx=10, pady=5)

        msg_box = tk.Frame(msg_frame, bg=panel_bg, highlightbackground=border, highlightthickness=1, bd=0)
        msg_box.pack(fill=tk.BOTH, expand=True)
        self.message_text = tk.Text(
            msg_box, height=6, wrap=tk.WORD, font=("Arial", 11),
            bg=panel_bg, fg=text_fg, insertbackground=text_fg,
            relief=tk.FLAT, bd=6, highlightthickness=0,
        )
        msg_scroll = tk.Scrollbar(msg_box, orient=tk.VERTICAL, command=self.message_text.yview)
        self.message_text.configure(yscrollcommand=msg_scroll.set)
        self.message_text.pack(side=tk.LEFT, fill=tk.BOTH, expand=True)
        msg_scroll.pack(side=tk.RIGHT, fill=tk.Y)

        # ── Control buttons ──
        btn_frame = ttk.Frame(self, padding=5)
        btn_frame.pack(fill=tk.X, padx=10)

        self.start_btn = ttk.Button(btn_frame, text="▶ 開始發送", command=self.start_send, style="Green.TButton")
        self.start_btn.pack(side=tk.LEFT, padx=5)

        self.pause_btn = ttk.Button(btn_frame, text="⏸ 暫停", command=self.toggle_pause, state=tk.DISABLED)
        self.pause_btn.pack(side=tk.LEFT, padx=5)

        self.stop_btn = ttk.Button(btn_frame, text="⏹ 停止", command=self.stop_send, state=tk.DISABLED)
        self.stop_btn.pack(side=tk.LEFT, padx=5)

        # Progress
        self.progress_var = tk.DoubleVar(value=0)
        self.progress_bar = ttk.Progressbar(btn_frame, variable=self.progress_var, maximum=100, length=200)
        self.progress_bar.pack(side=tk.RIGHT, padx=10)
        self.progress_label = ttk.Label(btn_frame, text="0/0", font=("Arial", 9))
        self.progress_label.pack(side=tk.RIGHT)

        # ── Log ──
        log_frame = ttk.LabelFrame(self, text="📋 執行記錄", padding=5)
        log_frame.pack(fill=tk.BOTH, expand=True, padx=10, pady=5)

        log_box = tk.Frame(log_frame, bg="#142028", highlightbackground=border, highlightthickness=1, bd=0)
        log_box.pack(fill=tk.BOTH, expand=True)
        self.log_area = tk.Text(
            log_box, height=12, font=("Menlo", 10),
            state=tk.DISABLED, bg="#142028", fg="#e6edf3",
            insertbackground="white", relief=tk.FLAT, bd=6, highlightthickness=0,
        )
        log_scroll = tk.Scrollbar(log_box, orient=tk.VERTICAL, command=self.log_area.yview)
        self.log_area.configure(yscrollcommand=log_scroll.set)
        self.log_area.pack(side=tk.LEFT, fill=tk.BOTH, expand=True)
        log_scroll.pack(side=tk.RIGHT, fill=tk.Y)

        # ── Status bar ──
        self.status_var = tk.StringVar(value="就緒 ✅")
        status_bar = ttk.Label(self, textvariable=self.status_var, relief=tk.SUNKEN, anchor=tk.W, padding=5)
        status_bar.pack(fill=tk.X, side=tk.BOTTOM)

        # Tag colors for log
        self.log_area.tag_configure("green", foreground="#25D366")
        self.log_area.tag_configure("red", foreground="#FF4444")
        self.log_area.tag_configure("yellow", foreground="#FFD700")
        self.log_area.tag_configure("cyan", foreground="#00CED1")

    def append_log(self, msg: str):
        """Add line to log area."""
        self.log_area.configure(state=tk.NORMAL)
        tag = None
        if msg.startswith("✅") or msg.startswith("📂") or msg.startswith("💾"):
            tag = "green"
        elif msg.startswith("❌") or msg.startswith("🔴"):
            tag = "red"
        elif msg.startswith("⚠️") or msg.startswith("⏳"):
            tag = "yellow"
        elif msg.startswith("🌐") or msg.startswith("📱") or msg.startswith("⏸"):
            tag = "cyan"

        if tag:
            self.log_area.insert(tk.END, msg + "\n", tag)
        else:
            self.log_area.insert(tk.END, msg + "\n")
        self.log_area.see(tk.END)
        self.log_area.configure(state=tk.DISABLED)

    def update_progress(self, current: int, total: int):
        pct = (current / total) * 100
        self.progress_var.set(pct)
        self.progress_label.configure(text=f"{current}/{total}")

    def load_contacts(self):
        """Load phone numbers from a file into the text box."""
        path = filedialog.askopenfilename(
            title="選擇收件人清單",
            filetypes=[("Text files", "*.txt"), ("All files", "*.*")]
        )
        if not path:
            return

        try:
            with open(path, "r") as f:
                content = f.read()
            # Clear and fill the text box
            self.contacts_text.delete("1.0", tk.END)
            self.contacts_text.insert("1.0", content)
            self.append_log(f"📂 已載入檔案: {path}")
            # Auto-apply
            self.apply_contacts()
        except Exception as e:
            messagebox.showerror("載入失敗", f"無法讀取檔案:\n{e}")

    def apply_contacts(self):
        """Parse the text box content into self.contacts."""
        raw = self.contacts_text.get("1.0", tk.END).strip()
        if not raw:
            self.contacts = []
            self.invalid_contacts = []
            self.recipients_count.configure(text="0 人", foreground="gray")
            self.recipients_preview.configure(text="")
            self.append_log("⚠️ 收件人為空")
            return

        self.contacts, self.invalid_contacts = parse_contacts(raw)
        valid = self.contacts
        count = len(valid)
        self.recipients_count.configure(text=f"{count} 人", foreground="#25D366")

        # Preview
        if count > 5:
            preview = ", ".join(valid[:5]) + f" ...等 {count} 人"
        else:
            preview = ", ".join(valid)
        self.recipients_preview.configure(text=preview, foreground="gray")

        self.append_log(f"📋 已套用 {count} 個收件人")
        if self.invalid_contacts:
            invalid_preview = ", ".join(self.invalid_contacts[:5])
            self.append_log(f"⚠️ 已忽略 {len(self.invalid_contacts)} 個無效號碼: {invalid_preview}")
        self.status_var.set(f"已準備：{count} 個收件人")

    def get_contacts(self) -> list:
        return self.contacts

    def get_message(self) -> str:
        return self.message_text.get("1.0", tk.END).strip()

    def get_delay(self) -> int:
        delay = parse_delay(self.delay_var.get())
        self.delay_var.set(delay)
        return delay

    def get_dry_run(self) -> bool:
        return self.dry_run_var.get()

    def set_stop(self):
        self.start_btn.configure(state=tk.NORMAL, text="▶ 開始發送")
        self.pause_btn.configure(state=tk.DISABLED, text="⏸ 暫停")
        self.stop_btn.configure(state=tk.DISABLED)
        self.status_var.set("已停止 ⏹")
        self.progress_var.set(0)
        self.progress_label.configure(text="0/0")

    def start_send(self):
        self.apply_contacts()
        job = SendJob.from_values(
            self.contacts,
            self.get_message(),
            self.get_delay(),
            self.get_dry_run(),
        )
        if not job.contacts:
            messagebox.showwarning("沒有有效收件人", "請輸入至少一個有效的國際電話號碼")
            return

        if not job.dry_run and not job.message.strip():
            messagebox.showwarning("訊息為空", "請輸入要發送的訊息內容")
            return

        if not job.dry_run:
            confirmed = messagebox.askyesno(
                "確認真實收件人",
                f"即將向 {len(job.contacts)} 個真實收件人發送訊息。\n\n"
                "你是否確認所有收件人均已同意接收此訊息？",
                icon="warning",
            )
            if not confirmed:
                self.append_log("⚠️ 使用者取消正式發送")
                return

        self.sender.running = True
        self.sender.paused = False

        self.start_btn.configure(state=tk.DISABLED, text="▶ 發送中...")
        self.pause_btn.configure(state=tk.NORMAL, text="⏸ 暫停")
        self.stop_btn.configure(state=tk.NORMAL)

        self.status_var.set(f"發送中... 共 {len(job.contacts)} 人")

        # Run the immutable job snapshot in a separate thread/event loop.
        def _run():
            loop = asyncio.new_event_loop()
            asyncio.set_event_loop(loop)
            try:
                loop.run_until_complete(self.sender.run(self, job))
            except Exception as e:
                self.after(0, self.append_log, f"❌ 發生錯誤: {e}")
                self.after(0, self.set_stop)
            finally:
                loop.close()

        self.send_thread = threading.Thread(target=_run, daemon=True)
        self.send_thread.start()

    def toggle_pause(self):
        if self.sender.paused:
            self.sender.paused = False
            self.pause_btn.configure(text="⏸ 暫停")
            self.append_log("▶️ 繼續發送")
            self.status_var.set("繼續發送...")
        else:
            self.sender.paused = True
            self.pause_btn.configure(text="▶ 繼續")
            self.append_log("⏸️ 已暫停")
            self.status_var.set("已暫停 ⏸️")

    def stop_send(self):
        self.sender.stop()
        self.append_log("⏹️ 正在停止...")
        self.status_var.set("正在停止...")

    def on_close(self):
        if self.sender.running:
            if messagebox.askyesno("確認", "發送進行中，確定要關閉嗎？"):
                self.sender.stop()
                self.destroy()
        else:
            self.destroy()


if __name__ == "__main__":
    app = App()
    app.mainloop()
