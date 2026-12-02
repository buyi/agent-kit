# Runtime tool protocol, v1

`python3 /Users/buyi/yongyue/skill/agent-workflow/agent_workflow.py COMMAND --host codex|claude --session-id NATIVE_SESSION --cwd WORKSPACE ...`

State is session/workspace isolated under `artifacts/agent-workflow/`; private logs can contain business data and must not be committed. `--run-dir` defaults to cwd at registration; artifact paths are relative to that directory, command cwd is the workspace root. Use host tooling for external source acquisition. Never store credentials in manifests.

Root manifest for `init --manifest manifest.json`:

```json
{
  "id": "requested-change",
  "goal": "Implement the requested feature and verify all acceptance requirements",
  "constraints": ["Preserve existing behavior outside this feature"],
  "inputs": [{"path": "evidence/requirements.md", "source": "original document URL and revision"}],
  "requirements": [{"id": "behavior", "text": "The requested behavior passes the existing test", "checks": [{"id": "tests", "kind": "command", "argv": ["npm", "test", "--", "feature.test.ts"], "inputs": ["src/feature.ts", "feature.test.ts"]}]}],
  "limits": {"continuations": 12, "noProgress": 3}
}
```

`add --spec step.json`:

```json
{"id":"implement","title":"Implement the behavior","instruction":"Inspect the source, implement, then run the required test","needs":[],"covers":["behavior"],"contextRefs":["evidence/requirements.md"],"checks":[{"id":"tests","kind":"command","argv":["npm","test","--","feature.test.ts"],"inputs":["src/feature.ts","feature.test.ts"]}]}
```

- `check`: computed progress, missing/unplanned original requirements and next ready step.
- `context --step ID`: original goal, constraints, source refs, current spec, upstream proofs and latest command attempts.
- `run --step ID --check CHECK --timeout 300 -- npm test -- feature.test.ts`: durable command intent/result. Returned stdout/stderr paths contain diagnostic details. Timeout/interrupt leaves uncertainty; do not infer rollback.
- `accept --step ID [--review review.json]`: capture current non-command evidence. Artifact checks require nonempty files created after step creation. JSON checks use `assertions:[{"pointer":"/status","equals":"pass"}]`. Review receipts use `{"verdict":"pass","rationale":"What was actually checked","refs":["evidence/observations.md"]}`. Review is an accountable agent judgement, not deterministic semantic verification.
- `revise --step ID --spec patch.json --reason "observed fact"`: amend instruction/dependencies/checks/coverage; old proofs become stale. No root requirement deletion.
- `split --step ID --spec children.json --reason TEXT`: add child step array; parent retains original checks and depends on children.
- `block --step ID --reason TEXT --evidence observed.json`: only for a real external dependency. `unblock --step ID` after resolution. Independent steps remain runnable.
- `reconcile --step ID --check CHECK --evidence observation.json`: reconcile an exact uncertain attempt. Observation: `{"attemptId":"exact receipt ID","exit_code":0,"basis":"how actual effects were observed","refs":["observed-result.json"]}`. Observed resolution is labelled separately; never fabricate a zero exit code.
- `pause` / `resume`: user control; SessionStart never automatically resumes a paused workflow.
- Mutations accept `--expected-revision N` for stale-write protection. The runtime locks and atomically replaces state. If locked, reread after the active operation; never delete the lock or overwrite state.

Changed source/test/evidence invalidates acceptance. Pinned original source changes require explicit source reconciliation and a new approved source contract; this v1 does not silently revise the original input. Completed workflows can be archived automatically when initializing the next one in the same session. No automatic deletion.

Native adapters: `hooks-config --host HOST` emits configuration with the current interpreter and script path. Codex uses SessionStart, Stop, Interrupt; Claude uses SessionStart, Stop, SessionEnd and interrupt-marked PostToolUseFailure. Claude has no universal user-interrupt Hook: explicitly pause before intentional suspension; don't promise notification for a killed process. A Stop block asks the host for another turn. It does not run an independent scheduler. Review native Hook trust through the host's normal UI. No trust bypass.
