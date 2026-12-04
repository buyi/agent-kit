"""Offline evidence-chain controls; synthetic identifiers and two clocks."""

import json
import sys
import unittest
from pathlib import Path
from unittest.mock import Mock

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "scripts"))
from poll import local
from trace_visit import trace_visit


class VisitTest(unittest.TestCase):
    def setUp(self):
        self.start = local("2026-01-31 23:59")
        self.end = local("2026-02-01 00:29")
        self.t = int(self.start.timestamp() * 1000) + 10000
        self.eid = "a" * 32
        self.release = "com.seedleap.loopitapp@1.3.65+101"
        root = dict(
            project_id="example-work",
            web_view_id="physical-example",
            load_generation=2,
            plt_trace_id="app-root",
            navigation_id="example-navigation",
        )
        wv = dict(
            projectId="example-work", webViewId="physical-example", loadGeneration=2, viewId="test-view"
        )
        data = dict(
            traceId="app-root",
            projectId="example-work",
            loadGeneration=2,
            milestones={"interactive": 5},
            visibility="visible",
            reason="assets_critical_signal",
            assetsCriticalLoadedSource="h5_sdk",
        )
        crumbs = [
            {"timestamp": (self.t + delta) / 1000, "data": d}
            for delta, d in [
                (2, data),
                (4, dict(data, loadGeneration=1)),
                (5, dict(data, navigationId="stale-nav")),
            ]
        ]
        tags = {
            "environment": "production",
            "os.name": "Android",
            "release": self.release,
            "transaction": "native_feed_page_load",
            "view_id": "test-view",
            "control_plane_version": "v2",
        }
        self.event = dict(
            eventID=self.eid,
            type="transaction",
            title="native_feed_page_load",
            user={"id": "test-account-private"},
            release={"version": self.release},
            tags=[dict(key=k, value=v) for k, v in tags.items()],
            contexts={"webview_runtime": wv, "trace": {"data": root}},
            entries=[dict(type="breadcrumbs", data={"values": crumbs})],
            startTimestamp=(self.t - 100) / 1000,
            endTimestamp=(self.t + 300) / 1000,
        )
        exp = dict(
            ev="p_exp",
            kind=None,
            device="test-private-device",
            distinct_id="test-private-distinct",
            t=self.t,
            recv=self.t + 7,
            ver="1.3.65",
            os_name="Android",
            sim="false",
            env="production",
            plane_version="v2",
            plane="unified",
            mode="preload",
            in_window=True,
        )
        self.rows = [
            exp,
            dict(
                exp,
                ev="a_loopit_project_event",
                kind="game_startup_diagnostic",
                doc="private-doc",
                nv="test-view",
                time_base="navigation",
                origin=self.t - 100,
                occurred=250,
                critical=5,
                t=self.t + 150,
                recv=self.t + 5000,
                currently_ready=True,
                first_ready=True,
            ),
            dict(exp, ev="p_beh", t=self.t + 600, recv=self.t + 5000),
            dict(exp, ev="p_leave", t=self.t + 3000, recv=self.t + 5000, leave_ok="false"),
            dict(exp, ev="p_exp_ok", device="different-device", t=self.t + 20, recv=self.t + 5000),
        ]

    def run_visit(self):
        self.reader = Mock(return_value=[dict(r, result_rows=len(self.rows)) for r in self.rows])
        return trace_visit(
            "1.3.65", self.eid, self.start, self.end, fetch=lambda _: self.event, td=self.reader
        )

    def test_true_missing_with_interaction_and_trusted_clipped_mark(self):
        v = self.run_visit()
        self.assertEqual((v["status"], v["outcome"]), ("matched", "closed_without_recorded_OK"))
        self.assertEqual(v["other_or_incomplete_owner_rows"], 1)
        self.assertEqual(v["native_evidence"]["visible_trusted_source_missing_relative_ms"], 1)
        self.assertEqual(len(v["native_callbacks"]), 1)
        diag = v["td_timeline"][1]
        self.assertTrue(diag["clock_agrees_within_1s"])
        self.assertEqual((diag["critical_ms_from_exp"], diag["receipt_ms_from_exp_receipt"]), (-95, 4993))
        rendered = json.dumps(v)
        for secret in (
            "test-account-private",
            "test-private-device",
            "test-private-distinct",
            "private-doc",
            "example-work",
            "test-view",
            "physical-example",
        ):
            self.assertNotIn(secret, rendered)

    def test_wrong_generation_refused_before_td(self):
        self.event["contexts"]["webview_runtime"]["loadGeneration"] = 3
        v = self.run_visit()
        self.assertEqual(v["status"], "unmatched")
        self.assertIn("generation", v["reasons"])
        self.reader.assert_not_called()

    def test_duplicate_anchors_or_unscoped_ok(self):
        self.rows.append(dict(self.rows[0]))
        self.assertEqual(self.run_visit()["reasons"], ["ambiguous_EXP"])
        self.rows.pop()
        self.rows[-1]["device"] = self.rows[0]["device"]
        self.rows[-1]["distinct_id"] = None
        self.assertEqual(self.run_visit()["outcome"], "ambiguous_outcome")

    def test_placeholder_owners_and_zero_generation(self):
        for key in ("device", "distinct_id"):
            original = self.rows[0][key]
            for value in ("0", "(null)", "00000000-0000-0000-0000-000000000000"):
                self.rows[0][key] = value
                self.assertEqual(self.run_visit()["status"], "unmatched")
            self.rows[0][key] = original
        for value in (0, "(null)", "00000000-0000-0000-0000-000000000000"):
            self.event["user"]["id"] = value
            self.assertIn("account", self.run_visit()["reasons"])
            self.reader.assert_not_called()
        self.event["user"]["id"] = "test-account-private"
        self.event["contexts"]["webview_runtime"]["loadGeneration"] = 0
        self.event["contexts"]["trace"]["data"]["load_generation"] = 0
        self.assertEqual(self.run_visit()["status"], "matched")

    def test_success_and_bad_diagnostic_clock(self):
        self.rows[-1]["device"] = self.rows[0]["device"]
        self.rows[-2]["leave_ok"] = "true"
        self.rows[1]["occurred"] = 3000
        v = self.run_visit()
        self.assertEqual(v["outcome"], "closed_with_OK")
        diag = next(r for r in v["td_timeline"] if r["event"] == "game_startup_diagnostic")
        self.assertIsNone(diag["critical_ms_from_exp"])
        self.assertIsNone(diag["currently_ready"])

    def test_open_is_not_a_closed_miss(self):
        self.rows.pop(-2)
        self.assertEqual(self.run_visit()["outcome"], "open_without_recorded_OK")


if __name__ == "__main__":
    unittest.main()
