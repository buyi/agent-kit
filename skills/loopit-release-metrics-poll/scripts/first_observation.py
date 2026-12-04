#!/usr/bin/env python3
"""Find the target release's first observed minute inside an explicit Beijing search window."""

import argparse
from concurrent.futures import ThreadPoolExecutor
from datetime import datetime, timedelta
import json
import re
import subprocess
import sys

import poll


def _td_first(version, start, end):
    sql = f"""WITH events AS (
      SELECT "$part_event" AS event, "#os" AS os,
             date_add('second', cast((8-coalesce("#zone_offset",0))*3600 AS bigint),
                      "#event_time") AS beijing
      FROM v_event_3
      WHERE "$part_date" BETWEEN '{start.date() - timedelta(days=2)}' AND '{end.date() + timedelta(days=1)}'
        AND "$part_event" IN ('ta_app_install','p_exp') AND "#app_version"='{version}'
        AND "#os" IN ('Android','iOS') AND "#bundle_id"='{poll.PACKAGE}'
        AND lower(cast("#simulator" AS varchar))='false'
        AND coalesce(lower(app_environment),'') NOT IN ('development','test','staging')
    ) SELECT event, os, cast(min(beijing) AS varchar) AS first_bjt, count(*) AS events
      FROM events
      WHERE beijing >= timestamp '{poll.timestamp(start)}' AND beijing < timestamp '{poll.timestamp(end)}'
      GROUP BY 1,2"""
    rows = poll.query_td(sql)
    first = min((datetime.fromisoformat(r["first_bjt"]).replace(tzinfo=poll.BJT) for r in rows), default=None)
    return {"first": first.isoformat() if first else None, "rows": rows, "sql": sql}


def _sentry_first(version, start, end):
    prefix = f"{poll.PACKAGE}@{version}+"
    for a, b in poll.cuts({"search": (start, end)}):
        # Keep inventory and exact-release queries on the same boundaries.
        # Hour-sized buckets can round an unaligned search start or cutoff.
        interval = "1m" if a.minute or b.minute else "1h"
        inventory_data = poll.sentry("sessions", a, b, [
            ("groupBy", "release"), ("field", "sum(session)"), ("interval", interval), ("per_page", 400),
        ])
        if inventory_data["start"] != poll.utc(a) or inventory_data["end"] != poll.utc(b):
            raise RuntimeError("Sentry release inventory did not cover the requested exact window")
        inventory = inventory_data["groups"]
        if len(inventory) >= 400:
            raise RuntimeError("Sentry release inventory reached its group limit")
        releases = sorted({group["by"]["release"] for group in inventory
                           if (group["by"]["release"] or "").startswith(prefix)
                           and group["totals"]["sum(session)"]})
        if not releases:
            continue

        field = "sum(session)"
        query = "release:[" + ",".join(json.dumps(release) for release in releases) + "]"
        data = poll.sentry("sessions", a, b, [
            ("query", query), ("groupBy", "release"), ("field", field),
            ("interval", "1m"), ("per_page", 400),
        ])
        if data["start"] != poll.utc(a) or data["end"] != poll.utc(b) or len(data["groups"]) >= 400:
            raise RuntimeError("Incomplete Sentry first-session window")
        times = data["intervals"]
        minutes = (b - a) // timedelta(minutes=1)
        if times != [poll.utc(a + timedelta(minutes=i)) for i in range(minutes)]:
            raise RuntimeError("Sentry first-session response is missing or reorders minute buckets")
        first_by_release = {}
        for g in data["groups"]:
            release = g["by"]["release"]
            series = g["series"][field]
            if release in first_by_release or release not in releases or len(series) != len(times):
                raise RuntimeError("Incomplete Sentry release minute series")
            if any(not isinstance(n, (int, float)) or n < 0 for n in series):
                raise RuntimeError("Sentry first-session minute series contains an unmeasured count")
            first = next((stamp for stamp, n in zip(times, series) if n > 0), None)
            if first is None or not g["totals"][field]:
                raise RuntimeError(f"No confirmed first session minute for inventoried release {release}")
            dt = datetime.fromisoformat(first.replace("Z", "+00:00")).astimezone(poll.BJT)
            first_by_release[release] = dt.isoformat()
        missing = set(releases) - first_by_release.keys()
        if missing:
            raise RuntimeError("Missing Sentry minute groups for inventoried releases: " + ", ".join(sorted(missing)))
        return {"first": min(first_by_release.values()), "first_minute_by_release_in_chunk": first_by_release,
                "chunk": [a.isoformat(), b.isoformat()]}
    return {"first": None}


def discover(target, start, end):
    if not re.fullmatch(r"\d+\.\d+\.\d+", target):
        raise ValueError("Use a numeric x.y.z target version")
    start, end = poll.local(start.isoformat()), poll.local(end.isoformat())
    if end <= start or end > datetime.now(poll.BJT):
        raise ValueError("Use an earlier search start and a past/current cutoff")
    sources, errors = {}, {}
    with ThreadPoolExecutor(max_workers=2) as pool:
        jobs = {name: pool.submit(fn, target, start, end)
                for name, fn in (("td", _td_first), ("sentry", _sentry_first))}
        for name, job in jobs.items():
            try:
                sources[name] = job.result()
            except (ValueError, KeyError, OSError, RuntimeError, subprocess.TimeoutExpired) as err:
                errors[name] = str(err)
    firsts = [datetime.fromisoformat(s["first"]) for s in sources.values() if s.get("first")]
    minute = min(firsts).replace(second=0, microsecond=0) if firsts and not errors else None
    return {
        "target": target, "window": [start.isoformat(), end.isoformat()],
        "first_minute": minute.isoformat() if minute else None,
        "definition": "Earliest observed TD real-device install/exposure for the production bundle or Sentry production "
                      "session for the exact package/version within this search window. Distribution channel is unverified.",
        "sources": sources, "errors": errors,
    }


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--target", required=True)
    parser.add_argument("--from", dest="start", required=True, type=poll.local, help="Inclusive search start")
    parser.add_argument("--at", required=True, type=poll.local, help="Exclusive search cutoff")
    args = parser.parse_args()
    try:
        result = discover(args.target, args.start, args.at)
    except ValueError as err:
        parser.error(str(err))
    print(json.dumps(result, ensure_ascii=False, indent=2))
    return 1 if result["errors"] else 0


if __name__ == "__main__":
    sys.exit(main())
