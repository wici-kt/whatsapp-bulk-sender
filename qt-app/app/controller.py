from __future__ import annotations

import asyncio
from pathlib import Path
from typing import Callable, Optional

from whatsapp_bulk_sender import (
    SendJob,
    WhatsAppBulkSender,
    parse_contacts,
    parse_delay,
)

from .state import JobState

MAX_CONTACTS = 500
MAX_ATTACHMENTS = 10


class SendController:
    def __init__(
        self,
        runner_factory=WhatsAppBulkSender,
        on_log: Optional[Callable[[str], None]] = None,
        on_progress: Optional[Callable[[int, int, str], None]] = None,
        on_finish: Optional[Callable[[dict], None]] = None,
    ):
        self.runner_factory = runner_factory
        self.state = JobState(
            on_log=on_log,
            on_progress=on_progress,
            on_finish=on_finish,
        )
        self.runner = None
        self.job = None

    def start(
        self,
        contacts: list[str] | str,
        message: str,
        delay: int,
        dry_run: bool,
        consent_confirmed: bool,
        attachments: list[str] | None = None,
    ):
        if self.state.snapshot()["running"]:
            raise RuntimeError("a sending job is already active")

        if isinstance(contacts, str):
            contacts_text = contacts
        else:
            contacts_text = "\n".join(str(item) for item in contacts)

        valid, invalid = parse_contacts(contacts_text)
        if len(valid) > MAX_CONTACTS:
            raise ValueError(f"a maximum of {MAX_CONTACTS} recipients is allowed")
        if not valid:
            raise ValueError("at least one valid international phone number is required")

        attachment_paths = self._normalise_attachments(attachments)
        if not dry_run and not message.strip() and not attachment_paths:
            raise ValueError("message is required for a live send when no attachment is provided")

        delay_sec = parse_delay(delay)
        job = SendJob.from_values(valid, message, delay_sec, dry_run, attachment_paths)
        self.state.reset()
        self.state.set_total(len(valid))
        if invalid:
            self.state.log(
                f"Ignored {len(invalid)} invalid contact(s): {', '.join(invalid[:10])}"
            )
        if attachment_paths:
            self.state.log(f"Ready to attach {len(attachment_paths)} file(s)")

        self.runner = self.runner_factory()
        self.runner.running = True
        self.runner.paused = False
        self.job = job
        return self.status()

    async def run(self):
        if self.runner is None or self.job is None:
            raise RuntimeError("no active job")
        await self.runner.run(self.job, self.state)

    def pause(self):
        if not self.state.snapshot()["running"] or not self.runner:
            raise RuntimeError("no active job")
        self.runner.pause()
        self.state.set_paused(True)
        return self.status()

    def resume(self):
        if not self.state.snapshot()["running"] or not self.runner:
            raise RuntimeError("no active job")
        self.runner.resume()
        self.state.set_paused(False)
        return self.status()

    def stop(self):
        if not self.state.snapshot()["running"] or not self.runner:
            raise RuntimeError("no active job")
        self.state.set_stopping()
        self.runner.stop()
        return self.status()

    def status(self):
        return self.state.snapshot()

    def report_file(self):
        with self.state.lock:
            return self.state.report_path

    @staticmethod
    def _normalise_attachments(attachments):
        if not attachments:
            return []
        if isinstance(attachments, str):
            attachments = [attachments]
        paths = [str(item) for item in attachments if str(item).strip()]
        if len(paths) > MAX_ATTACHMENTS:
            raise ValueError(f"a maximum of {MAX_ATTACHMENTS} attachments is allowed")
        for raw_path in paths:
            path = Path(raw_path).expanduser()
            if not path.is_file():
                raise ValueError(f"attachment not found: {raw_path}")
        return paths
