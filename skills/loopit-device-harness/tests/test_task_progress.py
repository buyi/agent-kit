import importlib.util
import json
import os
import subprocess
import sys
import tempfile
import unittest
from concurrent.futures import ThreadPoolExecutor
from datetime import datetime, timedelta, timezone
from pathlib import Path


ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "scripts"))
spec = importlib.util.spec_from_file_location("task_progress", ROOT / "scripts/task_progress.py")
progress = importlib.util.module_from_spec(spec)
spec.loader.exec_module(progress)


class TaskProgressTests(unittest.TestCase):
    def setUp(self):
        self.temporary = tempfile.TemporaryDirectory()
        self.addCleanup(self.temporary.cleanup)
        self.root = Path(self.temporary.name)
        (self.root / ".git").mkdir()
        self.run = self.root / "run"
        self.run.mkdir()
        self.plan = {"schema": progress.PLAN_SCHEMA, "taskId": "auth-suite", "scope": "Build and verify both platforms",
                     "steps": [{"id": "build", "kind": "command", "nextAction": "Inspect Pods and retry the build"},
                               {"id": "report", "kind": "artifact", "path": "REPORT.html", "dependsOn": ["build"], "nextAction": "Write the evidence report"}]}

    def write(self, name, value):
        path = self.run / name
        path.write_text(json.dumps(value))
        return path

    def init(self):
        progress.initialize(self.plan, self.run, self.root, "codex", "session-a")
        return self.load()

    def load(self):
        path = progress.location(self.root, "codex", "session-a")
        return progress.load(path, self.root, "codex", "session-a")

    def event(self, name="Stop", **kwargs):
        return {"hook_event_name": name, "session_id": "session-a", "cwd": str(self.root), **kwargs}

    def persist(self, state):
        progress.save(progress.location(self.root, "codex", "session-a"), state)

    def test_failed_build_continues_and_success_does_not_skip_report(self):
        state = self.init()
        self.write("build-fail.json", {"exit_code": 65})
        progress.record(state, "build", "build-fail.json")
        self.persist(state)
        self.assertEqual(progress.hook(self.event())["decision"], "block")
        self.assertEqual(progress.assess(self.load())["next"]["status"], "recoverable")
        state = self.load()
        self.write("build-ok.json", {"exit_code": 0})
        progress.record(state, "build", "build-ok.json")
        self.persist(state)
        self.assertEqual(progress.assess(state)["next"]["id"], "report")
        self.assertEqual(progress.hook(self.event())["decision"], "block")
        (self.run / "REPORT.html").write_text("Evidence report")
        self.assertEqual(progress.hook(self.event()), {})
        self.assertEqual(progress.assess(self.load())["decision"], "complete")

    def test_waiting_platform_does_not_stop_independent_work(self):
        self.plan["steps"].append({"id": "android", "kind": "command", "nextAction": "Verify Android"})
        state = self.init()
        self.write("offline.json", {"device": "offline"})
        progress.update(state, "build", "waiting", "iPhone missing", "Wait for iPhone", "offline.json")
        self.assertEqual(progress.assess(state)["next"]["id"], "android")
        self.write("android.json", {"exit_code": 0})
        progress.record(state, "android", "android.json")
        self.persist(state)
        self.assertEqual(progress.assess(state)["decision"], "wait")
        self.assertNotIn("decision", progress.hook(self.event()))
        self.assertIn("unfinished", progress.hook(self.event())["systemMessage"])

    def test_interrupt_pauses_and_session_start_does_not_resume(self):
        self.init()
        self.assertEqual(progress.hook(self.event("Interrupt")), {})
        self.assertEqual(progress.assess(self.load())["decision"], "paused")
        self.assertEqual(progress.hook(self.event()), {})
        context = progress.hook(self.event("SessionStart"))["hookSpecificOutput"]["additionalContext"]
        self.assertIn("paused", context)
        result = self.cli("resume")
        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertEqual(progress.hook(self.event())["decision"], "block")

    def cli(self, command, *extra):
        return subprocess.run([sys.executable, str(ROOT / "scripts/task_progress.py"), command, "--cwd", str(self.root),
                               "--session-id", "session-a", *extra], text=True, capture_output=True)

    def test_no_progress_and_total_continuation_limits_never_complete_task(self):
        self.plan["limits"] = {"maxNoProgress": 2, "maxContinuations": 8}
        self.init()
        self.assertEqual(progress.hook(self.event())["decision"], "block")
        self.assertEqual(progress.hook(self.event(stop_hook_active=True))["decision"], "block")
        self.assertIn("systemMessage", progress.hook(self.event(stop_hook_active=True)))
        self.assertEqual(self.load()["lastCheck"]["decision"], "limit")
        self.assertEqual(progress.assess(self.load())["decision"], "continue")
        self.assertEqual(self.load()["gate"]["continuations"], 2)
        state = self.load()
        state["limits"]["maxContinuations"] = 2
        state["gate"]["noProgress"] = 0
        state["gate"]["fingerprint"] = None
        self.assertEqual(progress.stop_decision(state)["decision"], "limit")

    def test_no_task_wrong_session_wrong_host_and_subdirectory_isolation(self):
        self.assertEqual(progress.hook(self.event()), {})
        self.assertFalse((self.root / "artifacts").exists())
        self.init()
        self.assertEqual(progress.hook(self.event(session_id="session-b")), {})
        self.assertNotEqual(progress.location(self.root, "codex", "session-a"), progress.location(self.root, "dsh", "session-a"))
        child = self.root / "subdir"
        child.mkdir()
        self.assertEqual(progress.hook(self.event(cwd=str(child)))["decision"], "block")

    def test_modified_receipt_missing_artifact_and_old_receipt_do_not_complete(self):
        state = self.init()
        path = self.write("command.json", {"exit_code": 0})
        progress.record(state, "build", "command.json")
        path.write_text(json.dumps({"exit_code": 65}))
        self.assertEqual(progress.assess(state)["next"]["status"], "pending")
        os.utime(path, (1, 1))
        with self.assertRaisesRegex(ValueError, "predates"):
            progress.record(state, "build", "command.json")
        with self.assertRaisesRegex(ValueError, "requires evidence"):
            progress.update(state, "build", "waiting", "missing", "wait", None)
        with self.assertRaisesRegex(ValueError, "escapes"):
            progress.artifact(self.run, "../outside")

    def test_complete_scope_can_archive_but_unfinished_scope_cannot_be_replaced(self):
        state = self.init()
        with self.assertRaisesRegex(ValueError, "unfinished"):
            self.init()
        self.write("ok.json", {"exitCode": 0})
        progress.record(state, "build", "ok.json")
        self.persist(state)
        (self.run / "REPORT.html").write_text("Complete report")
        self.init()
        self.assertEqual(len(list(progress.location(self.root, "codex", "session-a").parent.glob("*.archive.json"))), 1)
        path = progress.location(self.root, "codex", "session-a")
        self.assertEqual(path.stat().st_mode & 0o777, 0o600)
        self.assertEqual(path.parent.stat().st_mode & 0o777, 0o700)

    def case_step(self, accepted):
        case = {"schema": "loopit-device-case/2", "id": "cold-start", "target": {"platform": "ios", "app": "loopit"},
                "conditions": ["current"], "actions": [{"id": "launch"}],
                "checks": [{"id": "restored", "afterAction": "launch", "sources": ["ui"], "expect": {"op": "review"}}]}
        self.write("case.json", case)
        self.plan["steps"] = [{"id": "cold-start", "kind": "case", "case": "case.json", "trace": "trace.json", "report": "report.json",
            "buildId": "build-a", "deviceId": "iphone-a", "acceptedStatuses": accepted, "nextAction": "Execute and inspect cold start"}]
        return case, self.init()

    def case_evidence(self, case, outcome):
        start = datetime.now(timezone.utc)
        stamp = lambda seconds: (start + timedelta(seconds=seconds)).isoformat()
        self.run.joinpath("screen.txt").write_text("fixture UI")
        trace = {"schema": "loopit-device-trace/2", "caseId": "cold-start", "platform": "ios", "app": "loopit", "condition": "current",
            "provider": "fixture", "sessionId": "device-session", "deviceId": "iphone-a", "buildId": "build-a",
            "startedAt": stamp(0), "finishedAt": stamp(4), "events": [
                {"kind": "action", "id": "launch", "at": stamp(1), "sessionId": "device-session", "receiptRef": "launch-receipt", "outcome": "succeeded"},
                {"kind": "evidence", "ref": "screen", "source": "ui", "actionId": "launch", "artifactPath": str(self.run / "screen.txt"), "at": stamp(2), "sessionId": "device-session"},
                {"kind": "observation", "check": "restored", "outcome": outcome, "refs": ["screen"], "at": stamp(3), "sessionId": "device-session"}]}
        self.write("trace.json", trace)
        self.write("report.json", progress.evaluate(case, trace))
        return trace

    def test_case_can_complete_with_fail_without_claiming_pass(self):
        case, state = self.case_step(["pass", "fail"])
        self.case_evidence(case, "fail")
        checked = progress.assess(state)
        self.assertEqual(checked["decision"], "complete")
        self.assertEqual(checked["steps"][0]["verdict"], "fail")
        self.plan["steps"][0]["acceptedStatuses"] = ["pass"]
        state["steps"][0]["acceptedStatuses"] = ["pass"]
        self.assertEqual(progress.assess(state)["decision"], "continue")

    def test_case_rejects_changed_definition_wrong_build_and_forged_report(self):
        case, state = self.case_step(["pass"])
        trace = self.case_evidence(case, "pass")
        self.assertEqual(progress.assess(state)["decision"], "complete")
        forged = progress.evaluate(case, trace)
        forged["status"] = "fail"
        self.write("report.json", forged)
        self.assertEqual(progress.assess(state)["decision"], "continue")
        trace["buildId"] = "foreign-build"
        self.write("trace.json", trace)
        self.assertEqual(progress.assess(state)["decision"], "continue")
        self.write("case.json", {**case, "checks": []})
        self.assertIn("definition changed", progress.assess(state)["steps"][0]["issue"])

    def test_insufficient_old_or_missing_evidence_never_completes_case(self):
        case, state = self.case_step(["pass", "fail"])
        trace = self.case_evidence(case, "unknown")
        checked = progress.assess(state)
        self.assertEqual(checked["decision"], "continue")
        self.assertEqual(checked["steps"][0]["verdict"], "insufficient")
        trace = self.case_evidence(case, "pass")
        trace["startedAt"] = "2020-01-01T00:00:00+00:00"
        self.write("trace.json", trace)
        self.assertIn("predates", progress.assess(state)["steps"][0]["issue"])
        self.case_evidence(case, "pass")
        (self.run / "screen.txt").unlink()
        self.assertEqual(progress.assess(state)["decision"], "continue")

    def test_hook_wire_protocol_and_corrupt_state_warn_instead_of_crashing(self):
        self.init()
        cmd = [sys.executable, str(ROOT / "scripts/task_progress.py"), "hook"]
        result = subprocess.run(cmd, input=json.dumps(self.event()), text=True, capture_output=True)
        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertEqual(json.loads(result.stdout)["decision"], "block")
        path = progress.location(self.root, "codex", "session-a")
        path.write_text("{")
        result = subprocess.run(cmd, input=json.dumps(self.event()), text=True, capture_output=True)
        self.assertIn("unavailable", json.loads(result.stdout)["systemMessage"])
        self.assertEqual(result.returncode, 0)
        result = subprocess.run(cmd, input="[]", text=True, capture_output=True)
        self.assertIn("must be an object", json.loads(result.stdout)["systemMessage"])

    def test_concurrent_stop_checks_cannot_exceed_budget(self):
        self.plan["limits"] = {"maxNoProgress": 3, "maxContinuations": 3}
        self.init()
        def call(_):
            return subprocess.run([sys.executable, str(ROOT / "scripts/task_progress.py"), "hook"],
                                  input=json.dumps(self.event()), text=True, capture_output=True)
        with ThreadPoolExecutor(max_workers=6) as pool:
            results = list(pool.map(call, range(12)))
        self.assertTrue(all(r.returncode == 0 for r in results))
        self.assertLessEqual(sum(json.loads(r.stdout).get("decision") == "block" for r in results), 3)
        self.assertLessEqual(self.load()["gate"]["continuations"], 3)


if __name__ == "__main__":
    unittest.main()
