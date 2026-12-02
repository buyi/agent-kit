import importlib.util
import json
import os
import plistlib
import tempfile
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
spec = importlib.util.spec_from_file_location("ios_log_window_health", ROOT / "scripts/ios_log_window.py")
logs = importlib.util.module_from_spec(spec)
spec.loader.exec_module(logs)
MARKER = "Nov  5 12:00:00 SpringBoard[123] <Notice>: native marker"


class IosLogWindowTests(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.addCleanup(self.temp.cleanup)
        self.root = Path(self.temp.name)
        self.addCleanup(self.stop_captures)

    def stop_captures(self):
        for child in list(logs._children.values()):
            logs.stop_child(child)

    def fake(self, body):
        path = self.root / "fake-syslog"
        path.write_text("#!/usr/bin/env python3\nimport sys,time\n" + body + "\ntime.sleep(60)\n")
        path.chmod(0o700)
        return str(path)

    def app(self, executable="Loopit (Test)"):
        path = self.root / "Test.app"
        path.mkdir()
        (path / "Info.plist").write_bytes(plistlib.dumps({"CFBundleExecutable": executable}))
        return str(path)

    def test_waiting_for_device_fails_before_action_and_preserves_private_receipt(self):
        binary = self.fake("print('Waiting for device with UDID test to become available...', file=sys.stderr, flush=True)")
        with self.assertRaises(logs.CaptureError) as raised:
            logs.start("test", self.root / "window", binary=binary, readiness_timeout=1)
        self.assertEqual(raised.exception.code, "device_access_unavailable")
        record = json.loads((self.root / "window/window.json").read_text())
        self.assertEqual(record["status"], "blocked")
        self.assertNotIn("pid", record)
        self.assertIn("host USB access", record["hint"])
        self.assertFalse(logs._children)
        for path in (self.root / "window").iterdir():
            self.assertEqual(os.stat(path).st_mode & 0o777, 0o600)

    def test_live_process_without_native_output_is_not_ready(self):
        binary = self.fake("print('Connected to device', flush=True)")
        with self.assertRaises(logs.CaptureError) as raised:
            logs.start("test", self.root / "window", binary=binary, readiness_timeout=0.2)
        self.assertEqual(raised.exception.code, "syslog_preflight_no_data")

    def test_preflight_early_exit_has_durable_blocked_metadata(self):
        binary = self.fake("sys.exit(1)")
        with self.assertRaises(logs.CaptureError) as raised:
            logs.start("test", self.root / "window", binary=binary, readiness_timeout=1)
        self.assertEqual(raised.exception.code, "syslog_preflight_exited")
        self.assertEqual(json.loads(Path(raised.exception.window).read_text())["status"], "blocked")

    def test_missing_binary_has_durable_blocked_metadata(self):
        with self.assertRaises(logs.CaptureError) as raised:
            logs.start("test", self.root / "window", binary=str(self.root / "missing"))
        self.assertEqual(raised.exception.code, "syslog_start_failed")

    def test_app_executable_with_spaces_is_resolved_and_recorded(self):
        binary = self.fake(f"print({MARKER!r}, flush=True)")
        started = logs.start("test", self.root / "window", binary=binary, app_path=self.app())
        record = json.loads(Path(started["window"]).read_text())
        self.assertEqual(started["status"], "ready")
        self.assertEqual(record["command"][-2:], ["--process", "Loopit (Test)"])
        self.assertEqual(record["processSource"], "CFBundleExecutable")
        self.assertGreater(started["preflightBytes"], 0)
        self.assertLessEqual(record["preflight"]["finishedAt"], record["startedAt"])
        self.assertEqual(logs.collect(started["window"])["status"], "collected")

    def test_project_name_cannot_override_bundle_executable(self):
        with self.assertRaisesRegex(ValueError, "CFBundleExecutable"):
            logs.start("test", self.root / "window", process="leaprn", app_path=self.app())
        self.assertFalse((self.root / "window").exists())

    def test_empty_executable_is_rejected_before_capture(self):
        with self.assertRaisesRegex(ValueError, "valid CFBundleExecutable"):
            logs.start("test", self.root / "window", app_path=self.app(""))

    def test_quiet_target_does_not_inherit_system_preflight_as_app_evidence(self):
        binary = self.fake(f"\nif '--process' not in sys.argv: print({MARKER!r}, flush=True)")
        started = logs.start("test", self.root / "window", binary=binary, app_path=self.app())
        result = logs.collect(started["window"])
        self.assertEqual(result["status"], "insufficient")
        self.assertEqual(result["errorCode"], "no_matching_app_logs")
        self.assertEqual(result["bytes"], 0)
        self.assertGreater(json.loads(Path(started["window"]).read_text())["preflight"]["bytes"], 0)

    def test_disconnect_between_preflight_and_capture_is_blocked(self):
        binary = self.fake(f"\nif '--process' not in sys.argv: print({MARKER!r}, flush=True)\nelse: print('Waiting for device...', file=sys.stderr, flush=True)")
        with self.assertRaises(logs.CaptureError) as raised:
            logs.start("test", self.root / "window", binary=binary, app_path=self.app())
        self.assertEqual(raised.exception.code, "device_access_unavailable")
        self.assertFalse(logs._children)

    def test_window_cannot_overwrite_prior_attempt(self):
        binary = self.fake(f"print({MARKER!r}, flush=True)")
        started = logs.start("test", self.root / "window", binary=binary)
        with self.assertRaises(FileExistsError):
            logs.start("test", self.root / "window", binary=binary)
        logs.collect(started["window"])
        with self.assertRaisesRegex(ValueError, "already collected"):
            logs.collect(started["window"])


if __name__ == "__main__":
    unittest.main()
