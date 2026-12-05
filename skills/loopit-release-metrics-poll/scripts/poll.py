#!/usr/bin/env python3
"""Take one read-only Loopit release health snapshot. Times are Beijing local."""

import argparse
import fcntl
import json
import os
import re
import subprocess
import sys
import time
from collections import Counter
from concurrent.futures import ThreadPoolExecutor
from datetime import datetime, timedelta, timezone
from itertools import pairwise
from pathlib import Path
from tempfile import NamedTemporaryFile
from urllib.error import HTTPError, URLError
from urllib.parse import urlencode
from urllib.request import Request, urlopen

BJT = timezone(timedelta(hours=8))
ROOT = Path(__file__).resolve().parents[1]
PACKAGE = "com.seedleap.loopitapp"
HOST = "https://sentry-1.sddev.org"
PLATFORMS = ("Android", "iOS")
ANR = (
    "(error.type:ApplicationNotResponding OR error.type:AppNotResponding "
    "OR error.type:AppNotRespondingException OR error.mechanism:ANR "
    "OR error.mechanism:AnrExitReasons OR issue.category:anr)"
)
INVALID = "'','0','null','none','unknown','undefined','(null)','00000000-0000-0000-0000-000000000000'"


def local(value):
    dt = datetime.fromisoformat(value)
    dt = dt.replace(tzinfo=BJT) if dt.tzinfo is None else dt.astimezone(BJT)
    if dt.second or dt.microsecond:
        raise ValueError("Use whole minutes for observation boundaries")
    return dt


def utc(dt):
    return dt.astimezone(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")


def timestamp(dt):
    return dt.strftime("%Y-%m-%d %H:%M:%S")


def ratio(n, d, scale=100):
    return round(scale * n / d, 6) if d else None


def _async_td(sql, token):
    def request(endpoint, params, body=None):
        req = Request(
            "https://tea-open.loopit.me/open/" + endpoint + "?" + urlencode({"token": token, **params}),
            data=urlencode(body).encode() if body is not None else None,
        )
        try:
            with urlopen(req, timeout=45) as response:
                return response.read().decode()
        except OSError as err:
            raise RuntimeError(
                f"ThinkData {endpoint} failed ({type(err).__name__}, HTTP {getattr(err, 'code', 'unknown')})"
            ) from None

    def result(endpoint, params, body=None):
        meta = json.loads(request(endpoint, params, body))
        if meta.get("return_code") != 0:
            raise RuntimeError(f"ThinkData {endpoint} returned code {meta.get('return_code')}")
        return meta["data"]

    job = result("submit-sql", {}, {"sql": sql, "format": "json", "pageSize": 5000})
    params = {"taskId": job["taskId"]}
    deadline = time.monotonic() + 600
    while time.monotonic() < deadline:
        status = result("sql-task-info", params)
        if status["status"] == "FINISHED":
            stat = status["resultStat"]
            rows = []
            for page in range(stat["pageCount"]):
                payload = request("sql-result-page", {**params, "pageId": page})
                for line in payload.splitlines():
                    if line.strip():
                        row = json.loads(line)
                        rows.append(row if isinstance(row, dict) else dict(zip(stat["headers"], row, strict=True)))
            if len(rows) != stat["rowCount"]:
                raise RuntimeError("Incomplete ThinkData asynchronous result")
            return rows
        if status["status"] in {"FAILED", "CANCELLED", "CANCELED"}:
            raise RuntimeError("ThinkData asynchronous query " + status["status"])
        time.sleep(3)
    raise RuntimeError("ThinkData asynchronous query did not finish within 10 minutes")


def query_td(sql):
    token = os.environ.get("TEA_OPEN_TOKEN")
    if not token:
        raise RuntimeError("ThinkData requires TEA_OPEN_TOKEN in the environment")
    req = Request(
        "https://tea-open.loopit.me/querySql?" + urlencode({"token": token}),
        data=urlencode({"sql": sql, "format": "json", "timeoutSeconds": 90}).encode(),
    )
    try:
        with urlopen(req, timeout=105) as response:
            lines = response.read().decode().splitlines()
    except OSError as err:
        if (isinstance(err, HTTPError) and err.code in (502, 503, 504)
                or isinstance(err, TimeoutError)
                or isinstance(err, URLError) and isinstance(err.reason, TimeoutError)):
            return _async_td(sql, token)
        raise RuntimeError(
            f"ThinkData request failed ({type(err).__name__}, HTTP {getattr(err, 'code', 'unknown')})"
        ) from None
    meta, *rows = [json.loads(line) for line in lines if line.strip()]
    if meta.get("return_code") != 0:
        raise RuntimeError(
            f"ThinkData {meta.get('return_code')}: {str(meta.get('return_message', '')).replace(token, '[redacted]')[:400]}"
        )
    headers = meta["data"]["headers"]
    return [dict(zip(headers, row, strict=True)) for row in rows]


def business(name, windows, versions, cutoff):
    first = min(a for a, _ in windows.values())
    anchor_day = first.replace(hour=0, minute=0)
    sql = (
        (ROOT / "references" / (name + ".sql"))
        .read_text()
        .format(
            windows=", ".join(
                f"('{k}',timestamp '{timestamp(a)}',timestamp '{timestamp(b)}')"
                for k, (a, b) in windows.items()
            ),
            versions=",".join(f"'{v}'" for v in versions),
            invalid=INVALID,
            anchor_day=timestamp(anchor_day),
            cutoff=timestamp(cutoff),
            part_lo=(first.date() - timedelta(days=2)).isoformat(),
            part_hi=(cutoff.date() + timedelta(days=1)).isoformat(),
        )
    )
    return {"sql": sql, "rows": query_td(sql)}


def sentry(endpoint, start, end, params):
    path = f"organizations/seedleap/{endpoint}/?" + urlencode(
        [
            ("project", 4),
            ("environment", "production"),
            ("start", utc(start)),
            ("end", utc(end)),
        ]
        + params
    )
    env = dict(os.environ, SENTRY_URL=HOST, SENTRY_HOST="sentry-1.sddev.org")
    proc = subprocess.run(
        ["sentry", "api", path, "--method", "GET", "--json"],
        env=env,
        check=False,
        capture_output=True,
        text=True,
        timeout=90,
    )
    if proc.returncode:
        # Keep CLI authentication diagnostics and headers out of the snapshot.
        raise RuntimeError(
            f"Sentry GET {endpoint} failed (CLI status {proc.returncode})"
        )
    return json.loads(proc.stdout)


def events(start, end, dataset, query, fields):
    result = sentry(
        "events",
        start,
        end,
        [("dataset", dataset), ("query", query), ("per_page", 100)]
        + [("field", f) for f in fields],
    )["data"]
    if len(result) >= 100:
        raise RuntimeError(f"Sentry {dataset} grouped response hit its 100-row limit")
    return result


def cuts(windows):
    dates = sorted({dt for interval in windows.values() for dt in interval})
    for start, end in pairwise(dates):
        while start < end:
            stop = min(start + timedelta(hours=12), end)
            yield start, stop
            start = stop


def stability(windows, versions, previous_map):
    chunks = list(cuts(windows))
    if not chunks:
        return {"builds": {}, "parts": []}
    start, end = chunks[0][0], chunks[-1][1]
    inventory = set()
    for a, b in chunks:
        groups = sentry(
            "sessions",
            a,
            b,
            [
                ("groupBy", "release"),
                ("field", "sum(session)"),
                ("interval", "1h"),
                ("per_page", 400),
            ],
        )["groups"]
        if len(groups) >= 400:
            raise RuntimeError("Sentry release inventory reached its group limit")
        for group in groups:
            release = group["by"]["release"] or ""
            if any(release.startswith(f"{PACKAGE}@{v}+") for v in versions):
                inventory.add(release)

    build_map = {}

    def identify(a, b, query):
        for dataset in ("errors", "transactions"):
            for row in events(a, b, dataset, query, ["release", "os.name", "count()"]):
                key, platform = row["release"], row["os.name"]
                if key in inventory and platform in PLATFORMS:
                    if key in build_map and platform != build_map[key]:
                        raise RuntimeError(f"Conflicting platforms for {key}")
                    build_map[key] = platform

    for v in versions:
        identify(start, end, f"release:{PACKAGE}@{v}+*")
    for release in sorted(inventory - build_map.keys()):
        if previous_map.get(release) in PLATFORMS:
            build_map[release] = previous_map[release]
        else:
            identify(start - timedelta(days=14), end, f'release:"{release}"')
    missing = inventory - build_map.keys()
    if missing:
        raise RuntimeError(f"Unmapped Sentry builds: {', '.join(sorted(missing))}")

    def collect(job):
        a, b, name, key = job
        if name == "session":
            response = sentry(
                "sessions",
                a,
                b,
                [
                    ("query", f'release:["{key}"]'),
                    ("groupBy", "session.status"),
                    ("field", "sum(session)"),
                    ("interval", "1m"),
                    ("per_page", 8),
                ],
            )
            if (
                response["start"] != utc(a)
                or response["end"] != utc(b)
                or len(response["groups"]) >= 8
            ):
                raise RuntimeError(f"Incomplete Sentry session window for {key}")
            counts = {
                g["by"]["session.status"]: g["totals"]["sum(session)"]
                for g in response["groups"]
            }
            return {
                "from": a.isoformat(),
                "until": b.isoformat(),
                "release": key,
                "session_status": counts,
            }
        query = f"os.name:Android release:{PACKAGE}@{key}+* {ANR}"
        rows = events(a, b, "errors", query, ["app.in_foreground", "count()"])
        return {
            "from": a.isoformat(),
            "until": b.isoformat(),
            "version": key,
            "anr_events": rows,
        }

    jobs = [
        (a, b, kind, key)
        for a, b in chunks
        for kind, keys in (("session", sorted(inventory)), ("anr", versions))
        for key in keys
    ]
    with ThreadPoolExecutor(max_workers=5) as pool:
        parts = list(pool.map(collect, jobs))
    return {"builds": build_map, "parts": parts}


def summarize(snapshot, windows, exp_windows, versions):
    results = []
    receipts = snapshot["sources"]
    for name, (a, b) in exp_windows.items():
        for version in versions:
            for os_name in PLATFORMS:
                row = {"window": name, "version": version, "os": os_name}
                if "exposure" in receipts:
                    data = next(
                        (
                            r
                            for r in receipts["exposure"]["rows"]
                            if (r["win"], r["version"], r["os"])
                            == (name, version, os_name)
                        ),
                        {},
                    )
                    ok, exp = data.get("ok", 0), data.get("exp", 0)
                    row["exposure"] = {"ok": ok, "exp": exp, "pct": ratio(ok, exp)}
                    for field in ("users", "devices"):
                        if field in data or not exp:
                            row["exposure"][field] = data.get(field, 0)
                if name in windows and "login" in receipts:
                    data = next(
                        (
                            r
                            for r in receipts["login"]["rows"]
                            if (r["win"], r["version"], r["os"])
                            == (name, version, os_name)
                        ),
                        {},
                    )
                    ok, n = data.get("login_ok", 0), data.get("installs", 0)
                    row["login"] = {"ok": ok, "installs": n, "pct": ratio(ok, n)}
                if name in windows and "sentry" in receipts:
                    s = receipts["sentry"]
                    statuses = Counter()
                    anrs = Counter()
                    for part in s["parts"]:
                        if (
                            part["from"] < a.isoformat()
                            or part["until"] > b.isoformat()
                        ):
                            continue
                        build = part.get("release", "")
                        if (
                            build.startswith(f"{PACKAGE}@{version}+")
                            and s["builds"].get(build) == os_name
                        ):
                            statuses.update(part["session_status"])
                        if part.get("version") == version and os_name == "Android":
                            for r in part["anr_events"]:
                                anrs[str(r["app.in_foreground"]).lower()] += r[
                                    "count()"
                                ]
                    n = sum(statuses.values())
                    row["crash"] = {
                        "crashed": statuses["crashed"],
                        "sessions": n,
                        "pct": ratio(statuses["crashed"], n),
                    }
                    if os_name == "Android":
                        row["anr"] = {
                            "foreground": anrs["true"],
                            "background": anrs["false"],
                            "unknown": sum(anrs.values())
                            - anrs["true"]
                            - anrs["false"],
                            "foreground_per_10k": ratio(anrs["true"], n, 10000),
                        }
                results.append(row)
    return results


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--target", required=True)
    parser.add_argument("--compare")
    parser.add_argument(
        "--at", type=local, help="Exclusive cutoff, e.g. '2026-11-26 15:49'"
    )
    parser.add_argument(
        "--since", type=local, help="Override previous successful cutoff"
    )
    parser.add_argument(
        "--out", type=Path, default=Path.home() / ".local/share/loopit-release-polls"
    )
    args = parser.parse_args(argv)
    versions = [v for v in (args.target, args.compare) if v]
    if len(set(versions)) != len(versions) or any(
        not re.fullmatch(r"\d+\.\d+\.\d+", v) for v in versions
    ):
        parser.error("Use distinct numeric x.y.z versions")
    cutoff = args.at or datetime.now(BJT).replace(second=0, microsecond=0)
    if cutoff > datetime.now(BJT) or (args.since and args.since >= cutoff):
        parser.error("Use a past/current cutoff and an earlier --since")
    folder = args.out.expanduser().resolve() / "_vs_".join(versions)
    folder.mkdir(parents=True, exist_ok=True)
    stamp = cutoff.strftime("%Y%m%d-%H%M")
    with (folder / ".poll.lock").open("a") as lock:
        fcntl.flock(lock, fcntl.LOCK_EX)
        complete_path = folder / (stamp + ".json")
        partial_path = folder / (stamp + ".partial.json")
        def matches_pair(snap):
            return snap.get("target") == args.target and snap.get("compare") == args.compare

        previous = {}
        for candidate in sorted(folder.glob("????????-????.json"), reverse=True):
            if candidate.stem >= stamp:
                continue
            data = json.loads(candidate.read_text())
            if (matches_pair(data) and not data.get("errors")
                    and local(data["cutoff"]).strftime("%Y%m%d-%H%M") == candidate.stem):
                previous = data
                break
        since = args.since or (local(previous["cutoff"]) if previous else None)
        day = cutoff.replace(hour=0, minute=0)
        windows = {"day": (day, cutoff)}
        if since:
            windows["since"] = (since, cutoff)
        hour = cutoff.replace(minute=0)
        exp_windows = dict(windows, last_hour=(hour - timedelta(hours=1), hour))
        if hour < cutoff:
            exp_windows["current_hour"] = (hour, cutoff)
        snapshot = {
            "target": args.target,
            "compare": args.compare,
            "cutoff": cutoff.isoformat(),
            "queried_at": datetime.now(BJT).isoformat(),
            "windows": {
                k: [a.isoformat(), b.isoformat()] for k, (a, b) in exp_windows.items()
            },
            "sources": {},
            "errors": {},
            "source_checked_at": {},
        }
        saved_path = complete_path if complete_path.exists() else partial_path
        if saved_path.exists():
            saved = json.loads(saved_path.read_text())
            if (not matches_pair(saved) or saved.get("cutoff") != snapshot["cutoff"]
                    or saved.get("windows") != snapshot["windows"]):
                parser.error("Snapshot exists for a different version pair or window; use a distinct --out")
            needed = {"exposure", "login", "sentry"}
            if saved_path == complete_path:
                if saved.get("errors") or not needed.issubset(saved.get("sources", {})):
                    parser.error("Completed snapshot is incomplete; use a distinct --out to re-query")
                print(complete_path)
                return 0
            for name in needed:
                if name in saved.get("sources", {}) and name not in saved.get("errors", {}):
                    snapshot["sources"][name] = saved["sources"][name]
                    snapshot["source_checked_at"][name] = (
                        saved.get("source_checked_at", {}).get(name) or saved.get("queried_at")
                    )
        with ThreadPoolExecutor(max_workers=3) as pool:
            jobs = {}
            for name, selected in (("exposure", exp_windows), ("login", windows)):
                if name not in snapshot["sources"]:
                    jobs[name] = pool.submit(business, name, selected, versions, cutoff)
            if "sentry" not in snapshot["sources"]:
                builds = previous.get("sources", {}).get("sentry", {}).get("builds", {})
                jobs["sentry"] = pool.submit(stability, windows, versions, builds)
            for source, job in jobs.items():
                try:
                    snapshot["sources"][source] = job.result()
                    snapshot["source_checked_at"][source] = datetime.now(BJT).isoformat()
                except (
                    ValueError,
                    KeyError,
                    OSError,
                    RuntimeError,
                    subprocess.TimeoutExpired,
                ) as err:
                    snapshot["errors"][source] = str(err)
        snapshot["metrics"] = summarize(snapshot, windows, exp_windows, versions)
        path = folder / (stamp + (".partial.json" if snapshot["errors"] else ".json"))
        with NamedTemporaryFile("w", dir=folder, delete=False) as fp:
            json.dump(snapshot, fp, ensure_ascii=False, indent=2)
        Path(fp.name).replace(path)
    print(path)
    if snapshot["errors"]:
        print(json.dumps(snapshot["errors"], ensure_ascii=False), file=sys.stderr)
        return 1
    return 0


if __name__ == "__main__":
    sys.exit(main())
