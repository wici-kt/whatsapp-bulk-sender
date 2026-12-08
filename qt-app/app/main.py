from __future__ import annotations

import os
import sys
from pathlib import Path

from PySide6.QtCore import QCoreApplication, QUrl
from PySide6.QtGui import QGuiApplication
from PySide6.QtQml import QQmlApplicationEngine
from PySide6.QtQuickControls2 import QQuickStyle

if not getattr(sys, "frozen", False):
    repo_root = str(Path(__file__).resolve().parents[2])
    if repo_root not in sys.path:
        sys.path.insert(0, repo_root)

import app as qt_app
from app.bridge import QtBridge, ReportTableModel
from app.worker import SendWorker

QML_DIR = Path(qt_app.__file__).resolve().parent / "qml"


def check_chromium():
    from playwright.sync_api import sync_playwright

    with sync_playwright() as playwright:
        executable = Path(playwright.chromium.executable_path).resolve()
        if getattr(sys, "frozen", False):
            bundle = Path(sys._MEIPASS).resolve()
            if sys.platform == "darwin":
                bundle = bundle.parent / "Resources"
            if not executable.is_relative_to((bundle / "browsers").resolve()):
                raise RuntimeError(f"Expected packaged Chromium, found {executable}")

        # Use the full browser used for visible send jobs, with a temporary profile.
        browser = playwright.chromium.launch(channel="chromium", headless=True)
        try:
            page = browser.new_page(offline=True)
            page.set_content("<title>Offline startup check</title>")
            if page.title() != "Offline startup check":
                raise RuntimeError("Chromium failed to load the test page")
        finally:
            browser.close()


def main():
    smoke_test = "--smoke-test" in sys.argv[1:]
    if smoke_test:
        os.environ["QT_QPA_PLATFORM"] = "offscreen"
        os.environ["QT_QUICK_BACKEND"] = "software"

    QCoreApplication.setOrganizationName("WhatsAppSender")
    QCoreApplication.setApplicationName("WhatsApp Sender Qt")
    QQuickStyle.setStyle("Material")
    app = QGuiApplication(sys.argv)

    engine = QQmlApplicationEngine()
    engine.addImportPath(str(QML_DIR))

    worker = SendWorker()
    report_model = ReportTableModel()
    bridge = QtBridge(report_model=report_model)
    engine.rootContext().setContextProperty("worker", worker)
    engine.rootContext().setContextProperty("bridge", bridge)
    engine.rootContext().setContextProperty("reportModel", report_model)
    engine.load(QUrl.fromLocalFile(str(QML_DIR / "Main.qml")))
    if not engine.rootObjects():
        raise SystemExit("Failed to load QML UI")

    theme_preference = os.environ.get("WHATSAPP_SENDER_THEME", "system").lower()
    for root_object in engine.rootObjects():
        root_object.setProperty("themePreference", theme_preference)

    if smoke_test:
        app.processEvents()
        try:
            check_chromium()
        except Exception as exc:
            raise SystemExit(f"Chromium startup check failed: {exc}") from exc
        return 0

    return app.exec()


if __name__ == "__main__":
    raise SystemExit(main())
