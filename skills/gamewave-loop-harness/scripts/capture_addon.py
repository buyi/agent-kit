import hashlib
import json
import os
from pathlib import Path
import re
import time
from urllib.parse import parse_qsl, urlencode, urlsplit, urlunsplit

ROOT = Path(os.environ['GAMEWAVE_CAPTURE_DIR']).expanduser().resolve()
ROOT.mkdir(mode=0o700, exist_ok=True)
BODIES = ROOT / 'bodies'
BODIES.mkdir(mode=0o700, exist_ok=True)
SECRET = re.compile(r'token|password|cookie|authorization|secret|phone|email|device.?id|user.?id|signature|session|account|credential|client.?id|api.?key|player.?id|sharedByPlayer|shareId', re.I)
used_bytes = sum(p.stat().st_size for p in BODIES.iterdir())

def url_clean(value):
    u = urlsplit(value)
    path = re.sub(r'(/g/[^/]+/r/).*', r'\1[REDACTED-ROOM-SESSION]', u.path)
    query = urlencode([(k, '[REDACTED]' if SECRET.search(k) else v) for k, v in parse_qsl(u.query, keep_blank_values=True)])
    return urlunsplit((u.scheme, u.netloc, path, query, ''))

def clean(value):
    if isinstance(value, dict):
        return {k: '[REDACTED]' if SECRET.search(k) else clean(v) for k, v in value.items()}
    if isinstance(value, list):
        return [clean(v) for v in value]
    if isinstance(value, str):
        if re.search(r'eyJ[A-Za-z0-9_-]+\.[A-Za-z0-9_-]+\.', value):
            return '[REDACTED]'
        if value.startswith(('http://', 'https://', 'ws://', 'wss://')):
            return url_clean(value)
        if value.lstrip().startswith(('{', '[')):
            try:
                return clean(json.loads(value))
            except ValueError:
                pass
        return value[:50000]
    return value

def emit(row):
    path = ROOT / 'network.ndjson'
    with path.open('a') as out:
        out.write(json.dumps(row, ensure_ascii=False) + '\n')
    path.chmod(0o600)

def response(flow):
    global used_bytes
    request, response = flow.request, flow.response
    host = request.pretty_host
    row = {'schema': 2, 'id': flow.id, 'requestAt': request.timestamp_start,
           'responseAt': response.timestamp_end, 'method': request.method,
           'url': url_clean(request.pretty_url), 'host': host,
           'path': urlsplit(url_clean(request.pretty_url)).path,
           'status': response.status_code, 'tls': bool(flow.server_conn.tls),
           'requestBytes': len(request.raw_content or b''), 'responseBytes': len(response.raw_content or b''),
           'contentType': response.headers.get('content-type', ''),
           'requestHeaderNames': list(request.headers),
           'requestHeaders': {k: request.headers[k] for k in ['range', 'if-range', 'if-none-match', 'accept', 'accept-encoding', 'content-type'] if k in request.headers},
           'responseHeaders': {k: response.headers[k] for k in ['content-type', 'content-length', 'content-encoding', 'cache-control', 'etag', 'last-modified', 'access-control-allow-origin', 'content-range', 'accept-ranges', 'vary'] if k in response.headers},
           'attribution': 'emulator-proxy; correlate CDP URL/project/time before attributing game requests'}
    for side, message in [('request', request), ('response', response)]:
        if len(message.raw_content or b'') <= 8*1024*1024 and 'json' in message.headers.get('content-type', ''):
            try:
                row[side+'Json'] = clean(json.loads(message.get_text()))
            except (ValueError, UnicodeError):
                pass
    # Archive only public game static files; API response data stays sanitized above.
    public_asset = host.endswith(('neon-arcade.ai', 'game-wave.ai', 'loopit.me')) and any(s in row['path'] for s in ['/sites/', '/feed_cover/', '/assets/', '/games/'])
    if public_asset and request.method == 'GET' and response.status_code == 200 and 'json' not in row['contentType']:
        try:
            body = response.content or b''
            if len(body) <= 64*1024*1024 and used_bytes + len(body) <= 2*1024**3:
                sha = hashlib.sha256(body).hexdigest()
                file = BODIES / sha
                if not file.exists():
                    file.write_bytes(body)
                    file.chmod(0o600)
                    used_bytes += len(body)
                row['bodyArtifact'] = 'bodies/' + sha
                row['bodySha256'] = sha
                row['decodedBytes'] = len(body)
            else:
                row['bodyOmitted'] = '64MiB per file / 2GiB total archive bound'
        except Exception as error:
            row['bodyOmitted'] = type(error).__name__
    emit(row)

def error(flow):
    emit({'schema': 2, 'id': flow.id, 'requestAt': flow.request.timestamp_start,
          'method': flow.request.method, 'url': url_clean(flow.request.pretty_url),
          'host': flow.request.pretty_host, 'path': urlsplit(url_clean(flow.request.pretty_url)).path,
          'error': str(flow.error)[:300]})

def running():
    emit({'kind': 'collectorReady', 'at': time.time(), 'schema': 2})
