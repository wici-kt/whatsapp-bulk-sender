#!/usr/bin/env python3
"""Reusable WhatsApp Web automation and validation helpers.

The automation launches a visible Playwright Chromium window. User interfaces
(web, CLI, or otherwise) provide a thread-safe state object with log/progress
methods; this module has no desktop GUI toolkit dependency.
"""

import asyncio
import csv
import os
import random
import re
from dataclasses import dataclass
from datetime import datetime, timezone
from pathlib import Path
from urllib.parse import urlencode

try:
    from playwright.async_api import async_playwright
except ImportError:
    async_playwright = None

BASE_DIR = Path(__file__).resolve().parent
WHATSAPP_URL = "https://web.whatsapp.com"
SESSION_FILE = BASE_DIR / "whatsapp_session.json"
ARTIFACTS_DIR = BASE_DIR / "artifacts"
REPORT_FIELDS = ["phone", "status", "reason", "timestamp"]


@dataclass(frozen=True)
class SendJob:
    contacts: tuple[str, ...]
    message: str
    delay_sec: int
    dry_run: bool

    @classmethod
    def from_values(cls, contacts, message, delay_sec, dry_run):
        return cls(tuple(contacts), str(message), parse_delay(delay_sec), bool(dry_run))


def parse_delay(value) -> int:
    """Parse and clamp delay to 5-120 seconds, defaulting invalid input to 20."""
    try:
        delay = int(value)
    except (TypeError, ValueError):
        delay = 20
    return max(5, min(120, delay))


def ensure_private_file(path):
    """Restrict a sensitive file to its owner on POSIX systems."""
    path = Path(path)
    if os.name == "posix" and path.exists():
        path.chmod(0o600)


def normalize_phone(value: str):
    """Return an international phone number as digits only, or None if invalid."""
    candidate = str(value).strip().strip('"\'')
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
    """Normalize and deduplicate newline/comma/semicolon-separated contacts."""
    valid, invalid, seen = [], [], set()
    for item in re.split(r"[\n,;]+", raw or ""):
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


def ensure_private_directory(path):
    """Create an owner-only artifact directory on POSIX systems."""
    path = Path(path)
    path.mkdir(parents=True, exist_ok=True)
    if os.name == "posix":
        path.chmod(0o700)
    return path


def write_csv_report(rows, directory=None):
    """Write a private UTF-8 CSV delivery report and return its absolute path."""
    report_dir = ensure_private_directory(directory or ARTIFACTS_DIR)
    stamp = datetime.now().strftime("%Y%m%d-%H%M%S-%f")
    path = report_dir / f"send-report-{stamp}.csv"
    with path.open("w", newline="", encoding="utf-8-sig") as handle:
        writer = csv.DictWriter(handle, fieldnames=REPORT_FIELDS)
        writer.writeheader()
        writer.writerows(rows)
    ensure_private_file(path)
    return str(path.resolve())


def _report_row(phone, status, reason=""):
    return {
        "phone": phone,
        "status": status,
        "reason": reason,
        "timestamp": datetime.now(timezone.utc).isoformat(),
    }


class WhatsAppBulkSender:
    """Playwright sender controlled by a UI-neutral state object."""

    def __init__(self):
        self.running = False
        self.paused = False
        self.browser = None
        self.context = None
        self.page = None
        self.state = None

    def log(self, message: str):
        if self.state:
            self.state.log(message)

    def pause(self):
        if self.running:
            self.paused = True
            self.log("Paused")

    def resume(self):
        if self.running:
            self.paused = False
            self.log("Resumed")

    def stop(self):
        self.running = False
        self.paused = False
        self.log("Stop requested")

    async def _wait_if_paused(self):
        while self.paused and self.running:
            await asyncio.sleep(0.25)

    async def _interruptible_delay(self, seconds: int):
        remaining = float(seconds)
        while remaining > 0 and self.running:
            await self._wait_if_paused()
            if not self.running:
                break
            step = min(0.25, remaining)
            await asyncio.sleep(step)
            remaining -= step

    async def _first_visible(self, selectors, timeout=30000):
        deadline = asyncio.get_running_loop().time() + timeout / 1000
        while self.running and asyncio.get_running_loop().time() < deadline:
            for selector in selectors:
                try:
                    locator = self.page.locator(selector).last
                    if await locator.is_visible():
                        return locator
                except Exception:
                    pass
            await asyncio.sleep(0.5)
        return None

    async def _save_failure_screenshot(self, phone: str):
        ensure_private_directory(ARTIFACTS_DIR)
        stamp = datetime.now().strftime("%Y%m%d-%H%M%S-%f")
        path = ARTIFACTS_DIR / f"error-{phone}-{stamp}.png"
        try:
            await self.page.screenshot(path=str(path), full_page=True)
            ensure_private_file(path)
            self.log(f"Failure screenshot: {path.resolve()}")
        except Exception as exc:
            self.log(f"Could not save failure screenshot: {exc}")

    async def _wait_for_login(self):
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
            self.log("WhatsApp session is authenticated")
            return
        if await self._first_visible(qr_selectors, timeout=5000):
            self.log("Scan the QR code in the Chromium window")
        else:
            self.log("Waiting for WhatsApp login state")
        if not await self._first_visible(authenticated_selectors, timeout=120000):
            raise RuntimeError("could not confirm WhatsApp login")
        self.log("WhatsApp login confirmed")

    async def send_message(self, phone: str, message: str, dry_run=False):
        phone = normalize_phone(phone)
        if phone is None:
            return False, "invalid phone number"
        try:
            url = f"https://web.whatsapp.com/send?{urlencode({'phone': phone})}"
            await self.page.goto(url)
            self.log(f"Opened chat for {phone}")
            message_box = await self._first_visible([
                'footer div[contenteditable="true"][role="textbox"]',
                'div[contenteditable="true"][data-tab="10"]',
                'div[contenteditable="true"][aria-placeholder]',
                'footer div[contenteditable="true"]',
            ])
            if message_box is None:
                await self._save_failure_screenshot(phone)
                return False, "message box not found"
            await self._wait_if_paused()
            if not self.running:
                return False, "stopped by user"
            if dry_run:
                self.log(f"Dry run passed for {phone}; nothing sent")
                return True, "dry run - not sent"

            await asyncio.sleep(random.uniform(0.5, 1.5))
            await self._wait_if_paused()
            if not self.running:
                return False, "stopped by user"
            await message_box.fill(message)
            await asyncio.sleep(random.uniform(0.5, 1.0))
            await self._wait_if_paused()
            if not self.running:
                return False, "stopped by user"
            send_button = await self._first_visible([
                'button[aria-label="Send"]',
                'button[aria-label="傳送"]',
                'button[data-tab="11"]',
                'span[data-icon="send"]',
            ], timeout=5000)
            if send_button is None:
                await self._save_failure_screenshot(phone)
                return False, "send button not found"
            await self._wait_if_paused()
            if not self.running:
                return False, "stopped by user"
            await send_button.click()
            await asyncio.sleep(2)
            self.log(f"Sent to {phone}")
            return True, ""
        except Exception as exc:
            self.log(f"Failed for {phone}: {exc}")
            await self._save_failure_screenshot(phone)
            return False, str(exc)

    async def run(self, job: SendJob, state):
        """Run one job, update state, and always produce a CSV report."""
        self.state = state
        state.set_total(len(job.contacts))
        report_rows = []
        processed = set()
        fatal_error = ""

        try:
            if async_playwright is None:
                raise RuntimeError("Playwright is not installed")
            mode = "dry run" if job.dry_run else "live send"
            self.log(f"Starting {mode} for {len(job.contacts)} contact(s)")
            async with async_playwright() as playwright:
                self.browser = await playwright.chromium.launch(
                    headless=False,
                    args=["--disable-blink-features=AutomationControlled"],
                )
                options = {
                    "viewport": {"width": 1280, "height": 760},
                    "locale": "zh-HK",
                }
                if SESSION_FILE.exists():
                    options["storage_state"] = str(SESSION_FILE)
                try:
                    self.context = await self.browser.new_context(**options)
                    if "storage_state" in options:
                        self.log("Restored saved WhatsApp session")
                except Exception as exc:
                    self.log(f"Saved session was invalid; logging in again: {exc}")
                    options.pop("storage_state", None)
                    self.context = await self.browser.new_context(**options)

                self.page = await self.context.new_page()
                await self.page.goto(WHATSAPP_URL)
                await self.page.wait_for_timeout(3000)
                await self._wait_for_login()
                await self.context.storage_state(path=str(SESSION_FILE))
                ensure_private_file(SESSION_FILE)
                self.log("Saved private WhatsApp session state")

                for index, phone in enumerate(job.contacts, 1):
                    await self._wait_if_paused()
                    if not self.running:
                        break
                    state.update_progress(index - 1, len(job.contacts), phone)
                    ok, reason = await self.send_message(phone, job.message, job.dry_run)
                    status = "dry-run" if ok and job.dry_run else ("success" if ok else "failed")
                    report_rows.append(_report_row(phone, status, reason))
                    processed.add(phone)
                    state.update_progress(index, len(job.contacts), phone)
                    if index < len(job.contacts) and self.running:
                        self.log(f"Waiting {job.delay_sec} seconds")
                        await self._interruptible_delay(job.delay_sec)
        except Exception as exc:
            fatal_error = str(exc)
            self.log(f"Run failed: {exc}")
        finally:
            if self.browser:
                try:
                    await self.browser.close()
                except Exception:
                    pass
            for phone in job.contacts:
                if phone not in processed:
                    reason = fatal_error or ("stopped by user" if not self.running else "not processed")
                    report_rows.append(_report_row(phone, "failed", reason))
            report_path = ""
            try:
                report_path = write_csv_report(report_rows)
                self.log(f"CSV report ready: {report_path}")
            except Exception as exc:
                report_error = f"could not write CSV report: {exc}"
                fatal_error = f"{fatal_error}; {report_error}" if fatal_error else report_error
                self.log(report_error)
            finally:
                self.running = False
                self.paused = False
                state.finish(report_path=report_path, error=fatal_error)
