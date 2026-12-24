#!/usr/bin/env bash
set -euo pipefail

REPO_ROOT="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
SKILLS_SRC="${REPO_ROOT}/skills"
AGENT_MEMORY_DIR="${AGENT_MEMORY_DIR:-${HOME}/project/agent-memory}"
MEMORY_HOOK="${REPO_ROOT}/scripts/memory-hook.mjs"
NODE_BIN="$(command -v node || true)"
if [[ -x "/opt/homebrew/bin/node" ]]; then
  NODE_BIN="/opt/homebrew/bin/node"
fi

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
for core_skill in design-hardening-gate dual-native-fsd-app-blueprint self-loop-dev herdr-review-loop loopit-auto-loop loopit-iap-order-query loopit-release-metrics-poll loopit-webview-device-ops loopit-webview-perf-loop rn-pad-perf-loop android-apk-debug-mitm-repack android-8083-panel-observability re-workbench socratic-tutor; do
  if [[ -d "${SKILLS_SRC}/${core_skill}" ]]; then
    target="${GEMINI_DIR}/${core_skill}"
    if [[ ! -e "${target}" || -L "${target}" ]]; then
      ln -sfn "${SKILLS_SRC}/${core_skill}" "${target}"
    fi
  fi
done

# 3. Preserve legacy compatibility paths pointing to ~/project/agent-memory
mkdir -p "${HOME}/yongyue/skill" "${HOME}/yongyue/memory"
if [[ ! -e "${HOME}/yongyue/skill/shared-skills" || -L "${HOME}/yongyue/skill/shared-skills" ]]; then
  ln -sfn "${SKILLS_SRC}" "${HOME}/yongyue/skill/shared-skills"
fi

if [[ -d "${AGENT_MEMORY_DIR}" ]]; then
  for sub in pitfalls notes inbox; do
    if [[ -d "${AGENT_MEMORY_DIR}/${sub}" ]]; then
      legacy="${HOME}/yongyue/memory/${sub}"
      if [[ ! -e "${legacy}" || -L "${legacy}" ]]; then
        ln -sfn "${AGENT_MEMORY_DIR}/${sub}" "${legacy}"
      fi
    fi
  done
else
  echo "[install] notice: ${AGENT_MEMORY_DIR} not found yet."
  echo "[install] clone it with: git clone git@github.com:buyi/agent-memory.git ${AGENT_MEMORY_DIR}"
fi

# 4. Wire Antigravity global memory-pitfalls hook (non-destructive merge)
if [[ -n "${NODE_BIN}" && -f "${MEMORY_HOOK}" ]]; then
  "${NODE_BIN}" -e '
const fs = require("fs");
const path = require("path");
const os = require("os");
const nodeBin = process.argv[1];
const hookScript = process.argv[2];
const agyHooksPath = path.join(os.homedir(), ".gemini", "config", "hooks.json");
fs.mkdirSync(path.dirname(agyHooksPath), { recursive: true });
let cfg = {};
if (fs.existsSync(agyHooksPath)) {
  try { cfg = JSON.parse(fs.readFileSync(agyHooksPath, "utf8")); } catch { cfg = {}; }
}
const cmd = `${nodeBin} ${hookScript} --host agy`;
cfg["memory-pitfalls"] = {
  PreInvocation: [{ type: "command", command: cmd, timeout: 5 }],
  PostToolUse: [{ matcher: "run_command", hooks: [{ type: "command", command: cmd, timeout: 5 }] }],
  Stop: [{ type: "command", command: cmd, timeout: 5 }],
};
fs.writeFileSync(agyHooksPath, JSON.stringify(cfg, null, 2) + "\n", "utf8");
' "${NODE_BIN}" "${MEMORY_HOOK}"
fi

# 5. Install git pre-commit secret guard hook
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
echo "[install] memory=${AGENT_MEMORY_DIR}"
