"""Attach a passive sanitizer to the existing local WireGuard proxy, then restore it."""
import fcntl
import http.cookiejar
import json
import os
from pathlib import Path
import re
import time
import urllib.error
import urllib.request
import uuid

RUNTIME = Path(os.environ.get('RBX_DOM_RUNTIME', Path.home() / '.local/share/roblox-dom-tools'))
ORIGIN = 'http://127.0.0.1:8082'
LOG = Path(os.environ.get('RBX_DOM_PROXY_LOG', Path.home() / 'yongyue/loopit-panels/logs/mitm-android.out'))
ADDON = str(Path(__file__).resolve().with_name('proxy_api_addon.py'))


def connection():
    candidates = list(dict.fromkeys(re.findall(r'(?:\?|&)token=([A-Za-z0-9_-]+)', LOG.read_text(errors='replace'))))
    for token in reversed(candidates):
        jar = http.cookiejar.CookieJar()
        opener = urllib.request.build_opener(urllib.request.HTTPCookieProcessor(jar))
        try:
            with opener.open(ORIGIN + '/options?token=' + token, timeout=4) as response:
                return opener, jar, token, json.load(response)
        except urllib.error.HTTPError as error:
            if error.code != 403: raise RuntimeError('Local proxy HTTP ' + str(error.code)) from None
    raise RuntimeError('No active local proxy authentication session')


def scripts_set(opener, jar, token, scripts):
    try:
        with opener.open(ORIGIN + '/updates?token=' + token, timeout=4) as response: response.read(0)
    except urllib.error.HTTPError as error:
        if error.code != 400: raise RuntimeError('Proxy XSRF setup HTTP ' + str(error.code)) from None
    xsrf = next((cookie.value for cookie in jar if cookie.name in ('_mitmproxy_xsrf', '_xsrf')), '')
    if not xsrf: raise RuntimeError('Proxy did not issue its XSRF cookie')
    request = urllib.request.Request(ORIGIN + '/options?token=' + token,
        data=json.dumps({'scripts': scripts}).encode(), method='PUT',
        headers={'Content-Type': 'application/json', 'X-XSRFToken': xsrf})
    try:
        with opener.open(request, timeout=10) as response: response.read()
    except urllib.error.HTTPError as error:
        raise RuntimeError('Proxy addon update HTTP ' + str(error.code)) from None


def capture(start_ms=0, end_ms=None, hosts=None, duration_seconds=0, max_records=2000):
    if not 0 <= duration_seconds <= 30: raise ValueError('duration_seconds must be 0..30')
    if not 1 <= max_records <= 5000: raise ValueError('max_records must be 1..5000')
    if end_ms is not None and end_ms < start_ms: raise ValueError('end_ms precedes start_ms')
    hosts = hosts or []
    if any(not (h == 'roblox.com' or h.endswith('.roblox.com') or h.endswith('.rbxcdn.com')) for h in hosts):
        raise ValueError('Only Roblox/Roblox CDN hosts are supported')
    RUNTIME.mkdir(parents=True, exist_ok=True)
    with (RUNTIME / 'api-capture.lock').open('w') as lock:
        fcntl.flock(lock, fcntl.LOCK_EX)
        folder = RUNTIME / 'api-captures' / uuid.uuid4().hex
        folder.mkdir(parents=True, mode=0o700)
        file = folder / 'requests.ndjson'
        config = {'capture_file': str(file), 'start_ms': start_ms or int((time.time() - 7200) * 1000),
                  'end_ms': end_ms, 'hosts': hosts, 'client_ip': '10.0.0.1', 'max_records': max_records}
        (RUNTIME / 'api-capture-request.json').write_text(json.dumps(config))
        opener, jar, token, options = connection()
        original = options['scripts']['value']
        if ADDON in original: raise RuntimeError('An API capture addon is already active')
        try:
            scripts_set(opener, jar, token, original + [ADDON])
            deadline = time.monotonic() + 12
            complete = False
            while time.monotonic() < deadline:
                if file.exists():
                    complete = any('"kind": "history_complete"' in line for line in file.read_text().splitlines())
                    if complete: break
                time.sleep(0.1)
            if not complete: raise RuntimeError('Proxy snapshot did not complete; check scoped addon diagnostics')
            if duration_seconds: time.sleep(duration_seconds)
        finally:
            # Preserve independently added scripts, remove only this recorder.
            opener, jar, token, current = connection()
            scripts_set(opener, jar, token, [s for s in current['scripts']['value'] if s != ADDON])
        rows = [json.loads(line) for line in file.read_text().splitlines()]
        records = [r for r in rows if r.get('schema') == 'roblox-api.capture/1']
        manifest = {'capture_file': str(file), 'record_count': len(records),
                    'requested': config, 'routing_changed': False, 'tls_policy_changed': False,
                    'app_restarted': False, 'sanitized_before_persistence': True, 'addon_removed': True}
        (folder / 'manifest.json').write_text(json.dumps(manifest, indent=2))
        (RUNTIME / 'api-latest.json').write_text(json.dumps(manifest))
        return manifest
