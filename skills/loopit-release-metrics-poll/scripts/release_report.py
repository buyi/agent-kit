#!/usr/bin/env python3
"""Collect one cumulative Loopit rollout report, or render saved data offline."""
import argparse
import fcntl
import hashlib
import json
import os
import re
import subprocess
import sys
from concurrent.futures import ThreadPoolExecutor
from contextlib import contextmanager
from datetime import datetime, timedelta
from pathlib import Path
from tempfile import NamedTemporaryFile

from poll import BJT, local
from rollout_html import render

DEFAULT_OUT = Path.home() / ".local/share/loopit-release-polls/rollouts"
SCHEMA = "loopit-rollout-v1"


def read(path):
    return json.loads(path.read_text(encoding="utf-8"))


def atomic_write(path, text):
    with NamedTemporaryFile("w", encoding="utf-8", dir=path.parent, delete=False) as out:
        scratch = Path(out.name)
        try:
            out.write(text)
        except BaseException:
            scratch.unlink(missing_ok=True)
            raise
    try:
        scratch.replace(path)
    finally:
        scratch.unlink(missing_ok=True)


def save(path, data):
    atomic_write(path, json.dumps(data, ensure_ascii=False, indent=2, allow_nan=False) + "\n")


@contextmanager
def exclusive(folder):
    with (folder / ".report.lock").open("a") as lock:
        fcntl.flock(lock, fcntl.LOCK_EX)
        yield


def cutoff_time(at, offset):
    now = datetime.now(BJT)
    end = at or now.replace(second=0, microsecond=0)
    if offset is not None:
        if not 0 <= offset < 30:
            raise ValueError("--half-hour-offset must be between 0 and 29")
        end -= timedelta(minutes=(end.minute - offset) % 30)
    if end > now:
        raise ValueError("--at must be in the past or current minute")
    return end


def version(text):
    if not re.fullmatch(r"\d+\.\d+\.\d+", text):
        raise argparse.ArgumentTypeError("Use a numeric x.y.z version")
    return text


def base_metrics(target, compare, start, end, root):
    args = [sys.executable, str(Path(__file__).with_name("poll.py")), "--target", target,
            "--since", start.isoformat(), "--at", end.isoformat(), "--out", str(root)]
    if compare:
        args.extend(["--compare", compare])
    proc = subprocess.run(args, capture_output=True, text=True)
    if proc.returncode not in (0, 1) or not proc.stdout.strip():
        raise RuntimeError("poll.py did not return a snapshot; check its arguments and output directory")
    path = Path(proc.stdout.strip().splitlines()[-1])
    snap = read(path)
    window = [start.isoformat(), end.isoformat()]
    if (snap.get("target"), snap.get("compare"), snap.get("windows", {}).get("since")) != (target, compare, window):
        raise ValueError("Version snapshot identity/window mismatch")
    return {"sections": {"versions": [row for row in snap["metrics"] if row["window"] == "since"]},
            "errors": snap["errors"], "snapshot": str(path), "queried_at": snap["queried_at"]}


def anchor_for(args, folder, end):
    path = folder / "anchor.json"
    if path.exists():
        saved = read(path)
        if (saved["target"], saved["compare"]) != (args.target, args.compare):
            raise ValueError("Saved anchor belongs to a different version pair")
        start = local(saved["first_minute"])
        if args.since and args.since != start:
            raise ValueError("This version pair has a different fixed start. Use a separate --out for an independent window.")
        return saved
    if args.since:
        return {"target": args.target, "compare": args.compare, "first_minute": args.since.isoformat(), "origin": "explicit_since"}
    if not args.discover_from:
        raise ValueError("First report for this pair: supply --since or --discover-from")
    from first_observation import discover
    evidence = discover(args.target, args.discover_from, end)
    if not evidence.get("first_minute") or evidence.get("errors"):
        receipt = folder / (end.strftime("%Y%m%d-%H%M") + ".first-observation.json")
        save(receipt, evidence)
        raise ValueError(f"No verified first minute in the search interval. Evidence: {receipt}")
    return {"target": args.target, "compare": args.compare, "first_minute": local(evidence["first_minute"]).isoformat(),
            "origin": "first_observed_in_search_interval", "evidence": evidence}


def generate(args):
    end = cutoff_time(args.at, args.half_hour_offset)
    versions = [v for v in (args.target, args.compare) if v]
    root = args.out.expanduser().resolve()
    folder = root / "_vs_".join(versions)
    if (args.discover_from and args.discover_from >= end) or (args.since and args.since >= end):
        raise ValueError("Start must precede the exclusive cutoff")
    filter_id = hashlib.sha256(args.exclude_device.encode()).hexdigest() if args.exclude_device else None
    stem = end.strftime("%Y%m%d-%H%M") + ("-exclude-" + filter_id[:12] if filter_id else "")
    bundle = folder / (stem + ".report.json")
    if args.plan:
        saved = read(folder / "anchor.json") if (folder / "anchor.json").exists() else {}
        if saved and (saved.get("target"), saved.get("compare")) != (args.target, args.compare):
            raise ValueError("Saved anchor belongs to a different version pair")
        if saved and args.since and local(saved["first_minute"]) != args.since:
            raise ValueError("--since conflicts with the existing anchor for this pair")
        if saved and local(saved["first_minute"]) >= end:
            raise ValueError("The fixed anchor must precede this cutoff")
        print(json.dumps({"target": args.target, "compare": args.compare, "since": saved.get("first_minute") or
                          (args.since.isoformat() if args.since else None),
                          "discover_from": args.discover_from.isoformat() if args.discover_from else None,
                          "exclusive_cutoff": end.isoformat(), "time_zone": "Asia/Shanghai",
                          "collectors": ["poll", "feed_td", "feed_sentry"], "report": str(bundle),
                          "mode": "offline plan"}, indent=2, ensure_ascii=False))
        return 0
    folder.mkdir(parents=True, exist_ok=True)
    with exclusive(folder):
        anchor = anchor_for(args, folder, end)
        start = local(anchor["first_minute"])
        if start >= end:
            raise ValueError("The fixed anchor must precede this cutoff")
        if not (folder / "anchor.json").exists():
            save(folder / "anchor.json", anchor)
        window = [start.isoformat(), end.isoformat()]
        completed = bundle.exists()
        if completed:
            data = read(bundle)
            if (data["schema"], data["target"], data["compare"], data["window"], data["excluded_device_sha256"]) != (
                    SCHEMA, args.target, args.compare, window, filter_id):
                raise ValueError("Completed report does not match requested scope")
        else:
            from feed_td import collect as collect_td
            from feed_sentry import collect as collect_sentry

            jobs = {"release": (base_metrics, (args.target, args.compare, start, end, root / "core"), {}),
                    "td": (collect_td, (args.target, args.compare, start, end), {"exclude_device": args.exclude_device}),
                    "sentry": (collect_sentry, (args.target, args.compare, start, end), {})}
            sources = {}
            with ThreadPoolExecutor(max_workers=3) as pool:
                tasks = {key: pool.submit(fn, *pos, **kw) for key, (fn, pos, kw) in jobs.items()}
                for key, future in tasks.items():
                    try:
                        result = future.result()
                        if not isinstance(result.get("sections"), dict) or not isinstance(result.get("errors"), dict):
                            raise ValueError("Invalid collector response")
                        sources[key] = result
                    except Exception as exc:
                        sources[key] = {"sections": {}, "errors": {"collection": f"Collection failed ({type(exc).__name__})"}}
            data = {"schema": SCHEMA, "target": args.target, "compare": args.compare, "window": window,
                    "anchor_origin": anchor["origin"], "queried_at": datetime.now(BJT).isoformat(),
                    "excluded_device_sha256": filter_id, "sources": sources}
            if any(source["errors"] for source in sources.values()):
                bundle = folder / (stem + ".partial.report.json")
            save(bundle, data)
        html_path = bundle.with_suffix(".html")
        if not completed or not html_path.exists() or args.insights:
            write_html(bundle, data, args.insights)
        print(bundle)
        print(html_path)
        return int(any(source["errors"] for source in data["sources"].values()))


def insights_template(data):
    if data["schema"] != SCHEMA:
        raise ValueError("Expected a rollout *.report.json")
    encoded = json.dumps(data, ensure_ascii=False, sort_keys=True, separators=(",", ":")).encode()
    return {"target": data["target"], "compare": data["compare"], "window": data["window"],
            "report_id": hashlib.sha256(encoded).hexdigest(), "verdict": "", "insights": ["", "", ""],
            "next_check": ""}


def write_html(bundle, data, insights_path):
    expected = insights_template(data)
    summary = read(insights_path) if insights_path else None
    if summary is not None:
        for key in ("target", "compare", "window", "report_id"):
            if key not in summary or summary[key] != expected[key]:
                raise ValueError(f"Insights and report must share {key}")
        lines = summary.get("insights")
        if not isinstance(lines, list) or len(lines) != 3 or not all(isinstance(s, str) and s.strip() for s in lines):
            raise ValueError("Supply three nonempty insights")
        if not all(isinstance(summary.get(k), str) and summary[k].strip() for k in ("verdict", "next_check")):
            raise ValueError("Insights require verdict and next_check")
    html_path = bundle.with_suffix(".html")
    atomic_write(html_path, render(data, summary))
    return html_path


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    mode = parser.add_mutually_exclusive_group(required=True)
    mode.add_argument("--target", type=version)
    mode.add_argument("--render", type=Path, metavar="REPORT_JSON", help="Render saved report without data services")
    mode.add_argument("--insights-template", type=Path, metavar="REPORT_JSON", help="Print the decision template for this exact snapshot")
    parser.add_argument("--compare", type=version)
    anchor = parser.add_mutually_exclusive_group()
    anchor.add_argument("--since", type=local, help="Fixed first minute (Beijing)")
    anchor.add_argument("--discover-from", type=local, help="Search for the first observed target minute from this time")
    parser.add_argument("--at", type=local, help="Exclusive Beijing cutoff (default: current minute)")
    parser.add_argument("--half-hour-offset", type=int, help="Round cutoff down to :N or :(N+30), e.g. 0 or 28")
    parser.add_argument("--out", type=Path, default=DEFAULT_OUT)
    parser.add_argument("--exclude-device", help="Also show swipe sensitivity excluding this rollout's specified TD device")
    parser.add_argument("--insights", type=Path, help="Validated decision and three insights for this exact window")
    parser.add_argument("--plan", action="store_true", help="Print resolved scope and paths offline without writing")
    args = parser.parse_args()
    try:
        if args.render or args.insights_template:
            if args.plan or args.target or args.compare or args.since or args.at or args.discover_from or args.exclude_device or args.half_hour_offset is not None:
                parser.error("Offline rendering accepts a saved report without collection options")
            if args.insights_template:
                if args.insights:
                    parser.error("--insights is used with --render")
                print(json.dumps(insights_template(read(args.insights_template)), ensure_ascii=False, indent=2))
                return 0
            print(write_html(args.render, read(args.render), args.insights))
            return 0
        if args.target == args.compare:
            parser.error("Target and comparison versions must be distinct")
        return generate(args)
    except (ValueError, OSError, KeyError) as exc:
        parser.exit(2, f"{exc}\n")


if __name__ == "__main__":
    sys.exit(main())
