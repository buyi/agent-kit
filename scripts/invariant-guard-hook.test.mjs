import assert from "node:assert/strict";
import fs from "node:fs";
import os from "node:os";
import path from "node:path";
import test from "node:test";
import {
  analyzeCurrentTurnVerification,
  handleHookPayload,
  inspectProductionEdit,
  isProductionSourcePath,
} from "./invariant-guard-hook.mjs";

function makeTempDir(t) {
  const dir = fs.mkdtempSync(path.join(os.tmpdir(), "invariant-guard-test-"));
  t.after(() => fs.rmSync(dir, { recursive: true, force: true }));
  return dir;
}

test("isProductionSourcePath allows production sources and skips docs/tests/hook itself", () => {
  assert.equal(isProductionSourcePath("/repo/src/main/kotlin/PlayBillingEngine.kt"), true);
  assert.equal(isProductionSourcePath("/repo/gradle/libs.versions.toml"), true);
  assert.equal(isProductionSourcePath("/repo/docs/proposal.md"), false);
  assert.equal(isProductionSourcePath("/repo/src/test/kotlin/PlayBillingCoreTest.kt"), false);
  assert.equal(isProductionSourcePath("/repo/tools/audit-release.test.mjs"), false);
  assert.equal(isProductionSourcePath("/repo/scripts/invariant-guard-hook.mjs"), false);
});

test("PreInvocation injects compact reminder only on invocationNum=0 engineering turns", () => {
  const hit = handleHookPayload({
    hookEventName: "PreInvocation",
    invocationNum: 0,
    lastUserInput: "修一下 P1-01 的状态机竞态 bug",
  });
  assert.equal(hit.injectSteps?.length, 1);
  assert.match(hit.injectSteps[0].systemMessage.systemMessage, /EpochFence/);

  // Follow-up invocation inside same turn must stay silent
  const followup = handleHookPayload({
    hookEventName: "PreInvocation",
    invocationNum: 1,
    lastUserInput: "修一下 P1-01 的状态机竞态 bug",
  });
  assert.deepEqual(followup, {});

  // Casual Q&A stays silent
  const qa = handleHookPayload({
    hookEventName: "PreInvocation",
    invocationNum: 0,
    lastUserInput: "包名给我一下",
  });
  assert.deepEqual(qa, {});
});

test("PreToolUse deterministically blocks deprecated Billing v7, gate suppression, and unsafe purchase fallback", () => {
  const v7 = handleHookPayload({
    hookEventName: "PreToolUse",
    toolCall: {
      name: "edit_file",
      args: {
        Path: "/repo/android/gradle/libs.versions.toml",
        Replacement: 'playBilling = "7.1.1"',
      },
    },
  });
  assert.equal(v7.decision, "deny");
  assert.match(v7.reason, /8\.0\.0/);

  const v9 = handleHookPayload({
    hookEventName: "PreToolUse",
    toolCall: {
      name: "edit_file",
      args: {
        Path: "/repo/android/gradle/libs.versions.toml",
        Replacement: 'playBilling = "9.2.1"',
      },
    },
  });
  assert.deepEqual(v9, {});

  const fallback = handleHookPayload({
    hookEventName: "PreToolUse",
    toolCall: {
      name: "edit_file",
      args: {
        Path: "/repo/infra/billing/src/main/kotlin/PlayBillingEngine.kt",
        Replacement: "return purchases.firstOrNull { it.id == id } ?: purchases.firstOrNull()",
      },
    },
  });
  assert.equal(fallback.decision, "deny");
  assert.match(fallback.reason, /firstOrNull/);

  // Test files are never blocked
  const testEdit = handleHookPayload({
    hookEventName: "PreToolUse",
    toolCall: {
      name: "edit_file",
      args: {
        Path: "/repo/infra/billing/src/test/kotlin/PlayBillingCoreTest.kt",
        Replacement: "val x = purchases.firstOrNull() ?: purchases.firstOrNull()",
      },
    },
  });
  assert.deepEqual(testEdit, {});

  assert.ok(inspectProductionEdit("/repo/App.kt", '@Suppress("ALL")'));
});

test("AGY Stop bounces once when production code edited without verification, never loops or triggers on Q&A", (t) => {
  const dir = makeTempDir(t);
  const stateDir = path.join(dir, "state");
  const transcript = path.join(dir, "transcript.jsonl");

  // Turn 1: edited prod file, no verification -> bounce once
  const lines = [
    JSON.stringify({ type: "USER_INPUT", content: "<USER_REQUEST>fix billing</USER_REQUEST>" }),
    JSON.stringify({
      type: "PLANNER_RESPONSE",
      tool_calls: [{ name: "edit_file", args: { Path: "/repo/src/main/kotlin/BillingCoordinator.kt" } }],
    }),
  ];
  fs.writeFileSync(transcript, lines.join("\n") + "\n", "utf8");

  const firstStop = handleHookPayload(
    {
      hookEventName: "Stop",
      conversationId: "conv-1",
      terminationReason: "NO_TOOL_CALL",
      fullyIdle: true,
      continuationActive: false,
      transcriptPath: transcript,
    },
    { host: "agy", stateDir },
  );
  assert.equal(firstStop.decision, "continue");

  // Same turn Stop again (even if continuationActive wasn't set) -> never double-bounce
  const secondStop = handleHookPayload(
    {
      hookEventName: "Stop",
      conversationId: "conv-1",
      terminationReason: "NO_TOOL_CALL",
      fullyIdle: true,
      continuationActive: false,
      transcriptPath: transcript,
    },
    { host: "agy", stateDir },
  );
  assert.deepEqual(secondStop, {});

  // After running verification command -> silent
  lines.push(
    JSON.stringify({
      type: "PLANNER_RESPONSE",
      tool_calls: [{ name: "run_command", args: { CommandLine: "./gradlew :biz:biz-billing:test" } }],
    }),
  );
  fs.writeFileSync(transcript, lines.join("\n") + "\n", "utf8");
  const analysis = analyzeCurrentTurnVerification(transcript, "agy");
  assert.equal(analysis.verifiedAfterLastEdit, true);

  // New Q&A turn after an old dirty turn -> 100% silent
  lines.push(JSON.stringify({ type: "USER_INPUT", content: "<USER_REQUEST>what is the bundle id?</USER_REQUEST>" }));
  fs.writeFileSync(transcript, lines.join("\n") + "\n", "utf8");
  const qaStop = handleHookPayload(
    {
      hookEventName: "Stop",
      conversationId: "conv-2",
      terminationReason: "NO_TOOL_CALL",
      fullyIdle: true,
      continuationActive: false,
      transcriptPath: transcript,
    },
    { host: "agy", stateDir },
  );
  assert.deepEqual(qaStop, {});
});

test("Codex UserPromptSubmit and Stop respect Codex protocol and stop_hook_active guard", (t) => {
  const dir = makeTempDir(t);
  const stateDir = path.join(dir, "state");
  const transcript = path.join(dir, "rollout.jsonl");

  const promptOut = handleHookPayload(
    {
      hook_event_name: "UserPromptSubmit",
      prompt: "重构支付状态机并修复 P1 竞态",
    },
    { host: "codex", stateDir },
  );
  assert.equal(promptOut.hookSpecificOutput?.hookEventName, "UserPromptSubmit");
  assert.match(promptOut.hookSpecificOutput?.additionalContext || "", /Invariant Guard/);

  const codexLines = [
    JSON.stringify({ type: "response_item", payload: { type: "message", role: "user", content: [{ text: "fix" }] } }),
    JSON.stringify({
      type: "response_item",
      payload: { type: "custom_tool_call", name: "apply_patch", input: "*** Update File: /repo/src/main/kotlin/Foo.kt\n" },
    }),
  ];
  fs.writeFileSync(transcript, codexLines.join("\n") + "\n", "utf8");

  const stopOut = handleHookPayload(
    {
      hook_event_name: "Stop",
      session_id: "codex-1",
      stop_hook_active: false,
      transcript_path: transcript,
    },
    { host: "codex", stateDir },
  );
  assert.equal(stopOut.decision, "block");

  // stop_hook_active=true never loops
  const activeStopOut = handleHookPayload(
    {
      hook_event_name: "Stop",
      session_id: "codex-2",
      stop_hook_active: true,
      transcript_path: transcript,
    },
    { host: "codex", stateDir },
  );
  assert.deepEqual(activeStopOut, {});
});
