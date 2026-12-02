#!/usr/bin/env bash
set -euo pipefail

export PATH="/opt/homebrew/bin:/usr/local/bin:/usr/bin:/bin:${PATH:-}"

REPO_ROOT="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
cd "${REPO_ROOT}"

MODE="${1:-all}"

python3 - "${MODE}" <<'PY'
import os
import re
import subprocess
import sys

mode = sys.argv[1]
if mode == "--staged":
    cmd = ["git", "diff", "--cached", "--name-only", "--diff-filter=ACM", "-z"]
else:
    cmd = ["git", "ls-files", "--cached", "--others", "--exclude-standard", "-z"]

raw = subprocess.check_output(cmd)
paths = [p.decode("utf-8", "surrogateescape") for p in raw.split(b"\0") if p]

FORBIDDEN_NAME_RE = re.compile(
    r"(^|/)(\.env(\..+)?|key\.properties|google-play-api-key\.json|.*\.(pem|key|p8|p12|jks|keystore))$",
    re.IGNORECASE,
)

# High-confidence secret patterns; do NOT print matched values on failure.
SECRET_PATTERNS = [
    ("github_token", re.compile(r"(?:^|[^A-Za-z0-9_])(ghp_[A-Za-z0-9]{20,}|gho_[A-Za-z0-9]{20,}|github_pat_[A-Za-z0-9_]{30,})")),
    ("api_sk_token", re.compile(r"(?:^|[^A-Za-z0-9_])sk-(?:proj-|ant-)?[A-Za-z0-9_-]{24,}")),
    ("sentry_token", re.compile(r"(?:^|[^A-Za-z0-9_])sntrys_[A-Za-z0-9]{20,}")),
    ("aws_access_key", re.compile(r"(?:^|[^A-Za-z0-9_])AKIA[0-9A-Z]{16}(?:[^A-Za-z0-9_]|$)")),
    ("google_api_key", re.compile(r"(?:^|[^A-Za-z0-9_])AIza[0-9A-Za-z_-]{35}")),
    ("slack_token", re.compile(r"(?:^|[^A-Za-z0-9_])xox[baprs]-[0-9A-Za-z-]{10,}")),
    ("private_key_header", re.compile(r"-----BEGIN (?:RSA |EC |OPENSSH |PGP |DSA )?PRIVATE KEY-----")),
    ("jwt_token", re.compile(r"(?:^|[^A-Za-z0-9_-])eyJ[A-Za-z0-9_-]{15,}\.eyJ[A-Za-z0-9_-]{15,}\.[A-Za-z0-9_-]{15,}")),
    (
        "hardcoded_secret_assignment",
        re.compile(
            r"""(?i)(?:api_secret|app_secret|client_secret|private_key|access_token|refresh_token)\s*[:=]\s*["'][A-Za-z0-9._/+=-]{16,}["']"""
        ),
    ),
    (
        "bearer_token",
        re.compile(r"""(?i)Authorization\s*[:=]\s*["']?Bearer\s+[A-Za-z0-9._-]{25,}"""),
    ),
]

# Skip self-scanner file so regex definitions don't trigger themselves.
SKIP_SELF = {"scripts/check-secrets.sh"}

findings = []

for path in paths:
    if path in SKIP_SELF:
        continue
    if FORBIDDEN_NAME_RE.search(path):
        findings.append((path, 0, "forbidden_filename"))
        continue
    if not os.path.isfile(path) or os.path.islink(path):
        continue
    try:
        with open(path, "rb") as f:
            data = f.read()
    except OSError:
        continue
    # Skip binary files
    if b"\x00" in data[:8192]:
        continue
    text = data.decode("utf-8", errors="ignore")
    for idx, line in enumerate(text.splitlines(), start=1):
        for rule_name, pattern in SECRET_PATTERNS:
            if pattern.search(line):
                findings.append((path, idx, rule_name))

if findings:
    print(f"[check-secrets] BLOCKED: found {len(findings)} potential secret(s):", file=sys.stderr)
    for path, line_no, rule in findings[:30]:
        loc = f"{path}:{line_no}" if line_no else path
        print(f"  - {loc} [{rule}]", file=sys.stderr)
    sys.exit(1)

print(f"[check-secrets] OK ({len(paths)} files scanned, mode={mode})")
PY
