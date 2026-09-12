import sys
import tempfile
import unittest
from pathlib import Path

REPO_ROOT = Path(__file__).resolve().parents[2]
QT_APP_ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(REPO_ROOT))
sys.path.insert(0, str(QT_APP_ROOT))

from app.services import attachment_preview_path, parse_contacts_for_ui, read_report_rows


class QtServiceTests(unittest.TestCase):
    def test_parse_contacts_for_ui_returns_counts_and_lists(self):
        result = parse_contacts_for_ui("+852 9123 4567\ninvalid\n+852 9123 4567")
        self.assertEqual(result["valid"], ["85291234567"])
        self.assertEqual(result["invalid"], ["invalid"])
        self.assertEqual(result["valid_count"], 1)
        self.assertEqual(result["invalid_count"], 1)

    def test_image_preview_returns_source_path(self):
        with tempfile.TemporaryDirectory() as directory:
            image = Path(directory) / "photo.png"
            image.write_bytes(b"not a real png")
            self.assertEqual(attachment_preview_path(str(image)), str(image))

    def test_read_report_rows_returns_columns_and_rows(self):
        with tempfile.TemporaryDirectory() as directory:
            path = Path(directory) / "report.csv"
            path.write_text(
                "phone,status,reason,message,timestamp\n"
                "85291234567,success,,hello,2026-09-11T00:00:00+00:00\n",
                encoding="utf-8",
            )
            result = read_report_rows(str(path))
            self.assertEqual(result["columns"], ["phone", "status", "reason", "message", "timestamp"])
            self.assertEqual(result["rows"][0]["message"], "hello")


if __name__ == "__main__":
    unittest.main()
