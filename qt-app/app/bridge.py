from __future__ import annotations

from pathlib import Path

from PySide6.QtCore import QAbstractTableModel, QModelIndex, QObject, Qt, QUrl, Slot
from PySide6.QtGui import QDesktopServices

from . import services


class ReportTableModel(QAbstractTableModel):
    def __init__(self, parent=None):
        super().__init__(parent)
        self.columns = []
        self.rows = []

    def rowCount(self, parent=QModelIndex()):
        if parent.isValid():
            return 0
        return len(self.rows)

    def columnCount(self, parent=QModelIndex()):
        if parent.isValid():
            return 0
        return len(self.columns)

    def data(self, index, role=Qt.DisplayRole):
        if not index.isValid():
            return None
        if role == Qt.DisplayRole:
            column = self.columns[index.column()]
            return self.rows[index.row()].get(column, "")
        return None

    def headerData(self, section, orientation, role=Qt.DisplayRole):
        if role != Qt.DisplayRole:
            return None
        if orientation == Qt.Horizontal and 0 <= section < len(self.columns):
            return self.columns[section]
        return None

    def set_report(self, data):
        self.beginResetModel()
        self.columns = data.get("columns", [])
        self.rows = data.get("rows", [])
        self.endResetModel()

    @Slot(result="QVariant")
    def headers(self):
        return list(self.columns)


class QtBridge(QObject):
    def __init__(self, report_model=None, parent=None):
        super().__init__(parent)
        self.report_model = report_model

    @Slot(QUrl, result=str)
    def local_path(self, url):
        return url.toLocalFile()

    @Slot(str, result=QUrl)
    def file_url(self, path):
        return QUrl.fromLocalFile(path)

    @Slot(str, result=str)
    def read_text_file(self, path):
        try:
            return Path(path).read_text(encoding="utf-8")
        except Exception as exc:
            return f"Could not read file: {exc}"

    @Slot(str, result="QVariant")
    def validate_contacts(self, text):
        return services.parse_contacts_for_ui(text)

    @Slot(str, result=str)
    def preview_path(self, path):
        return services.attachment_preview_path(path)

    @Slot(str, result=str)
    def file_name(self, path):
        return Path(path).name

    @Slot(str)
    def load_report(self, path):
        if self.report_model is None:
            return
        self.report_model.set_report(services.read_report_rows(path))

    @Slot(str, str)
    def export_csv(self, source_path, destination_path):
        services.export_csv_copy(source_path, destination_path)

    @Slot(str)
    def open_file(self, path):
        if path:
            QDesktopServices.openUrl(QUrl.fromLocalFile(path))
