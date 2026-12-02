# Case and trace protocol v2

One scenario owns one `cases/<scenario>/case.json` and optional `procedure.md`. Reuse an existing case when its actions, reset boundary, and expected outcomes match; otherwise create a new scenario. Cases specify intent and evidence requirements, not a particular automation provider. Tool names and their method count are outside the protocol.

## Case: actions and expected results

```json
{
  "schema": "loopit-device-case/2",
  "id": "multiplayer-playing-now-first",
  "target": {"platform": "android", "app": "com.seedleap.loopitapp.test", "content": "game-id"},
  "conditions": ["off", "on"],
  "reset": "force-stop app; select JS variant; navigate Home > Multiplayer",
  "actions": [{"id": "open-first-game", "intent": "Tap the first Playing Now game"}],
  "checks": [
    {"id": "visualReady", "afterAction": "open-first-game", "sources": ["log"], "expect": {"op": "number", "unit": "ms"}},
    {"id": "target-visible", "afterAction": "open-first-game", "sources": ["ui", "screenshot"], "expect": {"op": "review"}}
  ]
}
```

`actions` contains stable, unique IDs for the scenario's relevant operations. Put exact navigation and reset steps in `procedure.md`; use the same IDs there. Each check must name one declared `afterAction`. `conditions` names the baseline and candidate for A/B; a single-condition case is valid for one-run evaluation. `number` accepts a finite numeric observation. `eq`, `lte`, and `gte` additionally require `expect.value`. `review` requires an observation `outcome` of `pass`, `fail`, or `unknown` and is explicitly reviewer judged. A numeric check may declare `expect.derivedField`; then its observation must include `derivedArtifactPath` pointing to a JSON extraction result. The verifier compares that field to the observation and the extraction's `sourceSha256` to a cited log artifact.

## Trace: one attempt, one fixed evidence set

```json
{
  "schema": "loopit-device-trace/2",
  "caseId": "multiplayer-playing-now-first",
  "platform": "android",
  "app": "com.seedleap.loopitapp.test",
  "provider": "dsh-mobile-ui",
  "sessionId": "run-123",
  "deviceId": "android-serial",
  "buildId": "apk-and-js-build-id",
  "condition": "on",
  "startedAt": "2026-11-03T10:00:00Z",
  "finishedAt": "2026-11-03T10:00:12Z",
  "toolDurationMs": 4300,
  "events": [
    {"kind": "action", "id": "open-first-game", "receiptRef": "ui-act-1", "outcome": "dispatched", "sessionId": "run-123", "at": "2026-11-03T10:00:04Z"},
    {"kind": "evidence", "source": "log", "ref": "log-window-1", "actionId": "open-first-game", "sessionId": "run-123", "at": "2026-11-03T10:00:10Z"},
    {"kind": "evidence", "source": "ui", "ref": "tree-1", "actionId": "open-first-game", "sessionId": "run-123", "at": "2026-11-03T10:00:10Z"},
    {"kind": "evidence", "source": "screenshot", "ref": "shot-1", "actionId": "open-first-game", "sessionId": "run-123", "at": "2026-11-03T10:00:10Z"},
    {"kind": "observation", "check": "visualReady", "value": 523, "refs": ["log-window-1"], "sessionId": "run-123", "at": "2026-11-03T10:00:11Z"},
    {"kind": "observation", "check": "target-visible", "outcome": "pass", "refs": ["tree-1", "shot-1"], "sessionId": "run-123", "at": "2026-11-03T10:00:11Z"}
  ]
}
```

Open native log and API capture windows before the action. Query and close them after it. An evidence event's `at` is the source event or screen capture time within the device run, no earlier than the action. If the query returns later, add `collectedAt` for the actual query receipt time and set top-level `reviewedAt` no earlier than that. For a bounded log or network result, use the time of the cited matching event, not the window start. Normalize source times to UTC before comparing them; an unknown device/server clock offset leaves ordering inconclusive. Record one action event per declared action used by a check. `receiptRef` points to the chosen device controller's action receipt; if the provider has no stable ID, save its sanitized response and add `receiptArtifactPath`, which the verifier hashes. `outcome` is `dispatched`, `succeeded`, `rejected`, or `uncertain`; only the first two can support a passing check. An action receipt proves dispatch, while the subsequent evidence proves the result.

Sources are `ui`, `screenshot`, `log` (native/device), `network` (captured API traffic), `analytics` (for example, a bounded TD event query), `timing`, and `build`. An evidence `ref` is a provider artifact or bounded query reference. Its `actionId` must match the check's action. Optional `artifactPath` must exist and is SHA-256 pinned in the report. A source without a persistent artifact is a declared external receipt. Never put raw log lines, tokens, or credentials in the trace. If a provider cannot return a durable or queryable receipt, explain that limitation; do not fabricate one.

Every event uses the harness `sessionId`, even when evidence came from a separate read-only provider. Keep that provider's own ID in the `ref` or artifact metadata. Action and source event times must lie inside `startedAt` to `finishedAt`. Evidence `collectedAt` and reviewer observations may be later if `reviewedAt` is set. Cited evidence must be collected no later than the observation and be attributed to the same action. A delayed TD/Logan query must prove that its source event occurred in this run; query time alone cannot do that. The verifier checks declared links and time bounds, not the truth of provider output or the pixels in a screenshot. Optional `toolDurationMs` is the measured sum of provider call durations; omit it when unknown.

`evaluate` returns `pass`, `fail`, or `insufficient`. Missing action receipts, missing sources, stale or foreign evidence, and absent artifacts produce `insufficient`. `compare` requires the same case, target, device, and build across passing reports, plus both declared conditions. It reports samples, medians, and absolute/percentage difference for each numeric check. A single pair is an observation, not a stable speedup estimate.

For mobile runtime, `scripts/compile_trace.py` reads a completed runtime manifest and event ledger. It checks the recorded session and explicit device identity, plus the recorded build ID when present. `ui_act.action_id` must match a declared case action; executed actions need `dispatched_at`, while rejected actions need `requested_at`. The compiler derives action receipts and subsequent UI/screenshot artifacts. Explicit external source receipts and observations remain separate JSON arrays. It never infers a business result from a successful tool call. See [runtime integration](runtime-integration.md).
