#!/usr/bin/env python3
"""Read one Sentry events page or one event through the installed, authenticated CLI.

Examples (all options follow the subcommand):
  sentry_read.py query logs --query 'severity:error' --period 24h --limit 20
  sentry_read.py event EVENT_ID --view breadcrumbs
  sentry_read.py query errors --dry-run --query 'level:error OR level:warning'
  sentry_read.py event EVENT_ID --input saved.json --view breadcrumbs
No raw response is written to disk. Scrubbing is best effort; review outputs before sharing.
"""
import argparse
import datetime as dt
import hashlib
import ipaddress
import json
import os
import re
import subprocess
import sys
from urllib.parse import unquote, urlencode, urlsplit

MASK = "[REDACTED]"
SECRET_KEYS = set("authorization proxyauthorization cookie setcookie token accesstoken "
                  "refreshtoken idtoken identitytoken sessiontoken authtoken clerkjwt jwt "
                  "jwttoken password passwd secret clientsecret apikey privatekey signingkey "
                  "credential credentials attemptticket committoken exchangeToken "
                  "identityproof otp authorizationcode".lower().split())
USER_KEYS = {"uid", "userid", "selfuserid", "authuserid", "clerkuserid", "actoruserid", "owneruserid",
             "loopituseridtag", "useridtag", "selfuseridtag"}
ID_KEYS = {"trace", "traceid", "spanid", "parentspanid", "flowid", "authflowid", "deviceid",
           "authdeviceid", "clientdeviceid", "distinctid", "installationid", "eventid", "loopittraceidtag"}
JWT = re.compile(r"(?<![\w-])[A-Za-z0-9_-]{8,}\.[A-Za-z0-9_-]{8,}\.[A-Za-z0-9_-]{8,}(?![\w-])")
BEARER = re.compile(r"\bBearer\s+[A-Za-z0-9._~+/-]+=*", re.I)
EMAIL = re.compile(r"[\w.!#$%&'*+/=?^`{|}~-]+@[A-Za-z0-9.-]+\.[A-Za-z]{2,}")
IP = re.compile(r"(?<![\w:])(?:\d{1,3}\.){3}\d{1,3}(?!\w)|(?<![\w:])(?:[\da-fA-F]{0,4}:){2,7}[\da-fA-F]{0,4}(?![\w:])")
SECRET_TEXT = re.compile(r"(?<![\w@])((?:access[_-]?token|refresh[_-]?token|id[_-]?token|"
                         r"api[_-]?key|password|passwd|secret|authorization|cookie)[\"']?\s*[:=]\s*)"
                         r"(?:\"[^\"]*\"|'[^']*'|[^\s,;}&]+)", re.I)
USER_TEXT = re.compile(r"\b((?:uid|user[_.-]?id|selfUserId|clerkUserId|loopit_user_id_tag)[\"']?\s*[:=]\s*)[\"']?([\w.-]+)[\"']?", re.I)


def norm(key):
    return re.sub(r"[^a-z0-9]", "", str(key).lower())


def is_secret(key):
    name = norm(key)
    return name in SECRET_KEYS or name.endswith(("token", "secret", "password", "apikey", "privatekey"))


def is_user(key, path):
    return norm(key) in USER_KEYS or (norm(key) in {"id", "username", "name"}
                                    and path and norm(path[-1]) == "user")


def mask_user(value):
    # Missing identity is evidence of an anonymous or not-yet-restored session.
    if value is None or value in ("", "unknown", "anonymous"):
        return value
    text = str(value)
    if text.startswith(("[", "<")):
        return text
    return "[USER:" + hashlib.sha256(text.encode()).hexdigest()[:8] + "]"


def redact(value):
    """Key-aware scrubbing; expiry fields and numeric timestamps are not credentials."""
    user_values = set()

    def remember(item):
        text = str(item)
        if isinstance(item, (str, int)) and len(text) >= 6 and not text.startswith(("[", "<")) and text not in {"unknown", "anonymous"}:
            user_values.add(text)

    def collect(obj, path=()):
        if isinstance(obj, dict):
            for key, item in obj.items():
                if is_user(key, path):
                    remember(item)
                collect(item, path + (key,))
            if is_user(obj.get("key", ""), path) and isinstance(obj.get("value"), (str, int)):
                remember(obj["value"])
        elif isinstance(obj, list):
            for item in obj:
                collect(item, path)

    collect(value)

    def scrub_text(text, key="", path=()):
        # Relay rule identifiers are evidence, not passwords or email addresses.
        if re.fullmatch(r"@[A-Za-z0-9_.:-]+(?:\[[A-Z_]+\])?", text):
            return text
        text = unquote(text)  # Encoded query URLs and CLI errors must not hide credentials.
        text = BEARER.sub("Bearer " + MASK, JWT.sub(MASK, text))
        text = SECRET_TEXT.sub(lambda m: m[1] + MASK, text)
        text = EMAIL.sub("[EMAIL]", text)
        def hide_ip(match):
            try:
                ipaddress.ip_address(match[0])
                return "[IP]"
            except ValueError:
                return match[0]
        if not re.search(r"version|kernel|release|build|^dist$", key, re.I) and "packages" not in path:
            text = IP.sub(hide_ip, text)
        text = USER_TEXT.sub(lambda m: m[1] + mask_user(m[2]), text)
        # Preserve exact diagnostic IDs and time values even if numerically UID-shaped.
        if norm(key) not in ID_KEYS and not re.search(r"time|expires|expiry|ttl|_at|^id$", key, re.I):
            for uid in user_values:
                text = re.sub(r"(?<!\w)" + re.escape(uid) + r"(?!\w)", mask_user(uid), text)
        return text

    def walk(obj, path=()):
        if isinstance(obj, dict):
            out = {}
            tagged_key = str(obj.get("key", ""))
            for key, item in obj.items():
                in_meta = "_meta" in path
                if in_meta and key == "val":
                    out[key] = MASK
                elif isinstance(item, bool) and norm(tagged_key if key == "value" else key) in {
                    "hastoken", "hasaccesstoken", "hasrefreshtoken", "hasat", "hasrt"
                }:
                    out[key] = item
                elif not in_meta and (is_secret(key) or (key == "value" and is_secret(tagged_key))):
                    out[key] = MASK
                elif not in_meta and (is_user(key, path) or (key == "value" and is_user(tagged_key, path))):
                    out[key] = mask_user(item)
                elif norm(key) in {"phone", "phonenumber", "telephone", "mobile"}:
                    out[key] = "[PHONE]"
                else:
                    out[key] = walk(item, path + (key,))
            return out
        if isinstance(obj, list):
            # Header arrays may be represented as [name, value].
            if "_meta" not in path and len(obj) == 2 and isinstance(obj[0], str) and is_secret(obj[0]):
                return [obj[0], MASK]
            return [walk(item, path) for item in obj]
        if isinstance(obj, str):
            key = path[-1] if path else ""
            if key in {"data_json", "body_json"}:
                try:
                    return json.dumps(redact(json.loads(obj)), ensure_ascii=False)
                except ValueError:
                    pass
            return scrub_text(obj, key, path)
        return obj
    return walk(value)


def host_value(value):
    parsed = urlsplit(value)
    if (parsed.scheme != "https" or not parsed.hostname or parsed.username or parsed.password
            or parsed.path not in {"", "/"} or parsed.query or parsed.fragment):
        raise argparse.ArgumentTypeError("host must be an HTTPS origin without credentials or path")
    return value.rstrip("/")


def slug(value):
    if not re.fullmatch(r"[A-Za-z0-9_-]+", value):
        raise argparse.ArgumentTypeError("expected an organization/project slug")
    return value


def bounded_limit(value):
    number = int(value)
    if not 1 <= number <= 100:
        raise argparse.ArgumentTypeError("limit must be between 1 and 100")
    return number


def parse_time(value):
    try:
        parsed = dt.datetime.fromisoformat(value.replace("Z", "+00:00"))
        if parsed.tzinfo is None:
            raise ValueError()
        return parsed
    except ValueError:
        raise ValueError("start/end require an ISO timestamp with an explicit UTC offset")


def parser():
    root = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    commands = root.add_subparsers(dest="command", required=True)
    query = commands.add_parser("query", help="one bounded page; no automatic pagination")
    query.add_argument("dataset", choices=["errors", "logs", "transactions"])
    query.add_argument("--query", default="")
    query.add_argument("--start")
    query.add_argument("--end")
    query.add_argument("--period", default="24h")
    query.add_argument("--environment", default="production")
    query.add_argument("--field", action="append", dest="fields")
    query.add_argument("--limit", type=bounded_limit, default=20)
    event = commands.add_parser("event", help="one event, fully redacted or breadcrumb view")
    event.add_argument("event_id")
    event.add_argument("--view", choices=["full", "breadcrumbs"], default="full")
    for cmd in (query, event):
        cmd.add_argument("--host", type=host_value, default="https://sentry-1.sddev.org")
        cmd.add_argument("--org", type=slug, default="seedleap")
        cmd.add_argument("--project", type=slug, default="loopit-mobile")
        cmd.add_argument("--project-id", type=int, default=4)
        offline = cmd.add_mutually_exclusive_group()
        offline.add_argument("--input", metavar="JSON_FILE", help="redact an offline response; '-' reads stdin")
        offline.add_argument("--dry-run", action="store_true", help="print redacted request plan; never invokes CLI")
    return root


def request(args):
    if args.project_id <= 0:
        raise ValueError("project-id must be positive")
    if args.command == "event":
        if not re.fullmatch(r"[0-9a-fA-F]{32}", args.event_id):
            raise ValueError("event_id must be a 32-character hexadecimal Sentry event ID")
        return f"projects/{args.org}/{args.project}/events/{args.event_id}/", []
    if bool(args.start) != bool(args.end):
        raise ValueError("start and end must be supplied together")
    if not re.fullmatch(r"[1-9][0-9]*(?:h|d|w)", args.period):
        raise ValueError("period must look like 24h, 7d, or 2w")
    if args.start:
        start, end = parse_time(args.start), parse_time(args.end)
        if start >= end:
            raise ValueError("start must precede end")
        args.start = start.astimezone(dt.timezone.utc).isoformat().replace("+00:00", "Z")
        args.end = end.astimezone(dt.timezone.utc).isoformat().replace("+00:00", "Z")
    fields = args.fields or {"errors": ["id", "timestamp", "title", "trace"],
                             "logs": ["id", "timestamp", "message", "severity", "trace"],
                             "transactions": ["id", "timestamp", "transaction", "trace", "loopit_trace_id_tag",
                                              "loopit_api_path_tag", "loopit_http_status_code_tag", "loopit_user_id_tag"]}[args.dataset]
    if len(fields) > 30 or any(not f or len(f) > 200 or "\n" in f for f in fields):
        raise ValueError("provide at most 30 nonempty fields of at most 200 characters")
    params = [("dataset", args.dataset), ("project", args.project_id), ("query", args.query),
              ("environment", args.environment), ("per_page", args.limit)]
    params += [("start", args.start), ("end", args.end)] if args.start else [("statsPeriod", args.period)]
    params += [("field", f) for f in fields]
    return f"organizations/{args.org}/events/", params


def main():
    args = parser().parse_args()
    path, params = request(args)
    if args.dry_run:
        safe_params = [(key, redact({key: val})[key]) for key, val in params]
        print(json.dumps({"method": "GET", "url": args.host + "/api/0/" + path +
                          ("?" + urlencode(safe_params) if params else ""),
                          "network_requested": False, "scope": "one page or one event only"}, ensure_ascii=False, indent=2))
        return
    if args.input:
        if args.input == "-":
            response = json.load(sys.stdin)
        else:
            with open(args.input, encoding="utf-8") as source:
                response = json.load(source)
    else:
        endpoint = path + ("?" + urlencode(params) if params else "")
        env = dict(os.environ, SENTRY_URL=args.host, SENTRY_HOST=args.host)
        result = subprocess.run(["sentry", "api", endpoint, "--method", "GET", "--json"],
                                shell=False, capture_output=True, text=True, env=env, timeout=60)
        if result.returncode:
            raise RuntimeError(redact(result.stderr or "sentry CLI failed"))
        response = json.loads(result.stdout)
    if args.command == "event" and args.view == "breadcrumbs":
        response = {"event": {k: response.get(k) for k in ("eventID", "id", "type", "dateReceived", "release", "dist", "tags")},
                    "contexts": {k: v for k, v in response.get("contexts", {}).items() if k in {"app", "device", "os", "runtime", "trace", "react_native_context"}},
                    # Retain entry positions: Relay _meta paths use the original indexes.
                    "entries": [x if x.get("type") == "breadcrumbs" else {"type": x.get("type"), "omitted_in_view": True}
                                for x in response.get("entries", [])],
                    "_meta": response.get("_meta", {})}
    rows = response.get("data") if isinstance(response, dict) else response
    scope = {"mode": "offline" if args.input else "live", "redacted": True,
             "result_set": "single_page" if args.command == "query" else "single_event",
             "completeness": "No automatic pagination; results do not establish an exhaustive history."}
    if args.command == "query":
        scope.update(limit=args.limit, returned_rows=len(rows) if isinstance(rows, list) else None)
    print(json.dumps({"scope": scope, "response": redact(response)}, ensure_ascii=False, indent=2))


if __name__ == "__main__":
    try:
        main()
    except (ValueError, OSError, RuntimeError, subprocess.TimeoutExpired) as error:
        print(json.dumps({"error": redact(str(error))}, ensure_ascii=False), file=sys.stderr)
        sys.exit(1)
