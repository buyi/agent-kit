#!/usr/bin/env python3
"""Correlate one Android native_feed_page_load original with one TD exposure."""
import argparse
import hashlib
import json
import math
import os
import re
import subprocess
import sys
from datetime import datetime, timedelta
from pathlib import Path
from tempfile import NamedTemporaryFile

from feed_sentry import _arm
from poll import BJT, HOST, PACKAGE, local, query_td, timestamp

ROOT_NAME = "native_feed_page_load"
STATUSES = {
    "p_exp": "EXP",
    "p_exp_ok": "OK",
    "p_leave": "leave",
    "p_beh": "p_beh",
    "p_play": "play",
}
OK_SOURCES = {"h5_assets_critical_loaded", "h5_interactive", "legacy_interactive", "native_visual_ready"}
REASONS = {
    "assets_critical_signal",
    "document_readiness_signal",
    "timingFlushed_bridge",
    "timingFlushed_backfill",
    "late_flush_timeout",
    "collect_timeout",
    "page_leave",
    "first_ready",
    "appearance",
    "pagehide_before_ready",
    "interactive",
}
GATES = {
    "awaiting_h5_assets_critical_loaded",
    "legacy_interactive_not_ready",
    "generation_mismatch",
    "token_mismatch",
    "stale_generation_rollback",
}
LIMITS = [
    "TD endpoints use the exposure's device, distinct ID, account, work and view. The Sentry installation and TD device have different identifier namespaces.",
    "Only this Sentry original's retained breadcrumbs are inspected. Absence cannot prove a bridge message was never sent. A trusted source, a relative milestone and a recorded TD OK are separate observations.",
    "H5 document IDs and native navigation IDs have different namespaces. Stage and receipt clocks do not establish what appeared on screen.",
]


def _id(value):
    s = str(value).strip() if value is not None else ""
    return (
        s
        if s.lower()
        not in {
            "",
            "null",
            "(null)",
            "none",
            "unknown",
            "undefined",
            "[filtered]",
            "[redacted]",
            "00000000-0000-0000-0000-000000000000",
        }
        else None
    )


def _owner(value):
    s = _id(value)
    return s if s and s != "0" else None


def _digest(value):
    return hashlib.sha256(str(value).encode()).hexdigest() if _id(value) else None


def _label(value, allowed):
    return value if value in allowed else ("other" if value else None)


def _ms(value):
    if isinstance(value, (int, float)) and math.isfinite(value):
        return round(value * 1000)
    if not isinstance(value, str):
        return None
    try:
        d = datetime.fromisoformat(value.replace("Z", "+00:00"))
        return round(d.timestamp() * 1000) if d.utcoffset() is not None else None
    except ValueError:
        return None


def _number(value):
    if isinstance(value, bool) or value is None:
        return None
    try:
        n = float(value)
        return n if math.isfinite(n) else None
    except (ValueError, TypeError, OverflowError):
        return None


def _bool(value):
    return {"true": True, "false": False, "1": True, "0": False}.get(str(value).lower())


def original(eid):
    proc = subprocess.run(
        ["sentry", "api", f"projects/seedleap/loopit-mobile/events/{eid}/", "--method", "GET", "--json"],
        env=dict(os.environ, SENTRY_URL=HOST, SENTRY_HOST="sentry-1.sddev.org"),
        capture_output=True,
        text=True,
        timeout=90,
    )
    if proc.returncode:
        raise RuntimeError("Sentry original unavailable")
    return json.loads(proc.stdout)


def _scope(event, eid, version):
    tags = {r["key"]: r.get("value") for r in event.get("tags") or []}
    ctx = event.get("contexts") or {}
    root = (ctx.get("trace") or {}).get("data") or {}
    wv = ctx.get("webview_runtime") or {}
    release = event.get("release")
    if isinstance(release, dict):
        release = release.get("version")
    gen = _id(wv.get("loadGeneration"))
    arm = _arm((tags.get("control_plane_version"), tags.get("control_plane")))
    runtime_pair = (root.get("control_plane_version"), root.get("control_plane"))
    checks = {
        "event_id": event.get("eventID") == eid,
        "native_root": event.get("type") == "transaction"
        and event.get("title") == ROOT_NAME
        and tags.get("transaction") == ROOT_NAME
        and bool(_id(root.get("plt_trace_id"))),
        "production_android": tags.get("environment") == "production" and tags.get("os.name") == "Android",
        "target_release": isinstance(release, str)
        and tags.get("release") == release
        and bool(re.fullmatch(re.escape(f"{PACKAGE}@{version}+") + r"[\w.-]+", release)),
        "known_engine": arm in ("v1", "v2") and (not any(runtime_pair) or _arm(runtime_pair) == arm),
        "account": bool(_owner((event.get("user") or {}).get("id"))),
        "view": bool(_id(wv.get("viewId"))) and _id(wv["viewId"]) == _id(tags.get("view_id")),
        "work": bool(_id(wv.get("projectId")))
        and _id(wv["projectId"]) == _id(root.get("project_id"))
        and (not tags.get("game_project_id") or tags["game_project_id"] == wv["projectId"]),
        "physical_webview": bool(_id(wv.get("webViewId")))
        and _id(wv["webViewId"]) == _id(root.get("web_view_id")),
        "generation": bool(gen and re.fullmatch(r"\d+", gen)) and gen == _id(root.get("load_generation")),
        "root_clock": _ms(event.get("startTimestamp")) is not None
        and _ms(event.get("endTimestamp")) is not None,
    }
    failed = [k for k, ok in checks.items() if not ok]
    if failed:
        return None, failed
    return (
        dict(
            view=_id(wv["viewId"]),
            work=_id(wv["projectId"]),
            account=_id(event["user"]["id"]),
            webview=_id(wv["webViewId"]),
            generation=gen,
            nav=root.get("navigation_id"),
            token=wv.get("renderLoadToken"),
            trace=root["plt_trace_id"],
            arm=arm,
            release=release,
            start=_ms(event["startTimestamp"]),
            end=_ms(event["endTimestamp"]),
        ),
        [],
    )


def _events_sql(scope, start, end):
    def literal(value):
        return "'" + value.replace("'", "''") + "'"

    # A narrow exact view/work/account query; the report never stores this SQL or the raw identifiers.
    return f"""SELECT "$part_event" ev, lower(trim(cast(event_type as varchar))) kind,
        cast("#device_id" as varchar) device, cast("#distinct_id" as varchar) distinct_id,
        try_cast(td_track_t as bigint) t, date_diff('millisecond',timestamp '1970-01-01',cast("#server_time" as timestamp)) recv,
        cast("#app_version" as varchar) ver, "#os" os_name, lower(cast("#simulator" as varchar)) sim,
        lower(coalesce(app_environment,'')) env, cast(control_plane_version as varchar) plane_version,
        cast(control_plane as varchar) plane, lower(cast(has_exp_ok as varchar)) leave_ok, exp_ok_source,
        try(json_extract_scalar(raw,'$.load_type')) mode, try_cast("#duration" as double) wait_seconds,
        case when "$part_event"='p_beh' then b_seq end movements,
        try(json_extract_scalar(raw,'$.document_id')) doc, try(json_extract_scalar(raw,'$.native_view_id')) nv,
        try(json_extract_scalar(raw,'$.time_base')) time_base, try(json_extract_scalar(raw,'$.reason')) reason,
        try(json_extract_scalar(raw,'$.current_ready_predicate')) currently_ready,
        try(json_extract_scalar(raw,'$.first_ready_occurred')) first_ready,
        try_cast(json_extract_scalar(raw,'$.time_origin_ms') as double) origin,
        try_cast(json_extract_scalar(raw,'$.occurred_nav_ms') as double) occurred,
        try_cast(json_extract_scalar(raw,'$.assets_critical_nav_ms') as double) critical,
        (date_add('second',cast((8-coalesce("#zone_offset",0))*3600 as bigint),"#event_time") >= timestamp '{timestamp(start)}'
         and date_add('second',cast((8-coalesce("#zone_offset",0))*3600 as bigint),"#event_time") < timestamp '{timestamp(end)}') in_window,
        count(*) over() result_rows
      FROM v_event_3
      WHERE "$part_date" between '{(start.date()-timedelta(days=2)).isoformat()}' and '{(end.date()+timedelta(days=1)).isoformat()}'
        and trim(cast(vid as varchar))={literal(scope["view"])}
        and trim(cast(pid as varchar))={literal(scope["work"])}
        and trim(cast("#account_id" as varchar))={literal(scope["account"])}
        and ("$part_event" in ('p_exp','p_exp_ok','p_leave','p_beh','p_play')
             or ("$part_event"='a_loopit_project_event' and event_type in ('game_startup_diagnostic','game_ready')))"""


def _callback_rows(event, scope, exp_t, leave_t):
    rows = []
    for entry in event.get("entries") or []:
        if entry.get("type") != "breadcrumbs":
            continue
        for crumb in (entry.get("data") or {}).get("values") or []:
            d = crumb.get("data") or {}
            marks = d.get("milestones")
            if (
                d.get("traceId") != scope["trace"]
                or _id(d.get("projectId")) != scope["work"]
                or _id(d.get("loadGeneration")) != scope["generation"]
                or not isinstance(marks, dict)
            ):
                continue
            # Most callbacks omit a physical ID. If supplied, reject a stale or different binding.
            identifiers = {
                "webViewId": "webview",
                "webviewId": "webview",
                "viewId": "view",
                "navigationId": "nav",
                "renderLoadToken": "token",
            }
            if any(
                _id(d.get(k)) and _id(scope[key]) and _id(d[k]) != _id(scope[key])
                for k, key in identifiers.items()
            ):
                continue
            t = _ms(crumb.get("timestamp"))
            rows.append(
                dict(
                    ms_from_exp=t - exp_t if t is not None else None,
                    in_closed_visit=(
                        (exp_t <= t <= leave_t) if leave_t is not None and t is not None else None
                    ),
                    visibility=_label(d.get("visibility"), {"visible", "offscreen", "hidden"}),
                    reason=_label(d.get("reason"), REASONS),
                    gate=_label(d.get("renderReadyDropReason"), GATES),
                    critical_source=_label(d.get("assetsCriticalLoadedSource"), {"h5_sdk"}),
                    critical_ms_from_native_t0=_number(marks.get("assetsCriticalLoaded")),
                    reported_critical_bool=_bool(d.get("isAssetsCriticalLoaded")),
                    interactive_source=_label(d.get("interactiveSource"), {"h5_sdk"}),
                    interactive_ms_from_native_t0=_number(marks.get("interactive")),
                )
            )
    return sorted(rows, key=lambda r: (r["ms_from_exp"] is None, r["ms_from_exp"] or 0))


def _td_row(row, scope, exp):
    t, exp_t = row["t"], exp["t"]
    event = STATUSES.get(row["ev"], row["kind"])
    out = {
        "event": event,
        "ms_from_exp": None if t is None else t - exp_t,
        "receipt_ms_from_exp_receipt": (
            None if row.get("recv") is None or exp.get("recv") is None else row["recv"] - exp["recv"]
        ),
        "in_requested_window": row["in_window"],
    }
    if event == "EXP":
        out["mode"] = _label(row.get("mode"), {"load", "preload", "reuse"})
    elif event == "OK":
        out.update(
            source=_label(row.get("exp_ok_source"), OK_SOURCES),
            duration_seconds=_number(row.get("wait_seconds")),
        )
    elif event == "leave":
        out["has_exp_ok"] = _bool(row.get("leave_ok"))
    elif event == "p_beh":
        seq = row.get("movements")
        out["gesture_code_count"] = len(seq) if isinstance(seq, list) else None
    elif event == "game_startup_diagnostic":
        origin, occurred, critical = (_number(row.get(k)) for k in ("origin", "occurred", "critical"))
        bound = (
            _id(row.get("doc"))
            and _id(row.get("nv")) == scope["view"]
            and row.get("time_base") == "navigation"
        )
        reliable = bool(
            bound
            and t is not None
            and origin is not None
            and occurred is not None
            and occurred >= 0
            and abs(t - origin - occurred) <= 1000
        )
        out.update(
            document_sha256=_digest(row.get("doc")),
            same_native_view_and_navigation_clock=bool(bound),
            clock_agrees_within_1s=reliable,
            reason=_label(row.get("reason"), REASONS),
            currently_ready=_bool(row.get("currently_ready")) if reliable else None,
            first_ready=_bool(row.get("first_ready")) if reliable else None,
            critical_ms_from_exp=(
                round(origin + critical - exp_t)
                if reliable and critical is not None and 0 <= critical <= occurred
                else None
            ),
        )
    return out


def trace_visit(target, eid, start, end, *, fetch=original, td=query_td):
    if not re.fullmatch(r"\d+\.\d+\.\d+", target) or not re.fullmatch(r"[0-9a-fA-F]{32}", eid):
        raise ValueError("Expected a numeric version and 32-hex Sentry event ID")
    if start.utcoffset() is None or end.utcoffset() is None or start >= end:
        raise ValueError("Expected an increasing timezone-aware window")
    start, end = start.astimezone(BJT), end.astimezone(BJT)
    eid = eid.lower()
    out = dict(
        target=target,
        sentry_event=eid,
        window=[start.isoformat(), end.isoformat()],
        queried_at=datetime.now(BJT).isoformat(),
        status="unmatched",
        limits=LIMITS,
    )
    event = fetch(eid)
    scope, failed = _scope(event, eid, target)
    if failed:
        return dict(out, reasons=failed)
    if (
        scope["start"] > scope["end"]
        or scope["end"] < start.timestamp() * 1000
        or scope["start"] >= end.timestamp() * 1000
    ):
        return dict(out, reasons=["root_outside_requested_window"])
    out["native_scope"] = dict(
        arm=scope["arm"],
        release=scope["release"],
        generation=int(scope["generation"]),
        view_sha256=_digest(scope["view"]),
        work_sha256=_digest(scope["work"]),
        webview_sha256=_digest(scope["webview"]),
        navigation_sha256=_digest(scope["nav"]),
    )
    rows = td(_events_sql(scope, start, end))
    if rows and any(r.get("result_rows") != len(rows) for r in rows):
        return dict(out, reasons=["incomplete_TD_result"])
    anchors = [r for r in rows if r["ev"] == "p_exp"]
    if len(anchors) != 1:
        return dict(
            out, reasons=["missing_EXP" if not anchors else "ambiguous_EXP"], candidate_exposures=len(anchors)
        )
    exp = anchors[0]
    device, distinct = _owner(exp["device"]), _owner(exp["distinct_id"])
    if (
        not device
        or not distinct
        or not exp["in_window"]
        or exp["t"] is None
        or exp["ver"] != target
        or exp["os_name"] != "Android"
        or exp["sim"] != "false"
        or exp["env"] in {"development", "test", "staging"}
        or _arm((exp["plane_version"], exp["plane"])) != scope["arm"]
    ):
        return dict(out, reasons=["incomplete_or_conflicting_TD_exposure_identity_or_environment"])
    if abs(scope["start"] - exp["t"]) > 5000:
        return dict(out, reasons=["root_start_and_EXP_more_than_5s_apart"])
    own = [r for r in rows if _owner(r["device"]) == device and _owner(r["distinct_id"]) == distinct]
    bad_owner = 0
    for r in rows:
        d, i = _owner(r["device"]), _owner(r["distinct_id"])
        if r["ev"] in {"p_exp_ok", "p_leave"} and (d is None or i is None):
            bad_owner += d in (None, device) and i in (None, distinct)
    timeline = sorted(
        (_td_row(r, scope, exp) for r in own), key=lambda z: (z["ms_from_exp"] is None, z["ms_from_exp"] or 0)
    )
    oks = [r for r in timeline if r["event"] == "OK"]
    leaves = [r for r in timeline if r["event"] == "leave"]
    leave = leaves[0] if len(leaves) == 1 else None
    stay = leave["ms_from_exp"] if leave else None
    if bad_owner or len(oks) > 1 or len(leaves) > 1:
        outcome = "ambiguous_outcome"
    elif leave is None:
        outcome = "open_with_OK" if oks else "open_without_recorded_OK"
    elif stay is None or stay < 0 or leave["has_exp_ok"] is None or leave["has_exp_ok"] != bool(oks):
        outcome = "inconsistent_endpoints"
    elif oks and (oks[0]["ms_from_exp"] is None or not 0 <= oks[0]["ms_from_exp"] <= stay):
        outcome = "OK_outside_active_visit"
    else:
        outcome = "closed_with_OK" if oks else "closed_without_recorded_OK"
    closed = stay is not None and stay >= 0
    callbacks = _callback_rows(event, scope, exp["t"], exp["t"] + stay if closed else None)
    visible = [r for r in callbacks if r["visibility"] == "visible" and r["in_closed_visit"]]
    evidence = {
        "scoped_callbacks_in_original": len(callbacks),
        "visible_in_closed_visit": len(visible) if closed else None,
        "visible_trusted_critical_source": (
            sum(r["critical_source"] == "h5_sdk" for r in visible) if closed else None
        ),
        "visible_trusted_source_missing_relative_ms": (
            sum(r["critical_source"] == "h5_sdk" and r["critical_ms_from_native_t0"] is None for r in visible)
            if closed
            else None
        ),
    }
    return dict(
        out,
        status="matched",
        outcome=outcome,
        td_timeline=timeline,
        root_start_ms_from_exp=scope["start"] - exp["t"],
        root_end_ms_from_exp=scope["end"] - exp["t"],
        native_callbacks=callbacks,
        native_evidence=evidence,
        other_or_incomplete_owner_rows=len(rows) - len(own),
        incomplete_owner_endpoints=bad_owner,
        receipt_scope="TD partitions from two dates before --since through one date after --at, as available at query time. Only the EXP is required inside the requested business window.",
    )


def main():
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument("--target", required=True)
    cli.add_argument("--event", required=True, help="32-hex Sentry transaction event ID")
    cli.add_argument("--since", type=local, required=True, help="Inclusive exposure-window start (Beijing)")
    cli.add_argument("--at", type=local, required=True, help="Exclusive exposure-window end (Beijing)")
    cli.add_argument("--out", type=Path)
    args = cli.parse_args()
    try:
        res = trace_visit(args.target, args.event, args.since, args.at)
    except (ValueError, TypeError, KeyError, OSError, RuntimeError, subprocess.TimeoutExpired) as exc:
        # Transport errors can contain query literals. Keep original identity and credentials out of output.
        print(f"Visit query failed ({type(exc).__name__})", file=sys.stderr)
        return 1
    payload = json.dumps(res, ensure_ascii=False, indent=2, allow_nan=False) + "\n"
    if args.out is None:
        print(payload, end="")
    else:
        args.out.parent.mkdir(parents=True, exist_ok=True)
        with NamedTemporaryFile(mode="w", encoding="utf-8", dir=args.out.parent, delete=False) as fp:
            scratch = Path(fp.name)
            try:
                fp.write(payload)
                fp.flush()
                os.replace(scratch, args.out)
            finally:
                scratch.unlink(missing_ok=True)
    return 0 if res["status"] == "matched" else 2


if __name__ == "__main__":
    sys.exit(main())
