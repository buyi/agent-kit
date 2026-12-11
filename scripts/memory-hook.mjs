#!/usr/bin/env node
/**
 * Shared cross-harness L2 Memory Hook for Antigravity (agy) and Codex (codex).
 *
 * Responsibilities:
 *  1. Read Memory (Pitfall Lookup):
 *     - On user prompt or command error, match against local pitfalls knowledge base
 *       (~/project/agent-memory/pitfalls/{cards,playbooks}/*.md by default, or $AGENT_MEMORY_DIR).
 *     - Inject at most Top 2 high-confidence cards; stay 100% silent ({}) on unrelated turns.
 *     - Deduplicate per conversation so the same card is never injected twice.
 *     - On AGY PostToolUse error, queue matched hints into conversation scratch state so the
 *       very next PreInvocation injects them via strict protojson injectSteps (never clobbering
 *       tool output with overwriteResult).
 *  2. Write Memory (Stop Draft Capture):
 *     - On normal turn completion (Stop), inspect transcript tail for a real failure -> fix cycle.
 *     - Write/update a redacted review candidate into ~/project/agent-memory/inbox/.
 *     - NEVER auto-modify formal pitfalls/cards/, INDEX.md, or AGENTS.md.
 *     - NEVER block Stop or force continuation loops.
 *
 * Fail-open guarantee: any unexpected error exits 0 with `{}` on stdout.
 */

import crypto from "node:crypto";
import fs from "node:fs";
import os from "node:os";
import path from "node:path";
import { pathToFileURL } from "node:url";

const DEFAULT_MEMORY_DIR = path.join(os.homedir(), "project", "agent-memory");
const DEFAULT_STATE_DIR = path.join(os.tmpdir(), "agent-memory-hook-state");
const INDEX_CACHE_VERSION = 1;
const MAX_TRANSCRIPT_TAIL_BYTES = 262_144; // 256 KB tail read for <10ms latency

// Generic terms that must never trigger a pitfall match on their own.
const GENERIC_TOKENS = new Set([
  "android",
  "ios",
  "rn",
  "react",
  "react-native",
  "native",
  "expo",
  "git",
  "node",
  "npm",
  "pnpm",
  "yarn",
  "js",
  "ts",
  "json",
  "sh",
  "bash",
  "zsh",
  "shell",
  "cli",
  "mcp",
  "sdk",
  "api",
  "ui",
  "app",
  "dev",
  "prod",
  "test",
  "tests",
  "debug",
  "release",
  "build",
  "error",
  "errors",
  "fail",
  "failed",
  "failure",
  "fix",
  "bug",
  "issue",
  "log",
  "logs",
  "file",
  "files",
  "path",
  "code",
  "run",
  "check",
  "script",
  "hook",
  "hooks",
  "skill",
  "skills",
  "config",
  "cache",
  "state",
  "loop",
  "loopit",
  "giddy",
  "web",
  "http",
  "https",
  "url",
  "start",
  "stop",
  "open",
  "close",
  "read",
  "write",
  "edit",
  "add",
  "remove",
  "delete",
  "update",
  "list",
  "get",
  "set",
  "true",
  "false",
  "null",
  "undefined",
  "macos",
  "mac",
  "linux",
  "local",
  "remote",
  "server",
  "client",
  "session",
  "timeout",
  "retry",
  "crash",
  "freeze",
  "slow",
  "black",
  "screen",
  "view",
  "page",
  "route",
  "login",
  "auth",
  "user",
  "data",
  "memory",
  "perf",
  "env",
  "proxy",
  "network",
  "image",
  "audio",
  "video",
]);

const DATE_RE = /^\d{4}-\d{2}(?:-\d{2})?$/;

const SECRET_PATTERNS = [
  // Authorization headers & bearer tokens
  [/(Authorization\s*:\s*Bearer\s+)[^\s"'`<>]+/gi, "$1[REDACTED]"],
  [/(\bBearer\s+)[A-Za-z0-9._~+/-]{12,}=*/g, "$1[REDACTED]"],
  // Well-known provider token prefixes
  [/\b(?:ghp|gho|ghu|ghs|ghr)_[A-Za-z0-9]{20,}\b/g, "[REDACTED]"],
  [/\bgithub_pat_[A-Za-z0-9_]{20,}\b/g, "[REDACTED]"],
  [/\bsk-(?:proj-|ant-)?[A-Za-z0-9_-]{16,}\b/g, "[REDACTED]"],
  [/\bAKIA[0-9A-Z]{16}\b/g, "[REDACTED]"],
  [/\bxox[baprs]-[A-Za-z0-9-]{10,}\b/g, "[REDACTED]"],
  [/\bAIza[0-9A-Za-z_-]{35}\b/g, "[REDACTED]"],
  [/\bsntry[su]_[A-Za-z0-9._-]{16,}\b/g, "[REDACTED]"],
  // Cookie headers
  [/((?:Set-)?Cookie\s*:\s*)[^\r\n]+/gi, "$1[REDACTED]"],
  // PEM private key blocks
  [/-----BEGIN [A-Z0-9 ]*PRIVATE KEY-----[\s\S]*?-----END [A-Z0-9 ]*PRIVATE KEY-----/g, "[REDACTED_PRIVATE_KEY]"],
  // Key-value secret assignments
  [
    /(\b(?:api[_-]?key|access[_-]?token|refresh[_-]?token|auth[_-]?token|secret[_-]?key|client[_-]?secret|password|passwd|keystore[_-]?password|private[_-]?key)\s*[:=]\s*["']?)[^\s"',;}{]{6,}/gi,
    "$1[REDACTED]",
  ],
];

export function redactSecrets(input) {
  if (typeof input !== "string" || !input) return "";
  let out = input;
  for (const [pattern, replacement] of SECRET_PATTERNS) {
    out = out.replace(pattern, replacement);
  }
  return out;
}

function resolveDirs(options = {}) {
  const memoryRoot = options.memoryDir || process.env.AGENT_MEMORY_DIR || DEFAULT_MEMORY_DIR;
  const pitfallsDir = options.pitfallsDir || process.env.MEMORY_PITFALLS_DIR || path.join(memoryRoot, "pitfalls");
  const inboxDir = options.inboxDir || process.env.MEMORY_INBOX_DIR || path.join(memoryRoot, "inbox");
  const stateDir = options.stateDir || process.env.MEMORY_STATE_DIR || DEFAULT_STATE_DIR;
  return { memoryRoot, pitfallsDir, inboxDir, stateDir };
}

function safeReadText(filePath, maxBytes = 65_536) {
  try {
    const stat = fs.statSync(filePath);
    if (!stat.isFile()) return "";
    if (stat.size <= maxBytes) {
      return fs.readFileSync(filePath, "utf8");
    }
    const fd = fs.openSync(filePath, "r");
    try {
      const buf = Buffer.alloc(maxBytes);
      const readBytes = fs.readSync(fd, buf, 0, maxBytes, 0);
      return buf.subarray(0, readBytes).toString("utf8");
    } finally {
      fs.closeSync(fd);
    }
  } catch {
    return "";
  }
}

function readTailText(filePath, maxBytes = MAX_TRANSCRIPT_TAIL_BYTES) {
  try {
    const stat = fs.statSync(filePath);
    if (!stat.isFile() || stat.size === 0) return "";
    if (stat.size <= maxBytes) {
      return fs.readFileSync(filePath, "utf8");
    }
    const fd = fs.openSync(filePath, "r");
    try {
      const start = stat.size - maxBytes;
      const buf = Buffer.alloc(maxBytes);
      const readBytes = fs.readSync(fd, buf, 0, maxBytes, start);
      const raw = buf.subarray(0, readBytes).toString("utf8");
      const firstNewline = raw.indexOf("\n");
      return firstNewline >= 0 ? raw.slice(firstNewline + 1) : raw;
    } finally {
      fs.closeSync(fd);
    }
  } catch {
    return "";
  }
}

function escapeRegExp(str) {
  return str.replace(/[.*+?^${}()|[\]\\]/g, "\\$&");
}

function isPureAsciiWord(term) {
  return /^[a-z0-9]+$/i.test(term);
}

function containsTerm(normalizedQuery, rawQuery, term) {
  if (!term) return false;
  if (isPureAsciiWord(term)) {
    const re = new RegExp(`(?<![a-z0-9])${escapeRegExp(term)}(?![a-z0-9])`, "i");
    return re.test(rawQuery);
  }
  return normalizedQuery.includes(term.toLowerCase());
}

function isHighSignalTerm(term) {
  if (!term || term.length < 4) return false;
  if (GENERIC_TOKENS.has(term.toLowerCase())) return false;
  if (DATE_RE.test(term)) return false;
  // Multi-word phrase, distinctive symbol/identifier, or camelCase/snake_case/dot/colon
  if (term.length >= 10) return true;
  if (/\s/.test(term) && term.length >= 7) return true;
  if (/[_.:=/{}]/.test(term) && term.length >= 6) return true;
  if (/[a-z][A-Z]/.test(term) && term.length >= 8) return true;
  return false;
}

function extractSection(text, headingName) {
  const re = new RegExp(
    `(?:^|\\r?\\n)##\\s+${escapeRegExp(headingName)}[ \\t]*\\r?\\n([\\s\\S]*?)(?=\\r?\\n##\\s+|$)`,
    "i",
  );
  const m = text.match(re);
  return m ? m[1] : "";
}

function parseMarkdownEntry(absPath, relPath, kind) {
  const text = safeReadText(absPath, 32_768);
  if (!text) return null;

  const titleMatch = text.match(/^#\s+(.+)$/m);
  const title = titleMatch ? titleMatch[1].trim() : path.basename(relPath, ".md");

  // Extract Keywords section
  const kwSectionBody = extractSection(text, "Keywords");
  const keywords = [];
  const seenKw = new Set();
  if (kwSectionBody) {
    const rawItems = kwSectionBody
      .replace(/`/g, "")
      .split(/[,，;\n]+/)
      .map((s) => s.replace(/^[-*•\s]+/, "").trim())
      .filter(Boolean);
    for (const item of rawItems) {
      const lower = item.toLowerCase();
      if (lower.length < 3 || DATE_RE.test(lower) || seenKw.has(lower)) continue;
      seenKw.add(lower);
      keywords.push(item);
    }
  }

  // Extract distinctive backtick code identifiers from Title + Symptom
  const symptomBody = extractSection(text, "Symptom");
  const headerAndSymptom = `${title}\n${symptomBody.slice(0, 1200)}`;
  const codeTokens = [];
  const seenCode = new Set();
  const codeMatches = headerAndSymptom.matchAll(/`([^`\n]{4,60})`/g);
  for (const m of codeMatches) {
    const tok = m[1].trim();
    const lower = tok.toLowerCase();
    if (GENERIC_TOKENS.has(lower) || DATE_RE.test(lower) || seenCode.has(lower)) continue;
    if (/^\d+(\.\d+)?(ms|s|px|%)?$/i.test(tok)) continue;
    seenCode.add(lower);
    codeTokens.push(tok);
  }

  // Extract filename slug tokens (strip leading YYYY-MM(-DD)-)
  const slug = path
    .basename(relPath, ".md")
    .replace(/^\d{4}-\d{2}(?:-\d{2})?-/, "");
  const slugTokens = slug
    .split("-")
    .map((t) => t.trim().toLowerCase())
    .filter((t) => t.length >= 4 && !GENERIC_TOKENS.has(t) && !DATE_RE.test(t));

  return {
    relPath,
    absPath,
    kind,
    title,
    keywords,
    codeTokens,
    slugTokens: [...new Set(slugTokens)],
  };
}

export function loadPitfallIndex(pitfallsDir, stateDir = DEFAULT_STATE_DIR) {
  if (!pitfallsDir || !fs.existsSync(pitfallsDir)) {
    return [];
  }

  const subdirs = [
    { dir: path.join(pitfallsDir, "cards"), prefix: "cards", kind: "card" },
    { dir: path.join(pitfallsDir, "playbooks"), prefix: "playbooks", kind: "playbook" },
  ];

  const fileList = [];
  let maxMtimeMs = 0;

  for (const { dir, prefix, kind } of subdirs) {
    if (!fs.existsSync(dir)) continue;
    let names;
    try {
      names = fs.readdirSync(dir);
    } catch {
      continue;
    }
    for (const name of names) {
      if (!name.endsWith(".md") || name.startsWith(".")) continue;
      const absPath = path.join(dir, name);
      try {
        const st = fs.statSync(absPath);
        if (!st.isFile()) continue;
        if (st.mtimeMs > maxMtimeMs) maxMtimeMs = st.mtimeMs;
        fileList.push({ absPath, relPath: `${prefix}/${name}`, kind });
      } catch {
        // ignore
      }
    }
  }

  const cacheKey = crypto.createHash("sha256").update(pitfallsDir).digest("hex").slice(0, 12);
  const cachePath = path.join(stateDir, `pitfall-index-v${INDEX_CACHE_VERSION}-${cacheKey}.json`);
  try {
    if (fs.existsSync(cachePath)) {
      const cached = JSON.parse(fs.readFileSync(cachePath, "utf8"));
      if (
        cached &&
        cached.version === INDEX_CACHE_VERSION &&
        cached.pitfallsDir === pitfallsDir &&
        cached.fileCount === fileList.length &&
        cached.maxMtimeMs === maxMtimeMs &&
        Array.isArray(cached.entries)
      ) {
        return cached.entries;
      }
    }
  } catch {
    // rebuild cache
  }

  const entries = [];
  for (const f of fileList) {
    const parsed = parseMarkdownEntry(f.absPath, f.relPath, f.kind);
    if (parsed) entries.push(parsed);
  }

  try {
    fs.mkdirSync(stateDir, { recursive: true });
    fs.writeFileSync(
      cachePath,
      JSON.stringify({
        version: INDEX_CACHE_VERSION,
        pitfallsDir,
        fileCount: fileList.length,
        maxMtimeMs,
        entries,
      }),
      "utf8",
    );
  } catch {
    // non-fatal cache write error
  }

  return entries;
}

export function matchPitfalls(queryText, entries, options = {}) {
  const {
    minScore = 6,
    maxResults = 2,
    excludeRelPaths = new Set(),
  } = options;

  if (!queryText || typeof queryText !== "string" || !Array.isArray(entries) || entries.length === 0) {
    return [];
  }

  const rawQuery = queryText.trim();
  if (rawQuery.length < 4) return [];
  const normalizedQuery = rawQuery.toLowerCase().replace(/\s+/g, " ");

  const scored = [];

  for (const entry of entries) {
    if (excludeRelPaths.has(entry.relPath)) continue;

    let strongScore = 0;
    let weakScore = 0;
    const matchedTerms = [];
    const counted = new Set();

    // 1. Score explicit Keywords (highest trust)
    for (const kw of entry.keywords || []) {
      const lower = kw.toLowerCase();
      if (counted.has(lower)) continue;
      if (!containsTerm(normalizedQuery, rawQuery, kw)) continue;
      counted.add(lower);

      if (GENERIC_TOKENS.has(lower)) {
        weakScore += 1;
      } else if (isHighSignalTerm(kw)) {
        strongScore += 5;
        matchedTerms.push(kw);
      } else if (kw.length >= 4) {
        strongScore += 3;
        matchedTerms.push(kw);
      }
    }

    // 2. Score backtick code tokens from Title / Symptom
    for (const tok of entry.codeTokens || []) {
      const lower = tok.toLowerCase();
      if (counted.has(lower)) continue;
      if (!containsTerm(normalizedQuery, rawQuery, tok)) continue;
      counted.add(lower);
      strongScore += isHighSignalTerm(tok) ? 5 : 4;
      matchedTerms.push(tok);
    }

    // 3. Score filename slug tokens (only non-generic >= 5 chars)
    for (const st of entry.slugTokens || []) {
      if (st.length < 5 || counted.has(st)) continue;
      if (!containsTerm(normalizedQuery, rawQuery, st)) continue;
      counted.add(st);
      strongScore += 2;
      matchedTerms.push(st);
    }

    // Never trigger solely on weak/generic tokens.
    if (strongScore === 0) continue;

    const totalScore = strongScore + Math.min(weakScore, 2);
    if (totalScore >= minScore) {
      scored.push({
        entry,
        score: totalScore,
        strongScore,
        matchedTerms: matchedTerms.slice(0, 4),
      });
    }
  }

  scored.sort((a, b) => {
    if (b.score !== a.score) return b.score - a.score;
    if (a.entry.kind !== b.entry.kind) return a.entry.kind === "card" ? -1 : 1;
    return a.entry.relPath.localeCompare(b.entry.relPath);
  });

  return scored.slice(0, maxResults);
}

function getConversationStatePath(host, payload, stateDir) {
  const convId =
    payload.conversationId ||
    payload.session_id ||
    payload.thread_id ||
    "default";

  if (host === "agy" && typeof payload.artifactDirectoryPath === "string" && payload.artifactDirectoryPath) {
    const scratchDir = path.join(payload.artifactDirectoryPath, "scratch");
    try {
      fs.mkdirSync(scratchDir, { recursive: true });
      return path.join(scratchDir, ".memory-hook-state.json");
    } catch {
      // fallback to stateDir
    }
  }

  const hash = crypto.createHash("sha256").update(`${host}:${convId}`).digest("hex").slice(0, 16);
  try {
    fs.mkdirSync(stateDir, { recursive: true });
  } catch {
    // ignore
  }
  return path.join(stateDir, `conv-${hash}.json`);
}

function loadState(stateFile) {
  try {
    if (fs.existsSync(stateFile)) {
      const parsed = JSON.parse(fs.readFileSync(stateFile, "utf8"));
      if (parsed && typeof parsed === "object") {
        return {
          injectedCards: Array.isArray(parsed.injectedCards) ? parsed.injectedCards : [],
          pendingErrorMatches: Array.isArray(parsed.pendingErrorMatches) ? parsed.pendingErrorMatches : [],
          lastStopFingerprint: typeof parsed.lastStopFingerprint === "string" ? parsed.lastStopFingerprint : "",
        };
      }
    }
  } catch {
    // ignore corrupted state
  }
  return { injectedCards: [], pendingErrorMatches: [], lastStopFingerprint: "" };
}

function saveState(stateFile, state) {
  try {
    fs.mkdirSync(path.dirname(stateFile), { recursive: true });
    fs.writeFileSync(stateFile, JSON.stringify(state, null, 2), "utf8");
  } catch {
    // non-fatal
  }
}

function formatPitfallNotice(matches, sourceLabel) {
  const lines = [
    `[Memory Pitfall Hit (${sourceLabel})] Before guessing or retrying, read these matching local pitfall notes:`,
  ];
  for (const m of matches) {
    const matched = m.matchedTerms.length ? ` (matched: ${m.matchedTerms.join(", ")})` : "";
    lines.push(`- ${m.entry.title}${matched}`);
    lines.push(`  Path: ${m.entry.absPath}`);
  }
  return lines.join("\n");
}

function extractAgyRecentErrorFromTranscript(transcriptPath, fallbackCmd, fallbackErr) {
  const parts = [];
  if (fallbackCmd) parts.push(fallbackCmd);
  if (fallbackErr) parts.push(fallbackErr);

  if (transcriptPath) {
    const tail = readTailText(transcriptPath, 65_536);
    if (tail) {
      const lines = tail.trim().split("\n").slice(-10);
      for (let i = lines.length - 1; i >= 0; i--) {
        try {
          const step = JSON.parse(lines[i]);
          const contentStr = typeof step.content === "string" ? step.content : JSON.stringify(step.content || "");
          if (
            /exited with code [1-9]|error|exception|failed|cannot|unable to resolve|terminated/i.test(contentStr)
          ) {
            parts.push(contentStr.slice(0, 2000));
            break;
          }
        } catch {
          // ignore malformed line
        }
      }
    }
  }
  return parts.join("\n");
}

function looksLikeErrorOutput(text) {
  if (!text || typeof text !== "string") return false;
  return (
    /(?:command )?exited with code [1-9]\d*/i.test(text) ||
    /"exit_?code"\s*:\s*[1-9]\d*/i.test(text) ||
    /\bexit status [1-9]\d*/i.test(text) ||
    /\b(?:BUILD FAILED|CommandError|AssertionError|TypeError|ReferenceError|SyntaxError|Traceback \(most recent call last\)|FATAL EXCEPTION|Unable to resolve module|Remote host terminated the handshake|RetryableMountingLayerException|DEVELOPER_ERROR|unbound variable)\b/i.test(
      text,
    )
  );
}

function looksLikeSuccessOutput(text) {
  if (!text || typeof text !== "string") return false;
  return (
    /(?:command )?exited with code 0\b/i.test(text) ||
    /"exit_?code"\s*:\s*0\b/i.test(text) ||
    /\b(?:BUILD SUCCESSFUL|PASS|0 failures|ok: true)\b/.test(text)
  );
}

function extractShortErrorLines(text, maxLines = 3) {
  if (!text) return "";
  const lines = text
    .split(/\r?\n/)
    .map((l) => l.trim())
    .filter(Boolean);
  const picked = [];
  for (const line of lines) {
    if (
      /error|fail|exception|exited with code [1-9]|exit status [1-9]|cannot|unable to|unbound|terminated|refused|denied|mismatch/i.test(
        line,
      )
    ) {
      picked.push(line.slice(0, 220));
      if (picked.length >= maxLines) break;
    }
  }
  if (picked.length === 0 && lines.length > 0) {
    picked.push(lines[0].slice(0, 220));
  }
  return picked.join(" | ");
}

export function extractDebugSignalFromTranscript(transcriptPath, host, extra = {}) {
  if (!transcriptPath || !fs.existsSync(transcriptPath)) {
    return null;
  }
  const tail = readTailText(transcriptPath, MAX_TRANSCRIPT_TAIL_BYTES);
  if (!tail) return null;

  const lines = tail.trim().split("\n").slice(-160);
  const errors = [];
  const editedFiles = new Set();
  let lastErrorIdx = -1;
  let recoveryAfterError = false;
  let userGoal = typeof extra.lastUserInput === "string" ? extra.lastUserInput.trim() : "";

  for (let i = 0; i < lines.length; i++) {
    let obj;
    try {
      obj = JSON.parse(lines[i]);
    } catch {
      continue;
    }

    if (host === "agy") {
      if (obj.type === "USER_INPUT" && typeof obj.content === "string") {
        const reqMatch = obj.content.match(/<USER_REQUEST>\s*([\s\S]*?)\s*<\/USER_REQUEST>/);
        const extracted = reqMatch ? reqMatch[1].trim() : obj.content.trim();
        if (extracted) userGoal = extracted.slice(0, 280);
      }
      if (obj.type === "PLANNER_RESPONSE" && Array.isArray(obj.tool_calls)) {
        for (const tc of obj.tool_calls) {
          const name = tc.name || tc.function?.name || "";
          if (name === "edit_file" || name === "write_file") {
            const p = tc.args?.Path || tc.arguments?.Path;
            if (typeof p === "string") editedFiles.add(p);
            if (lastErrorIdx >= 0) recoveryAfterError = true;
          }
        }
      }
      if (obj.type === "GENERIC" || obj.type === "ERROR_MESSAGE") {
        const contentStr = typeof obj.content === "string" ? obj.content : JSON.stringify(obj.content || "");
        if (obj.type === "ERROR_MESSAGE" || looksLikeErrorOutput(contentStr)) {
          const snippet = extractShortErrorLines(contentStr);
          if (snippet) {
            errors.push(snippet);
            lastErrorIdx = i;
          }
        } else if (lastErrorIdx >= 0 && looksLikeSuccessOutput(contentStr)) {
          recoveryAfterError = true;
        }
      }
    } else {
      // Codex rollout JSONL format
      const p = obj.payload || {};
      if (obj.type === "response_item" && p.type === "message" && p.role === "user") {
        const textParts = Array.isArray(p.content)
          ? p.content.map((c) => c.text || "").filter(Boolean).join(" ")
          : typeof p.content === "string"
            ? p.content
            : "";
        if (textParts.trim()) userGoal = textParts.trim().slice(0, 280);
      }
      if (obj.type === "response_item" && (p.type === "function_call" || p.type === "custom_tool_call")) {
        const toolName = p.name || "";
        if (/apply_patch|edit|write/i.test(toolName)) {
          const rawInput = typeof p.input === "string" ? p.input : JSON.stringify(p.arguments || "");
          for (const m of rawInput.matchAll(/\*\*\* (?:Update|Add) File:\s*([^\n]+)/g)) {
            editedFiles.add(m[1].trim());
          }
          if (lastErrorIdx >= 0) recoveryAfterError = true;
        }
      }
      if (obj.type === "response_item" && (p.type === "function_call_output" || p.type === "custom_tool_call_output")) {
        const outStr = typeof p.output === "string" ? p.output : JSON.stringify(p.output || "");
        if (looksLikeErrorOutput(outStr)) {
          const snippet = extractShortErrorLines(outStr);
          if (snippet) {
            errors.push(snippet);
            lastErrorIdx = i;
          }
        } else if (lastErrorIdx >= 0 && looksLikeSuccessOutput(outStr)) {
          recoveryAfterError = true;
        }
      }
    }
  }

  // Also allow Codex last_assistant_message summarizing a fix after an observed error
  if (
    !recoveryAfterError &&
    lastErrorIdx >= 0 &&
    typeof extra.lastAssistantMessage === "string" &&
    /fixed|resolved|passed|verified|已修复|已解决|通过|已验证/i.test(extra.lastAssistantMessage)
  ) {
    recoveryAfterError = true;
  }

  if (errors.length === 0 || !recoveryAfterError) {
    return null;
  }

  const dedupedErrors = [...new Set(errors)].slice(-5);
  return {
    userGoal: redactSecrets(userGoal),
    errors: dedupedErrors.map((e) => redactSecrets(e)),
    editedFiles: [...editedFiles].slice(0, 12),
    summary: extra.lastAssistantMessage ? redactSecrets(extra.lastAssistantMessage.slice(0, 600)) : "",
  };
}

function writeInboxDraft(inboxDir, host, payload, signal, state, stateFile) {
  const convId = payload.conversationId || payload.session_id || payload.thread_id || "session";
  const shortId = convId.replace(/[^a-zA-Z0-9_-]/g, "").slice(0, 12) || "session";
  const fingerprint = crypto
    .createHash("sha256")
    .update(JSON.stringify({ errors: signal.errors, editedFiles: signal.editedFiles }))
    .digest("hex")
    .slice(0, 16);

  if (state.lastStopFingerprint === fingerprint) {
    return null;
  }

  const now = new Date();
  const yyyy = now.getFullYear();
  const mm = String(now.getMonth() + 1).padStart(2, "0");
  const dd = String(now.getDate()).padStart(2, "0");
  const dateStr = `${yyyy}-${mm}-${dd}`;
  const repoCwd = payload.cwd || (Array.isArray(payload.workspacePaths) ? payload.workspacePaths[0] : "") || "";
  const repoName = repoCwd ? path.basename(repoCwd) : "unknown";

  const fileName = `${dateStr}-${host}-${shortId}.md`;
  const targetPath = path.join(inboxDir, fileName);

  const lines = [
    `# Pitfall Candidate — ${repoName} (${dateStr})`,
    "",
    `- **Status**: Draft (auto-captured by \`memory-hook.mjs\` on \`Stop\`; NOT yet promoted to \`pitfalls/cards/\`)`,
    `- **Host**: \`${host}\``,
    `- **Session**: \`${convId}\``,
    `- **CWD**: \`${repoCwd}\``,
    `- **Captured At**: \`${now.toISOString()}\``,
    "",
    "## Trigger / User Goal",
    "",
    signal.userGoal || "_(not available)_",
    "",
    "## Observed Errors (Redacted)",
    "",
    ...signal.errors.map((e) => `- \`${e.replace(/`/g, "'")}\``),
    "",
  ];

  if (signal.editedFiles.length > 0) {
    lines.push("## Files Touched", "", ...signal.editedFiles.map((f) => `- \`${f}\``), "");
  }

  if (signal.summary) {
    lines.push("## Resolution Summary (Redacted)", "", signal.summary, "");
  }

  lines.push(
    "## Review Checklist",
    "",
    `- [ ] Worth keeping as a reusable pitfall card? If yes, run \`/pitfall\` or promote to \`${path.join(path.dirname(inboxDir), "pitfalls", "cards")}/\` and update \`pitfalls/INDEX.md\`.`,
    "- [ ] If one-off noise, delete this inbox file.",
    "",
  );

  try {
    fs.mkdirSync(inboxDir, { recursive: true });
    fs.writeFileSync(targetPath, lines.join("\n"), "utf8");
    state.lastStopFingerprint = fingerprint;
    saveState(stateFile, state);
    return targetPath;
  } catch {
    return null;
  }
}

export function handleHookPayload(payload, options = {}) {
  if (process.env.MEMORY_HOOK_DISABLED === "1" && !options.ignoreDisableEnv) {
    return {};
  }
  if (!payload || typeof payload !== "object") {
    return {};
  }

  const host = options.host || (payload.hookEventName ? "agy" : "codex");
  const { pitfallsDir, inboxDir, stateDir } = resolveDirs(options);
  const stateFile = getConversationStatePath(host, payload, stateDir);

  if (host === "agy") {
    const event = payload.hookEventName;

    if (event === "PostToolUse") {
      const err = typeof payload.error === "string" ? payload.error.trim() : "";
      if (!err) return {};

      const state = loadState(stateFile);
      const exclude = new Set(state.injectedCards);
      const entries = loadPitfallIndex(pitfallsDir, stateDir);
      const cmdLine = payload.toolCall?.args?.CommandLine || "";
      const query = extractAgyRecentErrorFromTranscript(payload.transcriptPath, cmdLine, err);
      const matches = matchPitfalls(query, entries, { minScore: 5, maxResults: 2, excludeRelPaths: exclude });

      if (matches.length > 0) {
        state.pendingErrorMatches = matches.map((m) => ({
          relPath: m.entry.relPath,
          absPath: m.entry.absPath,
          title: m.entry.title,
          matchedTerms: m.matchedTerms,
        }));
        saveState(stateFile, state);
      }
      // NEVER emit overwriteResult: keep tool error output completely intact.
      return {};
    }

    if (event === "PreInvocation") {
      const state = loadState(stateFile);
      const exclude = new Set(state.injectedCards);
      let toInject = [];
      let sourceLabel = "prompt";

      // Priority 1: flush pending error matches queued by PostToolUse
      if (state.pendingErrorMatches.length > 0) {
        toInject = state.pendingErrorMatches
          .filter((m) => !exclude.has(m.relPath))
          .map((m) => ({
            entry: { relPath: m.relPath, absPath: m.absPath, title: m.title },
            matchedTerms: m.matchedTerms || [],
          }));
        state.pendingErrorMatches = [];
        sourceLabel = "tool-error";
      }

      // Priority 2: on first model invocation of turn, match user prompt against pitfalls
      if (toInject.length === 0 && payload.invocationNum === 0) {
        const prompt = typeof payload.lastUserInput === "string" ? payload.lastUserInput : "";
        if (prompt.trim()) {
          const entries = loadPitfallIndex(pitfallsDir, stateDir);
          toInject = matchPitfalls(prompt, entries, { minScore: 6, maxResults: 2, excludeRelPaths: exclude });
          sourceLabel = "prompt";
        }
      }

      if (toInject.length === 0) {
        if (sourceLabel === "tool-error") saveState(stateFile, state);
        return {};
      }

      for (const m of toInject) {
        if (!state.injectedCards.includes(m.entry.relPath)) {
          state.injectedCards.push(m.entry.relPath);
        }
      }
      saveState(stateFile, state);

      return {
        injectSteps: [
          {
            systemMessage: {
              systemMessage: formatPitfallNotice(toInject, sourceLabel),
            },
          },
        ],
        terminationBehavior: "",
      };
    }

    if (event === "Stop") {
      if (payload.terminationReason && payload.terminationReason !== "NO_TOOL_CALL") {
        return {};
      }
      const state = loadState(stateFile);
      const signal = extractDebugSignalFromTranscript(payload.transcriptPath, "agy", {
        lastUserInput: payload.lastUserInput,
      });
      if (signal) {
        writeInboxDraft(inboxDir, "agy", payload, signal, state, stateFile);
      }
      return {};
    }

    return {};
  }

  // Codex host
  const event = payload.hook_event_name;

  if (event === "UserPromptSubmit") {
    const prompt = typeof payload.prompt === "string" ? payload.prompt : "";
    if (!prompt.trim()) return {};

    const state = loadState(stateFile);
    const exclude = new Set(state.injectedCards);
    const entries = loadPitfallIndex(pitfallsDir, stateDir);
    const matches = matchPitfalls(prompt, entries, { minScore: 6, maxResults: 2, excludeRelPaths: exclude });
    if (matches.length === 0) return {};

    for (const m of matches) {
      state.injectedCards.push(m.entry.relPath);
    }
    saveState(stateFile, state);

    return {
      hookSpecificOutput: {
        hookEventName: "UserPromptSubmit",
        additionalContext: formatPitfallNotice(matches, "prompt"),
      },
    };
  }

  if (event === "PostToolUse") {
    const respStr =
      typeof payload.tool_response === "string"
        ? payload.tool_response
        : JSON.stringify(payload.tool_response || "");
    const inputStr =
      typeof payload.tool_input === "string"
        ? payload.tool_input
        : JSON.stringify(payload.tool_input || "");

    if (!looksLikeErrorOutput(respStr)) return {};

    const state = loadState(stateFile);
    const exclude = new Set(state.injectedCards);
    const entries = loadPitfallIndex(pitfallsDir, stateDir);
    const matches = matchPitfalls(`${inputStr}\n${respStr.slice(0, 2500)}`, entries, {
      minScore: 5,
      maxResults: 2,
      excludeRelPaths: exclude,
    });
    if (matches.length === 0) return {};

    for (const m of matches) {
      state.injectedCards.push(m.entry.relPath);
    }
    saveState(stateFile, state);

    return {
      hookSpecificOutput: {
        hookEventName: "PostToolUse",
        additionalContext: formatPitfallNotice(matches, "tool-error"),
      },
    };
  }

  if (event === "Stop") {
    if (payload.stop_hook_active === true) return {};
    const state = loadState(stateFile);
    const signal = extractDebugSignalFromTranscript(payload.transcript_path, "codex", {
      lastAssistantMessage: payload.last_assistant_message,
    });
    if (signal) {
      writeInboxDraft(inboxDir, "codex", payload, signal, state, stateFile);
    }
    return {};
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
    for await (const chunk of process.stdin) {
      chunks.push(chunk);
    }
    const raw = Buffer.concat(chunks).toString("utf8").trim();
    const payload = raw ? JSON.parse(raw) : {};
    const result = handleHookPayload(payload, { host: host || undefined });
    process.stdout.write(JSON.stringify(result || {}) + "\n");
  } catch {
    // Fail-open strictly
    process.stdout.write("{}\n");
  }
}

if (process.argv[1] && import.meta.url === pathToFileURL(process.argv[1]).href) {
  runCli();
}
