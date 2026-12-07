#!/usr/bin/env bash
# Helper CLI for operating & verifying the local 8083 Android observability workbench
# (~/yongyue/loopit-panels: panels-android :8083 + device-mirror :8787 + mitm-android :8082/51821).
set -euo pipefail

PANELS_DIR="${LOOPIT_PANELS_DIR:-$HOME/yongyue/loopit-panels}"
DM_DIR="${DEVICE_MIRROR_DIR:-$HOME/yongyue/new-mini-agent-android-device}"
PANELS_URL="http://127.0.0.1:8083"
DM_URL="http://127.0.0.1:8787"
MITM_URL="http://127.0.0.1:8082"

usage() {
  cat <<'USAGE'
Usage: panel8083.sh <subcommand> [args...]

Subcommands:
  check [--package <pkg>]            Check 8083/8787/8082 health, 8787 logcat liveness,
                                     Android WireGuard tun0, http_proxy, and meta.apps visibility
  up [--restart-dm]                  Start missing components via loopit-panels/up.sh;
                                     --restart-dm safely restarts only device-mirror (:8787)
  mark <label>                       Emit a /wire/mark timestamp on 8083
  logs <package|all> [from] [limit]  Fetch denoised logcat from 8787 (default from=-60s, limit=40)
  wire [after] [grep] [limit]        Query HTTP events from 8083 /wire/query (default after=60s)
  mitm-flows [since_ms] [host_sub]   Summarize recent mitmweb (:8082) flows (redacted, path w/o query)
  tls-errors [pattern]               Show recent TLS handshake failures in mitm-android.out
  set-gms-passthrough                Dynamically add Google/GMS auth domains to mitmweb ignore_hosts
USAGE
}

resolve_mitm_token() {
  curl -s -I "${PANELS_URL}/mitm-entry" --max-time 5 \
    | grep -i '^location:' \
    | sed -E 's/.*token=([0-9a-f]+).*/\1/' \
    | tr -d '\r\n'
}

cmd_check() {
  local pkg=""
  while [[ $# -gt 0 ]]; do
    case "$1" in
      --package) pkg="${2:-}"; shift 2 ;;
      *) echo "Unknown arg: $1" >&2; exit 2 ;;
    esac
  done

  echo "=== 1. loopit-panels status ==="
  if [[ -x "${PANELS_DIR}/status.sh" ]]; then
    "${PANELS_DIR}/status.sh" || true
  else
    echo "[warn] status.sh not found under ${PANELS_DIR}"
  fi

  echo "=== 2. device-mirror (:8787) liveness ==="
  local s1 s2
  s1="$(curl -s --max-time 3 "${DM_URL}/api/status" | python3 -c 'import json,sys; print(json.load(sys.stdin).get("logs","ERR"))' 2>/dev/null || echo DOWN)"
  if [[ "$s1" == "DOWN" || "$s1" == "ERR" ]]; then
    echo "device-mirror: DOWN (${s1})"
  else
    sleep 2
    s2="$(curl -s --max-time 3 "${DM_URL}/api/status" | python3 -c 'import json,sys; print(json.load(sys.stdin).get("logs","ERR"))' 2>/dev/null || echo DOWN)"
    echo "device-mirror logs counter: ${s1} -> ${s2}"
    if [[ "$s1" == "$s2" ]]; then
      echo "[warn] logcat counter did not increment over 2s (verify screen activity or restart device-mirror)"
    fi
  fi

  echo "=== 3. Android ADB / WireGuard / proxy ==="
  if command -v adb >/dev/null 2>&1 && adb get-state >/dev/null 2>&1; then
    adb devices -l | sed -n '2p'
    local tun proxy
    tun="$(adb shell ip route show table all 2>/dev/null | grep -m1 'dev tun0' || true)"
    proxy="$(adb shell settings get global http_proxy 2>/dev/null | tr -d '\r\n' || echo unknown)"
    echo "wireguard_tun0: ${tun:-NOT_CONNECTED}"
    echo "global_http_proxy: ${proxy}"
    if [[ -n "$pkg" ]]; then
      local pid
      pid="$(adb shell pidof "$pkg" 2>/dev/null | tr -d '\r\n' || true)"
      echo "target_package: ${pkg} pid=${pid:-NOT_RUNNING}"
      adb shell dumpsys package "$pkg" 2>/dev/null | grep -E "versionName|versionCode|pkgFlags" | head -n 4 || true
    fi
  else
    echo "adb: no connected device"
  fi

  if [[ -n "$pkg" && "$s1" != "DOWN" && -d "${DM_DIR}/node_modules/ws" ]]; then
    echo "=== 4. device-mirror meta.apps check ==="
    node - "$DM_DIR" "$pkg" <<'NODE'
const [dmDir, pkg] = process.argv.slice(2);
const WebSocket = require(`${dmDir}/node_modules/ws`);
const ws = new WebSocket("ws://127.0.0.1:8787/ws");
const timer = setTimeout(() => { console.log("meta.apps: timeout"); process.exit(0); }, 4000);
ws.on("message", (d) => {
  if (typeof d === "string" || d[0] === 123) {
    try {
      const msg = JSON.parse(d.toString());
      if (msg.type === "meta") {
        const apps = msg.apps || [];
        console.log(`in_meta_apps(${pkg})=${apps.includes(pkg)} total_apps=${apps.length} defaultPackage=${msg.defaultPackage}`);
        clearTimeout(timer);
        ws.close();
        process.exit(0);
      }
    } catch {}
  }
});
ws.on("error", (e) => { console.log("ws error:", e.message); clearTimeout(timer); process.exit(0); });
NODE
  fi
}

cmd_up() {
  local restart_dm=0
  while [[ $# -gt 0 ]]; do
    case "$1" in
      --restart-dm) restart_dm=1; shift ;;
      *) echo "Unknown arg: $1" >&2; exit 2 ;;
    esac
  done

  if [[ "$restart_dm" -eq 1 ]]; then
    echo "[up] Restarting device-mirror (:8787) only..."
    local dm_pids
    dm_pids="$(lsof -tiTCP:8787 -sTCP:LISTEN 2>/dev/null || true)"
    if [[ -n "$dm_pids" ]]; then
      kill $dm_pids 2>/dev/null || true
      sleep 1
    fi
  fi

  "${PANELS_DIR}/up.sh"
}

cmd_mark() {
  local label="${1:-mark}"
  local encoded
  encoded="$(python3 -c 'import urllib.parse,sys; print(urllib.parse.quote(sys.argv[1]))' "$label")"
  curl -s "${PANELS_URL}/wire/mark?label=${encoded}" --max-time 5
  echo ""
}

cmd_logs() {
  local pkg="${1:-all}"
  local from="${2:--60s}"
  local limit="${3:-40}"
  curl -s "${DM_URL}/api/logs?package=${pkg}&from=${from}" --max-time 8 | python3 -c '
import json, sys
limit = int(sys.argv[1])
d = json.load(sys.stdin)
entries = d.get("entries", [])
ssl_errs = [e for e in entries if "SSLHandshake" in e.get("message", "") or "CertPathValidator" in e.get("message", "")]
crashes = [e for e in entries if e.get("tag") == "AndroidRuntime" or "FATAL EXCEPTION" in e.get("message", "")]
noisy = {"FileUtils", "gralloc4", "TrafficStats", "OpenGLRenderer", "libMEOW", "SQLiteLog",
         "ViewManagerPropertyUpdater", "IntBufferBatchMountItem", "jni_lib_merge",
         "BufferQueueConsumer", "BLASTBufferQueue"}
biz = [
    e for e in entries
    if e.get("tag") not in noisy
    and "[okhttp]:" not in e.get("message", "")
    and "CtaAdapter" not in e.get("message", "")
    and "[OkHttp]" not in e.get("message", "")
]
print("total=%d filtered=%d ssl_errors=%d crashes=%d" % (len(entries), len(biz), len(ssl_errs), len(crashes)))
for e in biz[-limit:]:
    print("  %s %s: %s" % (e.get("level", "?"), e.get("tag", ""), e.get("message", "")[:180]))
' "$limit"
}

cmd_wire() {
  local after="${1:-60s}"
  local grep_q="${2:-}"
  local limit="${3:-50}"
  local url="${PANELS_URL}/wire/query?after=${after}&kind=http&limit=${limit}"
  if [[ -n "$grep_q" ]]; then
    local enc
    enc="$(python3 -c 'import urllib.parse,sys; print(urllib.parse.quote(sys.argv[1]))' "$grep_q")"
    url="${url}&grep=${enc}"
  fi
  curl -s "$url" --max-time 8 | python3 -c '
import json, sys
d = json.load(sys.stdin)
evs = d.get("events", [])
print("matched=%s returned=%d" % (d.get("matched"), len(evs)))
for e in evs:
    print("  %s %-4s %s%s -> %s (%sms) err=%s" % (e.get("time"), e.get("method", ""), e.get("host", ""), e.get("path", ""), e.get("status"), e.get("durationMs"), e.get("error")))
'
}

cmd_mitm_flows() {
  local since_ms="${1:-0}"
  local host_sub="${2:-}"
  local token
  token="$(resolve_mitm_token)"
  if [[ -z "$token" ]]; then
    echo "[error] Could not resolve mitmweb token via ${PANELS_URL}/mitm-entry" >&2
    exit 1
  fi
  curl -s "${MITM_URL}/flows.json?token=${token}" --max-time 10 | python3 -c '
import json, sys
since_ms = int(sys.argv[1])
host_sub = sys.argv[2].lower()
flows = json.load(sys.stdin)
matched = []
for f in flows:
    req = f.get("request") or {}
    ts_ms = int((req.get("timestamp_start") or 0) * 1000)
    if ts_ms < since_ms:
        continue
    host = req.get("pretty_host") or req.get("host") or ""
    if host_sub and host_sub not in host.lower():
        continue
    res = f.get("response") or {}
    path = (req.get("path") or "").split("?")[0]
    err = (f.get("error") or {}).get("msg")
    matched.append((req.get("method", ""), host, path, res.get("status_code"), err))
print("flows=%d" % len(matched))
for m, h, p, s, e in matched[-60:]:
    print("  %-4s %s%s -> %s err=%s" % (m, h, p[:80], s, e))
' "$since_ms" "$host_sub"
}

cmd_tls_errors() {
  local pattern="${1:-}"
  local log_file="${PANELS_DIR}/logs/mitm-android.out"
  if [[ ! -f "$log_file" ]]; then
    echo "[warn] Log file not found: $log_file"
    exit 0
  fi
  if [[ -n "$pattern" ]]; then
    tail -n 300 "$log_file" | grep -i "TLS handshake failed" | grep -iE "$pattern" | tail -n 30 || echo "(none matching: $pattern)"
  else
    tail -n 300 "$log_file" | grep -i "TLS handshake failed" | tail -n 30 || echo "(no recent TLS handshake failures)"
  fi
}

cmd_set_gms_passthrough() {
  local token
  token="$(resolve_mitm_token)"
  if [[ -z "$token" ]]; then
    echo "[error] Could not resolve mitmweb token via ${PANELS_URL}/mitm-entry" >&2
    exit 1
  fi
  local cj xsrf payload
  cj="$(mktemp /tmp/mitm8082.cj.XXXXXX)"
  trap 'rm -f "$cj"' RETURN
  curl -s -c "$cj" "${MITM_URL}/?token=${token}" >/dev/null
  # Merge existing ignore_hosts with Google/GMS auth passthrough rules
  payload="$(curl -s "${MITM_URL}/options?token=${token}" | python3 -c '
import json, sys
opts = json.load(sys.stdin)
cur = list((opts.get("ignore_hosts") or {}).get("value") or [])
defaults = [
    r"^(?:android|clientauthconfig|oauth2|oauthaccountmanager|play|www|people-pa|peoplestack-pa|securetoken|identitytoolkit)\.googleapis\.com:443$",
    r"^accounts\.google\.com:443$",
    r"^connectivitycheck\.gstatic\.com:443$",
]
for item in defaults:
    if item not in cur:
        cur.append(item)
print(json.dumps({"ignore_hosts": cur}))
')"
  # Tornado double-submit XSRF pattern used by mitmweb 12.x
  xsrf="$(python3 -c 'import secrets; print(secrets.token_hex(16))')"
  local code
  code="$(curl -s -o /dev/null -w '%{http_code}' -b "$cj" \
    --cookie "_mitmproxy_xsrf=${xsrf}" \
    -X PUT "${MITM_URL}/options?token=${token}" \
    -H "Content-Type: application/json" \
    -H "X-XSRFToken: ${xsrf}" \
    -d "$payload")"
  if [[ "$code" != "200" ]]; then
    echo "[error] PUT /options returned HTTP ${code}" >&2
    exit 1
  fi
  echo "[ok] Updated mitm-android ignore_hosts (HTTP 200):"
  curl -s "${MITM_URL}/options?token=${token}" | python3 -c 'import json,sys; print(json.dumps(json.load(sys.stdin)["ignore_hosts"]["value"], indent=2))'
}

cmd="${1:-}"
shift || true
case "$cmd" in
  check) cmd_check "$@" ;;
  up) cmd_up "$@" ;;
  mark) cmd_mark "$@" ;;
  logs) cmd_logs "$@" ;;
  wire) cmd_wire "$@" ;;
  mitm-flows) cmd_mitm_flows "$@" ;;
  tls-errors) cmd_tls_errors "$@" ;;
  set-gms-passthrough) cmd_set_gms_passthrough "$@" ;;
  -h|--help|"") usage; exit 0 ;;
  *) echo "Unknown subcommand: $cmd" >&2; usage; exit 2 ;;
esac
