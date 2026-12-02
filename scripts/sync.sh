#!/usr/bin/env bash
set -euo pipefail

export PATH="/opt/homebrew/bin:/usr/local/bin:/usr/bin:/bin:${PATH:-}"

REPO_ROOT="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
cd "${REPO_ROOT}"

STAMP="$(date '+%Y-%m-%d %H:%M:%S')"
echo "[sync ${STAMP}] start"

# 1. Always run full secret scan before staging anything
"${REPO_ROOT}/scripts/check-secrets.sh" all

# 2. Check working tree changes
if [[ -n "$(git status --porcelain)" ]]; then
  git add -A

  # Re-verify staged diff after git add
  "${REPO_ROOT}/scripts/check-secrets.sh" --staged

  CHANGED_COUNT="$(git diff --cached --name-only | wc -l | tr -d ' ')"
  TOP_AREAS="$(git diff --cached --name-only | awk -F/ '{print $1}' | sort -u | paste -sd ',' -)"
  COMMIT_MSG="chore(sync): $(date '+%Y-%m-%d %H:%M') (${CHANGED_COUNT} files: ${TOP_AREAS})"

  git commit -m "${COMMIT_MSG}"
  echo "[sync ${STAMP}] committed: ${COMMIT_MSG}"
else
  echo "[sync ${STAMP}] working tree clean"
fi

# 3. Sync with origin/main if remote exists
if git remote get-url origin >/dev/null 2>&1; then
  git fetch origin main >/dev/null 2>&1 || true
  if git rev-parse --verify origin/main >/dev/null 2>&1; then
    BEHIND="$(git rev-list --count HEAD..origin/main)"
    if [[ "${BEHIND}" -gt 0 ]]; then
      git pull --rebase origin main
    fi
    AHEAD="$(git rev-list --count origin/main..HEAD)"
    if [[ "${AHEAD}" -gt 0 ]]; then
      git push origin main
      echo "[sync ${STAMP}] pushed ${AHEAD} commit(s) to origin/main"
    else
      echo "[sync ${STAMP}] already up to date with origin/main"
    fi
  else
    git push -u origin main
    echo "[sync ${STAMP}] initial push to origin/main"
  fi
else
  echo "[sync ${STAMP}] no origin remote configured; skipped push"
fi
