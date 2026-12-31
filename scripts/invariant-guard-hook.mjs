#!/usr/bin/env node
/**
 * Cross-harness Anti-Patch & Verification-Loop Hook for Antigravity (agy) and Codex (codex).
 *
 * Design principles (zero ceremony, zero dead-loops, <20ms latency, strict fail-open):
 *  1. PreInvocation (AGY invocationNum==0) / UserPromptSubmit (Codex):
 *     - Injects a compact 3-line invariant reminder ONLY when the prompt indicates bugfixing,
 *       review-fixing, refactoring, or state/concurrency engineering. Silent on normal Q&A.
 *  2. PreToolUse (AGY edit_file|write_file):
 *     - Deterministic high-precision blockers on production source/build files ONLY:
 *       - Deprecated Google Play Billing SDK (< 8.0.0) pins in version catalogs / Gradle files
 *       - Blanket gate suppressions (@Suppress("ALL"), swiftlint:disable:all, giddy-check:ignore)
 *       - Unsafe purchase fallback `?: purchases.firstOrNull()` inside billing/purchase production code
 *     - Never fires on docs, markdown, tests, or hook scripts themselves.
 *  3. Stop (AGY & Codex):
 *     - Scans ONLY the current turn in transcriptPath (never git status!).
 *     - If THIS turn edited production source files and ran ZERO verification commands after
 *       the last production edit, bounces at most ONCE per turn (guarded by continuationActive /
 *       stop_hook_active AND per-turn state marker).
 */

import crypto from "node:crypto";
import fs from "node:fs";
import os from "node:os";
import path from "node:path";
import { pathToFileURL } from "node:url";

const DEFAULT_STATE_DIR = path.join(os.tmpdir(), "agent-invariant-guard-state");
const MAX_TRANSCRIPT_TAIL_BYTES = 262_144;

const ENGINEERING_TURN_RE =
  /(?:\bP[01]\b|\bREJECT\b|\bbug\b|\bfix\b|\brefactor\b|\breview\b|\bFSM\b|状态机|不变量|重构|评审|竞态|防假绿|补丁|修复|排查|根因)/i;

const PROD_SOURCE_EXT_RE = /\.(?:kt|kts|swift|ts|tsx|js|mjs|cjs|py|go|rs|java|toml)$/i;

const NON_PROD_PATH_RE =
  /(?:^|\/)(?:test|tests|androidTest|testDebug|testRelease|__tests__|fixtures|docs|openspec|scratch|brain|inbox|pitfalls|notes)\/|(?:Test|Tests|Spec)\.(?:kt|swift|ts|tsx|js|mjs)$|\.test\.(?:ts|tsx|js|mjs)$|invariant-guard-hook\.(?:mjs|test\.mjs)$|\.(?:md|txt|ya?ml|json)$/i;

const VERIFICATION_CMD_RE =
  /(?:\bgiddy\s+check\b|\bgradlew\b|\bxcodebuild\b|\bnode\s+--test\b|\bpnpm\b[^\n]*\b(?:test|typecheck|lint|build|check)\b|\bnpm\s+(?:run\s+)?(?:test|lint|build|check)\b|\b(?:vitest|jest|pytest|cargo\s+test|go\s+test|swift\s+test)\b|\baudit-(?:release|bypass-guards|fsm-algebra|concurrency|module-topology)\b|\bcheck-gates\.mjs\b)/i;

const BILLING_PATH_RE = /(?:billing|purchase|reconcil)/i;
const GRADLE_OR_TOML_RE = /(?:libs\.versions\.toml|build\.gradle(?:\.kts)?)$/i;

export function isProductionSourcePath(filePath) {
  if (!filePath || typeof filePath !== "string") return false;
  const norm = filePath.replace(/\\/g, "/");
  if (!PROD_SOURCE_EXT_RE.test(norm)) return false;
  if (NON_PROD_PATH_RE.test(norm)) return false;
  return true;
}

export function extractOutgoingCodeText(toolName, args) {
  if (!args || typeof args !== "object") return { filePath: "", codeText: "" };
  const filePath = typeof args.Path === "string" ? args.Path : typeof args.path === "string" ? args.path : "";
  if (toolName === "write_file") {
    return { filePath, codeText: typeof args.Content === "string" ? args.Content : "" };
  }
  if (toolName === "edit_file") {
    const chunks = [];
    if (typeof args.Replacement === "string") chunks.push(args.Replacement);
    if (Array.isArray(args.Edits)) {
      for (const e of args.Edits) {
        if (e && typeof e.Replacement === "string") chunks.push(e.Replacement);
      }
    }
    return { filePath, codeText: chunks.join("\n") };
  }
  return { filePath, codeText: "" };
}

export function inspectProductionEdit(filePath, codeText) {
  if (!isProductionSourcePath(filePath) || !codeText) return null;
  const normPath = filePath.replace(/\\/g, "/");

  if (GRADLE_OR_TOML_RE.test(normPath)) {
    if (
      /\bplayBilling\s*=\s*"[1-7]\./.test(codeText) ||
      /com\.android\.billingclient:billing(?:-ktx)?:[1-7]\./.test(codeText)
    ) {
      return {
        rule: "deprecated_play_billing_sdk",
        reason:
          "[Invariant Guard] Blocked deprecated Google Play Billing SDK (< 8.0.0; v7 expired 2026-11-01). Pin >= 8.x (e.g. 9.2.1 / 8.3.0) and verify live Maven/deprecation baseline.",
      };
    }
  }

  if (/\.(?:kt|swift)$/i.test(normPath)) {
    if (
      /@Suppress\s*\(\s*"ALL"\s*\)/.test(codeText) ||
      /\/\/\s*swiftlint:disable:all\b/.test(codeText) ||
      /\/\/\s*giddy-check:ignore\b/.test(codeText)
    ) {
      return {
        rule: "gate_bypass_suppression",
        reason:
          "[Invariant Guard] Blocked blanket static-gate suppression (@Suppress(\"ALL\") / swiftlint:disable:all / giddy-check:ignore). Fix the underlying invariant instead.",
      };
    }
  }

  if (BILLING_PATH_RE.test(normPath) && /\.kt$/i.test(normPath)) {
    if (/\?:\s*purchases\.firstOrNull\s*\(/.test(codeText)) {
      return {
        rule: "unsafe_purchase_first_or_null_fallback",
        reason:
          "[Invariant Guard] Blocked unsafe `?: purchases.firstOrNull()` purchase fallback. Strictly match product + non-conflicting obfuscatedAccountId/obfuscatedProfileId and route unmatched purchases to unsolicited reconciliation.",
      };
    }
  }

  return null;
}

function readTailText(filePath, maxBytes) {
  try {
    const stat = fs.statSync(filePath);
    if (stat.size === 0) return "";
    const start = Math.max(0, stat.size - maxBytes);
    const len = stat.size - start;
    const fd = fs.openSync(filePath, "r");
    try {
      const buf = Buffer.allocUnsafe(len);
      fs.readSync(fd, buf, 0, len, start);
      let text = buf.toString("utf8");
      if (start > 0) {
        const nl = text.indexOf("\n");
        text = nl >= 0 ? text.slice(nl + 1) : "";
      }
      return text;
    } finally {
      fs.closeSync(fd);
    }
  } catch {
    return "";
  }
}

export function analyzeCurrentTurnVerification(transcriptPath, host) {
  if (!transcriptPath || !fs.existsSync(transcriptPath)) {
    return { editedProdFiles: [], verifiedAfterLastEdit: true, turnFingerprint: "" };
  }
  const tail = readTailText(transcriptPath, MAX_TRANSCRIPT_TAIL_BYTES);
  if (!tail) return { editedProdFiles: [], verifiedAfterLastEdit: true, turnFingerprint: "" };

  const lines = tail.trim().split("\n");
  const parsed = [];
  for (const line of lines) {
    try {
      parsed.push(JSON.parse(line));
    } catch {
      // skip malformed line
    }
  }

  let turnStartIdx = 0;
  let turnAnchorText = "";
  for (let i = parsed.length - 1; i >= 0; i--) {
    const obj = parsed[i];
    if (host === "agy") {
      if (obj.type === "USER_INPUT") {
        turnStartIdx = i;
        turnAnchorText = typeof obj.content === "string" ? obj.content.slice(0, 160) : String(i);
        break;
      }
    } else {
      const p = obj.payload || {};
      if (obj.type === "response_item" && p.type === "message" && p.role === "user") {
        turnStartIdx = i;
        turnAnchorText = JSON.stringify(p.content || "").slice(0, 160);
        break;
      }
    }
  }

  const editedProdFiles = new Set();
  let lastProdEditIdx = -1;
  let lastVerifyIdx = -1;

  for (let i = turnStartIdx; i < parsed.length; i++) {
    const obj = parsed[i];
    if (host === "agy") {
      if (obj.type === "PLANNER_RESPONSE" && Array.isArray(obj.tool_calls)) {
        for (const tc of obj.tool_calls) {
          const name = tc.name || tc.function?.name || "";
          const args = tc.args || tc.arguments || {};
          if (name === "edit_file" || name === "write_file") {
            const p = args.Path || args.path || "";
            if (isProductionSourcePath(p)) {
              editedProdFiles.add(p);
              lastProdEditIdx = i;
            }
          } else if (name === "run_command") {
            const cmd = args.CommandLine || args.command || "";
            if (typeof cmd === "string" && VERIFICATION_CMD_RE.test(cmd)) {
              lastVerifyIdx = i;
            }
          }
        }
      }
    } else {
      const p = obj.payload || {};
      if (obj.type === "response_item" && (p.type === "function_call" || p.type === "custom_tool_call")) {
        const toolName = p.name || "";
        const rawInput = typeof p.input === "string" ? p.input : JSON.stringify(p.arguments || "");
        if (/apply_patch|edit|write/i.test(toolName)) {
          for (const m of rawInput.matchAll(/\*\*\* (?:Update|Add) File:\s*([^\n]+)/g)) {
            const fp = m[1].trim();
            if (isProductionSourcePath(fp)) {
              editedProdFiles.add(fp);
              lastProdEditIdx = i;
            }
          }
        } else if (/shell|exec_command|bash/i.test(toolName)) {
          if (VERIFICATION_CMD_RE.test(rawInput)) {
            lastVerifyIdx = i;
          }
        }
      }
    }
  }

  const fingerprint = crypto
    .createHash("sha256")
    .update(`${turnStartIdx}:${turnAnchorText}:${[...editedProdFiles].sort().join(",")}`)
    .digest("hex")
    .slice(0, 16);

  return {
    editedProdFiles: [...editedProdFiles],
    verifiedAfterLastEdit: lastProdEditIdx < 0 || lastVerifyIdx > lastProdEditIdx,
    turnFingerprint: fingerprint,
  };
}

function getStateFilePath(host, payload, stateDir) {
  const id =
    payload.conversationId ||
    payload.session_id ||
    payload.thread_id ||
    crypto.createHash("sha256").update(String(payload.transcriptPath || payload.transcript_path || "default")).digest("hex").slice(0, 12);
  const safe = String(id).replace(/[^a-zA-Z0-9._-]/g, "_").slice(0, 64);
  return path.join(stateDir, `${host}-${safe}.json`);
}

function loadState(stateFile) {
  try {
    if (fs.existsSync(stateFile)) {
      const parsed = JSON.parse(fs.readFileSync(stateFile, "utf8"));
      if (parsed && typeof parsed === "object") return parsed;
    }
  } catch {
    // ignore corrupted state
  }
  return { bouncedFingerprints: [] };
}

function saveState(stateFile, state) {
  try {
    fs.mkdirSync(path.dirname(stateFile), { recursive: true });
    fs.writeFileSync(stateFile, JSON.stringify(state), "utf8");
  } catch {
    // fail-open
  }
}

const COMPACT_INVARIANT_REMINDER = [
  "[Invariant Guard] Solve from design/math/state invariants, not symptom patches:",
  "1) Explicit ID/state conflict is an absorbing veto (no firstOrNull()/loose || fallback).",
  "2) Rescan all legacy derivations across Reducer/Checkout/UI/Persistence when adding fields.",
  "3) Fence multi-hop async side-effects with atomic EpochFence, and ratchet structural fixes into L1 types or L2 guards.",
].join("\n");

export function handleHookPayload(payload, options = {}) {
  if (process.env.INVARIANT_GUARD_DISABLED === "1" && !options.ignoreDisableEnv) {
    return {};
  }
  if (!payload || typeof payload !== "object") return {};

  const host = options.host || (payload.hookEventName ? "agy" : "codex");
  const stateDir = options.stateDir || DEFAULT_STATE_DIR;

  if (host === "agy") {
    const event = payload.hookEventName;

    if (event === "PreInvocation") {
      if (payload.invocationNum !== 0) return {};
      const prompt = typeof payload.lastUserInput === "string" ? payload.lastUserInput.trim() : "";
      if (prompt.length < 6 || !ENGINEERING_TURN_RE.test(prompt)) return {};
      return {
        injectSteps: [
          {
            systemMessage: {
              systemMessage: COMPACT_INVARIANT_REMINDER,
            },
          },
        ],
        terminationBehavior: "",
      };
    }

    if (event === "PreToolUse") {
      const tc = payload.toolCall || {};
      const toolName = tc.name || "";
      if (toolName !== "edit_file" && toolName !== "write_file") return { decision: "allow" };
      const { filePath, codeText } = extractOutgoingCodeText(toolName, tc.args || {});
      const hit = inspectProductionEdit(filePath, codeText);
      if (!hit) return { decision: "allow" };
      return {
        decision: "deny",
        reason: hit.reason,
      };
    }

    if (event === "Stop") {
      if (payload.continuationActive === true) return {};
      if (payload.fullyIdle === false) return {};
      if (payload.terminationReason && payload.terminationReason !== "NO_TOOL_CALL") return {};

      const analysis = analyzeCurrentTurnVerification(payload.transcriptPath, "agy");
      if (analysis.editedProdFiles.length === 0 || analysis.verifiedAfterLastEdit) return {};

      const stateFile = getStateFilePath("agy", payload, stateDir);
      const state = loadState(stateFile);
      const seen = new Set(Array.isArray(state.bouncedFingerprints) ? state.bouncedFingerprints : []);
      if (seen.has(analysis.turnFingerprint)) return {};
      seen.add(analysis.turnFingerprint);
      saveState(stateFile, { bouncedFingerprints: [...seen].slice(-20) });

      const sampleFiles = analysis.editedProdFiles.slice(0, 3).map((p) => path.basename(p)).join(", ");
      return {
        decision: "continue",
        reason: `[Invariant Guard] Production files edited in this turn (${sampleFiles}) have no verification run afterward. Run relevant check/tests (e.g. ./bin/giddy check, ./gradlew test, pnpm test, or node --test) before finishing.`,
      };
    }

    return {};
  }

  // Codex host
  const event = payload.hook_event_name;

  if (event === "UserPromptSubmit") {
    const prompt = typeof payload.prompt === "string" ? payload.prompt.trim() : "";
    if (prompt.length < 6 || !ENGINEERING_TURN_RE.test(prompt)) return {};
    return {
      hookSpecificOutput: {
        hookEventName: "UserPromptSubmit",
        additionalContext: COMPACT_INVARIANT_REMINDER,
      },
    };
  }

  if (event === "Stop") {
    if (payload.stop_hook_active === true) return {};
    const analysis = analyzeCurrentTurnVerification(payload.transcript_path, "codex");
    if (analysis.editedProdFiles.length === 0 || analysis.verifiedAfterLastEdit) return {};

    const stateFile = getStateFilePath("codex", payload, stateDir);
    const state = loadState(stateFile);
    const seen = new Set(Array.isArray(state.bouncedFingerprints) ? state.bouncedFingerprints : []);
    if (seen.has(analysis.turnFingerprint)) return {};
    seen.add(analysis.turnFingerprint);
    saveState(stateFile, { bouncedFingerprints: [...seen].slice(-20) });

    const sampleFiles = analysis.editedProdFiles.slice(0, 3).map((p) => path.basename(p)).join(", ");
    return {
      decision: "block",
      reason: `[Invariant Guard] Production files edited in this turn (${sampleFiles}) have no verification run afterward. Run relevant check/tests before stopping.`,
    };
  }

  return {};
}

function parseCliArgs(argv) {
  let host = "";
  for (let i = 0; i < argv.length; i++) {
    if (argv[i] === "--host" && argv[i + 1]) {
      host = argv[i + 1];
      i++;
    }
  }
  return { host };
}

async function runCli() {
  try {
    const { host } = parseCliArgs(process.argv.slice(2));
    const chunks = [];
    for await (const chunk of process.stdin) chunks.push(chunk);
    const raw = Buffer.concat(chunks).toString("utf8").trim();
    const payload = raw ? JSON.parse(raw) : {};
    const result = handleHookPayload(payload, { host: host || undefined });
    process.stdout.write(JSON.stringify(result || {}) + "\n");
  } catch {
    process.stdout.write("{}\n");
  }
}

if (process.argv[1] && import.meta.url === pathToFileURL(process.argv[1]).href) {
  runCli();
}
