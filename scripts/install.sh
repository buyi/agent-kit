#!/usr/bin/env bash
set -euo pipefail

REPO_ROOT="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
SKILLS_SRC="${REPO_ROOT}/skills"
AGENT_MEMORY_DIR="${AGENT_MEMORY_DIR:-${HOME}/project/agent-memory}"
MEMORY_HOOK="${REPO_ROOT}/scripts/memory-hook.mjs"
INVARIANT_HOOK="${REPO_ROOT}/scripts/invariant-guard-hook.mjs"
INVARIANT_RULE_FILE="${REPO_ROOT}/rules/engineering-invariants.md"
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

# 4. Wire Antigravity & Codex hooks + sync Engineering Invariants constitution (non-destructive, idempotent)
if [[ -n "${NODE_BIN}" ]]; then
  "${NODE_BIN}" -e '
const fs = require("fs");
const path = require("path");
const os = require("os");

const [nodeBin, memoryHook, invariantHook, ruleFile] = process.argv.slice(1);
const home = os.homedir();

// 4a. Antigravity global hooks.json
if (fs.existsSync(memoryHook) || fs.existsSync(invariantHook)) {
  const agyHooksPath = path.join(home, ".gemini", "config", "hooks.json");
  fs.mkdirSync(path.dirname(agyHooksPath), { recursive: true });
  let cfg = {};
  if (fs.existsSync(agyHooksPath)) {
    try { cfg = JSON.parse(fs.readFileSync(agyHooksPath, "utf8")); } catch { cfg = {}; }
  }
  if (fs.existsSync(memoryHook)) {
    const cmd = `${nodeBin} ${memoryHook} --host agy`;
    cfg["memory-pitfalls"] = {
      PreInvocation: [{ type: "command", command: cmd, timeout: 5 }],
      PostToolUse: [{ matcher: "run_command", hooks: [{ type: "command", command: cmd, timeout: 5 }] }],
      Stop: [{ type: "command", command: cmd, timeout: 5 }],
    };
  }
  if (fs.existsSync(invariantHook)) {
    const invCmd = `${nodeBin} ${invariantHook} --host agy`;
    cfg["invariant-guard"] = {
      PreInvocation: [{ type: "command", command: invCmd, timeout: 5 }],
      PreToolUse: [{ matcher: "edit_file|write_file", hooks: [{ type: "command", command: invCmd, timeout: 5 }] }],
      Stop: [{ type: "command", command: invCmd, timeout: 5 }],
    };
  }
  fs.writeFileSync(agyHooksPath, JSON.stringify(cfg, null, 2) + "\n", "utf8");
}

// 4b. Codex global hooks.json (idempotent append preserving existing entries)
const codexHooksPath = path.join(home, ".codex", "hooks.json");
if (fs.existsSync(invariantHook) && fs.existsSync(codexHooksPath)) {
  try {
    const codexCfg = JSON.parse(fs.readFileSync(codexHooksPath, "utf8"));
    codexCfg.hooks = codexCfg.hooks || {};
    const codexCmd = `${nodeBin} ${invariantHook} --host codex`;
    for (const eventName of ["UserPromptSubmit", "Stop"]) {
      const list = Array.isArray(codexCfg.hooks[eventName]) ? codexCfg.hooks[eventName] : [];
      const alreadyPresent = list.some((entry) =>
        Array.isArray(entry?.hooks) && entry.hooks.some((h) => h?.command === codexCmd),
      );
      if (!alreadyPresent) {
        list.push({ hooks: [{ type: "command", command: codexCmd, timeout: 5 }] });
      }
      codexCfg.hooks[eventName] = list;
    }
    fs.writeFileSync(codexHooksPath, JSON.stringify(codexCfg, null, 2) + "\n", "utf8");
  } catch (err) {
    console.error("[install] warning: failed updating ~/.codex/hooks.json:", err.message);
  }
}

// 4c. Sync compact Engineering Invariants Constitution into AGY / Codex / Claude global rules
if (fs.existsSync(ruleFile)) {
  const block = fs.readFileSync(ruleFile, "utf8").trim();
  const blockRe = /<!-- ENGINEERING_INVARIANTS_START -->[\s\S]*?<!-- ENGINEERING_INVARIANTS_END -->/m;
  const targets = [
    path.join(home, ".gemini", "GEMINI.md"),
    path.join(home, ".codex", "AGENTS.md"),
    path.join(home, ".claude", "CLAUDE.md"),
  ];
  for (const target of targets) {
    if (!fs.existsSync(target)) continue;
    const prev = fs.readFileSync(target, "utf8");
    const next = blockRe.test(prev)
      ? prev.replace(blockRe, block)
      : `${prev.trimEnd()}\n\n${block}\n`;
    if (next !== prev) {
      fs.writeFileSync(target, next, "utf8");
    }
  }
}
' "${NODE_BIN}" "${MEMORY_HOOK}" "${INVARIANT_HOOK}" "${INVARIANT_RULE_FILE}"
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
