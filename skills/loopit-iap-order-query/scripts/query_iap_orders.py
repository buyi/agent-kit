#!/usr/bin/env python3
"""Read-only ThinkingData (TEA) SQL query helper for Loopit IAP / coin-commerce orders.

Reads TEA_OPEN_TOKEN from environment only; never prints or persists credentials.
"""
from __future__ import annotations

import argparse
import datetime as dt
import json
import os
import re
import sys
import urllib.parse
import urllib.request
from typing import Any

TEA_SQL_ENDPOINT = "https://tea-open.loopit.me/querySql"
BJ = dt.timezone(dt.timedelta(hours=8))
DATE_RE = re.compile(r"^\d{4}-\d{2}-\d{2}$")
VERSION_RE = re.compile(r"^[A-Za-z0-9._-]{1,40}$")


def td_query(sql: str, timeout: int = 90) -> list[dict[str, Any]]:
    token = os.environ.get("TEA_OPEN_TOKEN")
    if not token:
        raise RuntimeError(
            "Missing TEA_OPEN_TOKEN in environment. Configure it locally (never paste into chat or files)."
        )
    url = f"{TEA_SQL_ENDPOINT}?" + urllib.parse.urlencode({"token": token})
    payload = urllib.parse.urlencode(
        {"sql": sql, "format": "json", "timeoutSeconds": timeout}
    ).encode("utf-8")
    req = urllib.request.Request(
        url,
        data=payload,
        headers={"Content-Type": "application/x-www-form-urlencoded"},
        method="POST",
    )
    try:
        with urllib.request.urlopen(req, timeout=timeout + 15) as resp:
            body = resp.read().decode("utf-8")
    except Exception as exc:
        safe_msg = str(exc).replace(token, "[REDACTED]")
        raise RuntimeError(f"TD request failed ({type(exc).__name__}): {safe_msg}") from None

    lines = [line for line in body.splitlines() if line.strip()]
    if not lines:
        raise RuntimeError("TD returned an empty response")
    meta = json.loads(lines[0])
    if meta.get("return_code") != 0:
        msg = str(meta.get("return_message", "")).replace(token, "[REDACTED]")
        raise RuntimeError(f"TD query error {meta.get('return_code')}: {msg}")
    headers = meta["data"]["headers"]
    return [dict(zip(headers, json.loads(line))) for line in lines[1:]]


def build_filters(
    start_date: str,
    end_date: str,
    env: str,
    os_name: str,
    version: str | None,
    include_simulator: bool,
    alias: str = "",
) -> str:
    p = f"{alias}." if alias else ""
    clauses = [f'{p}"$part_date" BETWEEN \'{start_date}\' AND \'{end_date}\'']
    if env != "all":
        clauses.append(f"try(json_extract_scalar({p}raw, '$.api_environment')) = '{env}'")
        if env == "prod":
            clauses.append(
                f"coalesce(try(json_extract_scalar({p}raw, '$.bundle_id')), 'com.seedleap.loopitapp') = 'com.seedleap.loopitapp'"
            )
    if os_name != "all":
        clauses.append(f'{p}"#os" = \'{os_name}\'')
    if version:
        clauses.append(f'{p}"#app_version" = \'{version}\'')
    if not include_simulator:
        clauses.append(f"coalesce(lower(cast({p}\"#simulator\" AS varchar)), '') <> 'true'")
    return "\n  AND ".join(clauses)


def build_queries(
    start_date: str,
    end_date: str,
    env: str,
    os_name: str,
    version: str | None,
    include_simulator: bool,
) -> dict[str, str]:
    where_base = build_filters(start_date, end_date, env, os_name, version, include_simulator)
    where_e = build_filters(start_date, end_date, env, os_name, version, include_simulator, alias="e")

    return {
        "summary": f"""
SELECT
  "#os" AS os,
  coalesce(try(json_extract_scalar(raw, '$.api_environment')), '(null)') AS api_env,
  "$part_event" AS event_name,
  count(*) AS event_cnt,
  count(distinct "#account_id") AS account_cnt,
  min("$part_date") AS first_date,
  max("$part_date") AS last_date
FROM v_event_3
WHERE {where_base}
  AND ("$part_event" LIKE 'a_recharge_%' OR "$part_event" LIKE 'a_purchase_%')
GROUP BY 1, 2, 3
ORDER BY api_env, os, event_cnt DESC
LIMIT 200
""".strip(),
        "daily": f"""
SELECT
  "$part_date" AS dt,
  "#os" AS os,
  count_if("$part_event" = 'a_recharge_entry_exp') AS entry_exp,
  count_if("$part_event" = 'a_recharge_entry_clk') AS entry_clk,
  count_if("$part_event" = 'a_recharge_get_clk') AS get_clk,
  count_if("$part_event" = 'a_recharge_submit') AS submit_cnt,
  count_if("$part_event" = 'a_recharge_state' AND flow_result = 'credited') AS credited_cnt,
  count_if("$part_event" = 'a_recharge_state' AND flow_result = 'cancelled') AS cancelled_cnt,
  count_if("$part_event" = 'a_recharge_state' AND flow_result IN ('failed', 'unknown', 'pending')) AS error_cnt
FROM v_event_3
WHERE {where_base}
  AND "$part_event" LIKE 'a_recharge_%'
GROUP BY 1, 2
ORDER BY dt DESC, os
LIMIT 200
""".strip(),
        "credited": f"""
WITH test_accounts AS (
  SELECT DISTINCT "#account_id" AS aid
  FROM v_event_3
  WHERE "$part_date" BETWEEN '{start_date}' AND '{end_date}'
    AND "$part_event" LIKE 'a_recharge_%'
    AND try(json_extract_scalar(raw, '$.api_environment')) = 'test'
    AND "#account_id" IS NOT NULL
)
SELECT
  date_trunc('second', date_add('second', cast((8 - coalesce(e."#zone_offset", 0)) * 3600 AS bigint), e."#event_time")) AS ts_utc8,
  e."#os" AS os,
  e."#app_version" AS app_version,
  coalesce(e."#country", '(null)') AS country,
  coalesce(try(json_extract_scalar(e.raw, '$.api_environment')), '(null)') AS api_env,
  substr(to_hex(sha256(to_utf8(coalesce(e."#account_id", '')))), 1, 8) AS acct_hash,
  CASE WHEN t.aid IS NOT NULL THEN 'also_in_test_env' ELSE 'prod_only' END AS acct_flag,
  coalesce(try(json_extract_scalar(e.raw, '$.store_product_id')), '(null)') AS store_product_id,
  coalesce(try(json_extract_scalar(e.raw, '$.total_coins')), '(null)') AS total_coins,
  coalesce(try(json_extract_scalar(e.raw, '$.is_recovery')), 'false') AS is_recovery,
  coalesce(e.source, '(null)') AS source,
  coalesce(e.pid, '(null)') AS pid
FROM v_event_3 e
LEFT JOIN test_accounts t ON e."#account_id" = t.aid
WHERE {where_e}
  AND e."$part_event" = 'a_recharge_state'
  AND e.flow_result = 'credited'
ORDER BY ts_utc8 DESC
LIMIT 200
""".strip(),
        "failures": f"""
SELECT
  "#os" AS os,
  coalesce(try(json_extract_scalar(raw, '$.api_environment')), '(null)') AS api_env,
  "$part_event" AS event_name,
  coalesce(flow_result, '(null)') AS flow_result,
  coalesce(failure_stage, '(null)') AS failure_stage,
  coalesce(reason_kind, '(null)') AS reason_kind,
  coalesce(try(json_extract_scalar(raw, '$.sdk_code')), '(null)') AS sdk_code,
  coalesce(try(json_extract_scalar(raw, '$.backend_code')), '(null)') AS backend_code,
  min("$part_date") AS first_date,
  max("$part_date") AS last_date,
  count(*) AS event_cnt,
  count(distinct "#account_id") AS account_cnt
FROM v_event_3
WHERE {where_base}
  AND (
    ("$part_event" = 'a_recharge_state' AND coalesce(flow_result, '') <> 'credited')
    OR ("$part_event" = 'a_purchase_state' AND coalesce(flow_result, '') <> 'delivered')
  )
GROUP BY 1, 2, 3, 4, 5, 6, 7, 8
ORDER BY event_cnt DESC
LIMIT 200
""".strip(),
        "purchases": f"""
SELECT
  "$part_date" AS dt,
  "#os" AS os,
  "#app_version" AS app_version,
  coalesce(flow_result, '(null)') AS flow_result,
  coalesce(pid, '(null)') AS pid,
  count(*) AS event_cnt,
  count(distinct "#account_id") AS account_cnt
FROM v_event_3
WHERE {where_base}
  AND "$part_event" = 'a_purchase_state'
GROUP BY 1, 2, 3, 4, 5
ORDER BY dt DESC, event_cnt DESC
LIMIT 200
""".strip(),
    }


def render_md_table(rows: list[dict[str, Any]]) -> str:
    if not rows:
        return "_(无记录)_"
    headers = list(rows[0].keys())
    lines = [
        "| " + " | ".join(headers) + " |",
        "| " + " | ".join(["---"] * len(headers)) + " |",
    ]
    for row in rows:
        vals = [str(row.get(h, "")).replace("|", "\\|").replace("\n", " ") for h in headers]
        lines.append("| " + " | ".join(vals) + " |")
    return "\n".join(lines)


def parse_args() -> argparse.Namespace:
    today = dt.datetime.now(BJ).date()
    parser = argparse.ArgumentParser(
        description="Read-only ThinkingData SQL query helper for Loopit IAP / coin-commerce orders."
    )
    parser.add_argument(
        "--mode",
        choices=["all", "summary", "daily", "credited", "failures", "purchases"],
        default="summary",
        help="Query mode (default: summary)",
    )
    parser.add_argument("--days", type=int, default=30, help="Lookback days if --start is omitted (default: 30)")
    parser.add_argument("--start", help="Start $part_date (YYYY-MM-DD, Asia/Shanghai)")
    parser.add_argument("--end", help="End $part_date (YYYY-MM-DD, Asia/Shanghai; default: tomorrow for TZ safety)")
    parser.add_argument("--env", choices=["prod", "test", "all"], default="prod", help="api_environment filter (default: prod)")
    parser.add_argument("--os", choices=["Android", "iOS", "HarmonyOS", "all"], default="all", help="OS filter (default: all)")
    parser.add_argument("--version", help="Exact #app_version filter (optional)")
    parser.add_argument("--include-simulator", action="store_true", help="Include #simulator='true' rows")
    parser.add_argument("--format", choices=["md", "json"], default="md", help="Output format (default: md)")
    parser.add_argument("--dry-run", action="store_true", help="Print SQL queries without calling TD API")
    args = parser.parse_args()

    if args.days < 1 or args.days > 365:
        parser.error("--days must be between 1 and 365")
    args.end = args.end or (today + dt.timedelta(days=1)).isoformat()
    args.start = args.start or (today - dt.timedelta(days=args.days)).isoformat()

    if not DATE_RE.match(args.start) or not DATE_RE.match(args.end):
        parser.error("--start and --end must match YYYY-MM-DD")
    if args.start > args.end:
        parser.error("--start must be <= --end")
    if args.version and not VERSION_RE.match(args.version):
        parser.error("--version contains invalid characters")
    return args


def main() -> int:
    args = parse_args()
    all_queries = build_queries(
        start_date=args.start,
        end_date=args.end,
        env=args.env,
        os_name=args.os,
        version=args.version,
        include_simulator=args.include_simulator,
    )
    selected = list(all_queries.keys()) if args.mode == "all" else [args.mode]

    if args.dry_run:
        if args.format == "json":
            print(json.dumps({k: all_queries[k] for k in selected}, ensure_ascii=False, indent=2))
        else:
            for name in selected:
                print(f"### SQL: {name}\n```sql\n{all_queries[name]}\n```\n")
        return 0

    results: dict[str, Any] = {
        "meta": {
            "source": "ThinkingData project 3 (v_event_3)",
            "part_date_range": [args.start, args.end],
            "env": args.env,
            "os": args.os,
            "version": args.version,
            "include_simulator": args.include_simulator,
            "queried_at_utc8": dt.datetime.now(BJ).isoformat(timespec="seconds"),
        },
        "sections": {},
    }

    for name in selected:
        results["sections"][name] = td_query(all_queries[name])

    if args.format == "json":
        print(json.dumps(results, ensure_ascii=False, indent=2))
        return 0

    meta = results["meta"]
    print(
        f"# Loopit IAP / Coin-Commerce 查询结果\n"
        f"- 分区范围：`{meta['part_date_range'][0]}` ~ `{meta['part_date_range'][1]}` | "
        f"环境：`{meta['env']}` | 平台：`{meta['os']}` | "
        f"包含模拟器：`{meta['include_simulator']}` | 查询时间：`{meta['queried_at_utc8']}`\n"
    )
    for name in selected:
        rows = results["sections"][name]
        print(f"## {name} ({len(rows)} rows)\n")
        print(render_md_table(rows))
        print()
    return 0


if __name__ == "__main__":
    try:
        raise SystemExit(main())
    except Exception as exc:
        print(f"ERROR: {exc}", file=sys.stderr)
        raise SystemExit(1)
