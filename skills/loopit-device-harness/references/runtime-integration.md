# Mobile runtime integration

Use this path when mobile-ui-runtime owns the UI. The case stays independent of the controller. Run these commands from the `loopit-device-harness` skill directory; use an explicit Android serial or iOS UDID for the same physical device throughout.

## Android-only configuration preflight

Use the existing isolated **0.21.1** candidate for Android, rather than an unqualified global `agent-device` command. This host's reviewed executable is:

```text
/Users/buyi/yongyue/mobile-ui-runtime/tools/agent-device/node_modules/agent-device/bin/agent-device.mjs
```

Verify it with `--version`, then configure an Android-only DSH runtime profile/process with:

```text
agentDevicePath: /Users/buyi/yongyue/mobile-ui-runtime/tools/agent-device/node_modules/agent-device/bin/agent-device.mjs
stateDir: PRIVATE_ATTEMPT_DIR/agent-device-state
```

The core provider equivalents are `agent_device_path` and `state_dir`. UI, App Ops, and Evidence use the same selected executable and private state directory. Other hosts resolve the reviewed candidate under their runtime checkout, not an arbitrary downloaded binary. Preserve existing iOS settings and the global CLI; a missing candidate or failed capability preflight is `blocked`, not permission to fall back silently. Close all sessions owned by the prior Android controller before switching; begin a new reservation and attempt, never reuse its refs.

Record the actual CLI version/provider, explicit serial, installed package/build and running JS/Update identity. For packaged-app acceptance, inspect actual debuggable/developer-support state; a Release-named variant or an APK containing JS does not prove that JS is running. In the Android 13/MIUI investigation, isolated 0.21.1 alone still had missing-app-window captures under the Metro/LogBox dev runtime. A non-debuggable test build plus the isolated candidate passed local snapshot/navigation diagnostics without new capture retries. This is a qualified local baseline, not a universal SDK fix or completion of the five login V4 paths. Keep missing sources `insufficient`; do not disable quality/revision/health gates, alter system animations, or retry uncertain mutations to force a pass.

## Attempt lifecycle

1. Reserve the device before `device_open`:

   ```text
   python3 scripts/device_lease.py bind --platform ios --device-id UDID --run-id CASE_ATTEMPT_ID
   ```

   Keep the returned token private. Pass it as `device_open.reservation_token`, with the same `udid` or `serial`. Mobile runtime's device coordinator refuses UI and app operations by other runtime sessions while this reservation exists. Direct ARTEMIS, iphone-use, ADB, independent capture tools, and human actions do not participate in that check; do not drive the device through another controller during the attempt.

2. For each declared case action, set `ui_act.action_id` to its stable case ID. The runtime ledger records the provider dispatch time for executed actions, the request time for preflight rejections, and the completion time. It never records fill text. Capture a later `ui_snapshot(screenshot=true)` when the check needs both UI and pixels. Start native log and API windows before the action. A successful `ui_act` receipt proves execution; it is not a business verdict.

3. Close the UI session and use `device_close.run_manifest_path` as the compiler input. That field is present only when the ledger finalized successfully. Collect bounded external source receipts. For a physical iPhone, the read-only syslog collector is:

   ```text
   python3 scripts/ios_log_window.py start --udid UDID --out-dir PRIVATE_RUN_DIR/ios-log --app-path BUILT_APP.app
   python3 scripts/ios_log_window.py collect PRIVATE_RUN_DIR/ios-log/window.json
   ```

   Use a unique private output directory and the same fixed absolute script path across cases. On this host that entry point is `/Users/buyi/.codex/skills/loopit-device-harness/scripts/ios_log_window.py`; `start` and `collect` share the same narrowly scoped executable approval. No per-case generated scripts or shell output redirection are needed. Host USB access may require the platform's approved host execution even when `idevice_id` and CoreDevice see the phone. This collector never changes that policy itself. Reuse existing user authorization for device permission dialogs; a new case/session ID does not revoke it.

   Wait for `start.status=ready` before the business action. The default readiness deadline is five seconds (`--readiness-timeout`, maximum 30). It probes the unfiltered system stream and persists its timestamps/bytes/paths separately from the filtered app capture. A live waiting process or connection banner is not ready. `device_access_unavailable` means inspect connection/host permissions; it does not establish whether the device is unplugged or the sandbox denied access. Other blocked codes distinguish no native output, early exit and startup failure. The CLI prints a path-only diagnostic and exits 2; preserve the failed attempt and use a fresh output directory for a corrected retry.

   `--app-path` reads the built app's `Info.plist` and uses its `CFBundleExecutable`, including spaces. Do not infer it from an Xcode project name (for example, `leaprn` versus `Loopit (Test)`). Supplying a conflicting `--process` fails before starting capture. Without `--app-path`, an independently verified explicit `--process` or an unfiltered capture remains supported.

   `collect` returns a path and SHA-256, not a parsed event. Empty target output or a device-access warning is `status=insufficient`, never evidence that no business events happened. A successful system preflight does not prove target-app logs exist. Inspect or extract the exact relevant app log line and its device timestamp; if its clock cannot be normalized to the run clock, do not claim ordered evidence. The output file can contain private data and must stay in private artifacts. Logan and TD are distinct sources.

4. Supply two optional JSON arrays to the compiler. `sources.json` contains one record per matching external source event, for example:

   ```json
   [{"source":"log","ref":"ios-native-event-1","actionId":"open","at":"2026-11-03T10:00:05Z","collectedAt":"2026-11-03T10:00:08Z","artifactPath":"/private/run/ios-log/syslog.txt"}]
   ```

   `observations.json` contains case check results and cited refs, for example:

   ```json
   [{"check":"visible","outcome":"pass","refs":["snapshot:r3","screenshot:r3"],"at":"2026-11-03T10:00:12Z"}]
   ```

   Numeric values should come from a case-specific extractor. When the case declares `derivedField`, include `derivedArtifactPath` and the verifier will match that extraction to the cited log file hash. For a delayed query, use the source event time in `at` and the query receipt time in `collectedAt`.

5. Compile and evaluate:

   ```text
   python3 scripts/compile_trace.py CASE.json RUNTIME_MANIFEST.json --condition CONDITION --device-id DEVICE --build-id BUILD --sources sources.json --observations observations.json --out trace.json
   python3 scripts/verify.py evaluate CASE.json trace.json --out report.json
   python3 scripts/device_lease.py unbind --platform ios --device-id UDID --token TOKEN
   ```

   The compiler rejects unknown or duplicate action IDs and missing timing receipts. A rejected action is retained with its request time and yields `insufficient` for checks that depend on it. The verifier returns `insufficient` for missing or stale required evidence. If the host crashes, inspect the reservation and the controller state. Only after confirming no active task or operation, call `device_lease.py recover --confirmed-idle` with the original token. Recovery never happens automatically.


## Inspect saved receipts without losing foreground controls

Use `scripts/snapshot_receipt.py` for a bounded view of a runtime snapshot, saved MCP result, or agent-device JSON receipt. It does not drive a device or replace runtime revision/foreground gates. Keep the original runtime ledger as the action authority.

```sh
python3 scripts/snapshot_receipt.py PRIVATE_RECEIPT.json --limit 40
python3 scripts/snapshot_receipt.py PRIVATE_RECEIPT.json --query "Close create entry"
python3 scripts/snapshot_receipt.py PRIVATE_RECEIPT.json --offset 40 --limit 40
```

For a tool result not already persisted, supply its JSON on stdin with `--save PRIVATE_NEW_RECEIPT.json`. The parent directory must exist. The helper writes the complete input with mode 0600 and refuses overwrites, then emits a summary with its path and hash. Raw receipts can contain private input or account information; keep them outside shared reports and version control. The summary masks password-marked node names/values, but is not a general PII sanitizer.

The summary distinguishes provider `truncated` from display pagination, includes exact omitted counts, original node order, refs, revision/generation, actions and ancestor context for searches. Never use an arbitrary last-N slice or string-length cutoff as a complete snapshot. If the node budget is exhausted, page or search the saved receipt. A query returning no matches does not establish visual absence.

Bounds intersecting the screen, node order, and a shared app ID do not prove which surface is in front: resident Create/Templates panels can coexist with underlying Home/Drafts nodes. Inspect the screenshot when surfaces disagree and select the observed foreground control. Do not promote an inaccessible leaf to a broad ancestor merely to produce a click. Read back the dispatched target and observe the result. Device ID missing from a snapshot must be checked against its owning runtime ledger, not filled from the requested device. Keep the explicit serial, isolated state directory and reservation on the controller; this read-only helper grants no device ownership.
