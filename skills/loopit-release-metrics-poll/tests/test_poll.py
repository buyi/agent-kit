"""Offline window, retry, and first-observation regressions. Uses only temporary outputs."""

import io
import json
import sys
import unittest
from contextlib import redirect_stderr, redirect_stdout
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest.mock import patch
from urllib.error import HTTPError

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "scripts"))
import first_observation
import poll


class WindowTests(unittest.TestCase):
    def test_fixed_origin_and_partial_retry(self):
        with TemporaryDirectory() as out:
            args = ["--target", "1.3.65", "--compare", "1.3.64", "--out", out]
            fixed = ["--since", "2026-01-01 23:58"]
            at = ["--at", "2026-01-02 00:28"]
            calls = []

            def business(name, windows, versions, cutoff):
                calls.append((name, versions, windows["since"]))
                if name == "login" and sum(c[0] == "login" for c in calls) == 1:
                    raise RuntimeError("synthetic timeout")
                return {"rows": []}

            with (patch.object(poll, "business", side_effect=business),
                  patch.object(poll, "stability", return_value={"builds": {}, "parts": []}) as sentry,
                  redirect_stdout(io.StringIO()), redirect_stderr(io.StringIO())):
                self.assertEqual(poll.main(args + fixed + at), 1)
                with self.assertRaises(SystemExit):
                    poll.main(args + ["--since", "2026-01-01 22:00"] + at)
                self.assertEqual(poll.main(args + fixed + at), 0)
                self.assertEqual(poll.main(args + fixed + at), 0)
                self.assertEqual(sorted(c[0] for c in calls), ["exposure", "login", "login"])
                self.assertEqual(sentry.call_count, 1)
                with self.assertRaises(SystemExit):
                    poll.main(args + ["--since", "2026-01-01 22:00"] + at)
                self.assertEqual(poll.main(args + fixed + ["--at", "2026-01-03 00:28"]), 0)
                self.assertEqual(poll.main(args + ["--at", "2026-01-03 00:58"]), 0)
                self.assertEqual(calls[-1][2][0], poll.local("2026-01-03 00:28"))
            self.assertTrue(all(c[1] == ["1.3.65", "1.3.64"] for c in calls))
            snapshot = json.loads((Path(out) / "1.3.65_vs_1.3.64" / "20260103-0028.json").read_text())
            self.assertEqual(snapshot["windows"]["since"][0], "2026-01-01T23:58:00+08:00")

    def test_timeout_paginates_async_results(self):
        def remote(data):
            return io.BytesIO(json.dumps({"return_code": 0, "data": data}).encode())

        replies = [HTTPError("", 504, "timeout", {}, None), remote({"taskId": "mock-task"}),
                   remote({"status": "FINISHED", "resultStat": {"headers": ["count"], "pageCount": 2, "rowCount": 2}}),
                   io.BytesIO(b"[3]\n"), io.BytesIO(b"[4]\n")]
        with (patch.dict(poll.os.environ, {"TEA_OPEN_TOKEN": "offline-test-only"}),
              patch.object(poll, "urlopen", side_effect=replies) as transport):
            self.assertEqual(poll.query_td("SELECT 3 AS count"), [{"count": 3}, {"count": 4}])
            self.assertIn(b"SELECT+3+AS+count", transport.call_args_list[1].args[0].data)


class FirstObservationTests(unittest.TestCase):
    def test_session_minute_can_precede_exposure(self):
        start = poll.local("2026-01-01 23:58")
        end = poll.local("2026-01-02 00:01")
        release = poll.PACKAGE + "@1.3.65+7"
        inventory = {"start": poll.utc(start), "end": poll.utc(end), "groups": [
            {"by": {"release": release}, "totals": {"sum(session)": 3}},
            {"by": {"release": poll.PACKAGE + "@1.3.650+1"}, "totals": {"sum(session)": 10}},
        ]}
        buckets = {"start": poll.utc(start), "end": poll.utc(end),
                   "intervals": ["2026-01-01T15:58:00Z", "2026-01-01T15:59:00Z", "2026-01-01T16:00:00Z"],
                   "groups": [{"by": {"release": release}, "series": {"sum(session)": [0, 1, 2]},
                               "totals": {"sum(session)": 3}}]}
        rows = [{"event": "p_exp", "os": "Android", "first_bjt": "2026-01-02 00:00:01.033", "events": 3}]
        with (patch.object(poll, "query_td", return_value=rows),
              patch.object(poll, "sentry", side_effect=[inventory, buckets]) as sentry):
            result = first_observation.discover("1.3.65", start, end)
        self.assertFalse(result["errors"])
        self.assertEqual(result["first_minute"], "2026-01-01T23:59:00+08:00")
        self.assertEqual(dict(sentry.call_args_list[1].args[3])["query"], f'release:["{release}"]')

    def test_empty_or_incomplete_window_has_no_origin(self):
        start, end = poll.local("2026-01-01"), poll.local("2026-01-02")
        def empty_inventory(endpoint, a, b, params):
            return {"start": poll.utc(a), "end": poll.utc(b), "groups": []}

        with patch.object(poll, "query_td", return_value=[]), patch.object(poll, "sentry", side_effect=empty_inventory):
            empty = first_observation.discover("1.3.65", start, end)
        self.assertIsNone(empty["first_minute"])
        self.assertFalse(empty["errors"])
        with (patch.object(poll, "query_td", return_value=[{"first_bjt": "2026-01-01 12:00:00"}]),
              patch.object(poll, "sentry", side_effect=RuntimeError("synthetic failure"))):
            incomplete = first_observation.discover("1.3.65", start, end)
        self.assertIsNone(incomplete["first_minute"])
        self.assertIn("sentry", incomplete["errors"])

    def test_partial_release_inventory_or_minute_series_cannot_freeze_later_td_anchor(self):
        start, end = poll.local("2026-01-01 23:00"), poll.local("2026-01-02 00:00")
        releases = [f"{poll.PACKAGE}@1.3.65+{build}" for build in (7, 8)]
        bounds = {"start": poll.utc(start), "end": poll.utc(end)}
        times = [poll.utc(start + poll.timedelta(minutes=i)) for i in range(60)]
        inventory = dict(bounds, groups=[{"by": {"release": r}, "totals": {"sum(session)": 1}} for r in releases])
        groups = [{"by": {"release": r}, "totals": {"sum(session)": 1},
                   "series": {"sum(session)": [1] + [0] * 59}} for r in releases]
        td = [{"first_bjt": "2026-01-01 23:58:00"}]
        for label, inventory_reply, detail in [
            ("no release groups", inventory, dict(bounds, intervals=times, groups=[])),
            ("one of two releases missing", inventory, dict(bounds, intervals=times, groups=groups[1:])),
            ("missing first minute", inventory, dict(bounds, intervals=times[1:], groups=groups)),
            ("duplicate last minute", inventory, dict(bounds, intervals=times[1:] + times[-1:], groups=groups)),
            ("inventory clipped", dict(inventory, start=times[1]), dict(bounds, intervals=times, groups=groups)),
            ("expected release all zero", inventory, dict(bounds, intervals=times, groups=[
                groups[0], {**groups[1], "totals": {"sum(session)": 0}, "series": {"sum(session)": [0] * 60}},
            ])),
        ]:
            with (self.subTest(label=label), patch.object(poll, "query_td", return_value=td),
                  patch.object(poll, "sentry", side_effect=[inventory_reply, detail])):
                result = first_observation.discover("1.3.65", start, end)
                self.assertIsNone(result["first_minute"])
                self.assertIn("sentry", result["errors"])
        with (patch.object(poll, "query_td", return_value=td),
              patch.object(poll, "sentry", side_effect=[inventory, dict(bounds, intervals=times, groups=groups)])):
            self.assertEqual(first_observation.discover("1.3.65", start, end)["first_minute"], start.isoformat())


if __name__ == "__main__":
    unittest.main()
