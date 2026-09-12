import sys
import tempfile
import unittest
from pathlib import Path

REPO_ROOT = Path(__file__).resolve().parents[2]
QT_APP_ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(REPO_ROOT))
sys.path.insert(0, str(QT_APP_ROOT))

from app.controller import SendController


class FakeRunner:
    def __init__(self):
        self.running = False
        self.paused = False

    async def run(self, job, state):
        self.running = True
        state.set_total(len(job.contacts))
        state.log("fake started")
        state.update_progress(1, len(job.contacts))
        state.finish(report_path="/tmp/fake-report.csv")
        self.running = False

    def pause(self):
        self.paused = True

    def resume(self):
        self.paused = False

    def stop(self):
        self.running = False


class SendControllerTests(unittest.IsolatedAsyncioTestCase):
    def test_dry_run_accepts_contacts(self):
        controller = SendController(runner_factory=FakeRunner)
        status = controller.start(
            contacts="+852 9123 4567",
            message="",
            delay=3,
            dry_run=True,
            consent_confirmed=False,
            attachments=[],
        )
        self.assertTrue(status["running"])
        self.assertEqual(status["progress"]["total"], 1)

    async def test_runner_finishes_and_exposes_report(self):
        controller = SendController(runner_factory=FakeRunner)
        controller.start(
            contacts=["+852 9123 4567"],
            message="",
            delay=3,
            dry_run=True,
            consent_confirmed=False,
            attachments=[],
        )
        await controller.run()
        status = controller.status()
        self.assertFalse(status["running"])
        self.assertTrue(status["report_available"])

    def test_live_send_does_not_require_consent(self):
        controller = SendController(runner_factory=FakeRunner)
        status = controller.start(
            contacts="85291234567",
            message="hello",
            delay=3,
            dry_run=False,
            consent_confirmed=False,
            attachments=[],
        )
        self.assertTrue(status["running"])

    def test_live_send_requires_message_or_attachment(self):
        controller = SendController(runner_factory=FakeRunner)
        with self.assertRaisesRegex(ValueError, "message"):
            controller.start(
                contacts="85291234567",
                message="",
                delay=3,
                dry_run=False,
                consent_confirmed=True,
                attachments=[],
            )

    def test_attachment_must_exist(self):
        controller = SendController(runner_factory=FakeRunner)
        with self.assertRaisesRegex(ValueError, "attachment not found"):
            controller.start(
                contacts="85291234567",
                message="",
                delay=3,
                dry_run=True,
                consent_confirmed=False,
                attachments=["/tmp/does-not-exist-file.txt"],
            )


if __name__ == "__main__":
    unittest.main()
