# Recovery and observation decisions

## Ownership boundary

Here, Agent Harness means the host that runs the model/tool loop, such as the execution layer of Codex, DSH, Claude Code or Grok. This functional-verification skill is a separate consumer of that execution layer.

- The active agent decides how to diagnose a recoverable failure, use another valid evidence path and continue independent work. An ordinary Pod mismatch or rejected query while the agent is active is not a reason to require a new execution service.
- The Agent Harness owns turn/tool lifecycle, completion handling and any supported automatic continuation. Its host/supervisor owns recovery when the agent process actually exits. Establish the real failure mode before attributing a stopped task to process interruption.
- Product cases supply target behavior and acceptance criteria. The verifier supplies evidence contracts and verdicts. Neither is responsible for implementing a general agent scheduler.

Reuse or improve the selected agent product's execution capabilities when sustained execution needs work. Do not turn this verification task into a business-side Task Runner project. A generic execution-layer change is a separate infrastructure task only when explicitly requested.

## Continue after a failed step

Treat build, device control, native capture, API capture and analytics lookup as separate steps. A failure in one does not imply that all steps or platforms are blocked.

1. Preserve the failed command/action receipt and inspect the actual error. Determine whether the operation never dispatched, finished unsuccessfully, or has an unknown outcome. For an uncertain mutation, inspect real device/request state before doing anything that might repeat it.
2. Within existing authorization, repair a diagnosed, reversible cause and retry the affected step. Examples: synchronize Pods to the existing lock before rebuilding; restore this task's failed capture service after proving its endpoint unavailable; compare a rejected analytics request with a prior successful payload and correct its event/property path. Repeating an unchanged command after the same failure adds no evidence: investigate or use another supported path instead of looping indefinitely.
3. Keep completed build/case results and resume the failed step. A new device attempt gets its own trace and capture windows; retain the original failure. Do not rebuild or rerun an entire successful platform because an independent query failed.
4. If a case needs an unavailable capability, missing authorization/credential or an external change, state the concrete dependency and continue independent cases. Ask only for the missing input when necessary. Reuse the authorization already granted for the task; controller session IDs do not create new consent requirements.
5. Before ending work, account for every requested case as completed, failed, blocked or not executed, with the actual next dependency for unfinished work. Do not stop just because one check is `insufficient`; attempt available, appropriate evidence paths and finish independent work. Retain `insufficient` when the required evidence is still missing.

While the agent is active, use this decision loop on a failure: inspect the receipt → classify the outcome → choose an evidence-based repair or supported alternative → act → verify the result. If the action outcome is unknown, observation/reconciliation is the next step before any retry. Record the cause and next action so a summary or context handoff does not erase the unfinished step.

Before a final response, compare the requested scope with actual receipts. If an unfinished item has a safe, authorized next action available, continue tool execution instead of ending with a plan or asking whether to continue already requested work. A successful tool dispatch, an agent turn ending, or a written progress file does not prove the user task is complete. The packaged [task progress helper](task-progress.md) supplies a bounded completion check and a native Codex adapter. Enforcement requires a compatible host to load/trust that adapter and deliver real lifecycle events; the skill alone cannot install that behavior in every product.

These rules do not authorize destructive resets, changing system identities, changing security policies or exceeding the user's chosen scope. Unknown action outcome, a different permission scope, and a genuine unavailable dependency call for inspection or the missing authorization, not blind retry.

## Checkpoints and interrupted execution

Reuse the agent host's run/turn persistence where available. Keep the verification-specific checkpoint beside the case artifacts: remaining case queue, actual per-case status, current step, last receipt/manifest reference, pinned device/build identity, active controller/capture references and the next recovery action. Record the failure before attempting recovery and update the checkpoint after a meaningful step. This records verification progress; it does not implement an agent scheduler. Store secrets and lease tokens only in the controller's private state, not in the progress/report file.

When the lifecycle adapter is enabled, register the complete scope with `task_progress.py init` before the first build so a Pod error does not leave an unregistered suite. Keep the helper's state bound to the agent session rather than the mobile UI session. Use its `record` and `update` commands for observed receipts and recovery dependencies, and its `check` command to inspect actual remaining work. Case verdicts remain separate from completion; do not accept `insufficient` as successful completion to make the gate stop.

After interruption, read the checkpoint and actual receipts, inspect the current lease/controller, installed/running build, processes and capture readiness, then resume from the first unverified step. A stale checkpoint alone does not prove that a mutation failed. Never steal another owner's reservation or restart a shared WDA/driver just to resume.

A skill cannot wake an exited agent or guarantee execution after its host session stops. For an unattended/overnight commitment, inspect the selected agent host's actual background execution, continuation and recovery capabilities and record any job/run reference used. A background build process by itself does not execute the later device cases. If the host lacks the needed recovery capability, state that execution-layer limit while continuing authorized work in the active session. Do not promise automatic overnight completion from a prompt, or make a new business-side scheduler a prerequisite for ordinary troubleshooting.

## UI snapshot first

For navigation, reuse the latest action-returned snapshot when it represents the current state, or obtain a fresh observation after an asynchronous change. Prefer semantic names/roles from that observation. Request additional observations based on an expected state change or provider wait result rather than repeatedly polling an unchanged tree.

When a target is missing, first distinguish these conditions:

| Condition | How to recognize it | Next step |
| --- | --- | --- |
| Page still loading or transitioning | Expected provider/app surface has not appeared; loading state or transition is visible | Wait within a bounded, relevant condition and observe again; do not label the control missing yet |
| Wrong foreground/surface | Snapshot identifies the app underneath a system sheet, another app or the wrong window | Inspect the foreground through the owning controller and existing app allow list; do not introduce another controller |
| Limited tree output | Depth/node limit, truncation flag or an explicit provider accessibility error | Use the provider's supported fuller observation or report the capability limit; an incomplete dump is not proof of an inaccessible control |
| Offscreen/virtualized content | The target belongs to a known list/scroll region but is not currently rendered/on screen | Scroll that region and observe; a screenshot does not reveal unrendered list items |
| Grouped accessibility elements | A parent exposes one merged label while visible child buttons have no independent nodes | Inspect the available parent/roles; use a screenshot if an independent visible target cannot be expressed semantically |
| Custom rendered controls | Canvas, game/Metal/OpenGL surface, or a custom control exposes only a container | Inspect a fresh screenshot for the visible target; WebView alone does not imply missing controls, since accessible HTML can expose nodes |
| Native remote/system UI omitted from the tree | Screenshot shows an authorization sheet/keypad while the snapshot contains only the underlying app or SpringBoard container | Use the owning controller's screenshot fallback within existing authorization; preserve the surface and observation reference |

A missing test ID or one failed selector is not a missing control: the same node may have a label/name/role, or the selector may be wrong. Follow the provider's documented failed-selector recovery; if it explicitly returns a screenshot/tap points and requires a coordinate next step, inspect that image rather than trying a selector loop.

## When a screenshot is needed

Use a screenshot for a target absent from an otherwise adequate current tree, for layout/occlusion/hit-area ambiguity, or for a visual acceptance check. Tree-only semantic checks need no routine screenshot. A screenshot and an accessibility tree are distinct evidence sources; neither proves a network response or analytics receipt.

Before a coordinate action, inspect the actual fresh image, verify the foreground and viewport/coordinate conversion, and bind the action to that observation. After it, use the returned observation to check what changed; wait for the real outcome when asynchronous. Never infer successful login from a tap receipt alone. Screenshot fallback does not bypass secure-input/takeover restrictions, missing authorization, device ownership or an unknown earlier action outcome.
