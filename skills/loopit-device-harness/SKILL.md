---
name: loopit-device-harness
description: Verify Loopit behavior on Android or iOS with reusable scenario cases, device actions, fresh evidence, and a provider-independent trace. Works with Codex, DSH, or OMP tools.
---

# Loopit device harness

This skill orchestrates a verification run. Its four parts have distinct jobs:

| Part | Job |
| --- | --- |
| Verify skill | Select the case, open and close the run, collect evidence, evaluate, and report gaps. |
| Case | Reuse or define the scenario's actions, reset boundary, and expected observations. |
| Device controller | Own the device and execute actions. ARTEMIS, mobile runtime, or another driver can fill this role. It may also capture screen, logs, and API traffic; independent read-only collectors can supply sources it lacks. |
| Trace and verifier | Bind action receipts and source evidence to this run; evaluate the fixed trace against the case. Neither operates the device. |

The case and trace are portable across Codex, DSH, and OMP. No OMP session, daemon, or campaign is required.

## Recovery and observation decisions

This is a functional-verification skill, distinct from the Agent Harness that runs Codex, DSH, Claude Code or another agent product. The active agent owns reasoning and continued troubleshooting; the agent host owns process/turn lifecycle and unattended recovery. These are agent execution responsibilities, not a requirement to add a scheduler or Task Runner to Loopit business code or this verification skill.

Keep working through recoverable failures within the user's authorized scope. Diagnose the failed step, make an evidence-based correction and retry safely; a failed build, empty capture or invalid query does not end the suite. When one case genuinely cannot proceed, preserve its status and continue independent cases. An `insufficient` evidence check is a report verdict, not an instruction to abandon remaining work. Read [recovery and observation decisions](references/recovery-and-observation.md) for retry boundaries, interruption recovery and unattended execution limits.

For lifecycle-enforced continuation, use the existing `scripts/task_progress.py` helper: register the entire requested work graph before builds or device actions, retain actual command receipts, and evaluate case completion from fresh reports. Read [task progress and host integration](references/task-progress.md) for the state/plan format and CLI. Its Codex adapter handles `SessionStart`, `Stop` and `Interrupt`; configure and trust the native hook, then confirm an actual event receipt before claiming it active. Other hosts reuse the state/checks through their own adapter. This helper never starts agents, executes next actions, bypasses permissions or revives an exited host. Respect explicit user pauses; a continuation limit preserves unfinished work.

For saved snapshot receipts, use `scripts/snapshot_receipt.py` to page or search nodes with explicit omission counts; see [runtime integration](references/runtime-integration.md#inspect-saved-receipts-without-losing-foreground-controls). Keep full private receipts and do not infer foreground or control absence from a truncated summary.

Use the current UI snapshot first for navigation and semantic targets; a fresh snapshot returned by an action already counts, so do not take a redundant one. When a target is missing, check foreground surface, loading/transition state and tree truncation before treating it as absent from accessibility. Request a screenshot when the tree cannot express the visible target, layout/occlusion matters, or visual acceptance requires it. The same reference explains genuine missing-control cases and safe screenshot fallback.

## Android runtime selection

When mobile runtime owns an Android attempt, explicitly select the reviewed, isolated **agent-device 0.21.1** toolchain, not the global `agent-device` found on `PATH`. On this host, set `agentDevicePath` (or core `agent_device_path`) to `/Users/buyi/yongyue/mobile-ui-runtime/tools/agent-device/node_modules/agent-device/bin/agent-device.mjs`. On another host, resolve the equivalent path in its approved runtime checkout and verify the actual version before opening a session. Use an Android-only runtime profile/process with a fresh private `stateDir` / `state_dir`; UI, App Ops, and Evidence must share that CLI and state directory. Do not replace the global CLI or change the existing iOS controller/toolchain. If the candidate or its required capabilities are unavailable, report `blocked` rather than silently falling back to 0.14.7.

Close the old session before changing toolchains; reserve the device for the new attempt and never reuse old refs or replay an indeterminate action. For packaged-build acceptance, verify actual `debuggable` / developer-support settings and running JS/Update identity: a custom Release variant with an embedded bundle may still run Metro/LogBox. Use the case's explicit non-debuggable build condition when validating the packaged app; a case intentionally testing Metro must declare that different condition. A successful UI diagnostic does not complete the business cases or their telemetry checks. See [runtime integration](references/runtime-integration.md) for the configuration preflight and evidence boundary.

## Verification flow

### Existing authorization and iOS log readiness

Carry the user's authorization for the same task across cases and sessions. A runtime session ID or reservation token is controller bookkeeping, not a reason to ask the user to authorize the task again. When the user has authorized Test App system permission dialogs, the owning controller may confirm an observed, clearly attributed dialog within that scope using a unique action ID and the actual receipt. Configure expected system permission apps in the session's foreground allow list where supported; never disable drift guards or add a second controller to click around a lock. Account credentials, a different identity or an expanded permission scope still require the missing information or authorization.

Host command approvals are separate from device permissions. Reuse a fixed collector entry point and existing narrowly scoped command approvals; vary command arguments rather than generating per-case scripts and shell redirections. Do not change sandbox/security policies or self-elevate. If USB/syslog access is blocked in the sandbox, use the same entry point through the platform's host-execution approval mechanism, explaining that device enumeration and working UI do not establish log access. Once approved for this entry point, reuse that grant instead of asking for the same business permission again.

Before an iOS action requiring native logs, require `ios_log_window.py start` to return `status=ready`. It first proves an unfiltered native stream has produced a real log line, then opens the attempt's capture. Prefer `--app-path BUILT_APP.app`, which reads `CFBundleExecutable`; the project/target name is not the executable name. A conflicting explicit `--process` is rejected. The system-stream preflight is a separate private artifact and must never be cited as target-app evidence. A quiet app may produce no matching lines until launch; `collect` reports `insufficient` when no target data was captured. Inspect actual matching events after the action before passing a log check.

1. Reuse `cases/<scenario>/case.json` and its `procedure.md` when they cover the requested action and outcome. Otherwise create a scenario directory. The case owns its target, conditions, actions, checks, required sources, and reset boundary. Read [the case format](references/case-contract.md) when adding or changing a case.
2. Discover the host's actual capabilities. Give one device controller ownership of actions for the attempt. Confirm device, installed build, active JS variant, and fresh screen. Reserve the explicit device for the whole attempt with `scripts/device_lease.py bind`; pass its token to mobile runtime `device_open` when that controller is used. Start each available evidence window before the action, then perform the action and capture its receipt. Collect bounded screen, log, and API evidence required by the case. Read [provider mapping](references/adapters.md) when adapting an unfamiliar tool. A missing source stays a gap; it is not inferred from another source.
3. Query the corresponding evidence interfaces during or after the device run, then save a sanitized v2 trace with session/device/build identity, condition, action receipts, tool durations when known, evidence references, and observations. For mobile runtime, pass each case action ID as `ui_act.action_id` and use [the runtime integration](references/runtime-integration.md) to compile its ledger into the trace. Other controllers may produce the trace through their adapters. Each evidence item records when the source event occurred; a delayed query also records when it was collected. Every check names an action; every cited evidence item binds to that action ID. Keep raw screenshots and logs in provider artifacts; do not copy credentials or log bodies into the trace. The verifier reads this fixed trace and does not query live device state again.
4. Run `python3 scripts/verify.py evaluate CASE.json TRACE.json --out REPORT.json`. A `pass` is a checked claim about the trace, with source and reviewer basis in the report. Missing, stale, or foreign evidence yields `insufficient`.
5. For A/B, declare the baseline and candidate conditions in the case, then repeat with the same case, device, build, target, and reset boundary. Run `python3 scripts/verify.py compare REPORT.json REPORT.json [...] --out COMPARISON.json`. Report metric samples and harness wall/tool overhead separately. A single pair is an observation, not a stable speedup estimate.

Use semantic UI targets from the current screen revision where supported. A failed attempt stays in the record; retry in a new trace. Close the device session and release the device reservation when finished. If interrupted, inspect the reservation and active controller before manual recovery; never silently steal it. Visual checks use a reviewer observation citing a fresh screenshot; the verifier checks provenance and coverage, but does not claim to understand pixels.
