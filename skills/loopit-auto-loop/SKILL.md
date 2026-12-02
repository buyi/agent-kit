---
name: loopit-auto-loop
description: >-
  Use in Loopit RN whenever the user asks to start an "auto loop" or run
  loopit-auto-loop — either starting a feature/fix from zero locally (Mode A)
  or resuming an existing cloud/remote branch (Mode B). Guides the user with a
  kickoff template when inputs are missing, confirms spec ambiguities and the
  device acceptance script once, then autonomously executes worktree hydration,
  implementation, full-directory gates, adversarial self-review, iOS/Android
  real-device verification, and clean PR delivery.
---

# Loopit Auto-Loop (Dual-Entry Autonomous Delivery)

Run this dual-entry pipeline in an isolated worktree under
`../loopit-worktrees/<slug>` without modifying the main `leap_loopit_rn`
checkout.

## Kickoff Intake Guidance (When User Input Is Minimal)

If the user invokes `loopit-auto-loop` (or says "开个 auto loop") **without**
providing either a concrete goal (Mode A) or a branch name (Mode B), do **not**
guess or create a worktree yet. Immediately present this concise guided
template in Chinese and invite them to reply with the filled items (or just the
key bullets):

```text
请选一种模式并补齐关键信息（没写的按默认值走），我会先出/核对 OpenSpec 歧义，你确认后全自动做到提 PR：

【模式 A：本地从 0 开始（基于 origin/dev）】
- 目标：<一句话说清要做什么 / 修什么问题>
- 参考材料：<飞书文档 / Figma / 报错日志 / 相关路径；无则留空>
- 验收重点：<核心交互 / 埋点 / Sentry 或日志检查点；无则由我拟定>
- 验证范围：<默认 iOS + Android 真机；可改单端或仅单测>

【模式 B：接手已有/云端分支续跑】
- 分支名与 SHA：<branch-name>（最新提交 <sha>，可省略 SHA 由我拉最新）
- 额外要求：<例如特殊验证边界 / 是否需要提 PR 到 dev；默认跑完门禁+双端真机+提 PR>
```

If the user has **already** provided a clear goal or branch, skip the blank
template and go straight to Phase 0.

## Phase 0: Auto-Detect Entry Mode & Spec Ambiguity Gate

Detect automatically whether a remote/existing branch + OpenSpec already exist:

- **Mode B — Resume Existing / Cloud Branch ("有就继续")**:
  1. `git fetch origin <branch>` and verify `git rev-parse origin/<branch>`
     matches the handoff SHA (if supplied).
  2. Create worktree `../loopit-worktrees/<slug>` tracking `origin/<branch>`.
  3. Read existing OpenSpec docs (`proposal.md`, `design.md`, `specs/`,
     `tasks.md`) and verify every referenced test path with `test -f`.
- **Mode A — Start From Zero Locally ("没有就从零开始")**:
  1. `git fetch origin dev` and create a new branch + worktree
     `../loopit-worktrees/<slug>` from `origin/dev`.
  2. Check `AGENTS.md` specialty routing table and read every triggered owner
     contract (naming, analytics, image, IM, native-feed, motion, etc.) before
     designing.
  3. Inspect affected code and generate OpenSpec docs (`proposal.md`,
     `design.md`, `specs/`, `tasks.md`), explicitly including a **Real-Device
     Acceptance Script** (entry route/DeepLink, exact states/actions to execute,
     expected Native log / DataReport / Sentry evidence, and unit-test-only
     boundaries).

### Single Human Confirmation Gate & Re-escalation Redlines

- **Before Phase 1–6**: Check strictly for unresolved spec ambiguities,
  conflicting requirements, missing acceptance criteria, or missing
  authorization.
  - **If ambiguities exist**: Ask all questions + confirm the real-device
    acceptance script in **one concise batch**, then wait for answers.
  - **If clear (or once confirmed)**: Run Phases 1 through 6 **autonomously
    without pausing between phases**.
- **Mid-loop Re-escalation Redlines (stop and ask ONLY if hit)**:
  - Requirements or user-visible scope must change.
  - External API, wire contract, or persisted schema must change incompatibly.
  - A new third-party dependency, native permission, signing/keystore change,
    prod config/GrowthBook rule, or backend change is required.
  - A genuine external blocker occurs (missing device, OS/MIUI security dialog
    needing physical tap, CAPTCHA).
  - Never silently invent requirements or weaken assertions to force green tests.

## Phase 1: Fast Worktree Hydration & Environment Isolation

1. Pick a Metro port free on both IPv4 and IPv6 (never assume `8081` or `8086`
   are free): `lsof -nP -iTCP:<port> -sTCP:LISTEN`.
2. Release any stale `agent-device` session before iOS automation.
3. Compare lockfiles and patches against the main repo:
   `git diff --stat HEAD origin/<base-or-branch> -- package-lock.json ios/Podfile.lock patches/`.
   - If unchanged: APFS CoW-clone `node_modules`
     (`cp -c -R <main>/node_modules <worktree>/node_modules`) and copy
     gitignored `.env.local`, `.env.test`, `ios/.xcode.env.local`.
   - Otherwise: run `npm ci --prefer-offline --ignore-scripts && npm run apply:patches`.
4. Only run `pod install` when an iOS native build is needed. Always pass the
   matching environment (`APP_ENV=test LANG=en_US.UTF-8 pod install`) and never
   cancel it mid-flight (interruption leaves missing `*.modulemap` headers).

## Phase 2: Implementation (Mode A) & Progress Anchoring

- Use OpenSpec `tasks.md` as the external source of truth so long sessions do
  not drift; check off completed tasks as you go.
- In Mode A, implement code and unit/integration tests per `design.md` and
  `spec.md` (Mode B skips greenfield coding and proceeds directly to Phase 3).
- Whenever source templates change, regenerate derived artifacts immediately
  (e.g., `node scripts/generate-bridge-injection-ios.js`).

## Phase 3: Independent Gates & Autonomous Fix Loop

1. Run each gate **independently** (do not chain unrelated gates with `&&`) and
   capture every exit code:
   - `npx eslint` on all touched and newly added/fixed files (0 errors, 0 warnings).
   - `npx jest --runInBand --watchman=false` across **full affected directories**
     (never only a handpicked test list) to catch sibling contract regressions.
   - Relevant repo contracts (`npm run bridge:verify`, `npm run lint:track-attrs`,
     `npm run lint:architecture`, `npm run lint:analytics-architecture`, etc.).
2. Classify failures strictly:
   - **Branch regression / touched-scope failure**: fix immediately, regenerate
     any derived artifacts, and re-run affected suites until 100% green.
   - **Pre-existing repo baseline debt** (e.g., expired unrelated legacy bridges
     or unrelated AppState inventory entries): record explicitly as "0 branch
     violations", do not modify unrelated files, and do not loop on them.

## Phase 4: Independent Adversarial Self-Review

1. Spawn a fresh read-only subagent to review the full worktree `git diff`
   against `spec.md`, `design.md`, and `docs/skills/code_review_guide.md`.
2. Verify every reported P0/P1/P2 finding directly against code/tests. Fix
   confirmed issues, regenerate derived artifacts if needed, and re-run Phase 3
   gates before device testing or PR delivery.

## Phase 5: Smart Platform Build & Closed-Loop Real-Device Verification

1. Start worktree Metro as a daemon on the verified free port:
   - iOS: `APP_ENV=test npx expo start --host lan --port <port>`
   - Android: `APP_ENV=test npx expo start --host localhost --port <port>`
2. **iOS**: Rebuild Debug when `ios/` or native pods changed (`APP_ENV=test
   RCT_METRO_PORT=<port> npx expo run:ios --scheme leaprn --configuration Debug
   --no-bundler --no-install --device <udid>`). If `expo run:ios` fails
   post-build on busy `8081`, install the built `.app` directly via
   `xcrun devicectl device install app`. Verify updated assets exist inside the
   built `.app`, and wait for Metro `Bundled` before triggering `Reload JS`.
3. **Android**: If diff has zero `.kt`/`.java`/Android native asset changes and
   `com.seedleap.loopitapp.test` (`DEBUGGABLE`) is installed, attach directly via
   `adb -s <serial> reverse tcp:8081 tcp:<port>` and relaunch (skips Gradle
   build and MIUI dialogs). Rebuild APK only when Android native code changed.
4. Execute the Spec's Real-Device Acceptance Script (prefer DeepLinks such as
   `leaprn://debug` and `leaprn://bridge-test` over fragile multi-step clicks)
   and cross-verify independent evidence layers:
   - **Native logs**: `idevicesyslog` / `adb logcat`.
   - **In-app DataReport**: verify TD event name, channel (`TR✵ / TD✅`), count.
   - **Sentry API**: filter transactions by `device:<model>` (avoid
     `platform:ios/android` in Discover since `platform` is reserved as
     `javascript`; confirm `tags.platform` on full event JSON) and error logs via
     `dataset=logs`. Allow 10–15s indexing delay.
5. Record exact event IDs/timestamps and explicitly list any scenarios covered
   only by unit tests (never claim unverified runtime coverage).

## Phase 6: Hygiene, Evidence & Delivery

1. Clean up all temporary resources:
   - Close `agent-device` session (`agent-device close --session <name>`).
   - Kill temporary Metro and `idevicesyslog` daemons.
   - Clear `adb reverse --remove-all` and device `/sdcard/ui*.xml` temp dumps.
2. Audit `git status --short` and `git diff --stat`:
   - Revert accidental lockfile noise (e.g., `ios/Podfile.lock` from `pod install`).
   - Run `git diff --check`.
3. Update OpenSpec `tasks.md` with exact verified evidence and remaining boundaries.
4. When authorized to deliver: commit per `docs/skills/commit_message_contract.md`
   (never `--no-verify`, never `--amend`), push branch, and create/update PR via
   `gh pr create -R seedleap/leap_loopit_rn --base dev --head <branch>`.
