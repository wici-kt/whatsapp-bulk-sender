from __future__ import annotations

from dataclasses import dataclass, field
from threading import Lock
from typing import Callable, Optional


@dataclass
class JobState:
    running: bool = False
    paused: bool = False
    stopping: bool = False
    current: int = 0
    total: int = 0
    current_phone: str = ""
    logs: list[str] = field(default_factory=list)
    report_path: str = ""
    error: str = ""
    lock: Lock = field(default_factory=Lock, repr=False)
    on_log: Optional[Callable[[str], None]] = None
    on_progress: Optional[Callable[[int, int, str], None]] = None
    on_finish: Optional[Callable[[dict], None]] = None

    def reset(self):
        with self.lock:
            self.running = True
            self.paused = False
            self.stopping = False
            self.current = 0
            self.total = 0
            self.current_phone = ""
            self.logs = []
            self.report_path = ""
            self.error = ""

    def log(self, message: str):
        with self.lock:
            self.logs.append(str(message))
            self.logs = self.logs[-1000:]
        if self.on_log:
            self.on_log(str(message))

    def set_total(self, total: int):
        with self.lock:
            self.total = total

    def update_progress(self, current: int, total: int, phone: str = ""):
        with self.lock:
            self.current = current
            self.total = total
            self.current_phone = phone
        if self.on_progress:
            self.on_progress(current, total, phone)

    def set_paused(self, paused: bool):
        with self.lock:
            self.paused = paused

    def set_stopping(self):
        with self.lock:
            self.stopping = True

    def finish(self, report_path: str = "", error: str = ""):
        with self.lock:
            self.running = False
            self.paused = False
            self.stopping = False
            self.report_path = report_path or self.report_path
            self.error = error
        if self.on_finish:
            self.on_finish(self.snapshot())

    def snapshot(self):
        with self.lock:
            percent = round((self.current / self.total * 100), 1) if self.total else 0
            return {
                "running": self.running,
                "paused": self.paused,
                "stopping": self.stopping,
                "progress": {
                    "current": self.current,
                    "total": self.total,
                    "percent": percent,
                },
                "logs": list(self.logs),
                "report_available": bool(self.report_path),
                "report_path": self.report_path,
                "error": self.error,
            }
