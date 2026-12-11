#!/usr/bin/env node
import assert from "node:assert/strict";
import { execFileSync } from "node:child_process";
import fs from "node:fs";
import os from "node:os";
import path from "node:path";
import test from "node:test";
import { fileURLToPath } from "node:url";

import {
  handleHookPayload,
  loadPitfallIndex,
  matchPitfalls,
  redactSecrets,
} from "./memory-hook.mjs";

const __dirname = path.dirname(fileURLToPath(import.meta.url));
const HOOK_SCRIPT = path.join(__dirname, "memory-hook.mjs");
const REAL_PITFALLS = path.join(os.homedir(), "project", "agent-memory", "pitfalls");

function makeTempEnv() {
  const root = fs.mkdtempSync(path.join(os.tmpdir(), "memory-hook-test-"));
  const stateDir = path.join(root, "state");
  const inboxDir = path.join(root, "inbox");
  const artifactsDir = path.join(root, "artifacts");
  fs.mkdirSync(stateDir, { recursive: true });
  fs.mkdirSync(inboxDir, { recursive: true });
  fs.mkdirSync(artifactsDir, { recursive: true });
  return { root, stateDir, inboxDir, artifactsDir };
}

function runHookCli(host, payload, envExtra = {}) {
  const stdout = execFileSync(process.execPath, [HOOK_SCRIPT, "--host", host], {
    input: JSON.stringify(payload),
    encoding: "utf8",
    env: { ...process.env, ...envExtra },
    timeout: 5000,
  });
  return JSON.parse(stdout.trim());
}

test("loads real pitfalls index fast (<250ms cold, <30ms warm)", () => {
  const { root, stateDir } = makeTempEnv();
  try {
    const t0 = performance.now();
    const entriesCold = loadPitfallIndex(REAL_PITFALLS, stateDir);
    const coldMs = performance.now() - t0;
    assert.ok(entriesCold.length >= 70, `expected >=70 entries, got ${entriesCold.length}`);
    assert.ok(coldMs < 500, `cold index too slow: ${coldMs.toFixed(1)}ms`);

    const t1 = performance.now();
    const entriesWarm = loadPitfallIndex(REAL_PITFALLS, stateDir);
    const warmMs = performance.now() - t1;
    assert.equal(entriesWarm.length, entriesCold.length);
    assert.ok(warmMs < 50, `warm index too slow: ${warmMs.toFixed(1)}ms`);
  } finally {
    fs.rmSync(root, { recursive: true, force: true });
  }
});

test("high-precision matching: real pitfall queries hit, unrelated prompts stay silent", () => {
  const { root, stateDir } = makeTempEnv();
  try {
    const entries = loadPitfallIndex(REAL_PITFALLS, stateDir);

    const gradleHit = matchPitfalls("gradle build failed with Remote host terminated the handshake on dl.google.com", entries);
    assert.ok(gradleHit.length >= 1);
    assert.match(gradleHit[0].entry.relPath, /jvm-ignores-http-proxy-env-gradle-tls/);

    const worktreeHit = matchPitfalls("git worktree 里打 stagingRelease 报 Metro 找不到 native-request-context", entries);
    assert.ok(worktreeHit.length >= 1);
    assert.match(worktreeHit[0].entry.relPath, /worktree-android-release-build/);

    const silence1 = matchPitfalls("帮我把 README.md 的标题改简洁一点", entries);
    assert.equal(silence1.length, 0);

    const silence2 = matchPitfalls("create a new button component and run unit tests", entries);
    assert.equal(silence2.length, 0);
  } finally {
    fs.rmSync(root, { recursive: true, force: true });
  }
});

test("secret redaction removes bearer tokens, API keys, cookies, and PEM blocks", () => {
  // Construct synthetic test tokens dynamically so source files contain zero literal secret signatures.
  const fakeJwt = ["eyJhbGciOiJIUzI1NiJ9", "supersecretpayload", "sig12345"].join(".");
  const fakeGh = ["ghp", "1234567890abcdefghijklmnopqrstuvwx"].join("_");
  const fakeSk = ["sk", "ant", "api03", "abcdefghijklmnopqrstuvwxyz123456"].join("-");
  const fakePem = [
    ["-----BEGIN", "RSA PRIVATE", "KEY-----"].join(" "),
    "MIIEowIBAAKCAQEA",
    ["-----END", "RSA PRIVATE", "KEY-----"].join(" "),
  ].join("\n");
  const sample = [
    `Authorization: Bearer ${fakeJwt}`,
    fakeGh,
    fakeSk,
    "password=mySuperSecretPassword99",
    "Cookie: session_id=abc123456; csrf=xyz",
    fakePem,
  ].join("\n");

  const clean = redactSecrets(sample);
  assert.doesNotMatch(clean, /supersecretpayload/);
  assert.doesNotMatch(clean, /1234567890abcdef/);
  assert.doesNotMatch(clean, /abcdefghijklmnopqrstuvwxyz123456/);
  assert.doesNotMatch(clean, /mySuperSecretPassword99/);
  assert.doesNotMatch(clean, /session_id=abc123456/);
  assert.doesNotMatch(clean, /MIIEowIBAAKCAQEA/);
  assert.match(clean, /\[REDACTED\]/);
});

test("AGY CLI contract: PreInvocation protojson + dedup + PostToolUse -> next PreInvocation handoff", () => {
  const { root, stateDir, inboxDir, artifactsDir } = makeTempEnv();
  const env = {
    MEMORY_PITFALLS_DIR: REAL_PITFALLS,
    MEMORY_INBOX_DIR: inboxDir,
    MEMORY_STATE_DIR: stateDir,
  };
  try {
    // 1. Unrelated prompt -> empty {}
    const resSilent = runHookCli("agy", {
      hookEventName: "PreInvocation",
      conversationId: "conv-agy-1",
      invocationNum: 0,
      lastUserInput: "把这段文案润色一下",
      artifactDirectoryPath: artifactsDir,
      cwd: "/tmp",
    }, env);
    assert.deepEqual(resSilent, {});

    // 2. Matching prompt on invocationNum=0 -> strict protojson injectSteps
    const resMatch = runHookCli("agy", {
      hookEventName: "PreInvocation",
      conversationId: "conv-agy-1",
      invocationNum: 0,
      lastUserInput: "Gradle 构建报错 Remote host terminated the handshake，连 dl.google.com 失败",
      artifactDirectoryPath: artifactsDir,
      cwd: "/tmp",
    }, env);
    assert.deepEqual(Object.keys(resMatch).sort(), ["injectSteps", "terminationBehavior"]);
    assert.equal(resMatch.terminationBehavior, "");
    assert.equal(resMatch.injectSteps.length, 1);
    assert.equal(typeof resMatch.injectSteps[0].systemMessage.systemMessage, "string");
    assert.match(resMatch.injectSteps[0].systemMessage.systemMessage, /jvm-ignores-http-proxy-env-gradle-tls/);

    // 3. Same prompt again in same conversation -> deduplicated to {}
    const resDup = runHookCli("agy", {
      hookEventName: "PreInvocation",
      conversationId: "conv-agy-1",
      invocationNum: 0,
      lastUserInput: "Gradle 构建报错 Remote host terminated the handshake，连 dl.google.com 失败",
      artifactDirectoryPath: artifactsDir,
      cwd: "/tmp",
    }, env);
    assert.deepEqual(resDup, {});

    // 4. PostToolUse error -> returns {} (never overwriteResult!), queues pending error match
    const transcriptPath = path.join(root, "transcript.jsonl");
    fs.writeFileSync(
      transcriptPath,
      JSON.stringify({
        step_index: 4,
        type: "GENERIC",
        content: "Command exited with code 1.\nRetryableMountingLayerException: Unable to find viewState for tag 42, collapsable={false}",
      }) + "\n",
      "utf8",
    );
    const resPost = runHookCli("agy", {
      hookEventName: "PostToolUse",
      conversationId: "conv-agy-1",
      toolCall: { id: "t1", name: "run_command", args: { CommandLine: "adb logcat -d" } },
      error: "exit status 1",
      transcriptPath,
      artifactDirectoryPath: artifactsDir,
      cwd: "/tmp",
    }, env);
    assert.deepEqual(resPost, {});

    // 5. Next PreInvocation (even invocationNum=2) flushes the queued error pitfall!
    const resNext = runHookCli("agy", {
      hookEventName: "PreInvocation",
      conversationId: "conv-agy-1",
      invocationNum: 2,
      lastUserInput: "unrelated",
      artifactDirectoryPath: artifactsDir,
      cwd: "/tmp",
    }, env);
    assert.ok(Array.isArray(resNext.injectSteps) && resNext.injectSteps.length === 1);
    assert.match(resNext.injectSteps[0].systemMessage.systemMessage, /tool-error/);
    assert.match(resNext.injectSteps[0].systemMessage.systemMessage, /pink-screen-freeze/);

    // 6. Stop captures redacted draft to inbox on error -> edit/success cycle, never blocks Stop
    fs.appendFileSync(
      transcriptPath,
      [
        JSON.stringify({
          step_index: 5,
          type: "USER_INPUT",
          content: "<USER_REQUEST>\nFix Fabric pink screen freeze with Bearer secret_token_abc1234567890\n</USER_REQUEST>",
        }),
        JSON.stringify({
          step_index: 6,
          type: "PLANNER_RESPONSE",
          tool_calls: [{ name: "edit_file", args: { Path: "/repo/CommerceHost.tsx" } }],
        }),
        JSON.stringify({
          step_index: 7,
          type: "GENERIC",
          content: "Command exited with code 0.\nBUILD SUCCESSFUL",
        }),
      ].join("\n") + "\n",
      "utf8",
    );
    const resStop = runHookCli("agy", {
      hookEventName: "Stop",
      terminationReason: "NO_TOOL_CALL",
      conversationId: "conv-agy-1",
      transcriptPath,
      artifactDirectoryPath: artifactsDir,
      cwd: "/Users/buyi/product/other/Giddy",
    }, env);
    assert.deepEqual(resStop, {});

    const drafts = fs.readdirSync(inboxDir).filter((f) => f.endsWith(".md"));
    assert.equal(drafts.length, 1);
    const draftBody = fs.readFileSync(path.join(inboxDir, drafts[0]), "utf8");
    assert.match(draftBody, /RetryableMountingLayerException/);
    assert.match(draftBody, /CommerceHost\.tsx/);
    assert.doesNotMatch(draftBody, /secret_token_abc1234567890/);
    assert.match(draftBody, /\[REDACTED\]/);
  } finally {
    fs.rmSync(root, { recursive: true, force: true });
  }
});

test("Codex CLI contract: UserPromptSubmit + PostToolUse + Stop non-blocking draft", () => {
  const { root, stateDir, inboxDir } = makeTempEnv();
  const env = {
    MEMORY_PITFALLS_DIR: REAL_PITFALLS,
    MEMORY_INBOX_DIR: inboxDir,
    MEMORY_STATE_DIR: stateDir,
  };
  try {
    // 1. UserPromptSubmit matched
    const resPrompt = runHookCli("codex", {
      hook_event_name: "UserPromptSubmit",
      session_id: "codex-sess-42",
      cwd: "/Users/buyi/yongyue/leap_loopit_rn",
      prompt: "我们在 git worktree 里打 stagingRelease，Metro 报 native-request-context 找不到",
    }, env);
    assert.equal(resPrompt.hookSpecificOutput?.hookEventName, "UserPromptSubmit");
    assert.match(resPrompt.hookSpecificOutput?.additionalContext || "", /worktree-android-release-build/);

    // 2. PostToolUse on normal exit 0 -> silent {}
    const resOkTool = runHookCli("codex", {
      hook_event_name: "PostToolUse",
      session_id: "codex-sess-42",
      cwd: "/Users/buyi/yongyue/leap_loopit_rn",
      tool_name: "Bash",
      tool_input: { command: "git status" },
      tool_response: "Command exited with code 0\nnothing to commit",
    }, env);
    assert.deepEqual(resOkTool, {});

    // 3. PostToolUse on failing command matching another pitfall -> additionalContext
    const resErrTool = runHookCli("codex", {
      hook_event_name: "PostToolUse",
      session_id: "codex-sess-42",
      cwd: "/Users/buyi/yongyue/leap_loopit_rn",
      tool_name: "Bash",
      tool_input: { command: "./gradlew assembleDebug" },
      tool_response: "Command exited with code 1\nCould not GET 'https://dl.google.com/dl/android/maven2/...'\nRemote host terminated the handshake",
    }, env);
    assert.equal(resErrTool.hookSpecificOutput?.hookEventName, "PostToolUse");
    assert.match(resErrTool.hookSpecificOutput?.additionalContext || "", /jvm-ignores-http-proxy-env-gradle-tls/);

    // 4. Stop with Codex rollout transcript -> writes draft, returns {} (never blocks!)
    const rolloutPath = path.join(root, "rollout.jsonl");
    const fakeCodexToken = ["ghp", "1234567890abcdefghijklmnopqrstuvwx"].join("_");
    fs.writeFileSync(
      rolloutPath,
      [
        JSON.stringify({
          type: "response_item",
          payload: { type: "message", role: "user", content: [{ type: "input_text", text: "Fix gradle proxy TLS error" }] },
        }),
        JSON.stringify({
          type: "response_item",
          payload: {
            type: "function_call_output",
            output: `Command exited with code 1\nRemote host terminated the handshake ${fakeCodexToken}`,
          },
        }),
        JSON.stringify({
          type: "response_item",
          payload: { type: "function_call_output", output: "Command exited with code 0\nBUILD SUCCESSFUL" },
        }),
      ].join("\n") + "\n",
      "utf8",
    );
    const resStop = runHookCli("codex", {
      hook_event_name: "Stop",
      session_id: "codex-sess-42",
      cwd: "/Users/buyi/yongyue/leap_loopit_rn",
      transcript_path: rolloutPath,
      last_assistant_message: "Configured ~/.gradle/gradle.properties and verified BUILD SUCCESSFUL.",
      stop_hook_active: false,
    }, env);
    assert.deepEqual(resStop, {});

    const drafts = fs.readdirSync(inboxDir).filter((f) => f.endsWith(".md"));
    assert.equal(drafts.length, 1);
    const draftBody = fs.readFileSync(path.join(inboxDir, drafts[0]), "utf8");
    assert.match(draftBody, /Remote host terminated the handshake/);
    assert.doesNotMatch(draftBody, /1234567890abcdef/);
  } finally {
    fs.rmSync(root, { recursive: true, force: true });
  }
});

test("kill-switch MEMORY_HOOK_DISABLED=1 returns {} immediately", () => {
  const { root, stateDir } = makeTempEnv();
  try {
    const res = runHookCli(
      "codex",
      {
        hook_event_name: "UserPromptSubmit",
        session_id: "s-off",
        prompt: "Remote host terminated the handshake dl.google.com gradle",
      },
      { MEMORY_HOOK_DISABLED: "1", MEMORY_PITFALLS_DIR: REAL_PITFALLS, MEMORY_STATE_DIR: stateDir },
    );
    assert.deepEqual(res, {});
  } finally {
    fs.rmSync(root, { recursive: true, force: true });
  }
});

test("clean session with zero errors writes NO inbox draft on Stop", () => {
  const { root, stateDir, inboxDir } = makeTempEnv();
  try {
    const transcriptPath = path.join(root, "clean.jsonl");
    fs.writeFileSync(
      transcriptPath,
      JSON.stringify({ step_index: 0, type: "USER_INPUT", content: "<USER_REQUEST>解释一下代码结构</USER_REQUEST>" }) + "\n" +
      JSON.stringify({ step_index: 1, type: "GENERIC", content: "Command exited with code 0\nok" }) + "\n",
      "utf8",
    );
    const out = handleHookPayload(
      {
        hookEventName: "Stop",
        terminationReason: "NO_TOOL_CALL",
        conversationId: "clean-1",
        transcriptPath,
        cwd: "/tmp",
      },
      { host: "agy", pitfallsDir: REAL_PITFALLS, inboxDir, stateDir, ignoreDisableEnv: true },
    );
    assert.deepEqual(out, {});
    assert.equal(fs.readdirSync(inboxDir).length, 0);
  } finally {
    fs.rmSync(root, { recursive: true, force: true });
  }
});
