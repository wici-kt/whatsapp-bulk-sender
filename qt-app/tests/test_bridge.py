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

from PySide6.QtCore import QCoreApplication, QMetaObject, QObject, QUrl
from PySide6.QtGui import QGuiApplication, QImage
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
            photo = Path(directory) / "圖片 #1%20.png"
            image = QImage(2, 2, QImage.Format_RGB32)
            image.fill(0)
            self.assertTrue(image.save(str(photo)))
            engine.rootContext().setContextProperty("photoPath", str(photo))
            component = QQmlComponent(engine)
            component.setData(
                b'import QtQuick\nImage {\n'
                b'    property string name: bridge.file_name(photoPath)\n'
                b'    property string preview: bridge.preview_path(photoPath)\n'
                b'    source: bridge.file_url(preview)\n'
                b'}\n',
                QUrl(),
            )
            created = component.create()
            self.assertIsNotNone(created, [error.toString() for error in component.errors()])
            self.assertIsInstance(created, QObject)
            self.assertEqual(created.property("name"), photo.name)
            self.assertEqual(created.property("preview"), str(photo))
            self.assertEqual(created.property("source"), QUrl.fromLocalFile(str(photo)))
            self.assertEqual(created.property("sourceSize"), image.size())


class MainQmlLayoutTests(unittest.TestCase):
    def load_window(self):
        ensure_gui_app()
        from app.worker import SendWorker

        engine = QQmlApplicationEngine()
        engine.addImportPath(str(QML_DIR))
        worker = SendWorker(parent=engine)
        model = ReportTableModel(parent=engine)
        bridge = QtBridge(report_model=model, parent=engine)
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

    def test_file_dialogs_round_trip_local_file_urls(self):
        engine, window = self.load_window()
        context = engine.contextForObject(window)

        def accept_file(dialog_id, path):
            dialog = context.objectForName(dialog_id)
            self.assertTrue(dialog.setProperty("selectedFile", QUrl.fromLocalFile(str(path))))
            self.assertTrue(QMetaObject.invokeMethod(dialog, "accepted"))

        with tempfile.TemporaryDirectory() as directory:
            folder = Path(directory) / "名單 #1%20"
            folder.mkdir()
            contacts = folder / "contacts.txt"
            contacts.write_text("+852 9123 4567", encoding="utf-8")
            accept_file("contactsFileDialog", contacts)
            self.assertEqual(context.objectForName("contactsArea").property("text"), "+852 9123 4567")

            accept_file("attachmentsFileDialog", contacts)
            paths = window.property("attachmentPaths").toVariant()
            self.assertEqual([Path(path) for path in paths], [contacts])

            report = folder / "report.csv"
            report.write_bytes(b"phone,status\n")
            window.setProperty("lastReportPath", str(report))
            destination = folder / "export #2.csv"
            accept_file("exportDialog", destination)
            self.assertEqual(destination.read_bytes(), report.read_bytes())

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
