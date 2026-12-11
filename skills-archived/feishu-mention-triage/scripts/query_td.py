#!/usr/bin/env python3
"""Read-only ThinkingData (TEA) Open API SQL query helper for Loopit.

Queries https://tea-open.loopit.me/querySql (project 3 / v_event_3) using
TEA_OPEN_TOKEN from the environment (or ~/.zshrc fallback). Never prints or
persists tokens. Strictly enforces read-only SELECT / WITH queries.
"""

from __future__ import annotations

import argparse
import json
import os
import re
import sys
import urllib.error
import urllib.parse
import urllib.request
from pathlib import Path

TEA_QUERY_URL = "https://tea-open.loopit.me/querySql"

FORBIDDEN_SQL_RE = re.compile(
    r"\b(INSERT|UPDATE|DELETE|DROP|ALTER|CREATE|TRUNCATE|GRANT|REVOKE|MERGE|CALL|EXEC)\b",
    re.IGNORECASE,
)


def resolve_tea_token() -> str:
    token = os.environ.get("TEA_OPEN_TOKEN", "").strip()
    if token:
        return token
    for rc_name in (".zshrc", ".zprofile", ".bash_profile"):
        rc_path = Path.home() / rc_name
        if not rc_path.is_file():
            continue
        try:
            content = rc_path.read_text(encoding="utf-8", errors="ignore")
        except OSError:
            continue
        m = re.search(
            r"""^\s*(?:export\s+)?TEA_OPEN_TOKEN\s*=\s*(?:"([^"]+)"|'([^']+)'|([^\s#]+))""",
            content,
            re.MULTILINE,
        )
        if m:
            found = (m.group(1) or m.group(2) or m.group(3) or "").strip()
            if found:
                return found
    return ""


def validate_readonly_sql(raw_sql: str) -> str:
    sql = raw_sql.strip()
    while sql.endswith(";"):
        sql = sql[:-1].rstrip()
    if not sql:
        raise ValueError("SQL query must not be empty.")
    if ";" in sql:
        raise ValueError("Multi-statement SQL is not allowed.")
    # Strip SQL line/block comments before checking leading verb and forbidden keywords
    stripped = re.sub(r"/\*.*?\*/", " ", sql, flags=re.DOTALL)
    stripped = re.sub(r"--[^\n]*", " ", stripped).strip()
    if not re.match(r"^(SELECT|WITH)\b", stripped, re.IGNORECASE):
        raise ValueError("Only read-only SELECT / WITH queries are permitted.")
    # Mask single-quoted string literals before scanning for forbidden keywords
    without_literals = re.sub(r"'(?:''|[^'])*'", "''", stripped)
    bad = FORBIDDEN_SQL_RE.search(without_literals)
    if bad:
        raise ValueError(f"Forbidden SQL keyword detected: {bad.group(1)}")
    return sql


def execute_td_sql(sql: str, token: str, timeout_sec: int) -> tuple[list[str], list[list[object]]]:
    encoded = urllib.parse.urlencode(
        {"token": token, "sql": sql, "format": "json"}
    ).encode("utf-8")
    req = urllib.request.Request(
        TEA_QUERY_URL,
        data=encoded,
        headers={"Content-Type": "application/x-www-form-urlencoded"},
        method="POST",
    )
    try:
        with urllib.request.urlopen(req, timeout=timeout_sec) as resp:
            raw = resp.read().decode("utf-8", errors="replace")
    except urllib.error.HTTPError as exc:
        body = exc.read().decode("utf-8", errors="replace")[:300]
        raise RuntimeError(f"TD HTTP {exc.code}: {body}") from None
    except urllib.error.URLError as exc:
        raise RuntimeError(f"TD network error: {exc.reason}") from None

    lines = [line.strip() for line in raw.splitlines() if line.strip()]
    if not lines:
        raise RuntimeError("TD returned empty response.")

    meta = json.loads(lines[0])
    return_code = meta.get("return_code")
    if return_code != 0:
        msg = meta.get("return_message", "unknown error")
        raise RuntimeError(f"TD API error (code={return_code}): {msg}")

    headers = list(meta.get("data", {}).get("headers", []))
    rows: list[list[object]] = []
    for line in lines[1:]:
        row = json.loads(line)
        if isinstance(row, list):
            rows.append(row)
    return headers, rows


def format_markdown_table(headers: list[str], rows: list[list[object]], max_rows: int) -> str:
    if not headers:
        return "(no columns returned)"
    shown = rows[:max_rows]
    def esc(val: object) -> str:
        s = "" if val is None else str(val)
        return s.replace("|", "\\|").replace("\n", " ")

    lines = [
        "| " + " | ".join(esc(h) for h in headers) + " |",
        "| " + " | ".join("---" for _ in headers) + " |",
    ]
    for row in shown:
        padded = list(row) + [""] * max(0, len(headers) - len(row))
        lines.append("| " + " | ".join(esc(v) for v in padded[: len(headers)]) + " |")
    if len(rows) > max_rows:
        lines.append(f"\n... ({len(rows)} rows total; showing first {max_rows})")
    return "\n".join(lines)


def main() -> int:
    parser = argparse.ArgumentParser(description="Read-only ThinkingData (TEA) SQL runner")
    group = parser.add_mutually_exclusive_group(required=True)
    group.add_argument("--sql", help="Read-only SELECT/WITH SQL string")
    group.add_argument("--sql-file", help="Path to a .sql file containing one SELECT/WITH query")
    parser.add_argument("--format", choices=["table", "json", "tsv"], default="table")
    parser.add_argument("--max-rows", type=int, default=50)
    parser.add_argument("--timeout", type=int, default=60)
    parser.add_argument("--dry-run", action="store_true", help="Validate and print SQL without querying")
    args = parser.parse_args()

    raw_sql = Path(args.sql_file).read_text(encoding="utf-8") if args.sql_file else args.sql
    try:
        sql = validate_readonly_sql(raw_sql)
    except ValueError as exc:
        print(f"[query_td] INVALID SQL: {exc}", file=sys.stderr)
        return 2

    if args.dry_run:
        print(sql)
        return 0

    token = resolve_tea_token()
    if not token:
        print(
            "[query_td] Missing TEA_OPEN_TOKEN. Export TEA_OPEN_TOKEN in your local shell (~/.zshrc).",
            file=sys.stderr,
        )
        return 2

    try:
        headers, rows = execute_td_sql(sql, token, args.timeout)
    except Exception as exc:
        print(f"[query_td] ERROR: {exc}", file=sys.stderr)
        return 1

    if args.format == "json":
        records = [dict(zip(headers, row)) for row in rows[: args.max_rows]]
        print(json.dumps({"headers": headers, "total_rows": len(rows), "rows": records}, ensure_ascii=False, indent=2))
    elif args.format == "tsv":
        print("\t".join(str(h) for h in headers))
        for row in rows[: args.max_rows]:
            print("\t".join("" if v is None else str(v) for v in row))
    else:
        print(format_markdown_table(headers, rows, args.max_rows))
    return 0


if __name__ == "__main__":
    sys.exit(main())
