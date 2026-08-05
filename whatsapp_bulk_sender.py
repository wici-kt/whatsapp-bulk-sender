#!/usr/bin/env python3
"""
WhatsApp Bulk Message Sender (GUI version)
===========================================
Sends individual messages via WhatsApp Web using Playwright + tkinter GUI.

⚠️  RISK: Automation of WhatsApp Web violates their ToS.
     Your account MAY be banned. Use at your own risk.
"""

import asyncio
import json
import os
import random
import re
import subprocess
import sys
import threading
import time
from pathlib import Path

import tkinter as tk
from tkinter import filedialog, messagebox, scrolledtext, ttk

# Try to import playwright — show error if missing
try:
    from playwright.async_api import async_playwright
except ImportError:
    HAS_PLAYWRIGHT = False
else:
    HAS_PLAYWRIGHT = True


WHATSAPP_URL = "https://web.whatsapp.com"
SESSION_FILE = os.path.join(os.path.dirname(os.path.abspath(__file__)), "whatsapp_session.json")


class WhatsAppBulkSender:
    def __init__(self):
        self.running = False
        self.paused = False
        self.browser = None
        self.context = None
        self.page = None
        self.playwright = None

    async def send_message(self, phone: str, message: str) -> bool:
        """Open individual chat and send one message."""
        try:
            chat_url = f"https://web.whatsapp.com/send?phone={phone}"
            await self.page.goto(chat_url)
            self.log(f"   開啟對話 {phone}...")

            # Wait for message input box
            try:
                await self.page.wait_for_selector('div[contenteditable="true"][data-tab="10"]', timeout=30000)
            except Exception:
                try:
                    await self.page.wait_for_selector('div[contenteditable="true"]', timeout=10000)
                except Exception:
                    self.log(f"   ❌ 對話框載入失敗 — 跳過 {phone}")
                    return False

            await asyncio.sleep(random.uniform(0.5, 1.5))

            msg_box = self.page.locator('div[contenteditable="true"][data-tab="10"]')
            await msg_box.fill(message)

            await asyncio.sleep(random.uniform(0.5, 1.0))

            send_button = self.page.locator('button[data-tab="11"]')
            if await send_button.is_visible():
                await send_button.click()
            else:
                await self.page.keyboard.press("Enter")

            await asyncio.sleep(2.0)
            self.log(f"   ✅ 已發送至 {phone}")
            return True

        except Exception as e:
            self.log(f"   ❌ 發送失敗 {phone}: {e}")
            return False

    def log(self, msg: str):
        """Thread-safe log to GUI."""
        if hasattr(self, 'gui') and self.gui:
            self.gui.after(0, self.gui.append_log, msg)

    async def run(self, gui):
        self.gui = gui
        contacts = gui.get_contacts()
        message = gui.get_message()
        delay_sec = gui.get_delay()

        if not contacts:
            gui.after(0, gui.append_log, "❌ 沒有收件人，請先載入名單")
            gui.after(0, gui.set_stop)
            return

        if not message.strip():
            gui.after(0, gui.append_log, "❌ 訊息內容為空")
            gui.after(0, gui.set_stop)
            return

        total = len(contacts)
        success_count = 0
        fail_count = 0

        gui.after(0, gui.append_log, f"\n{'='*50}")
        gui.after(0, gui.append_log, f"  開始發送 {total} 則訊息...")
        gui.after(0, gui.append_log, f"  每則間隔: {delay_sec}秒")
        gui.after(0, gui.append_log, f"{'='*50}\n")

        async with async_playwright() as pw:
            self.playwright = pw
            self.browser = await pw.chromium.launch(
                headless=False,
                args=["--disable-blink-features=AutomationControlled"],
            )

            self.context = await self.browser.new_context(
                user_agent=(
                    "Mozilla/5.0 (Windows NT 10.0; Win64; x64) "
                    "AppleWebKit/537.36 (KHTML, like Gecko) "
                    "Chrome/125.0.0.0 Safari/537.36"
                ),
                viewport={"width": 1280, "height": 720},
                locale="zh-HK",
            )

            self.page = await self.context.new_page()

            # Restore session
            if os.path.exists(SESSION_FILE):
                with open(SESSION_FILE, "r") as f:
                    storage_state = json.load(f)
                await self.context.add_cookies(storage_state.get("cookies", []))
                gui.after(0, gui.append_log, "📂 已還原已儲存 Session")

            gui.after(0, gui.append_log, "🌐 開啟 WhatsApp Web...")
            await self.page.goto(WHATSAPP_URL)
            await self.page.wait_for_timeout(5000)

            # Check login
            qr_selector = 'canvas[aria-label="Scan this QR code to link a device!"]'
            try:
                qr_visible = await self.page.locator(qr_selector).is_visible()
            except Exception:
                qr_visible = False

            if qr_visible:
                gui.after(0, gui.append_log, "🔴 請用手機掃描 QR Code 登入...")
                try:
                    await self.page.wait_for_url("**/send/**", timeout=120000)
                    gui.after(0, gui.append_log, "   ✅ 已登入！")
                except Exception:
                    await self.page.wait_for_selector('div[contenteditable="true"]', timeout=120000)
                    gui.after(0, gui.append_log, "   ✅ 已登入！")
            else:
                gui.after(0, gui.append_log, "   ✅ 已登入（Session 有效）")

            # Save session
            storage = await self.context.storage_state()
            with open(SESSION_FILE, "w") as f:
                json.dump({"cookies": storage.get("cookies", [])}, f, indent=2)
            gui.after(0, gui.append_log, f"   💾 Session 已儲存")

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

                ok = await self.send_message(phone, message)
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

            await asyncio.sleep(3)
            await self.browser.close()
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
        self._applied = False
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
        # Style
        style = ttk.Style()
        style.configure("Green.TButton", foreground="white", background="#25D366")

        # ── Top frame: controls ──
        top_frame = ttk.Frame(self, padding=10)
        top_frame.pack(fill=tk.X)

        # Recipients header row
        header_row = ttk.Frame(top_frame)
        header_row.pack(fill=tk.X)
        ttk.Label(header_row, text="📋 收件人:", font=("Arial", 10, "bold")).pack(side=tk.LEFT)
        self.recipients_count = ttk.Label(header_row, text="0 人", foreground="gray", font=("Arial", 9))
        self.recipients_count.pack(side=tk.LEFT, padx=10)
        ttk.Button(header_row, text="📂 載入名單...", command=self.load_contacts).pack(side=tk.RIGHT, padx=2)
        ttk.Button(header_row, text="✅ 套用", command=self.apply_contacts).pack(side=tk.RIGHT, padx=2)

        # Manual phone number entry (multi-line text box)
        self.contacts_text = tk.Text(top_frame, height=4, wrap=tk.WORD, font=("Consolas", 10), fg="#333")
        self.contacts_text.insert("1.0", "+85291234567\n+85298765432")
        contacts_scroll = ttk.Scrollbar(top_frame, orient=tk.VERTICAL, command=self.contacts_text.yview)
        self.contacts_text.configure(yscrollcommand=contacts_scroll.set)
        self.contacts_text.pack(fill=tk.X, pady=3)
        contacts_scroll.pack(side=tk.RIGHT, fill=tk.Y, before=self.contacts_text)
        ttk.Label(top_frame, text="每行一個號碼（含區號 +852...），或按「載入名單」從檔案匯入",
                  foreground="gray", font=("Arial", 8)).pack(anchor=tk.W)

        # Preview (show first few parsed numbers)
        self.recipients_preview = ttk.Label(top_frame, text="", foreground="gray", font=("Arial", 8))
        self.recipients_preview.pack(anchor=tk.W, pady=2)

        # Delay
        delay_row = ttk.Frame(top_frame)
        delay_row.pack(fill=tk.X, pady=3)
        ttk.Label(delay_row, text="⏱ 間隔(秒):", font=("Arial", 10, "bold")).pack(side=tk.LEFT)
        self.delay_var = tk.IntVar(value=20)
        delay_spin = ttk.Spinbox(delay_row, from_=5, to=120, textvariable=self.delay_var, width=5)
        delay_spin.pack(side=tk.LEFT, padx=5)

        # ── Message input ──
        msg_frame = ttk.LabelFrame(self, text="📝 訊息內容", padding=5)
        msg_frame.pack(fill=tk.BOTH, expand=True, padx=10, pady=5)

        self.message_text = tk.Text(msg_frame, height=6, wrap=tk.WORD, font=("Arial", 10))
        self.message_text.insert("1.0", "Hello, this is a test message sent via WhatsApp bulk sender.")
        msg_scroll = ttk.Scrollbar(msg_frame, orient=tk.VERTICAL, command=self.message_text.yview)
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

        self.log_area = scrolledtext.ScrolledText(
            log_frame, height=12, font=("Consolas", 9),
            state=tk.DISABLED, bg="#1a1a2e", fg="#e0e0e0",
            insertbackground="white"
        )
        self.log_area.pack(fill=tk.BOTH, expand=True)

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
            self.recipients_count.configure(text="0 人", foreground="gray")
            self.recipients_preview.configure(text="")
            self.append_log("⚠️ 收件人為空")
            return

        # Parse: split by newline/comma/semicolon, strip whitespace
        valid = []
        for line in raw.split("\n"):
            nums = re.split(r'[,\s;]+', line.strip())
            for n in nums:
                n = n.strip().strip('"\'')
                if n:
                    valid.append(n)

        self.contacts = valid
        count = len(valid)
        self.recipients_count.configure(text=f"{count} 人", foreground="#25D366")

        # Preview
        if count > 5:
            preview = ", ".join(valid[:5]) + f" ...等 {count} 人"
        else:
            preview = ", ".join(valid)
        self.recipients_preview.configure(text=preview, foreground="gray")

        self.append_log(f"📋 已套用 {count} 個收件人")
        self.status_var.set(f"已準備：{count} 個收件人")

    def get_contacts(self) -> list:
        # Auto-apply if never applied
        if not hasattr(self, '_applied') or not self._applied:
            self.apply_contacts()
            self._applied = True
        return self.contacts

    def get_message(self) -> str:
        return self.message_text.get("1.0", tk.END).strip()

    def get_delay(self) -> int:
        return self.delay_var.get()

    def set_stop(self):
        self.start_btn.configure(state=tk.NORMAL, text="▶ 開始發送")
        self.pause_btn.configure(state=tk.DISABLED, text="⏸ 暫停")
        self.stop_btn.configure(state=tk.DISABLED)
        self.status_var.set("已停止 ⏹")
        self.progress_var.set(0)
        self.progress_label.configure(text="0/0")

    def start_send(self):
        if not self.contacts:
            messagebox.showwarning("沒有收件人", "請先載入收件人名單")
            return

        if not self.get_message().strip():
            messagebox.showwarning("訊息為空", "請輸入要發送的訊息內容")
            return

        self.sender.running = True
        self.sender.paused = False

        self.start_btn.configure(state=tk.DISABLED, text="▶ 發送中...")
        self.pause_btn.configure(state=tk.NORMAL, text="⏸ 暫停")
        self.stop_btn.configure(state=tk.NORMAL)

        self.status_var.set(f"發送中... 共 {len(self.contacts)} 人")

        # Run in a separate thread with its own event loop
        def _run():
            loop = asyncio.new_event_loop()
            asyncio.set_event_loop(loop)
            try:
                loop.run_until_complete(self.sender.run(self))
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
