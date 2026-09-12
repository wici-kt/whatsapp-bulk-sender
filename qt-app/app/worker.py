from __future__ import annotations

import asyncio
import threading

from PySide6.QtCore import QObject, Signal, Slot

from .controller import SendController


class SendWorker(QObject):
    logMessage = Signal(str)
    progressChanged = Signal(int, int, str)
    finished = Signal("QVariant")
    failed = Signal(str)

    def __init__(self, controller_factory=SendController, parent=None):
        super().__init__(parent)
        self.controller_factory = controller_factory
        self.controller = None
        self._thread = None
        self._active = False

    @Slot(str, str, int, bool, bool, list)
    def start(
        self,
        contacts,
        message,
        delay,
        dry_run,
        consent_confirmed,
        attachments=None,
    ):
        if self._active:
            self.failed.emit("a sending job is already active")
            return

        self.controller = self.controller_factory(
            on_log=self.logMessage.emit,
            on_progress=self.progressChanged.emit,
            on_finish=self.finished.emit,
        )
        try:
            self.controller.start(
                contacts=contacts,
                message=message,
                delay=delay,
                dry_run=dry_run,
                consent_confirmed=consent_confirmed,
                attachments=attachments or [],
            )
        except (ValueError, RuntimeError) as exc:
            self.failed.emit(str(exc))
            return

        self._active = True
        self._thread = threading.Thread(target=self._run, daemon=True)
        self._thread.start()

    def _run(self):
        try:
            asyncio.run(self.controller.run())
        except Exception as exc:
            self.failed.emit(str(exc))
        finally:
            self._active = False

    @Slot()
    def pause(self):
        self._call_controller("pause")

    @Slot()
    def resume(self):
        self._call_controller("resume")

    @Slot()
    def stop(self):
        self._call_controller("stop")

    @Slot(result="QVariant")
    def status(self):
        if self.controller is None:
            return {
                "running": False,
                "paused": False,
                "stopping": False,
                "progress": {"current": 0, "total": 0, "percent": 0.0},
                "logs": [],
                "report_available": False,
                "report_path": "",
                "error": "",
            }
        return self.controller.status()

    def _call_controller(self, method):
        if self.controller is None:
            self.failed.emit("no active job")
            return
        try:
            result = getattr(self.controller, method)()
            self.finished.emit(result)
        except (ValueError, RuntimeError) as exc:
            self.failed.emit(str(exc))
