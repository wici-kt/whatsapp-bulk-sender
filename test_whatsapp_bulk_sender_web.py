import asyncio
import tempfile
import unittest
from pathlib import Path

from whatsapp_bulk_sender import parse_delay
from whatsapp_bulk_sender_web import JobController, StartRequest, app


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
        self.assertEqual(parse_delay(4), 5)
        self.assertEqual(parse_delay("20"), 20)
        self.assertEqual(parse_delay(121), 120)

    def test_parse_delay_rejects_non_numeric_values(self):
        with self.assertRaises(ValueError):
            parse_delay("later")


class WebStateTests(unittest.IsolatedAsyncioTestCase):
    async def test_controller_runs_one_job_and_exposes_report(self):
        controller = JobController(runner_factory=FakeRunner)
        request = StartRequest(
            contacts=["+852 9123 4567"],
            message="",
            delay=20,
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
            contacts=["85291234567"], message="", delay=20,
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
            contacts=["85291234567"], message="hello", delay=20,
            dry_run=False, consent_confirmed=False,
        )
        with self.assertRaisesRegex(ValueError, "consent"):
            await controller.start(no_consent)

        no_message = StartRequest(
            contacts=["85291234567"], message="", delay=20,
            dry_run=False, consent_confirmed=True,
        )
        with self.assertRaisesRegex(ValueError, "message"):
            await controller.start(no_message)


class WebAppSmokeTests(unittest.TestCase):
    def test_routes_are_registered(self):
        paths = {route.path for route in app.routes}
        self.assertTrue({
            "/", "/api/parse-contacts", "/api/start", "/api/pause",
            "/api/resume", "/api/stop", "/api/status", "/api/report",
        } <= paths)


if __name__ == "__main__":
    unittest.main()
