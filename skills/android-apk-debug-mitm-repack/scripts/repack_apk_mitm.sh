#!/usr/bin/env bash
# Lossless Android APK repacking for local debugging & mitmproxy HTTPS observability:
# - Uses a temporary Case-Sensitive APFS sparseimage on macOS to prevent case-collision resource corruption
# - Preserves all classes*.dex byte-for-byte via apktool -s (--no-src)
# - Sets android:debuggable="true", injects network_security_config trusting system + user (+ optional local mitmproxy CA)
# - Aligns with 16KB page size (zipalign -P 16 -f 4) and signs with v1+v2+v3 debug keystore
# - Runs 4 static verification gates before finishing
set -euo pipefail

usage() {
  cat <<'USAGE'
Usage:
  repack_apk_mitm.sh --apk <input.apk> [--out <output.apk>] [options]

Options:
  --apk <path>          Input standalone APK path (required)
  --out <path>          Output APK path (default: <input-stem>-rea-mitm-debug.apk)
  --ca <path>           CA PEM to bundle into res/raw/rea_mitmproxy_ca.pem
                        (default: ~/.mitmproxy/mitmproxy-ca-cert.pem if present)
  --no-bundle-ca        Do not bundle a raw CA PEM; trust system + user CAs only
  --no-cleartext        Keep cleartextTrafficPermitted="false" and do not force usesCleartextTraffic="true"
  --keystore <path>     Keystore for apksigner (default: ~/.android/debug.keystore)
  --ks-alias <name>     Keystore alias (default: androiddebugkey)
  --ks-pass <pass>      Keystore/key password (default: android)
  --apktool <path>      Explicit apktool binary path
  --image-size <size>   Sparse APFS volume size on macOS (default: 2g)
  -h, --help            Show this help
USAGE
}

APK=""
OUT=""
CA_PEM="$HOME/.mitmproxy/mitmproxy-ca-cert.pem"
BUNDLE_CA=1
ALLOW_CLEARTEXT=1
KEYSTORE="$HOME/.android/debug.keystore"
KS_ALIAS="androiddebugkey"
KS_PASS="android"
APKTOOL_BIN=""
IMAGE_SIZE="2g"

while [[ $# -gt 0 ]]; do
  case "$1" in
    --apk) APK="${2:-}"; shift 2 ;;
    --out) OUT="${2:-}"; shift 2 ;;
    --ca) CA_PEM="${2:-}"; BUNDLE_CA=1; shift 2 ;;
    --no-bundle-ca) BUNDLE_CA=0; shift ;;
    --no-cleartext) ALLOW_CLEARTEXT=0; shift ;;
    --keystore) KEYSTORE="${2:-}"; shift 2 ;;
    --ks-alias) KS_ALIAS="${2:-}"; shift 2 ;;
    --ks-pass) KS_PASS="${2:-}"; shift 2 ;;
    --apktool) APKTOOL_BIN="${2:-}"; shift 2 ;;
    --image-size) IMAGE_SIZE="${2:-}"; shift 2 ;;
    -h|--help) usage; exit 0 ;;
    *) echo "Unknown argument: $1" >&2; usage; exit 2 ;;
  esac
done

if [[ -z "$APK" || ! -f "$APK" ]]; then
  echo "[error] Missing or unreadable --apk: ${APK:-<empty>}" >&2
  exit 2
fi

APK="$(cd "$(dirname "$APK")" && pwd)/$(basename "$APK")"
if [[ -z "$OUT" ]]; then
  OUT="${APK%.apk}-rea-mitm-debug.apk"
fi
mkdir -p "$(dirname "$OUT")"

# Locate apktool
if [[ -z "$APKTOOL_BIN" ]]; then
  if [[ -x "$HOME/yongyue/jingpin/.tools/bin/apktool" ]]; then
    APKTOOL_BIN="$HOME/yongyue/jingpin/.tools/bin/apktool"
  elif command -v apktool >/dev/null 2>&1; then
    APKTOOL_BIN="$(command -v apktool)"
  else
    echo "[error] apktool not found (checked ~/yongyue/jingpin/.tools/bin/apktool and PATH)" >&2
    exit 1
  fi
fi

# Locate Android SDK build-tools
ANDROID_SDK="${ANDROID_HOME:-${ANDROID_SDK_ROOT:-$HOME/Library/Android/sdk}}"
BUILD_TOOLS_DIR="$(find "$ANDROID_SDK/build-tools" -mindepth 1 -maxdepth 1 -type d 2>/dev/null | sort -V | tail -n 1 || true)"
if [[ -z "$BUILD_TOOLS_DIR" ]]; then
  echo "[error] Android SDK build-tools not found under $ANDROID_SDK/build-tools" >&2
  exit 1
fi
AAPT2="$BUILD_TOOLS_DIR/aapt2"
ZIPALIGN="$BUILD_TOOLS_DIR/zipalign"
APKSIGNER="$BUILD_TOOLS_DIR/apksigner"

for bin in "$AAPT2" "$ZIPALIGN" "$APKSIGNER"; do
  if [[ ! -x "$bin" ]]; then
    echo "[error] Missing build-tools binary: $bin" >&2
    exit 1
  fi
done

if [[ ! -f "$KEYSTORE" ]]; then
  echo "[error] Keystore not found: $KEYSTORE" >&2
  exit 1
fi

if [[ "$BUNDLE_CA" -eq 1 && ! -f "$CA_PEM" ]]; then
  echo "[warn] CA file not found at $CA_PEM; falling back to system + user trust anchors only" >&2
  BUNDLE_CA=0
fi

# Report case-collision stats on input APK
echo "=== 1. Preflight input APK ==="
python3 - "$APK" <<'PY'
import sys, zipfile
apk = sys.argv[1]
with zipfile.ZipFile(apk) as z:
    infos = z.infolist()
    names = [i.filename for i in infos]
    seen = {}
    collisions = 0
    for n in names:
        k = n.lower()
        if k in seen:
            collisions += 1
        else:
            seen[k] = n
    so = [i for i in infos if i.filename.endswith(".so")]
    print(f"input_entries={len(infos)} case_collisions={collisions} so_count={len(so)}")
PY

# Prepare workspace (Case-Sensitive APFS sparseimage on macOS; mktemp dir on Linux)
RUN_ID="apk-repack-$$-$(date +%s)"
WORK_MNT=""
SPARSE_IMG=""

cleanup() {
  set +e
  if [[ -n "$SPARSE_IMG" && -n "$WORK_MNT" ]]; then
    if mount | grep -q "$WORK_MNT"; then
      hdiutil detach "$WORK_MNT" -force >/dev/null 2>&1 || true
    fi
    rm -rf "$SPARSE_IMG" "$WORK_MNT"
  elif [[ -n "$WORK_MNT" ]]; then
    rm -rf "$WORK_MNT"
  fi
}
trap cleanup EXIT

if [[ "$(uname -s)" == "Darwin" ]]; then
  SPARSE_IMG="/tmp/${RUN_ID}.sparseimage"
  WORK_MNT="/tmp/${RUN_ID}-mnt"
  mkdir -p "$WORK_MNT"
  hdiutil create -size "$IMAGE_SIZE" -type SPARSE -fs "Case-sensitive APFS" -volname "ApkRepackCS" "$SPARSE_IMG" >/dev/null
  hdiutil attach "$SPARSE_IMG" -mountpoint "$WORK_MNT" -nobrowse >/dev/null
  echo "[workspace] Mounted Case-sensitive APFS at $WORK_MNT"
else
  WORK_MNT="$(mktemp -d "/tmp/${RUN_ID}.XXXXXX")"
  echo "[workspace] Using directory $WORK_MNT"
fi

DEC="$WORK_MNT/decoded"

echo "=== 2. Decode resources with apktool -s (DEX untouched) ==="
"$APKTOOL_BIN" d -s -f "$APK" -o "$DEC"

echo "=== 3. Inject network_security_config and patch AndroidManifest.xml ==="
mkdir -p "$DEC/res/xml"
CA_LINE=""
if [[ "$BUNDLE_CA" -eq 1 ]]; then
  mkdir -p "$DEC/res/raw"
  cp "$CA_PEM" "$DEC/res/raw/rea_mitmproxy_ca.pem"
  CA_LINE='            <certificates src="@raw/rea_mitmproxy_ca" />'
  CA_HASH="$(openssl x509 -inform PEM -subject_hash_old -in "$CA_PEM" -noout 2>/dev/null || echo unknown)"
  echo "[ca] Bundled $CA_PEM -> res/raw/rea_mitmproxy_ca.pem (hash=$CA_HASH)"
fi

CLEARTEXT_ATTR="true"
if [[ "$ALLOW_CLEARTEXT" -eq 0 ]]; then
  CLEARTEXT_ATTR="false"
fi

cat > "$DEC/res/xml/rea_network_security_config.xml" <<EOF
<?xml version="1.0" encoding="utf-8"?>
<network-security-config>
    <base-config cleartextTrafficPermitted="${CLEARTEXT_ATTR}">
        <trust-anchors>
            <certificates src="system" />
            <certificates src="user" />
${CA_LINE}
        </trust-anchors>
    </base-config>
    <debug-overrides>
        <trust-anchors>
            <certificates src="system" />
            <certificates src="user" />
${CA_LINE}
        </trust-anchors>
    </debug-overrides>
</network-security-config>
EOF

python3 - "$DEC/AndroidManifest.xml" "$ALLOW_CLEARTEXT" <<'PY'
from pathlib import Path
import re, sys

manifest_path = Path(sys.argv[1])
allow_cleartext = sys.argv[2] == "1"
txt = manifest_path.read_text(encoding="utf-8")

def set_attr(tag, attr, value):
    pat = re.compile(rf'{re.escape(attr)}="[^"]*"')
    if pat.search(tag):
        return pat.sub(f'{attr}="{value}"', tag, count=1)
    return tag[:-1] + f' {attr}="{value}">'

def patch_app(m):
    tag = m.group(0)
    tag = set_attr(tag, "android:debuggable", "true")
    tag = set_attr(tag, "android:networkSecurityConfig", "@xml/rea_network_security_config")
    if allow_cleartext:
        tag = set_attr(tag, "android:usesCleartextTraffic", "true")
    return tag

new_txt, n = re.subn(r'<application\b[^>]*>', patch_app, txt, count=1)
if n != 1:
    raise SystemExit(f"Expected 1 <application> tag, found {n}")
manifest_path.write_text(new_txt, encoding="utf-8")
PY

echo "=== 4. Rebuild APK with apktool b ==="
"$APKTOOL_BIN" b "$DEC" -o "$WORK_MNT/unsigned.apk"

echo "=== 5. Zipalign (16KB .so page alignment) ==="
"$ZIPALIGN" -P 16 -f 4 "$WORK_MNT/unsigned.apk" "$WORK_MNT/aligned.apk"
"$ZIPALIGN" -c -P 16 4 "$WORK_MNT/aligned.apk"
echo "[verify] zipalign -c -P 16 4: OK"

echo "=== 6. Sign APK (v1 + v2 + v3) ==="
"$APKSIGNER" sign \
  --ks "$KEYSTORE" \
  --ks-pass "pass:${KS_PASS}" \
  --key-pass "pass:${KS_PASS}" \
  --ks-key-alias "$KS_ALIAS" \
  --v1-signing-enabled true \
  --v2-signing-enabled true \
  --v3-signing-enabled true \
  --out "$OUT" \
  "$WORK_MNT/aligned.apk"

echo "=== 7. Static verification gates ==="
"$APKSIGNER" verify --verbose --print-certs "$OUT" | grep -E "Verifies|Verified using v[123]|Signer #1 certificate SHA-1|Signer #1 certificate SHA-256"
"$AAPT2" dump badging "$OUT" | grep -E "package:|application-debuggable|targetSdkVersion|native-code"
"$AAPT2" dump xmltree "$OUT" --file AndroidManifest.xml | grep -E "debuggable|networkSecurityConfig|usesCleartextTraffic|extractNativeLibs"
"$AAPT2" dump xmltree "$OUT" --file res/xml/rea_network_security_config.xml

python3 - "$APK" "$OUT" "$BUNDLE_CA" <<'PY'
import sys, zipfile
orig_apk, out_apk, bundle_ca = sys.argv[1], sys.argv[2], sys.argv[3] == "1"
with zipfile.ZipFile(orig_apk) as z0, zipfile.ZipFile(out_apk) as z1:
    i0, i1 = z0.infolist(), z1.infolist()
    so0 = [i for i in i0 if i.filename.endswith(".so")]
    so1 = [i for i in i1 if i.filename.endswith(".so")]
    arsc_stored = z1.getinfo("resources.arsc").compress_type == 0
    so_stored = sum(1 for i in so1 if i.compress_type == 0)
    print(f"entries: orig={len(i0)} out={len(i1)}")
    print(f"resources.arsc stored={arsc_stored}")
    print(f".so count: orig={len(so0)} out={len(so1)} stored={so_stored}")
    if "assets/index.android.bundle" in z1.namelist():
        print("index.android.bundle stored=", z1.getinfo("assets/index.android.bundle").compress_type == 0)
    assert arsc_stored, "resources.arsc must be STORED (uncompressed)"
    assert len(so1) == len(so0) and so_stored == len(so1), ".so count or STORED compression mismatch"
    assert "res/xml/rea_network_security_config.xml" in z1.namelist(), "missing rea_network_security_config.xml"
    if bundle_ca:
        assert "res/raw/rea_mitmproxy_ca.pem" in z1.namelist(), "missing rea_mitmproxy_ca.pem"
print("[verify] ZIP integrity & compression checks: OK")
PY

echo "=== DONE ==="
ls -lh "$OUT"
shasum -a 256 "$OUT"
