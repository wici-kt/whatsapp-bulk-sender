import os
import sys
import tempfile
import unittest
from pathlib import Path

REPO_ROOT = Path(__file__).resolve().parents[2]
QT_APP_ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(REPO_ROOT))
sys.path.insert(0, str(QT_APP_ROOT))

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

from PySide6.QtCore import QCoreApplication, QObject, QUrl
from PySide6.QtGui import QGuiApplication
from PySide6.QtQml import QQmlApplicationEngine, QQmlComponent, QQmlEngine
from PySide6.QtQuick import QQuickItem
from PySide6.QtQuickControls2 import QQuickStyle

from app.bridge import QtBridge, ReportTableModel

QML_DIR = QT_APP_ROOT / "app" / "qml"


def ensure_gui_app():
    app = QGuiApplication.instance()
    if app is None:
        QQuickStyle.setStyle("Material")
        app = QGuiApplication(sys.argv[:1])
    return app


class ReportTableModelTests(unittest.TestCase):
    def test_set_report_exposes_headers_and_rows(self):
        model = ReportTableModel()
        model.set_report(
            {
                "columns": ["phone", "status", "message"],
                "rows": [{"phone": "85291234567", "status": "sent", "message": "hi"}],
            }
        )

        self.assertEqual(model.headers(), ["phone", "status", "message"])
        self.assertEqual(model.rowCount(), 1)
        self.assertEqual(model.data(model.index(0, 1)), "sent")


class BridgeQmlTests(unittest.TestCase):
    def test_string_slots_are_callable_from_qml(self):
        ensure_gui_app()
        engine = QQmlEngine()
        bridge = QtBridge(report_model=ReportTableModel())
        engine.rootContext().setContextProperty("bridge", bridge)

        with tempfile.TemporaryDirectory() as directory:
            photo = Path(directory) / "photo.png"
            photo.write_bytes(b"not a real png")
            component = QQmlComponent(engine)
            component.setData(
                (
                    'import QtQml\nQtObject {\n'
                    '    property string name: bridge.file_name("%s")\n'
                    '    property string preview: bridge.preview_path("%s")\n'
                    '}\n' % (photo, photo)
                ).encode("utf-8"),
                QUrl(),
            )
            created = component.create()
            self.assertIsNotNone(created, [error.toString() for error in component.errors()])
            self.assertIsInstance(created, QObject)
            self.assertEqual(created.property("name"), "photo.png")
            self.assertEqual(created.property("preview"), str(photo))


class MainQmlLayoutTests(unittest.TestCase):
    def load_window(self):
        ensure_gui_app()
        from app.worker import SendWorker

        engine = QQmlApplicationEngine()
        engine.addImportPath(str(QML_DIR))
        worker = SendWorker()
        model = ReportTableModel()
        bridge = QtBridge(report_model=model)
        engine.rootContext().setContextProperty("worker", worker)
        engine.rootContext().setContextProperty("bridge", bridge)
        engine.rootContext().setContextProperty("reportModel", model)
        engine.load(QUrl.fromLocalFile(str(QML_DIR / "Main.qml")))
        roots = engine.rootObjects()
        self.assertTrue(roots, "Main.qml failed to load")
        window = roots[0]
        window.setProperty("width", 1180)
        window.setProperty("height", 800)
        window.setProperty("themePreference", "light")
        window.setProperty("visible", True)
        for _ in range(5):
            QCoreApplication.processEvents()
        return engine, window

    def find_item(self, window, object_name):
        for item in window.findChildren(QQuickItem):
            if item.objectName() == object_name:
                return item
        self.fail(f"item {object_name} was not found in the QML tree")

    def test_main_qml_loads(self):
        self.load_window()

    def test_labels_sit_above_their_input_boxes(self):
        engine, window = self.load_window()
        try:
            for label_name, field_name in (
                ("recipientsLabel", "contactsArea"),
                ("messageLabel", "messageArea"),
            ):
                label = self.find_item(window, label_name)
                field = self.find_item(window, field_name)
                label_bottom = label.y() + label.height()
                self.assertLessEqual(
                    label_bottom,
                    field.y() + 0.5,
                    f"{label_name} (bottom {label_bottom}) overlaps {field_name} (top {field.y()})",
                )
        finally:
            del engine


if __name__ == "__main__":
    unittest.main()
