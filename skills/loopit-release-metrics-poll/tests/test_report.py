import io
import json
import sys
import tempfile
import unittest
from contextlib import redirect_stdout
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import patch

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "scripts"))
import feed_td
import release_report as report
from poll import local


class CumulativeReportTests(unittest.TestCase):
    def test_resume_partial_render_and_new_pair(self):
        with tempfile.TemporaryDirectory() as tmp, redirect_stdout(io.StringIO()):
            root = Path(tmp)
            args = SimpleNamespace(target="1.3.65", compare="1.3.64", out=root, since=local("2026-01-01 23:58"),
                                   at=local("2026-01-02 00:28"), discover_from=None, exclude_device=None,
                                   insights=None, half_hour_offset=None, plan=True)
            self.assertEqual(report.generate(args), 0)
            self.assertEqual(list(root.iterdir()), [])
            args.plan = False

            def td(v, c, a, b, **kw):
                sections = {}
                for key in ("exposure", "visits", "login", "waits"):
                    sections.update(feed_td.sections_for(key, [], v, c, kw.get("exclude_device")))
                return {"sections": sections, "errors": {}}

            empty = {"sections": {}, "errors": {}}
            failed = {"sections": {}, "errors": {"sentry_faults/anr": "fixture timeout"}}
            with (patch.object(report, "base_metrics", return_value=empty),
                  patch("feed_td.collect", side_effect=td),
                  patch("feed_sentry.collect", side_effect=[failed, empty, empty, empty]) as sentry):
                self.assertEqual(report.generate(args), 1)
                folder = root / "1.3.65_vs_1.3.64"
                partial = next(folder.glob("*.partial.report.json"))
                summary = report.insights_template(report.read(partial))
                summary.update(verdict="继续观察", insights=["一", "二", "<三>"], next_check="核对新包")
                notes = root / "notes.json"
                report.save(notes, summary)
                self.assertIn("fixture timeout", report.write_html(partial, report.read(partial), notes).read_text())
                args.since = None
                self.assertEqual(report.generate(args), 0)
                complete = folder / "20260102-0028.report.json"
                data = report.read(complete)
                self.assertEqual(data["window"][0], "2026-01-01T23:58:00+08:00")
                with self.assertRaisesRegex(ValueError, "report_id"):
                    report.write_html(complete, data, notes)
                summary.update(report_id=report.insights_template(data)["report_id"])
                report.save(notes, summary)
                html = report.write_html(complete, data, notes).read_text()
                self.assertIn("&lt;三&gt;", html)
                self.assertIn("0/0（无样本）", html)
                self.assertEqual(report.generate(args), 0)
                self.assertEqual(sentry.call_count, 2)
                self.assertEqual(complete.with_suffix(".html").read_text(), html)
                args.at = local("2026-01-02 00:58")
                self.assertEqual(report.generate(args), 0)
                self.assertEqual(report.read(folder / "20260102-0058.report.json")["window"][0], data["window"][0])
                args.target, args.compare = "1.4.0", "1.3.65"
                with self.assertRaisesRegex(ValueError, "First report"):
                    report.generate(args)
                args.since = local("2026-01-02 00:30")
                self.assertEqual(report.generate(args), 0)
                other = report.read(root / "1.4.0_vs_1.3.65" / "20260102-0058.report.json")
                self.assertNotEqual(other["window"][0], data["window"][0])

    def test_plan_respects_fixed_anchor(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            anchor = root / "2.0.0"
            anchor.mkdir()
            report.save(anchor / "anchor.json", {"target": "2.0.0", "compare": None,
                                                 "first_minute": "2026-01-02T00:00:00+08:00"})
            args = SimpleNamespace(target="2.0.0", compare=None, out=root, at=local("2026-01-02 00:00"),
                                   since=None, discover_from=None, exclude_device=None, half_hour_offset=0, plan=True)
            with self.assertRaisesRegex(ValueError, "precede"):
                report.generate(args)


if __name__ == "__main__":
    unittest.main()
