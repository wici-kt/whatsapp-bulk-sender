import csv
import tempfile
import unittest
from pathlib import Path

from whatsapp_bulk_sender import normalize_phone, parse_contacts, write_csv_report


class ContactParsingTests(unittest.TestCase):
    def test_normalize_phone_removes_common_formatting(self):
        self.assertEqual(normalize_phone("+852 9123 4567"), "85291234567")
        self.assertEqual(normalize_phone("(44) 7700-900123"), "447700900123")

    def test_normalize_phone_rejects_invalid_values(self):
        for value in ("", "abc", "+12", "852-hello-1234", "0000000"):
            with self.subTest(value=value):
                self.assertIsNone(normalize_phone(value))

    def test_parse_contacts_supports_one_contact_per_line_and_deduplicates(self):
        raw = "+852 9123 4567\n85291234567\n+44 7700 900123\ninvalid"
        valid, invalid = parse_contacts(raw)
        self.assertEqual(valid, ["85291234567", "447700900123"])
        self.assertEqual(invalid, ["invalid"])


class ReportTests(unittest.TestCase):
    def test_write_csv_report_exports_expected_columns(self):
        rows = [{
            "phone": "85291234567",
            "status": "success",
            "reason": "",
            "timestamp": "2026-08-05T12:00:00+00:00",
        }]
        with tempfile.TemporaryDirectory() as directory:
            path = write_csv_report(rows, directory=directory)
            with Path(path).open(newline="", encoding="utf-8-sig") as handle:
                reader = csv.DictReader(handle)
                self.assertEqual(reader.fieldnames, ["phone", "status", "reason", "timestamp"])
                self.assertEqual(list(reader), rows)


if __name__ == "__main__":
    unittest.main()
