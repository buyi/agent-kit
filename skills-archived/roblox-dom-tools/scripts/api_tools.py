"""API-first tools: passive capture, endpoint overview, details and schemas."""
from collections import Counter
import json
import os
from pathlib import Path
from api_capture import capture, RUNTIME
from api_sanitize import sanitize, safe_headers, safe_text, SECRET, REDACTED


def records(capture_file=None):
    if not capture_file:
        latest = RUNTIME / 'api-latest.json'
        if not latest.exists(): raise ValueError('No API capture yet; call roblox_api_capture')
        capture_file = json.loads(latest.read_text())['capture_file']
    path = Path(capture_file).expanduser().resolve(strict=True)
    if path.suffix != '.ndjson' or path.stat().st_size > 256 * 1024 * 1024:
        raise ValueError('Expected a sanitized API NDJSON capture smaller than 256 MiB')
    rows = []
    with path.open() as source:
        for line in source:
            row = json.loads(line)
            if row.get('schema') == 'roblox-api.capture/1' and row.get('sanitized') is True:
                # Reapply redaction to bodies if an imported file was edited externally.
                for side in ['request', 'response']:
                    if row.get(side) and row[side].get('body'):
                        body = row[side]['body']
                        if 'value' in body: body['value'] = sanitize(body['value'])
                        row[side]['headers'] = safe_headers(row[side].get('headers', {}))
                if row.get('request'):
                    row['request']['query'] = [{'name': q['name'], 'value': REDACTED if SECRET.search(q['name']) else safe_text(str(q['value']))}
                                               for q in row['request'].get('query', [])]
                rows.append(row)
    return str(path), rows


def flatten(value, path='$', out=None, depth=0):
    out = out if out is not None else {}
    label = 'null' if value is None else 'boolean' if isinstance(value, bool) else 'number' if isinstance(value, (float, int)) else 'object' if isinstance(value, dict) else 'array' if isinstance(value, list) else 'string'
    out.setdefault(path, set()).add(label)
    if depth < 7:
        if isinstance(value, dict):
            for key, child in value.items(): flatten(child, path + '.' + key, out, depth + 1)
        elif isinstance(value, list):
            for child in value[:5]: flatten(child, path + '[]', out, depth + 1)
    return out


def register(mcp, read, write):
    @mcp.tool(annotations=write)
    def roblox_api_capture(start_ms: int = 0, end_ms: int | None = None, hosts: list[str] | None = None,
                           duration_seconds: int = 0, max_records: int = 2000) -> dict:
        """Capture Roblox API requests and responses through the existing local WireGuard/mitmproxy session. Snapshot already-observed HTTP flows, optionally observe 0..30 more seconds, then remove only this passive recorder. Includes method, host/path, sanitized query, safe headers, request/response JSON/form/text, status and timing; binary payloads become byte counts. Authentication cookies, tokens, tickets and sensitive fields are filtered before persistence. Default history is the last two hours. Does not send/replay requests, restart apps or alter VPN routing/TLS policy. Use this for API/HTTP questions before choosing DOM/model parsers."""
        return capture(start_ms, end_ms, hosts, duration_seconds, max_records)

    @mcp.tool(annotations=read)
    def roblox_api_endpoints(capture_file: str | None = None, host: str | None = None,
                             path_contains: str | None = None, method: str | None = None,
                             status: int | None = None, limit: int = 30) -> dict:
        """Summarize a sanitized Roblox API capture by method+host+path. Filter by host/path/method/status; return call counts, status distributions, observed body formats and example flow IDs. Use to discover game join, resource delivery, game metadata, telemetry and failing APIs without dumping every body. Pass an example flow_id to roblox_api_detail for actual request/response values. Reads the latest capture when capture_file is omitted."""
        if not 1 <= limit <= 100: raise ValueError('limit must be 1..100')
        file, rows = records(capture_file)
        rows = [r for r in rows if (not host or r['host'] == host)
                and (not path_contains or path_contains in r['path'])
                and (not method or r['method'] == method.upper())
                and (status is None or r['status'] == status)]
        grouped = {}
        for row in rows:
            key = (row['method'], row['host'], row['path'])
            item = grouped.setdefault(key, {'method': key[0], 'host': key[1], 'path': key[2],
                'count': 0, 'statuses': Counter(), 'request_formats': Counter(), 'response_formats': Counter(), 'example_flow_ids': []})
            item['count'] += 1
            item['statuses'][str(row['status'])] += 1
            for side in ['request', 'response']:
                item[side + '_formats'][row[side]['body']['format'] if row.get(side) else 'none'] += 1
            if len(item['example_flow_ids']) < 3: item['example_flow_ids'].append(row['flow_id'])
        ordered = sorted(grouped.values(), key=lambda r: (-r['count'], r['host'], r['path']))
        return {'capture_file': file, 'matching_records': len(rows), 'endpoint_count': len(grouped),
                'endpoints': ordered[:limit], 'more_endpoints': len(ordered) > limit}

    @mcp.tool(annotations=read)
    def roblox_api_detail(flow_id: str, capture_file: str | None = None, max_body_chars: int = 16000) -> dict:
        """Read one captured API exchange by exact flow_id: sanitized query and safe request headers, actual request body, HTTP status, response headers/body, timing and source timestamp. Supports JSON, form and text API data, not only model files. Credential filtering cannot be disabled. Large bodies are explicitly truncated; inspect their schema with roblox_api_schema. This reads evidence only and never replays an API call."""
        if not 1000 <= max_body_chars <= 64000: raise ValueError('max_body_chars must be 1000..64000')
        file, rows = records(capture_file)
        matches = [r for r in rows if r['flow_id'] == flow_id]
        if not matches: raise ValueError('flow_id not found; discover IDs with roblox_api_endpoints')
        row = matches[-1]
        for side in ['request', 'response']:
            if not row.get(side): continue
            body = row[side]['body']
            text = json.dumps(body, ensure_ascii=False)
            if len(text) > max_body_chars:
                row[side]['body'] = {'format': body['format'], 'preview': text[:max_body_chars],
                                      'truncated': True, 'sanitized_serialized_chars': len(text)}
        return {'capture_file': file, 'exchange': row}

    @mcp.tool(annotations=read)
    def roblox_api_schema(host: str, path_contains: str, capture_file: str | None = None,
                           method: str | None = None) -> dict:
        """Infer observed request/response field paths and JSON types for a captured API endpoint across its calls. Returns field-type unions and status counts, with source flow IDs; it is evidence-derived, not an official API contract. Useful for understanding nested joinScript configuration, asset batch responses, errors and request-to-response relationships without exposing credentials or mistaking every response for a model file."""
        file, rows = records(capture_file)
        rows = [r for r in rows if r['host'] == host and path_contains in r['path']
                and (not method or r['method'] == method.upper())]
        fields = {'request': {}, 'response': {}}
        for row in rows:
            for side in fields:
                if row.get(side): flatten(row[side]['body'].get('value'), out=fields[side])
        return {'capture_file': file, 'sample_count': len(rows),
                'statuses': dict(Counter(str(r['status']) for r in rows)),
                'fields': {side: {k: sorted(v) for k, v in sorted(mapping.items())} for side, mapping in fields.items()},
                'source_flow_ids': [r['flow_id'] for r in rows[:10]], 'official_contract': False}
