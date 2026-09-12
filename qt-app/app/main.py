from __future__ import annotations

import os
import sys
from pathlib import Path

from PySide6.QtCore import QCoreApplication, QUrl
from PySide6.QtGui import QGuiApplication
from PySide6.QtQml import QQmlApplicationEngine
from PySide6.QtQuickControls2 import QQuickStyle

REPO_ROOT = Path(__file__).resolve().parents[2]
QML_DIR = Path(__file__).resolve().parent / "qml"

if str(REPO_ROOT) not in sys.path:
    sys.path.insert(0, str(REPO_ROOT))

from app.bridge import QtBridge, ReportTableModel
from app.worker import SendWorker


def main():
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

    return app.exec()


if __name__ == "__main__":
    raise SystemExit(main())
