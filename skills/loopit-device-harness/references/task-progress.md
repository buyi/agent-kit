# Task progress and host lifecycle integration

This is the opt-in completion gate packaged with the device verifier. It stores
verification work and returns feedback to an agent host. It does not operate a
device, execute shell commands from a plan, start agents or implement a daemon.

## Three integration pieces

- `scripts/task_progress.py`: portable state commands and completion checks. Its
  `assess()` result is independent of the host's event format.
- A task state JSON, isolated by workspace, host and **agent session ID**. A device
  controller's session ID is a different identity and must not be used here.
- A host adapter. `hook` implements Codex's native `SessionStart`, `Stop` and
  `Interrupt` protocol. Other hosts can use the state commands but need their own
  lifecycle adapter and an actual end-to-end continuation test.

The skill tells the active agent when to register and update the task. Registering
the requested scope is still required: hooks cannot recover a task that was never
registered, or prove that an agent omitted no requirements from its plan.

## State location and meaning

In a Git checkout, the script finds the nearest ancestor with `.git` (directory
or worktree file). Otherwise it uses the supplied working directory. State is:

```text
<workspace>/artifacts/loopit-device-harness/task-state/<sha256(host,agent-session)>.json
```

Use the same explicit `--cwd` for a non-Git workspace. Changing directories inside
a Git checkout resolves to the same task. A different worktree, session or host
has separate state. The state directory is created privately, files are mode
`0600`, updates use a lock and atomic rename. Contention produces a visible hook
warning rather than an indefinite wait. This implementation requires a POSIX
host with Python 3.11+; Windows needs a lock adapter.

The JSON keeps these responsibilities separate:

| Field | Meaning |
| --- | --- |
| `schema`, `taskId`, `scope` | Version, task identity and the complete requested scope |
| `binding` | Host, agent session and resolved workspace |
| `runDir` | Root for this task's receipts, copied cases, traces and delivery artifacts |
| `steps` | Ordered work graph, dependencies, next actions and acceptance policy |
| `progress` | Command receipts or explicit running/recovery/waiting observations |
| `control` | `active` or `paused`; a user pause is not a technical failure |
| `limits` | Maximum automatic continuations and repeated checks without new facts |
| `gate` | Continuation count and fingerprint of inspected step results |
| `createdAt`, `updatedAt`, `lastCheck` | Registration, persisted update and last host-gate decision |

Step execution states are `pending`, `running`, `recoverable`, `waiting`,
`dependent` and `completed`. `dependent` and `completed` are derived from current
evidence/dependencies; callers cannot just set a step to completed. A case's
`verdict` (`pass`, `fail` or `insufficient`) is separate. For an execute-and-report
task, accepting both `pass` and `fail` lets a proven defect complete that work
without calling the product correct. `insufficient` remains unfinished: pursue
available evidence paths, then use an evidenced blocker or the bounded exit.

Gate decisions are `continue`, `complete`, `wait`, `paused` or `limit`. A limit
never changes unfinished steps to completed. A `check` command inspects progress
without consuming a continuation; only an actual `Stop` check consumes the budget.
Changing next-action wording does not reset the no-progress fingerprint. The
total continuation bound applies even when each attempt produces new evidence.

## Register before builds and device work

Prepare the case definitions inside a fresh run directory, then write a plan.
This small example has one case; a requested 11-case suite must enumerate all 11
cases plus its builds and report delivery, including independent platform work.

```json
{
  "schema": "loopit-device-task-plan/1",
  "taskId": "login-cold-start",
  "scope": "Build iOS, execute cold-start restoration and deliver its report",
  "limits": {"maxContinuations": 12, "maxNoProgress": 3},
  "steps": [
    {"id": "ios-build", "kind": "command", "nextAction": "Inspect the build receipt; diagnose and repair a failed build"},
    {"id": "ios-cold-start", "kind": "case", "dependsOn": ["ios-build"],
     "case": "case.json", "trace": "trace.json", "report": "report.json",
     "buildId": "actual-pinned-build", "deviceId": "actual-pinned-iphone",
     "acceptedStatuses": ["pass", "fail"],
     "nextAction": "Run cold-start restoration with fresh capture windows and verify its trace"},
    {"id": "delivery", "kind": "artifact", "dependsOn": ["ios-cold-start"],
     "path": "REPORT.html", "nextAction": "Write the complete evidence report"}
  ]
}
```

Paths are relative to `runDir`; absolute paths and paths resolving outside it are
rejected. Case definitions are pinned by hash at registration. Pin the expected
build identifier (for example, the intended source/build identity known before
compilation) and target device when registering. Verify the actual installed and
running identity during the case; its trace must match those expectations.

```bash
python3 <skill>/scripts/task_progress.py init --plan <run>/plan.json --run-dir <run> --session-id <agent-session>
```

`--host` defaults to `codex`; pass the actual host for another adapter. On Codex,
`--session-id` can default to `CODEX_THREAD_ID` when the host exposes it. Confirm
that it matches native hook `session_id`; never guess an ID or use a device ID.

After a command completes, preserve its actual sanitized tool result JSON (for
example, an observed top-level `exit_code`) and register the receipt:

```bash
python3 <skill>/scripts/task_progress.py record --step ios-build --source build-receipt.json --session-id <agent-session>
```

`record` checks an unambiguous integer exit code, file freshness and source hash.
Exit `0` completes only that command step. Nonzero exit remains recoverable; a
missing or subsequently changed receipt cannot establish completion. Do not put
credentials, command output containing secrets, lease tokens or log bodies in
state. Keep raw receipts in the task's protected evidence storage.

Record an observed failure, uncertain running operation or real missing dependency:

```bash
python3 <skill>/scripts/task_progress.py update --step ios-build --status recoverable --reason 'Pods differ from lock' --next-action 'Inspect lock consistency, repair and rebuild' --session-id <agent-session>
python3 <skill>/scripts/task_progress.py update --step ios-build --status waiting --reason 'Target iPhone is offline' --next-action 'Wait for target device' --evidence device-preflight.json --session-id <agent-session>
python3 <skill>/scripts/task_progress.py check --session-id <agent-session>
```

`waiting` requires a current evidence reference. It does not stop independent
ready steps. A user's explicit pause uses `pause`; an explicit request to continue
uses `resume`, which opens a fresh bounded continuation budget. Do not resume an
interrupted task just because a session restarted. Inspect the real device,
controller, process and receipts before repeating an indeterminate mutation.

A case step re-runs the existing `verify.evaluate()` over its registered case and
current trace and requires the stored report to match. It checks pinned build,
device and a trace starting after registration. Missing/changed evidence, a
changed case, foreign build or altered report does not complete the step. A
delivery-artifact step checks a fresh nonempty file, not its prose quality; the
agent still reviews the report against the requested scope.

Existing unfinished scope cannot be silently replaced. Registering the next task
in a completed session preserves the old state as a private archive first.

## Native Codex adapter

Current Codex lifecycle catalog (14 events; names/semantics are host-specific):

| Event | Trigger / additional input | This package's response |
| --- | --- | --- |
| `SessionStart` | Startup, resume, clear, compact or fork; `source` | Restore registered progress context |
| `UserPromptSubmit` | New user prompt; `prompt`, `turn_id` | No handler; agent interprets scope changes and explicit pause/resume |
| `PreModelRequest` | Each model request attempt; model and turn | No handler; diagnostic only, cannot block or change context |
| `PostModelRequest` | Each attempt ends; status/error/usage | No handler; not evidence of business-task completion |
| `PreToolUse` | Before a supported tool call; tool name/input | No handler; preserve the host's existing controls |
| `PermissionRequest` | Host requests tool permission; tool/input | No handler; do not silently grant permissions |
| `PostToolUse` | Tool output becomes available, including nonzero command exit; response and tool-use ID | No generic collector; register explicit sanitized receipts |
| `PreCompact` | Before context compaction; trigger and turn | No handler; state is already durable |
| `PostCompact` | After compaction; trigger and turn | No handler; supported compact SessionStart restores context |
| `SubagentStart` | Subagent begins; agent identity/type | No handler; no automatic delegation |
| `SubagentStop` | Subagent prepares to stop; identity, stop flag and latest message | No handler; owner tracks its requested subtask |
| `Stop` | Main agent prepares to end its turn; `stop_hook_active`, `turn_id`, latest assistant message | Reinspect task and request bounded continuation when actionable |
| `Interrupt` | User interrupts the active main turn; turn | Save pause; never reject interruption or restart it |
| `SessionEnd` | Main session actually closes/ends; reason | No handler; not the same as each turn ending, not crash recovery |

Common native input includes `hook_event_name`, `session_id` and `cwd`. Fields
specific to a tool/model event are not present on every event. Do not rely on
transcript text/format or infer a command receipt from the assistant's last text.
The `Stop` adapter gets its evidence from registered files, not tool-response
fields that do not exist on `Stop`.

Generate configuration from the **installed** script, so it references a durable
path and the actual Python executable:

```bash
python3 <skill>/scripts/task_progress.py hooks-config
```

Merge the three event entries into the user's existing `~/.codex/hooks.json`, or
the selected project hook config. Preserve other hooks. No permission hooks or
policy changes are needed. Review/trust the hook through Codex's native `/hooks`
or desktop hook review. A saved config, enabled CLI feature or passing script
test alone does not prove that the current chat loaded/trusted it.

| Event | Adapter behavior |
| --- | --- |
| `SessionStart` | Read this session's task, inspect current progress and supply concise recovery context |
| `Stop` | Return `decision: block` plus a concrete next action when unfinished authorized work is actionable |
| `Interrupt` | Persist `control: paused`; do not prevent interruption or restart the turn |

No registered task for the exact session means no output decision and no state
directory creation. Hook input is bounded JSON on stdin; output is JSON on stdout.
The script records its last native check in `lastCheck`, which can serve as a
receipt that a registered task actually reached the adapter.

Before claiming the host integration active, confirm a real native `Stop` input
reaches this script, its continuation is honored, and `Interrupt` pauses it. Keep
that acceptance distinct from fixture-driven protocol tests. The current package
does not automatically collect every `PostToolUse` payload or install adapters for
DSH, Claude Code or Grok. Their tool results remain usable as explicit receipts.

## Host boundary and failure behavior

Codex's [official hooks documentation](https://learn.chatgpt.com/docs/hooks) defines
the protocol and trust requirements. Local command hooks require a compatible
local orchestrator. Cloud orchestration does not load local command-hook config
merely because tools can access local files. A cloud-host adapter needs a supported
server-side lifecycle mechanism; this script cannot create one.

`Stop` prevents premature normal completion while a host is running. It does not
resurrect a crashed/exited process, poll missing external devices in the background
or bypass approvals. `SessionStart` recovers context only when the host starts or
resumes a session. A malformed state, read error, contention or hook runtime error
is reported visibly and never translated into completed work. Hook execution
failures/timeouts can prevent enforcement, so preserve the task and investigate
the adapter rather than claiming guaranteed unattended completion.
