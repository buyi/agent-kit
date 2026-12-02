import importlib.util
import hashlib
import json
import tempfile
import unittest
from pathlib import Path


spec = importlib.util.spec_from_file_location("verify", Path(__file__).resolve().parents[1] / "scripts/verify.py")
verify = importlib.util.module_from_spec(spec)
spec.loader.exec_module(verify)
extract_spec = importlib.util.spec_from_file_location("extract_native", Path(__file__).resolve().parents[1] / "cases/multiplayer-preload/extract_native.py")
extract_native = importlib.util.module_from_spec(extract_spec)
extract_spec.loader.exec_module(extract_native)

CASE = {"schema": "loopit-device-case/2", "id": "playing-now", "target": {"platform": "android", "app": "loopit", "content": "game-1"}, "conditions": ["off", "on"], "actions": [{"id": "open-game", "intent": "Open first game"}], "checks": [{"id": "visualReady", "afterAction": "open-game", "sources": ["log"], "expect": {"op": "number", "unit": "ms"}}, {"id": "visible", "afterAction": "open-game", "sources": ["ui", "screenshot"], "expect": {"op": "review"}}]}


def trace(provider="dsh", condition="on", ms=500):
    session = f"{provider}-{condition}"
    return {"schema": "loopit-device-trace/2", "caseId": "playing-now", "platform": "android", "app": "loopit", "provider": provider, "sessionId": session, "deviceId": "phone-1", "buildId": "build-1", "condition": condition, "startedAt": "2026-11-03T10:00:00Z", "finishedAt": "2026-11-03T10:00:10Z", "toolDurationMs": 4000, "events": [
        {"kind": "action", "id": "open-game", "receiptRef": "ui-act-1", "outcome": "dispatched", "sessionId": session, "at": "2026-11-03T10:00:04Z"},
    ] + [
        {"kind": "evidence", "source": source, "ref": source + "-1", "actionId": "open-game", "sessionId": session, "at": "2026-11-03T10:00:05Z"} for source in ("log", "ui", "screenshot")
    ] + [
        {"kind": "observation", "check": "visualReady", "value": ms, "refs": ["log-1"], "sessionId": session, "at": "2026-11-03T10:00:06Z"},
        {"kind": "observation", "check": "visible", "outcome": "pass", "refs": ["ui-1", "screenshot-1"], "sessionId": session, "at": "2026-11-03T10:00:06Z"},
    ]}


class HarnessTests(unittest.TestCase):
    def test_all_hosts_share_verdict(self):
        for host in ("codex", "dsh", "omp"):
            with self.subTest(host=host):
                report = verify.evaluate(CASE, trace(host))
                self.assertEqual(report["status"], "pass")
                self.assertEqual(report["checks"][0]["value"], 500)
                self.assertEqual(report["harnessOverheadMs"], 6000)

    def test_missing_or_foreign_evidence_is_insufficient(self):
        item = trace()
        item["events"][1]["sessionId"] = "another-session"
        self.assertEqual(verify.evaluate(CASE, item)["status"], "insufficient")
        item = trace()
        item["events"][2]["at"] = "2026-11-03T09:00:00Z"
        self.assertEqual(verify.evaluate(CASE, item)["status"], "insufficient")

    def test_action_receipt_and_evidence_must_match_check(self):
        item = trace()
        item["events"] = [event for event in item["events"] if event.get("kind") != "action"]
        self.assertEqual(verify.evaluate(CASE, item)["status"], "insufficient")

        item = trace()
        item["events"][0]["outcome"] = "uncertain"
        self.assertEqual(verify.evaluate(CASE, item)["status"], "insufficient")

        item = trace()
        item["events"][1]["at"] = "2026-11-03T10:00:03Z"
        self.assertEqual(verify.evaluate(CASE, item)["status"], "insufficient")

        case = {**CASE, "actions": CASE["actions"] + [{"id": "other-action", "intent": "Another tap"}]}
        item = trace()
        item["events"].insert(1, {"kind": "action", "id": "other-action", "receiptRef": "ui-act-2", "outcome": "dispatched", "sessionId": item["sessionId"], "at": "2026-11-03T10:00:04Z"})
        item["events"][2]["actionId"] = "other-action"
        self.assertEqual(verify.evaluate(case, item)["status"], "insufficient")

    def test_old_schema_and_undeclared_check_action_are_rejected(self):
        item = trace()
        item["schema"] = "loopit-device-trace/1"
        with self.assertRaises(ValueError):
            verify.evaluate(CASE, item)
        case = {**CASE, "checks": [{**CASE["checks"][0], "afterAction": "not-in-case"}]}
        with self.assertRaises(ValueError):
            verify.evaluate(case, trace())

    def test_delayed_analytics_query_uses_event_time_and_collection_time(self):
        case = {**CASE, "checks": [{"id": "td-event", "afterAction": "open-game", "sources": ["analytics"], "expect": {"op": "review"}}]}
        item = trace()
        item["reviewedAt"] = "2026-11-03T10:01:00Z"
        item["events"] = [item["events"][0],
            {"kind": "evidence", "source": "analytics", "ref": "td-query-1", "actionId": "open-game", "sessionId": item["sessionId"], "at": "2026-11-03T10:00:06Z", "collectedAt": "2026-11-03T10:00:45Z"},
            {"kind": "observation", "check": "td-event", "outcome": "pass", "refs": ["td-query-1"], "sessionId": item["sessionId"], "at": "2026-11-03T10:00:50Z"}]
        self.assertEqual(verify.evaluate(case, item)["status"], "pass")
        item["events"][1]["collectedAt"] = "2026-11-03T10:01:01Z"
        self.assertEqual(verify.evaluate(case, item)["status"], "insufficient")

    def test_artifact_is_hashed_and_missing_artifact_rejected(self):
        with tempfile.TemporaryDirectory() as directory:
            path = Path(directory) / "capture.png"
            path.write_bytes(b"image")
            item = trace()
            item["events"][3]["artifactPath"] = str(path)
            report = verify.evaluate(CASE, item)
            self.assertEqual(report["status"], "pass")
            self.assertIn("sha256", report["evidence"][2])
            path.unlink()
            self.assertEqual(verify.evaluate(CASE, item)["status"], "insufficient")

    def test_local_action_receipt_is_hashed(self):
        with tempfile.TemporaryDirectory() as directory:
            path = Path(directory) / "action.json"
            path.write_text('{"dispatched":true}')
            item = trace()
            item["events"][0]["receiptArtifactPath"] = str(path)
            report = verify.evaluate(CASE, item)
            self.assertEqual(report["status"], "pass")
            self.assertEqual(report["actions"][0]["receiptSha256"], hashlib.sha256(path.read_bytes()).hexdigest())
            path.unlink()
            self.assertEqual(verify.evaluate(CASE, item)["status"], "insufficient")

    def test_comparison_checks_identity_and_calculates_delta(self):
        off = verify.evaluate(CASE, trace(condition="off", ms=740))
        on = verify.evaluate(CASE, trace(condition="on", ms=523))
        comparison = verify.compare([off, on])
        self.assertEqual(comparison["metrics"]["visualReady"]["delta"], -217)
        self.assertAlmostEqual(comparison["metrics"]["visualReady"]["changePct"], -29.3243, places=3)
        on["buildId"] = "other-build"
        with self.assertRaises(ValueError):
            verify.compare([off, on])

    def test_case_owns_condition_names_and_metric(self):
        case = {**CASE, "conditions": ["before", "after"], "checks": [{"id": "loginResult", "afterAction": "open-game", "sources": ["ui"], "expect": {"op": "review"}}]}
        before = trace(condition="before")
        after = trace(condition="after")
        for item in (before, after):
            item["events"] = [event for event in item["events"] if event.get("kind") == "action" or event.get("ref") == "ui-1" or event.get("check") == "visible"]
            item["events"][-1]["check"] = "loginResult"
            item["events"][-1]["refs"] = ["ui-1"]
        result = verify.compare([verify.evaluate(case, before), verify.evaluate(case, after)])
        self.assertEqual((result["baseline"], result["candidate"]), ("before", "after"))

    def test_native_extractor_requires_matching_handoff_and_unique_final_trace(self):
        log = "[acquire] owner=tag:0 game=game1234 priority=CURRENT pool=[wv=abc123:O:owner=preload:1]\n[timing] EMIT visibility=visible pos=0 proj=game1234 wv=abc123 | userAction:0 → visualReady:431"
        self.assertEqual(extract_native.extract(log, "game1234-full", "on")["visualReadyMs"], 431)
        with self.assertRaises(ValueError):
            extract_native.extract(log, "game1234-full", "off")
        with self.assertRaises(ValueError):
            extract_native.extract(log + "\n" + log.splitlines()[-1], "game1234-full", "on")

    def test_derived_metric_must_match_cited_log_hash(self):
        case = {**CASE, "checks": [{"id": "visualReady", "afterAction": "open-game", "sources": ["log"], "expect": {"op": "number", "unit": "ms", "derivedField": "visualReadyMs"}}]}
        with tempfile.TemporaryDirectory() as directory:
            log = Path(directory) / "native.log"
            log.write_text("native timing")
            derived = Path(directory) / "timing.json"
            derived.write_text(json.dumps({"visualReadyMs": 500, "sourceSha256": hashlib.sha256(log.read_bytes()).hexdigest()}))
            item = trace()
            item["events"] = [event for event in item["events"] if event.get("kind") == "action" or event.get("source") == "log" or event.get("check") == "visualReady"]
            item["events"][1]["artifactPath"] = str(log)
            item["events"][2]["derivedArtifactPath"] = str(derived)
            self.assertEqual(verify.evaluate(case, item)["status"], "pass")
            derived.write_text(json.dumps({"visualReadyMs": 501, "sourceSha256": hashlib.sha256(log.read_bytes()).hexdigest()}))
            self.assertEqual(verify.evaluate(case, item)["status"], "fail")


if __name__ == "__main__":
    unittest.main()
