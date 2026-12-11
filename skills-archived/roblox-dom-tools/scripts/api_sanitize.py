"""Roblox API sanitization before persistence or model-visible output."""
import json
import re
from urllib.parse import parse_qsl, urlencode, urlsplit, urlunsplit

REDACTED = '[REDACTED]'
SECRET = re.compile(r'auth|ticket|cookie|csrf|token|secret|passw|session|credential|signature|private.?key|api.?key|captcha|nonce|email|phone|(?:^otp(?:code|value)?$)|(?:^|[_-])otp(?:[_-]|$)', re.I)
JWT = re.compile(r'eyJ[A-Za-z0-9_-]{6,}\.[A-Za-z0-9_-]{6,}\.[A-Za-z0-9_-]{6,}')
BEARER = re.compile(r'(?i)\b(bearer|basic)\s+[A-Za-z0-9._~+/=-]{8,}')
OPAQUE = re.compile(r'[A-Za-z0-9+/_=-]{96,}')
URL = re.compile(r'https?://[^\s"<>]+')
SAFE_HEADERS = {'accept', 'accept-encoding', 'accept-language', 'content-type', 'content-encoding',
                'content-length', 'cache-control', 'etag', 'last-modified', 'date', 'server', 'user-agent'}


def safe_url(value):
    try:
        parsed = urlsplit(value)
        query = [(k, REDACTED if SECRET.search(k) else safe_text(v, urls=False))
                 for k, v in parse_qsl(parsed.query, keep_blank_values=True)]
        host = parsed.hostname or ''
        if parsed.port: host += ':' + str(parsed.port)
        return urlunsplit((parsed.scheme, host, parsed.path, urlencode(query), ''))
    except ValueError:
        return '[REDACTED_URL]'


def safe_text(value, urls=True):
    value = JWT.sub('[REDACTED_JWT]', value)
    value = BEARER.sub(lambda m: m.group(1) + ' ' + REDACTED, value)
    if urls: value = URL.sub(lambda m: safe_url(m.group()), value)
    value = OPAQUE.sub('[REDACTED_OPAQUE]', value)
    return value[:4000] + ('[TRUNCATED]' if len(value) > 4000 else '')


def sanitize(value, depth=0):
    if depth > 12: return '[DEPTH_LIMIT]'
    if isinstance(value, dict):
        result = {str(k): REDACTED if SECRET.search(str(k)) else sanitize(v, depth + 1)
                  for k, v in list(value.items())[:150]}
        if len(value) > 150: result['__truncated_keys__'] = len(value) - 150
        return result
    if isinstance(value, list):
        result = [sanitize(v, depth + 1) for v in value[:80]]
        if len(value) > 80: result.append({'__truncated_items__': len(value) - 80})
        return result
    if isinstance(value, str):
        stripped = value.lstrip()
        if len(value) <= 128 * 1024 and stripped.startswith(('{', '[')):
            try: return sanitize(json.loads(value), depth + 1)
            except ValueError: pass
        return safe_text(value)
    return value


def safe_headers(headers):
    return {str(k).lower(): safe_text(str(v)) for k, v in headers.items()
            if str(k).lower() in SAFE_HEADERS}


def safe_body(raw, content_type, auth_endpoint=False):
    if auth_endpoint: return {'format': 'redacted_auth_body', 'value': REDACTED}
    if not raw: return {'format': 'empty', 'value': None}
    if len(raw) > 2 * 1024 * 1024: return {'format': 'omitted_large_body', 'bytes': len(raw)}
    mime = (content_type or '').lower()
    if not any(x in mime for x in ['json', 'text', 'xml', 'urlencoded', 'javascript']) and mime:
        return {'format': 'binary', 'bytes': len(raw)}
    try: value = raw.decode('utf-8')
    except UnicodeDecodeError: return {'format': 'binary', 'bytes': len(raw)}
    try:
        parsed = json.loads(value)
        result = {'format': 'json', 'value': sanitize(parsed)}
        if isinstance(parsed, list): result['original_item_count'] = len(parsed)
        return result
    except ValueError: pass
    if 'urlencoded' in mime:
        return {'format': 'form', 'value': [{'name': k, 'value': REDACTED if SECRET.search(k) else safe_text(v)}
                                           for k, v in parse_qsl(value, keep_blank_values=True)]}
    # Free-form text is structure-poor: remove credential assignments as well.
    value = re.sub(r'(?i)((?:token|ticket|password|secret|cookie|authorization)\s*[:=]\s*)[^\s,;<]+',
                   lambda m: m.group(1) + REDACTED, value)
    return {'format': 'text', 'value': safe_text(value)}
