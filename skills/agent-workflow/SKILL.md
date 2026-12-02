---
name: agent-workflow
description: Carry an authorized multi-step goal through dynamic planning, real tool execution, evidence checks and native host continuation. Use for durable end-to-end work, changing plans after observed failures, resuming a registered workflow, or diagnosing premature completion. Requires an installed agent-workflow runtime and a compatible native host Hook.
---

# Agent workflow

Use `/Users/buyi/yongyue/skill/agent-workflow/agent_workflow.py` as the generic task tool. It owns durable task state and acceptance facts. Native host Hooks call the same runtime; this Skill explains its use. A Skill alone cannot schedule another model turn.

Read [the tool protocol](references/protocol.md) before registration. Use the exact host/session binding from SessionStart; Codex CLI also defaults to `CODEX_THREAD_ID`. Never invent a session ID or borrow another conversation's state. If no native binding is available, explain that tool state works but automatic native continuation is not established.

1. Capture the complete authorized goal, original requirements, constraints and source references once. Pin available source versions with local `inputs[].path`; do not pin files that implementation must change. Define immutable root checks for important automated acceptance. Register before execution with `init`.
2. Read `check`, then create the next small useful steps with `add`. Steps can be introduced as facts emerge; a complete static plan is unnecessary. Keep original requirements represented. Use `split` for a large step; parent checks remain. Use `revise` with an observed reason, preserving goal and acceptance. No direct state editing.
3. Before a step, read `context --step`. Run commands through `run` for durable intent, actual exit status and log paths. Inspect the returned logs. Record artifact or explicit review evidence with `accept`. A report saying failure does not satisfy a goal requiring working behavior.
4. After failure, classify observed results: known unsuccessful/no uncertain effects → diagnose, repair or change route; uncertain timeout/crash → observe actual effects and `reconcile` before replay; external input/access genuinely required → `block` with evidence, continue independent steps. Never turn one recoverable error into an unexplained end. Never repeatedly retry the identical failure without new evidence.
5. Stop only when `check` is complete, the user pauses, no authorized work can progress, or a bounded continuation limit is reached. Preserve unfinished state and report the concrete dependency/limit; never mark it complete. `resume` is for an explicit user request after pause, not a way around a bound. An API outage/process death cannot run an in-process Hook; recovery occurs when the native session is resumed.

Security and approval rules still apply. Hooks do not approve tools, dismiss trust prompts, grant access, or restart user-cancelled work. Do not add a daemon, model-specific repair program or business-specific failure branches to this runtime.
