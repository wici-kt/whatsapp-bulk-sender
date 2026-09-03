import asyncio
import tempfile
import unittest
from pathlib import Path

from fastapi.testclient import TestClient
from whatsapp_bulk_sender import ARTIFACTS_DIR, ATTACHMENTS_DIR, parse_delay, write_csv_report
from whatsapp_bulk_sender_web import CONTROL_TOKEN, JobController, StartRequest, app, controller


class FakeRunner:
    def __init__(self):
        self.running = False
        self.paused = False

    async def run(self, job, state):
        self.running = True
        state.set_total(len(job.contacts))
        state.log("fake started")
        state.update_progress(1, len(job.contacts))
        state.finish(report_path="/tmp/example.csv")
        self.running = False

    def pause(self):
        self.paused = True

    def resume(self):
        self.paused = False

    def stop(self):
        self.running = False


class DelayTests(unittest.TestCase):
    def test_parse_delay_clamps_to_safe_range(self):
        self.assertEqual(parse_delay(0), 1)
        self.assertEqual(parse_delay("4"), 4)
        self.assertEqual(parse_delay(121), 10)

    def test_parse_delay_rejects_non_numeric_values(self):
        self.assertEqual(parse_delay("later"), 3)


class WebStateTests(unittest.IsolatedAsyncioTestCase):
    async def test_controller_runs_one_job_and_exposes_report(self):
        controller = JobController(runner_factory=FakeRunner)
        request = StartRequest(
            contacts=["+852 9123 4567"],
            message="",
            delay=3,
            dry_run=True,
            consent_confirmed=False,
        )
        snapshot = await controller.start(request)
        self.assertTrue(snapshot["running"])
        await controller.wait()
        status = controller.status()
        self.assertFalse(status["running"])
        self.assertEqual(status["progress"]["current"], 1)
        self.assertEqual(status["report_url"], "/api/report")
        self.assertNotIn("report_path", status)
        self.assertNotIn("phone", status["progress"])

    async def test_controller_rejects_second_active_job(self):
        gate = asyncio.Event()

        class BlockingRunner(FakeRunner):
            async def run(self, job, state):
                self.running = True
                state.set_total(len(job.contacts))
                await gate.wait()
                state.finish()

        controller = JobController(runner_factory=BlockingRunner)
        request = StartRequest(
            contacts=["85291234567"], message="", delay=3,
            dry_run=True, consent_confirmed=False,
        )
        await controller.start(request)
        with self.assertRaisesRegex(RuntimeError, "already active"):
            await controller.start(request)
        gate.set()
        await controller.wait()

    async def test_live_send_requires_consent_and_message(self):
        controller = JobController(runner_factory=FakeRunner)
        no_consent = StartRequest(
            contacts=["85291234567"], message="hello", delay=3,
            dry_run=False, consent_confirmed=False,
        )
        with self.assertRaisesRegex(ValueError, "consent"):
            await controller.start(no_consent)

        no_message = StartRequest(
            contacts=["85291234567"], message="", delay=3,
            dry_run=False, consent_confirmed=True,
        )
        with self.assertRaisesRegex(ValueError, "message"):
            await controller.start(no_message)

    async def test_immediate_pause_and_stop_are_not_lost(self):
        gate = asyncio.Event()

        class StartupRunner(FakeRunner):
            async def run(self, job, state):
                await asyncio.sleep(0)
                await gate.wait()
                state.finish()

        request = StartRequest(
            contacts=["85291234567"], message="", delay=3,
            dry_run=True, consent_confirmed=False,
        )
        controller = JobController(runner_factory=StartupRunner)
        await controller.start(request)
        controller.pause()
        self.assertTrue(controller.runner.paused)
        controller.stop()
        self.assertFalse(controller.runner.running)
        gate.set()
        await controller.wait()

    async def test_runner_exception_clears_running_state(self):
        class FailingRunner(FakeRunner):
            async def run(self, job, state):
                raise RuntimeError("runner exploded")

        controller = JobController(runner_factory=FailingRunner)
        request = StartRequest(
            contacts=["85291234567"], message="", delay=3,
            dry_run=True, consent_confirmed=False,
        )
        await controller.start(request)
        await controller.wait()
        status = controller.status()
        self.assertFalse(status["running"])
        self.assertIn("runner exploded", status["error"])

    async def test_attachment_path_must_be_inside_upload_directory(self):
        with tempfile.NamedTemporaryFile(suffix=".txt") as handle:
            outside_path = handle.name
        controller = JobController(runner_factory=FakeRunner)
        request = StartRequest(
            contacts=["85291234567"], message="", delay=3,
            dry_run=True, consent_confirmed=False, attachments=[outside_path],
        )
        with self.assertRaisesRegex(ValueError, "upload"):
            await controller.start(request)

    async def test_live_send_accepts_attachment_without_caption(self):
        ATTACHMENTS_DIR.mkdir(parents=True, exist_ok=True)
        with tempfile.NamedTemporaryFile(dir=ATTACHMENTS_DIR, suffix=".txt", delete=False) as handle:
            handle.write(b"attachment")
            attachment_path = handle.name
        self.addCleanup(Path(attachment_path).unlink, missing_ok=True)

        controller = JobController(runner_factory=FakeRunner)
        request = StartRequest(
            contacts=["85291234567"], message="", delay=3,
            dry_run=False, consent_confirmed=True, attachments=[attachment_path],
        )
        snapshot = await controller.start(request)
        self.assertTrue(snapshot["running"])
        await controller.wait()
        self.assertFalse(controller.status()["running"])


class WebAppSmokeTests(unittest.TestCase):
    def setUp(self):
        self.client = TestClient(app)
        self.headers = {"X-Control-Token": CONTROL_TOKEN}

    def test_routes_are_registered(self):
        paths = {route.path for route in app.routes}
        self.assertTrue({
            "/", "/api/parse-contacts", "/api/start", "/api/pause",
            "/api/resume", "/api/stop", "/api/status", "/api/report",
            "/api/report/view", "/api/upload",
        } <= paths)

    def test_mutating_api_requires_control_token_and_valid_origin(self):
        payload = {"text": "+852 9123 4567"}
        self.assertEqual(self.client.post("/api/parse-contacts", json=payload).status_code, 403)
        response = self.client.post(
            "/api/parse-contacts", json=payload, headers={
                **self.headers, "Origin": "https://malicious.example",
            },
        )
        self.assertEqual(response.status_code, 403)
        response = self.client.post("/api/parse-contacts", json=payload, headers=self.headers)
        self.assertEqual(response.status_code, 200)

    def test_invalid_host_is_rejected(self):
        response = self.client.get("/api/status", headers={"Host": "evil.example"})
        self.assertEqual(response.status_code, 400)

    def test_ui_uses_text_content_and_embeds_control_token(self):
        html = self.client.get("/").text
        self.assertIn(CONTROL_TOKEN, html)
        self.assertNotIn("parseResult').innerHTML", html)
        self.assertIn("d.invalid.join(', ')", html)
        self.assertNotIn("Number.MAX_SAFE_INTEGER", html)

    def test_report_view_returns_message_column(self):
        rows = [{
            "phone": "85291234567",
            "status": "success",
            "reason": "",
            "message": "hello attachment",
            "timestamp": "2026-09-03T12:00:00+00:00",
        }]
        report_path = write_csv_report(rows)
        self.addCleanup(Path(report_path).unlink, missing_ok=True)
        original_report_path = controller.state.report_file()
        controller.state.report_path = report_path
        try:
            response = self.client.get("/api/report/view")
            self.assertEqual(response.status_code, 200)
            data = response.json()
            self.assertEqual(data["columns"], ["phone", "status", "reason", "message", "timestamp"])
            self.assertEqual(data["rows"][0]["message"], "hello attachment")
        finally:
            controller.state.report_path = original_report_path


if __name__ == "__main__":
    unittest.main()
