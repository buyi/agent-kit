#!/usr/bin/env bash
set -euo pipefail

REPO_ROOT="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
SKILLS_SRC="${REPO_ROOT}/skills"
PITFALLS_SRC="${REPO_ROOT}/pitfalls"

# 1. Link shared skills into standard Agent host directories
HOST_DIRS=(
  "${HOME}/.agents/skills"
  "${HOME}/.claude/skills"
  "${HOME}/.codex/skills"
)

linked=0
skipped=0

for host_dir in "${HOST_DIRS[@]}"; do
  mkdir -p "${host_dir}"
  for skill_path in "${SKILLS_SRC}"/*; do
    [[ -d "${skill_path}" ]] || continue
    skill_name="$(basename "${skill_path}")"
    target="${host_dir}/${skill_name}"
    if [[ -e "${target}" && ! -L "${target}" ]]; then
      skipped=$((skipped + 1))
      continue
    fi
    ln -sfn "${skill_path}" "${target}"
    linked=$((linked + 1))
  done
done

# 2. Ensure core personal skills are also linked for Antigravity (.gemini/config/skills)
GEMINI_DIR="${HOME}/.gemini/config/skills"
mkdir -p "${GEMINI_DIR}"
for core_skill in design-hardening-gate dual-native-fsd-app-blueprint self-loop-dev loopit-auto-loop loopit-iap-order-query loopit-release-metrics-poll loopit-webview-device-ops loopit-webview-perf-loop android-apk-debug-mitm-repack android-8083-panel-observability; do
  if [[ -d "${SKILLS_SRC}/${core_skill}" ]]; then
    target="${GEMINI_DIR}/${core_skill}"
    if [[ ! -e "${target}" || -L "${target}" ]]; then
      ln -sfn "${SKILLS_SRC}/${core_skill}" "${target}"
    fi
  fi
done

# 3. Preserve legacy compatibility paths used by existing scripts/cards
mkdir -p "${HOME}/yongyue/skill" "${HOME}/yongyue/memory"
if [[ ! -e "${HOME}/yongyue/skill/shared-skills" ]]; then
  ln -s "${SKILLS_SRC}" "${HOME}/yongyue/skill/shared-skills"
fi
if [[ ! -e "${HOME}/yongyue/memory/pitfalls" ]]; then
  ln -s "${PITFALLS_SRC}" "${HOME}/yongyue/memory/pitfalls"
fi

# 4. Install git pre-commit secret guard hook
if [[ -d "${REPO_ROOT}/.git/hooks" ]]; then
  cat > "${REPO_ROOT}/.git/hooks/pre-commit" <<'HOOK'
#!/usr/bin/env bash
set -euo pipefail
REPO_ROOT="$(git rev-parse --show-toplevel)"
exec "${REPO_ROOT}/scripts/check-secrets.sh" --staged
HOOK
  chmod +x "${REPO_ROOT}/.git/hooks/pre-commit"
fi

echo "[install] done: linked=${linked}, skipped_non_symlink=${skipped}"
echo "[install] skills=${SKILLS_SRC}"
echo "[install] pitfalls=${PITFALLS_SRC}"
