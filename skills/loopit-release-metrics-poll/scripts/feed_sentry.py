"""Read indexed production feed transactions and faults in an explicit release window."""

import json
import math
import re
import subprocess
from concurrent.futures import ThreadPoolExecutor, as_completed

from poll import ANR, PACKAGE, PLATFORMS, events

ARMS = ("v2", "v1", "unknown")
TAGS = ("control_plane_version", "control_plane")
FEED = "transaction:native_feed_page_load transaction.duration:>0"
COUNT = "count()"
ROOT_P95 = "p95(transaction.duration)"
WATCHDOG = "error.type:WatchdogTermination"
MILESTONES = {"visible": "visible", "interactive": "interactable"}
READ_ERRORS = (OSError, RuntimeError, ValueError, KeyError, TypeError, subprocess.TimeoutExpired)


def _arm(pair):
    version, mode = (str(value or "").strip().lower() for value in pair)
    mapped = {"legacy": "v1", "unified": "v2"}.get(mode)
    if version and version not in ("v1", "v2"):
        return "unknown"
    if mode and (mapped is None or (version and mapped != version)):
        return "unknown"
    return version or mapped or "unknown"


def _pair(row):
    return tuple(row[tag] for tag in TAGS)


def _arm_filter(pairs):
    # Compute the percentile across the union on the server. Group percentiles
    # or user counts cannot be added across missing, legacy and dual tag forms.
    clauses = []
    for pair in pairs:
        terms = [
            f"{tag}:{json.dumps(value)}" if value else f"!has:{tag}"
            for tag, value in zip(TAGS, pair, strict=True)
        ]
        clauses.append("(" + " ".join(terms) + ")")
    return "(" + " OR ".join(clauses) + ")"


def _read(start, end, dataset, query, fields):
    for attempt in range(2):
        try:
            return events(start, end, dataset, query, fields)
        except (OSError, RuntimeError, subprocess.TimeoutExpired):
            if attempt:
                raise


def _single(rows):
    if not rows:
        return {COUNT: 0}
    if len(rows) != 1:
        raise ValueError("Expected a single Sentry aggregate")
    return rows[0]


def _above(metric, ms):
    return f"count_if({metric},greater,{ms})"


def _quantile(start, end, row, query, metric):
    """Verify the nearest-rank P95 to the next integer ms in one final receipt."""
    p95 = f"p95({metric})"
    maximum = f"max({metric})"
    tail = _above(metric, 30000)
    fields = [COUNT, p95, maximum, ROOT_P95, tail]
    probes = []
    # Measurement and root P95 have different clocks. Keep the root's indexed
    # estimate from the exact same reply as the milestone threshold counts.
    for _ in range(15):
        thresholds = [_above(metric, value) for value in probes]
        data = _single(_read(start, end, "transactions", query, fields + thresholds))
        samples = data[COUNT]
        if not samples:
            return dict(row, samples=0, p95_ms=None, root_p95_ms=None, over_30s=0, p95_method="no_samples")
        high_bound = math.ceil(data[maximum])
        rank = (95 * samples + 99) // 100
        greater_limit = samples - rank
        below = [v for v in probes if data[_above(metric, v)] > greater_limit]
        above = [v for v in probes if data[_above(metric, v)] <= greater_limit]
        low = max(below, default=-1)
        high = min(above, default=high_bound)
        # The maximum and bounds must come from this reply; samples can arrive
        # late between the initial aggregate and a later threshold request.
        if high - low <= 1:
            return dict(
                row,
                samples=samples,
                p95_ms=high,
                root_p95_ms=data[ROOT_P95],
                over_30s=data[tail],
                p95_method="nearest_rank_ceiling_ms",
            )
        probes = {round(low + (high - low) * i / 8) for i in range(9)}
        hint = math.ceil(data[p95])
        probes.update((hint - 1, hint))
        probes = sorted(v for v in probes if v >= 0 and low <= v <= high)
    raise ValueError("Sentry P95 threshold did not converge in this window")


def _milestone_jobs(jobs, start, end, version, os_name, arm, query, stages=MILESTONES):
    for stage in stages:
        field = MILESTONES[stage]
        metric = f"measurements.native_feed_{field}_ms"
        scoped = f"{query} loopit_nf_reached_{field}_tag:true has:{metric} {metric}:>=0"
        row = {"version": version, "os": os_name, "arm": arm, "stage": stage}
        key = f"sentry_load/{version}/{os_name}/{arm}/{stage}"
        jobs[key] = (_quantile, (start, end, row, scoped, metric))


def collect(target, compare, start, end):
    """Return independently recoverable sections and a per-query error ledger."""
    versions = [v for v in (target, compare) if v is not None]
    if (
        not target
        or len(set(versions)) != len(versions)
        or any(not re.fullmatch(r"\d+\.\d+\.\d+", v) for v in versions)
    ):
        raise ValueError("Expected distinct numeric release versions")
    if any(d.utcoffset() is None for d in (start, end)) or start >= end:
        raise ValueError("Expected an increasing timezone-aware release window")

    sections = {name: [] for name in ("sentry_load", "sentry_faults", "sentry_watchdog", "sentry_tail")}
    errors = {}
    jobs = {}
    for version in versions:
        release = f"release:{PACKAGE}@{version}+*"
        for os_name in PLATFORMS:
            scope = f"{release} os.name:{os_name}"
            _milestone_jobs(jobs, start, end, version, os_name, "all", f"{scope} {FEED}")
            metric = "measurements.game_open_to_ready_ms"
            query = f"{scope} transaction:webview_loading_time_v2 transaction.duration:>=0 has:{metric} {metric}:>=0"
            row = dict(version=version, os=os_name, arm="all", stage="t0_t8")
            jobs[f"sentry_load/{version}/{os_name}/all/t0_t8"] = (_quantile, (start, end, row, query, metric))
        query = f"{release} os.name:iOS {WATCHDOG}"
        jobs[f"sentry_watchdog/{version}"] = (
            _read,
            (start, end, "errors", query, ["release", COUNT, "count_unique(user)"]),
        )

    android = f"release:{PACKAGE}@{target}+* os.name:Android"
    feed = f"{android} {FEED}"
    key = "sentry_load/container_tags"
    try:
        pairs = [_pair(row) for row in _read(start, end, "transactions", feed, [*TAGS, COUNT])]
    except READ_ERRORS as exc:
        errors[key] = str(exc)
        errors["sentry_tail/v2"] = "Container tag inventory unavailable"
    else:
        for arm in ARMS:
            matching = [p for p in pairs if _arm(p) == arm]
            if not matching:
                for stage in MILESTONES:
                    sections["sentry_load"].append(
                        dict(
                            version=target,
                            os="Android",
                            arm=arm,
                            stage=stage,
                            samples=0,
                            p95_ms=None,
                            root_p95_ms=None,
                            over_30s=0,
                            p95_method="no_samples",
                        )
                    )
                if arm == "v2":
                    sections["sentry_tail"].append(
                        dict(
                            version=target,
                            os="Android",
                            arm=arm,
                            samples=0,
                            root_p95_ms=None,
                            root_max_ms=None,
                        )
                    )
                continue
            scope = f"{feed} {_arm_filter(matching)}"
            _milestone_jobs(jobs, start, end, target, "Android", arm, scope)
            if arm == "v2":
                query = f"{scope} loopit_nf_reached_interactable_tag:true measurements.native_feed_interactable_ms:>30000"
                jobs["sentry_tail/v2"] = (
                    _read,
                    (
                        start,
                        end,
                        "transactions",
                        query,
                        [COUNT, ROOT_P95, "max(transaction.duration)"],
                    ),
                )

    jobs["sentry_faults/fatal_or_unhandled_events"] = (
        _read,
        (start, end, "errors", f"{android} (level:fatal OR error.unhandled:true)", [*TAGS, COUNT]),
    )
    jobs["sentry_faults/anr"] = (
        _read,
        (start, end, "errors", f"{android} {ANR}", [*TAGS, "app.in_foreground", COUNT]),
    )
    faults = {
        arm: dict(
            version=target,
            os="Android",
            arm=arm,
            fatal_or_unhandled_events=None,
            anr_foreground=None,
            anr_background=None,
            anr_unknown=None,
        )
        for arm in ARMS
    }
    with ThreadPoolExecutor(max_workers=5) as pool:
        futures = {pool.submit(fn, *args): key for key, (fn, args) in jobs.items()}
        for fut in as_completed(futures):
            key = futures[fut]
            section, dimension, *_ = key.split("/")
            try:
                result = fut.result()
                if section == "sentry_load":
                    sections[section].append(result)
                elif section == "sentry_watchdog":
                    records = [
                        dict(
                            version=dimension,
                            os="iOS",
                            release=r["release"],
                            events=r[COUNT],
                            users=r["count_unique(user)"],
                        )
                        for r in result
                    ]
                    sections[section].extend(
                        records or [dict(version=dimension, os="iOS", release=None, events=0, users=0)]
                    )
                elif section == "sentry_tail":
                    r = _single(result)
                    n = r[COUNT]
                    sections[section].append(
                        dict(
                            version=target,
                            os="Android",
                            arm="v2",
                            samples=n,
                            root_p95_ms=r[ROOT_P95] if n else None,
                            root_max_ms=r["max(transaction.duration)"] if n else None,
                        )
                    )
                else:
                    fields = (
                        ["anr_foreground", "anr_background", "anr_unknown"]
                        if dimension == "anr"
                        else [dimension]
                    )
                    counts = {arm: dict.fromkeys(fields, 0) for arm in ARMS}
                    for r in result:
                        field = dimension
                        if dimension == "anr":
                            fg = str(r["app.in_foreground"]).lower()
                            field = {"true": "anr_foreground", "false": "anr_background"}.get(
                                fg, "anr_unknown"
                            )
                        counts[_arm(_pair(r))][field] += r[COUNT]
                    for arm in ARMS:
                        faults[arm].update(counts[arm])
            except READ_ERRORS as exc:
                errors[key] = str(exc)
    sections["sentry_faults"] = list(faults.values())
    for rows in sections.values():
        rows.sort(
            key=lambda r: (
                versions.index(r["version"]),
                r["os"],
                r.get("arm", ""),
                r.get("stage", ""),
                r.get("release") or "",
            )
        )
    return {"sections": sections, "errors": dict(sorted(errors.items()))}
