"""Render the Qt UI offscreen to a PNG so layout can be checked without a display."""
from __future__ import annotations

import argparse
import os
import sys
from pathlib import Path

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
os.environ.setdefault("QT_QUICK_BACKEND", "software")

from PySide6.QtCore import QCoreApplication, QMetaObject, QObject, QTimer, QUrl, Slot, Signal
from PySide6.QtGui import QGuiApplication
from PySide6.QtQml import QQmlApplicationEngine
from PySide6.QtQuickControls2 import QQuickStyle

QT_APP = Path(__file__).resolve().parents[1] if "__file__" in globals() else Path("/tmp")
REPO_ROOT = Path("/Users/wici/Documents/GitHub/whatsapp-bulk-sender")
sys.path.insert(0, str(REPO_ROOT))
sys.path.insert(0, str(REPO_ROOT / "qt-app"))

from app.bridge import ReportTableModel

SAMPLE_REPORT = {
    "columns": ["phone", "status", "reason", "message", "timestamp"],
    "rows": [
        {
            "phone": "+852 9123 4567",
            "status": "sent" if index % 3 else "skipped",
            "reason": "" if index % 3 else "invalid number",
            "message": "Hello there, this is a demo caption for the preview.",
            "timestamp": "2026-09-11 12:%02d:0%d" % (index, index % 10),
        }
        for index in range(1, 13)
    ],
}


class MockWorker(QObject):
    logMessage = Signal(str)
    progressChanged = Signal(int, int, str)
    finished = Signal("QVariant")
    failed = Signal(str)

    def __init__(self):
        super().__init__()
        self._logs = []
        self._report = None
        self._running = False

    @Slot(str, str, int, bool, bool, list)
    def start(self, contacts, message, delay, dry_run, keep_open, attachments):
        pass

    @Slot()
    def pause(self):
        pass

    @Slot()
    def resume(self):
        pass

    @Slot()
    def stop(self):
        pass

    @Slot(result="QVariant")
    def status(self):
        return {
            "running": self._running,
            "paused": False,
            "stopping": False,
            "error": None,
            "logs": list(self._logs),
            "progress": {"current": 1, "total": 2, "percent": 50},
            "report_available": bool(self._report),
            "report_path": self._report or "",
        }


class MockBridge(QObject):
    def __init__(self, report_model):
        super().__init__()
        self.report_model = report_model

    @Slot(str, result=str)
    def read_text_file(self, path):
        return "+852 9123 4567\n+44 7700 900123"

    @Slot(str, result="QVariant")
    def validate_contacts(self, text):
        lines = [line.strip() for line in text.splitlines() if line.strip()]
        return {"valid_count": len(lines), "invalid_count": 0, "invalid": []}

    @Slot(str, result=str)
    def preview_path(self, path):
        return ""

    @Slot(str, result=str)
    def file_name(self, path):
        return Path(path).name

    @Slot(str)
    def load_report(self, path):
        self.report_model.set_report(SAMPLE_REPORT)

    @Slot(str, str)
    def export_csv(self, source_path, destination_path):
        pass

    @Slot(str)
    def open_file(self, path):
        pass


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--out", default="/tmp/qt-preview.png")
    parser.add_argument("--width", type=int, default=1180)
    parser.add_argument("--height", type=int, default=780)
    parser.add_argument("--theme", choices=["light", "dark", "system"], default="light")
    parser.add_argument("--fill", action="store_true", help="populate the UI with sample state")
    parser.add_argument("--attachments", action="store_true", help="populate the attachment strip")
    args = parser.parse_args()

    QCoreApplication.setOrganizationName("WhatsAppSender")
    QCoreApplication.setApplicationName("WhatsApp Sender Qt")
    QQuickStyle.setStyle("Material")
    app = QGuiApplication(sys.argv)

    engine = QQmlApplicationEngine()
    engine.addImportPath(str(REPO_ROOT / "qt-app" / "app" / "qml"))
    worker = MockWorker()
    report_model = ReportTableModel()
    bridge = MockBridge(report_model)
    engine.rootContext().setContextProperty("worker", worker)
    engine.rootContext().setContextProperty("bridge", bridge)
    engine.rootContext().setContextProperty("reportModel", report_model)
    engine.load(QUrl.fromLocalFile(str(REPO_ROOT / "qt-app" / "app" / "qml" / "Main.qml")))
    if not engine.rootObjects():
        print("QML_LOADED 0")
        return 1

    window = engine.rootObjects()[0]
    window.setProperty("width", args.width)
    window.setProperty("height", args.height)
    window.setProperty("themePreference", args.theme)
    if args.fill:
        worker._logs = [
            "Loaded 2 recipient(s)",
            "+852 9123 4567 -> sent",
            "+44 7700 900123 -> skipped (invalid number)",
        ]
        worker._report = "/tmp/report.csv"
        worker._running = True
        contacts = window.findChild(QObject, "contactsArea")
        message = window.findChild(QObject, "messageArea")
        if contacts is not None:
            contacts.setProperty("text", "+852 9123 4567\n+44 7700 900123")
        if message is not None:
            message.setProperty(
                "text",
                "Hi! Here is a fairly long caption that should wrap inside the message box "
                "instead of running past its border.",
            )

    if args.attachments:
        window.setProperty(
            "attachmentPaths",
            [
                "/tmp/DSC_0001.HEIC",
                "/tmp/holiday-clip-2026.mp4",
                "/tmp/quarterly-report.pdf",
                "/tmp/menu-board.png",
            ],
        )
        QMetaObject.invokeMethod(window, "refreshAttachmentPreview")

    def grab() -> None:
        image = window.grabWindow()
        ok = image.save(args.out, "PNG")
        print("QML_LOADED", 1, "SAVED", bool(ok), args.out)
        app.quit()

    QTimer.singleShot(700, grab)
    return app.exec()


if __name__ == "__main__":
    raise SystemExit(main())
