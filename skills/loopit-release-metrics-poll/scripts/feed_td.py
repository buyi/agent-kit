"""Read-only feed detail for a pair of releases over one Beijing event-time window."""

import re
from concurrent.futures import ThreadPoolExecutor
from datetime import timedelta

import poll

REF = poll.ROOT / "references"
ARMS = ("v2", "v1", "unknown")
MODES = ("all", "load", "preload", "reuse", "unknown")


def normalized_id(column):
    value = f"trim(cast({column} AS varchar))"
    return f"IF(lower({value}) IN ({poll.INVALID}), NULL, {value})"


VIEW_FIELDS = f"""
           , {normalized_id('pid')} AS game
           , {normalized_id('vid')} AS view_id
           , CASE WHEN lower(trim(try(json_extract_scalar(raw,'$.load_type')))) IN ('load','preload','reuse')
                  THEN lower(trim(try(json_extract_scalar(raw,'$.load_type')))) ELSE 'unknown' END AS load_type
           , try_cast("#duration" AS double) AS seconds"""
VISIT_FIELDS = VIEW_FIELDS + f"""
           , try_cast(td_track_t AS bigint) AS track_ms, slide_type
           , {normalized_id('"#account_id"')} AS account_id
           , {normalized_id('"#distinct_id"')} AS distinct_id"""
WAIT_FIELDS = VIEW_FIELDS + """
           , try_cast(try(json_extract_scalar(raw,'$.start_duration')) AS double) AS start_seconds"""
EVENTS = {
    "exposure": (("p_exp", "p_exp_ok", "p_3s_slide"), ""),
    "visits": (("p_exp", "p_exp_ok", "p_slide", "p_play"), VISIT_FIELDS),
    "waits": (("p_exp", "p_exp_ok"), WAIT_FIELDS),
}
SECTIONS = {
    "exposure": ("exposure", "device_overlap"),
    "visits": ("swipes", "mode_outcomes"),
    "waits": ("load_time", "start_duration"),
    "login": ("container_login",),
}


def literal(value):
    return "'" + value.replace("'", "''") + "'"


def engine_case():
    version = "nullif(lower(trim(cast(control_plane_version AS varchar))), '')"
    plane = "nullif(lower(trim(cast(control_plane AS varchar))), '')"
    # Both tags missing, conflicting recognized tags and unknown values stay ungrouped.
    clauses = [
        f"WHEN coalesce({version}, '{v}')='{v}' AND coalesce({plane}, '{p}')='{p}' "
        f"AND ({version} IS NOT NULL OR {plane} IS NOT NULL) THEN '{v}'"
        for v, p in (("v1", "legacy"), ("v2", "unified"))
    ]
    return "CASE " + " ".join(clauses) + " ELSE 'unknown' END"


def queries(target, compare, start, end, exclude_device=None):
    versions = [target, compare] if compare is not None else [target]
    if len(set(versions)) != len(versions) or any(not re.fullmatch(r"[0-9]+\.[0-9]+\.[0-9]+", v) for v in versions):
        raise ValueError("Use distinct numeric x.y.z versions")
    if start.utcoffset() is None or end.utcoffset() is None or start >= end:
        raise ValueError("Use an increasing timezone-aware interval")
    if exclude_device is not None and (not isinstance(exclude_device, str) or not exclude_device.strip()):
        raise ValueError("The excluded device must be a nonempty TD device ID")
    start = poll.local(start.astimezone(poll.BJT).isoformat())
    end = poll.local(end.astimezone(poll.BJT).isoformat())
    params = dict(
        target=literal(target), versions=", ".join(map(literal, versions)),
        start=poll.timestamp(start), end=poll.timestamp(end), arm_case=engine_case(), device_id=normalized_id('"#device_id"'),
        part_lo=(start.date() - timedelta(days=2)).isoformat(),
        part_hi=(end.date() + timedelta(days=1)).isoformat(),
        excluded_device=literal(exclude_device.strip()) if exclude_device is not None else "CAST(NULL AS varchar)",
        device_scopes="ARRAY['all','excluding_device']" if exclude_device is not None else "ARRAY['all']",
    )
    common = (REF / "feed_events.sql").read_text()
    result = {}
    for name, (events, fields) in EVENTS.items():
        prefix = common.format(**params, event_types=", ".join(map(literal, events)), fields=fields)
        result[name] = prefix + (REF / f"feed_{name}.sql").read_text().format(**params)

    # Attribute the existing R02 outcome to the tags on its actual install anchor.
    # Keep the source funnel (valid identity, restoration, date and version) shared.
    login = (REF / "login.sql").read_text()
    common, output, _ = login.partition("\nSELECT win, os, version,")
    projection = 'SELECT lower(trim("#distinct_id")) AS instance'
    if not output or common.count(projection) != 1:
        raise ValueError("R02 install-cohort template changed; review feed install attribution")
    common = common.replace(projection, f"SELECT {params['arm_case']} AS install_arm, lower(trim(\"#distinct_id\")) AS instance")
    result["login"] = common.format(
        windows=f"('since',timestamp '{params['start']}',timestamp '{params['end']}')",
        versions=literal(target), invalid=poll.INVALID,
        anchor_day=poll.timestamp(start.replace(hour=0, minute=0)), cutoff=params["end"],
        part_lo=params["part_lo"], part_hi=params["part_hi"],
    ) + (REF / "feed_login.sql").read_text().format(**params)
    return result


def grouped(rows, scopes, extra_axes, counts, quantiles=()):
    """Materialize empty groups only after a successful remote query."""
    result = []
    dimensions = ("os", "version", "arm", *extra_axes)
    by_group = {tuple(row[key] for key in dimensions): row for row in rows}
    for scope, axes in scopes:
        for values in axes:
            group = (*scope, *values)
            row = by_group.get(group, {})
            result.append(dict(zip(dimensions, group)) | {key: row.get(key) or 0 for key in counts}
                          | {key: row.get(key) for key in quantiles})
    return result


def sections_for(name, rows, target, compare, exclude_device):
    versions = (target, compare) if compare is not None else (target,)
    scopes = [(os_name, version, "all") for version in versions for os_name in poll.PLATFORMS]
    engines = [("Android", target, arm) for arm in ARMS]
    all_scopes = scopes + engines
    plain = [(scope, [()]) for scope in all_scopes]
    if name == "exposure":
        records = grouped(rows, plain, (), ("exp", "ok", "legacy_3s", "devices", "shared_devices"))
        android = {r["arm"]: r for r in records if r["os"] == "Android" and r["version"] == target}
        for field in ("exp", "ok", "legacy_3s"):
            if sum(android[a][field] for a in ARMS) != android["all"][field]:
                raise ValueError(f"Engine {field} event totals disagree")
        overlap = {"version": target, "devices": android["all"]["devices"], "v1_devices": android["v1"]["devices"],
                   "v2_devices": android["v2"]["devices"], "shared_devices": android["all"]["shared_devices"]}
        return {"exposure": [{k: v for k, v in r.items() if k != "shared_devices"} for r in records],
                "device_overlap": [overlap]}
    if name == "login":
        records = grouped(rows, [(scope, [()]) for scope in [("Android", target, "all"), *engines]],
                          (), ("installs", "login_ok"))
        if any(sum(row[key] for row in records[1:]) != records[0][key] for key in ("installs", "login_ok")):
            raise ValueError("Install attribution disagrees with R02 totals")
        return {"container_login": records}
    if name == "waits":
        durations = ("n", "above_3s")
        quantiles = ("p50_seconds", "p95_seconds")
        all_modes = [(scope, [(m,) for m in MODES]) for scope in all_scopes]
        starts = grouped([r for r in rows if r["clock"] == "start_duration"], plain, (), durations, quantiles)
        waits = grouped([r for r in rows if r["clock"] == "load_time"], all_modes, ("mode",), durations, quantiles)
        return {"load_time": waits, "start_duration": starts}

    ranges = ("all", "excluding_device") if exclude_device is not None else ("all",)
    groups = [(scope, [(m, d) for m in (MODES if scope in engines else ("all",)) for d in ranges])
              for scope in all_scopes]
    fields = ("exp", "eligible", "swipe_1s", "swipe_2s", "swipe_3s", "second_no_ok", "second_ok_no_play",
              "second_ok_play", "matched_ok", "within_3s")
    visits = grouped(rows, groups, ("mode", "device_scope"), fields)
    outcomes = []
    swipes = []
    for row in visits:
        if row["swipe_2s"] - row["swipe_1s"] != sum(row[k] for k in ("second_no_ok", "second_ok_no_play", "second_ok_play")):
            raise ValueError("Second-second swipe states disagree with gesture totals")
        if row["arm"] in ARMS and row["device_scope"] == "all" and row["mode"] in ("load", "preload", "reuse"):
            outcomes.append({k: row[k] for k in ("os", "version", "arm", "mode", "matched_ok", "within_3s")}
                            | {"exp": row["eligible"]})
        swipes.append({k: v for k, v in row.items() if k not in ("matched_ok", "within_3s")})
    return {"swipes": swipes, "mode_outcomes": outcomes}


def collect(target, compare, start, end, *, exclude_device=None):
    sql = queries(target, compare, start, end, exclude_device)
    sections, errors = {}, {}
    with ThreadPoolExecutor(max_workers=len(sql)) as pool:
        jobs = {name: pool.submit(poll.query_td, statement) for name, statement in sql.items()}
        for name, job in jobs.items():
            try:
                sections.update(sections_for(name, job.result(), target, compare, exclude_device))
            except (OSError, RuntimeError, ValueError, KeyError) as err:
                for section in SECTIONS[name]:
                    errors[section] = str(err)[:250]
    return {"sections": sections, "errors": errors}
