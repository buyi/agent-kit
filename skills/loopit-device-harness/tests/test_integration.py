import importlib.util
import json
import os
import tempfile
import time
import unittest
from pathlib import Path


def module(name, path):
    spec = importlib.util.spec_from_file_location(name, path)
    loaded = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(loaded)
    return loaded


ROOT = Path(__file__).resolve().parents[1]
compile_trace = module("compile_trace", ROOT / "scripts/compile_trace.py")
device_lease = module("device_lease", ROOT / "scripts/device_lease.py")
ios_log_window = module("ios_log_window", ROOT / "scripts/ios_log_window.py")
verify = module("verify", ROOT / "scripts/verify.py")


class IntegrationTests(unittest.TestCase):
    def test_runtime_ledger_to_verified_trace(self):
        case = {"schema": "loopit-device-case/2", "id": "game", "target": {"platform": "android", "app": "loopit"},
                "conditions": ["on"], "actions": [{"id": "open", "intent": "Open game"}],
                "checks": [{"id": "visible", "afterAction": "open", "sources": ["ui", "screenshot"], "expect": {"op": "review"}},
                           {"id": "load", "afterAction": "open", "sources": ["log"], "expect": {"op": "number", "unit": "ms"}}]}
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            screenshot = root / "screen.png"
            screenshot.write_bytes(b"png")
            native_log = root / "native.log"
            native_log.write_text("load=500\n")
            snapshot = root / "snapshot.json"
            snapshot.write_text(json.dumps({"revision": 2, "captured_at": "2026-11-03T10:00:06Z", "screenshot_path": str(screenshot)}))
            events_path = root / "events.ndjson"
            events = [
                {"type": "run_started", "at": "2026-11-03T10:00:00Z"},
                {"type": "device_opened", "at": "2026-11-03T10:00:01Z", "device_id": "serial-1", "result": {"session_id": "run-1", "platform": "android", "app": "loopit", "capabilities": {"provider": "agent-device"}}},
                {"type": "ui_action", "at": "2026-11-03T10:00:05Z", "dispatched_at": "2026-11-03T10:00:04Z", "request": {"action_id": "open"}, "result": {"status": "ok"}},
                {"type": "ui_snapshot", "at": "2026-11-03T10:00:07Z", "snapshot_ref": str(snapshot)},
                {"type": "run_finished", "at": "2026-11-03T10:00:10Z"},
            ]
            events_path.write_text("\n".join(json.dumps(event) for event in events) + "\n")
            manifest = root / "manifest.json"
            manifest.write_text(json.dumps({"context": {"device_session_id": "run-1", "status": "completed"},
                                            "events_path": str(events_path), "finished_at": "2026-11-03T10:00:10Z"}))
            sources = [{"source": "log", "ref": "native-log-1", "actionId": "open", "at": "2026-11-03T10:00:05Z",
                        "collectedAt": "2026-11-03T10:00:08Z", "artifactPath": str(native_log)}]
            observations = [{"check": "visible", "outcome": "pass", "refs": ["snapshot:r2", "screenshot:r2"], "at": "2026-11-03T10:00:11Z"},
                            {"check": "load", "value": 500, "refs": ["native-log-1"], "at": "2026-11-03T10:00:11Z"}]
            trace = compile_trace.compile_trace(case, manifest, "on", "serial-1", "apk-1", sources, observations)
            self.assertEqual(verify.evaluate(case, trace)["status"], "pass")
            with self.assertRaisesRegex(ValueError, "device identity"):
                compile_trace.compile_trace(case, manifest, "on", "another-device", "apk-1", sources, observations)
            del events[2]["dispatched_at"]
            events_path.write_text("\n".join(json.dumps(event) for event in events) + "\n")
            with self.assertRaisesRegex(ValueError, "dispatch or request timestamp"):
                compile_trace.compile_trace(case, manifest, "on", "serial-1", "apk-1", sources, observations)
            events[2]["result"]["status"] = "stale_snapshot"
            events[2]["requested_at"] = "2026-11-03T10:00:04Z"
            events_path.write_text("\n".join(json.dumps(event) for event in events) + "\n")
            rejected = compile_trace.compile_trace(case, manifest, "on", "serial-1", "apk-1", sources, observations)
            self.assertEqual(verify.evaluate(case, rejected)["status"], "insufficient")

    def test_reservation_blocks_duplicate_and_requires_token(self):
        with tempfile.TemporaryDirectory() as root:
            first = device_lease.bind("android", "serial-1", "run-1", root)
            self.assertEqual(first["runId"], "run-1")
            with self.assertRaises(FileExistsError):
                device_lease.bind("android", "serial-1", "run-2", root)
            with self.assertRaises(ValueError):
                device_lease.release("android", "serial-1", "wrong", root)
            device_lease.release("android", "serial-1", first["token"], root)
            second = device_lease.bind("android", "serial-1", "run-2", root)
            device_lease.release("android", "serial-1", second["token"], root)

    def test_ios_log_window_collects_bounded_private_artifact(self):
        with tempfile.TemporaryDirectory() as root:
            fake = Path(root) / "fake-syslog"
            fake.write_text("#!/usr/bin/env python3\nimport time\nprint('Nov  5 12:00:00 Test[123] <Notice>: native marker', flush=True)\ntime.sleep(60)\n")
            fake.chmod(0o700)
            window_dir = Path(root) / "window"
            started = ios_log_window.start("test-udid", window_dir, binary=str(fake))
            deadline = time.monotonic() + 3
            while "native marker" not in (window_dir / "syslog.txt").read_text() and time.monotonic() < deadline:
                time.sleep(0.02)
            collected = ios_log_window.collect(started["window"])
            self.assertIn("native marker", Path(collected["artifactPath"]).read_text())
            self.assertEqual(os.stat(collected["artifactPath"]).st_mode & 0o777, 0o600)
            self.assertEqual(len(collected["sha256"]), 64)


if __name__ == "__main__":
    unittest.main()
