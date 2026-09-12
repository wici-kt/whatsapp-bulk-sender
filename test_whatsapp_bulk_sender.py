import csv
import os
import tempfile
import unittest
from pathlib import Path

from whatsapp_bulk_sender import (
    PROFILE_DIR,
    SendJob,
    WhatsAppBulkSender,
    ensure_private_file,
    normalize_phone,
    parse_delay,
    parse_contacts,
    write_csv_report,
)


class ContactParsingTests(unittest.TestCase):
    def test_normalize_phone_removes_common_formatting(self):
        self.assertEqual(normalize_phone("+852 9123 4567"), "85291234567")
        self.assertEqual(normalize_phone("(44) 7700-900123"), "447700900123")

    def test_normalize_phone_rejects_invalid_values(self):
        for value in (
            "", "abc", "+12", "852-hello-1234", "0000000",
            "++85291234567", "+852+91234567", "+(852))9123..4567",
        ):
            with self.subTest(value=value):
                self.assertIsNone(normalize_phone(value))

    def test_parse_contacts_supports_one_contact_per_line_and_deduplicates(self):
        raw = "+852 9123 4567\n85291234567\n+44 7700 900123\ninvalid"
        valid, invalid = parse_contacts(raw)
        self.assertEqual(valid, ["85291234567", "447700900123"])
        self.assertEqual(invalid, ["invalid"])


class JobAndSessionSafetyTests(unittest.TestCase):
    def test_persistent_profile_is_private_and_gitignored(self):
        self.assertEqual(PROFILE_DIR.name, ".whatsapp_browser_profile")
        gitignore = (Path(__file__).parent / ".gitignore").read_text(encoding="utf-8")
        self.assertIn(".whatsapp_browser_profile/", gitignore)

    def test_parse_delay_uses_safe_bounds_and_default(self):
        self.assertEqual(parse_delay("0"), 1)
        self.assertEqual(parse_delay("4"), 4)
        self.assertEqual(parse_delay("45"), 10)
        self.assertEqual(parse_delay("not a number"), 3)

    def test_send_job_copies_mutable_contacts(self):
        contacts = ["85291234567"]
        job = SendJob.from_values(contacts, "hello", "bad delay", True)
        contacts.append("447700900123")
        self.assertEqual(job.contacts, ("85291234567",))
        self.assertEqual(job.delay_sec, 3)
        self.assertTrue(job.dry_run)

    def test_ensure_private_file_sets_owner_only_permissions(self):
        with tempfile.TemporaryDirectory() as directory:
            path = Path(directory) / "session.json"
            path.write_text("{}", encoding="utf-8")
            os.chmod(path, 0o644)
            ensure_private_file(path)
            self.assertEqual(path.stat().st_mode & 0o777, 0o600)


class ReportTests(unittest.TestCase):
    def test_write_csv_report_exports_expected_columns(self):
        rows = [{
            "phone": "85291234567",
            "status": "success",
            "reason": "",
            "message": "hello",
            "timestamp": "2026-08-05T12:00:00+00:00",
        }]
        with tempfile.TemporaryDirectory() as directory:
            path = write_csv_report(rows, directory=directory)
            with Path(path).open(newline="", encoding="utf-8-sig") as handle:
                reader = csv.DictReader(handle)
                self.assertEqual(reader.fieldnames, ["phone", "status", "reason", "message", "timestamp"])
                self.assertEqual(list(reader), rows)
            if os.name == "posix":
                self.assertEqual(Path(path).stat().st_mode & 0o777, 0o600)


class AttachmentWaitBudgetTests(unittest.TestCase):
    def test_attachment_waits_are_bounded(self):
        sender = WhatsAppBulkSender()
        self.assertEqual(sender._upload_settle_seconds([]), 3)
        self.assertEqual(sender._post_send_seconds([]), 4)

        with tempfile.TemporaryDirectory() as directory:
            path = Path(directory) / "large.mp4"
            path.write_bytes(b"x" * (10 * 1024 * 1024))
            settle = sender._upload_settle_seconds([str(path)])
            post_send = sender._post_send_seconds([str(path)])
            self.assertGreaterEqual(settle, 3)
            self.assertLessEqual(settle, 15)
            self.assertGreaterEqual(post_send, 4)
            self.assertLessEqual(post_send, 30)


if __name__ == "__main__":
    unittest.main()
