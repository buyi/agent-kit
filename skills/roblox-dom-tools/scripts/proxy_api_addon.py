"""Passive Roblox HTTP request/response recorder; sanitize before writing."""
import importlib
import json
import os
from pathlib import Path
import re
import sys
import time
from mitmproxy import ctx

sys.path.insert(0, str(Path(__file__).resolve().parent))
import api_sanitize
# mitmproxy keeps imported modules cached after a script is detached.
# Refresh the sanitizer when attaching a new recorder after a tool update.
importlib.reload(api_sanitize)
from api_sanitize import safe_body, safe_headers, safe_text, SECRET, REDACTED

RUNTIME = Path(os.environ.get('RBX_DOM_RUNTIME', Path.home() / '.local/share/roblox-dom-tools'))


class ApiCapture:
    def __init__(self):
        self.config = json.loads((RUNTIME / 'api-capture-request.json').read_text())
        self.output = Path(self.config['capture_file'])
        self.seen = set()
        self.count = 0

    def emit(self, value):
        fd = os.open(self.output, os.O_WRONLY | os.O_APPEND | os.O_CREAT, 0o600)
        with os.fdopen(fd, 'a') as out:
            out.write(json.dumps(value, ensure_ascii=False) + '\n')

    def running(self):
        view = getattr(ctx.master, 'view', None)
        if view is None:
            self.emit({'kind': 'capture_error', 'error': 'proxy_view_unavailable'})
            return
        for flow in list(view):
            if flow.type == 'http': self.record(flow, history=True)
        self.emit({'kind': 'history_complete', 'ts': int(time.time() * 1000), 'records': self.count})

    def record(self, flow, history=False):
        if self.count >= self.config['max_records']: return
        request = flow.request
        host = request.pretty_host.lower().rstrip('.')
        if not (host == 'roblox.com' or host.endswith('.roblox.com') or host.endswith('.rbxcdn.com')): return
        if self.config['hosts'] and host not in self.config['hosts']: return
        peer = flow.client_conn.peername
        if not peer or peer[0] != self.config['client_ip']: return
        ts = int(request.timestamp_start * 1000)
        if ts < self.config['start_ms'] or (self.config['end_ms'] and ts > self.config['end_ms']): return
        if not flow.response and not flow.error: return
        key = (flow.id, bool(flow.response), str(flow.error))
        if key in self.seen: return
        self.seen.add(key)
        response = flow.response
        path = request.path.split('?', 1)[0]
        auth_endpoint = host.startswith('auth.') or bool(re.search(r'/(?:login|logout|signup|challenge|otp)(?:/|$)', path, re.I))
        def describe(message):
            if message is None: return None
            ctype = message.headers.get('content-type', '')
            encoded_bytes = len(message.raw_content or b'')
            textual = any(t in ctype.lower() for t in ['json', 'text', 'xml', 'urlencoded', 'javascript'])
            if encoded_bytes > 2 * 1024 * 1024 or (ctype and not textual):
                body = {'format': 'binary_or_large', 'bytes': encoded_bytes}
            else:
                body = safe_body(message.get_content(strict=False), ctype, auth_endpoint)
            return {'headers': safe_headers(message.headers), 'content_type': ctype,
                    'encoded_bytes': encoded_bytes, 'body': body}
        req = describe(request)
        req['query'] = [{'name': str(k), 'value': REDACTED if SECRET.search(k) else safe_text(v)}
                        for k, v in request.query.items(multi=True)]
        result = {'schema': 'roblox-api.capture/1', 'kind': 'http', 'sanitized': True,
                  'flow_id': flow.id, 'request_at_ms': ts, 'recorded_at_ms': int(time.time() * 1000),
                  'history': history, 'method': request.method, 'host': host, 'path': safe_text(path),
                  'status': response.status_code if response else None,
                  'duration_ms': int(((response.timestamp_end or time.time()) - request.timestamp_start) * 1000) if response else None,
                  'capture_mode': getattr(flow.client_conn.proxy_mode, 'type_name', None),
                  'client_ip': peer[0], 'request': req, 'response': describe(response),
                  'error': safe_text(str(flow.error)) if flow.error else None}
        self.emit(result)
        self.count += 1

    def response(self, flow): self.record(flow)
    def error(self, flow): self.record(flow)
    def done(self): self.emit({'kind': 'capture_end', 'ts': int(time.time() * 1000), 'records': self.count})


addons = [ApiCapture()]
