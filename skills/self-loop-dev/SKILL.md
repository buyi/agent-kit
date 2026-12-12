---
name: self-loop-dev
description: Closed-loop autonomous software engineering workflow (自循环开发 / loop 开发) distilled from real PR and CI debugging. Use when the user asks to run a self-loop dev cycle, autonomous end-to-end feature/bugfix delivery, multi-round adversarial self-review, or CI self-healing loop (investigation -> scoped design -> implementation + contract tests -> multi-round adversarial attack -> honest verification -> commit/PR -> CI triage & repair until clean).
---
# Self-Loop Development (`self-loop-dev`)

Run a disciplined, closed-loop engineering workflow that catches behavioral bugs, static import/boot regressions, and exotic test-harness breakages *before* merge, and self-heals diff-induced CI failures without drifting out of scope.

## Operating Modes

Choose the mode from the user's explicit instruction:

- **Checkpoint mode (default)**: Execute Phases 0–5 autonomously; pause before repo-external/public writes (`git commit`, `git push`, `gh pr create`) or whenever a real product/architecture fork appears. Always obey repository rules (such as `AGENTS.md` commit/push gates).
- **Autonomous loop mode**: When the user explicitly requests end-to-end self-loop execution (e.g., "直接 loop 自循环跑完 / 修到 CI 全绿") — optionally combined with `/goal` — run Phases 0–7 continuously until exit criteria or a circuit breaker is reached.

## Closed-Loop State Machine

```text
Phase 0: Contracts, Pitfall Memory & Baseline
   │  (PreInvocation hook / scan ~/project/agent-memory/pitfalls/INDEX.md)
Phase 1: Evidence & Blast-Radius Audit
   │
Phase 2: Scoped Design Gate (design-hardening-gate 4 Tables for cross-layer work)
   │  • Single Source of Truth in biz/domain; thin dumb host glue; MECE states
Phase 3: Implementation & Layered Tests (Unit + Live Interactive Seam Tests)
   │
Phase 4: Multi-Round Adversarial Self-Review Loop ◄──┐
   │  (Pass A: Behavior/Security/Hot-Path)           │ Fix & Re-Attack
   │  (Pass B: Import Closure/Mocks/Source-Eval)     │ (max 3 rounds)
   │  (Pass C: Legacy Premise/Spec/Fresh Reviewer)   │
   ├── [Critical/High/Actionable Medium > 0] ────────┘
   ▼
Phase 4.5: Visual & Live-Device Empirical Loop ◄─────┐
   │  • Run project fast loop (e.g. ./bin/giddy loop)│ Fix Visual/Gesture/
   │  • Inspect headless PNGs / USB device screenshot│ Flicker & Re-Verify
   ├── [Visual, Gesture, or Logcat Defect > 0] ──────┘ (max 3 rounds)
   ▼
Phase 5: Honest Layered Verification + Post-Fix Structural Hardening
   │  • Lift every defect caught in Phases 4/4.5 into:
   │    L1 (type/component ceiling) -> L2 (static check gate + live seam test)
   ▼
Phase 6: Commit, Push & PR Delivery (if authorized / autonomous)
   │
Phase 7: CI Self-Healing Loop ◄──────────────────────┐
   │  (Inspect -> Triage Diff-Induced vs Baseline)   │ Minimal Fix +
   ├── [Diff-Induced CI Failures > 0] ───────────────┘ Mini Phase 4 + Push
   ▼                                                   (max 3 rounds)
Phase 7.5: Knowledge Flywheel (Pitfall Card -> agent-memory + Red Flag -> design-hardening-gate)
   ▼
Done / Escalate cleanly on external blocker
```

---

## Phase 0: Repo Contracts & Clean Baseline

1. Read repository instructions (`AGENTS.md`, `CLAUDE.md`, or equivalent) and load every triggered domain contract (architecture/layering, naming, code review, commit message, analytics, security) **before** choosing names or writing code.
2. Check git state (`git status`, current branch, base branch e.g. `origin/dev`). Preserve any pre-existing unrelated workspace changes.
3. Confirm whether local toolchain/test runner works or has environment constraints (e.g., private npm registry 401, missing native SDK) early so Phase 5 plans realistic verification.

## Phase 1: Evidence-First Audit & Blast-Radius Mapping

Before proposing a design, collect concrete evidence from the codebase:

1. **Enumerate ALL entry vectors**: list primary untrusted/external vectors AND secondary internal vectors (deep links, universal links, native intents, router layouts, JS bridges, push/banner/redirect resolvers).
2. **Audit build & runtime profiles**: check env flags, build-strip/dead-code configs, platform branches (iOS/Android/Web), and release vs dev behavior.
3. **Map existing tests & shared mocks** around every file you expect to touch. Note any unusual test styles early (source-reading contract tests, AST/eval harnesses, partial module mocks).

## Phase 2: Scoped Design & Permanent Regression Contract

1. **Invoke `design-hardening-gate` before coding (cross-layer / state / UI-navigation work)**: complete the Seven Laws & 4 Tables (Seams & Reordering, Single Source of Truth / Dumb Host Glue, Five-Exit + Hang Matrix, Anti-False-Green DoD). Never keep shadow navigation/lifecycle state or transition-guessing branches in `:app` / top-level Host glue.
2. **Single source of truth + narrow public API**: centralize policy/rules and MECE state machines in a dedicated, layer-compliant module/slice with minimal exported surface; wire thin dumb adapters at each entry boundary.
3. **Protect global hot paths**: if touching root layouts, global middleware, or native entry hooks, design a tight fast-path guard so normal traffic incurs zero extra work or side effects.
4. **Pair with a permanent regression contract test**: encode the core invariant (e.g., every registered route/adapter/policy entry stays covered; presentation mode bound to route type) as an automated architecture/contract test so future additions cannot silently regress.
5. **Surface real forks early**: only pause to ask the user if there is genuine product ambiguity, cross-team tradeoff, or broad blast-radius risk.

## Phase 3: Implementation & Layered Tests

1. Implement cleanly inside the agreed scope; keep diff focused and preserve unrelated comments/docstrings.
2. Add targeted unit tests covering:
   - normal / allowed paths,
   - blocked / error / adversarial edge inputs,
   - adapter / boundary integration,
   - permanent architecture/contract invariants.
3. **Anti-false-green test rules (mandatory)**:
   - **Zero-mock seam integration**: whenever modifying an emitter ↔ subscriber/callback boundary (e.g., state machine ↔ UI view, listener registry ↔ presenter), add at least one real-assembly test wiring the real upstream + real downstream + async callbacks (e.g., deferred visual/frame callback) and assert the full intermediate state trajectory, not only the final state.
   - **No idealized fixtures**: never let test helper defaults (e.g., `loadTime = 0`) or zero-skew timestamps (`responseEnd === loadTime`) silently bypass validation branches; include realistic delay/skew, missing/absent events, and out-of-order/replay sequences.

## Phase 4: Multi-Round Adversarial Self-Review Loop (Mandatory)

Switch roles into a hostile reviewer actively trying to break your own diff in production, cold start, or CI. Classify every finding as `Critical`, `High`, `Medium`, or `Low`.

### Pass A — Behavioral, Security & Hot-Path Attack

Check every modified entry and handler for:

1. **Pre-guard side-effect leaks**: Does any state mutation, analytics/tab tracking, fullscreen exit, modal dismiss, or navigation occur *before* the block/validation check?
2. **Input obfuscation & boundary bypasses**: Test mixed case, percent-encoding, repeated slashes, query strings/hashes, trailing slashes, and prefix vs segment-boundary matching (e.g., `debug` falsely matching `debug-crash` or `debug-tools`).
3. **Global trunk blast radius**: On root `_layout`, router interceptors, or shared hooks, verify unaffected routes skip new logic cleanly (fast-path gating).
4. **UI frame-0 / dead-end leaks**: Ensure guarded screens neither flash protected content on frame 0 nor trap users on a blank screen when redirected.
5. **Threat-model & scope discipline**: Explicitly distinguish untrusted external inputs vs trusted/server-controlled secondary paths; avoid unrequested scope creep while documenting why out-of-scope vectors remain safe (e.g., covered by downstream layers).

### Pass B — Static Graph, Boot Side-Effects & Exotic Test Harness Attack

Perform these static & repo-wide scans on the full diff:

1. **Transitive static import closure & module top-level side effects**:
   - Inspect every new top-level `import` added to early-boot or widely-imported files (`+native-intent`, `_layout`, router adapters, shared policy).
   - Trace transitive imports for module-level side effects (singleton subscribers, native module access, storage/analytics init).
   - For rare/cold branches (e.g., blocked-event telemetry or error reporters), prefer lazy `require(...)` inside the rare function rather than a top-level static `import` so boot closure and lightweight tests stay clean.
2. **Repo-wide partial `jest.mock(...)` scan**:
   - Search tests for `jest.mock` targeting any module or barrel you added exports to or newly imported; verify partial mocks will not return `undefined` for new helpers.
3. **AST / `vm.compileFunction` / `new Function` / regex source-eval test scan**:
   - For every modified file (especially `_layout`, navigation, auth, config, and entry files), search the entire repo's tests for references to its filename or contained log/symbol strings (`rg -n "<filename-or-key-symbol>" src/ __tests__/`).
   - Inspect matches that use `fs.readFileSync`, TypeScript AST parsing, `vm.compileFunction`, `new Function`, or regex assertions.
   - **Critical trap**: Tests that extract a `useEffect`/function body and evaluate it inside `with (state)` / `Proxy` sandboxes will crash with `TypeError` on *any* new free identifier introduced into that block unless the test harness provides it or the logic is isolated cleanly.
4. **Compiler, linter & shared-mock hygiene**:
   - Audit edits to shared mocks (`__tests__/mocks/*`) for unintended side effects on unrelated suites.
   - Check strict TypeScript (`typedRoutes`, exact union types), ESLint rules, architecture boundary configs, and `git diff --check`.

### Pass C — Legacy Premise Inversion, External Spec Audit & Independent Review

Break author confirmation bias before exiting Phase 4:

1. **Reverse-scan broken legacy assumptions**: whenever the change introduces a new timing or state invariant (e.g., revealing content before `loadFinish`), grep ALL untouched downstream callbacks and state writers for code/comments still relying on the old invariant.
2. **Audit external OS/browser/engine premises**: never encode guessed platform behavior (e.g., AOSP `GrantPermissionsActivity` dismiss payloads, Blink `loadTime` vs `responseEnd` thread skew, Canvas FCP emission) into both implementation and unit tests. Verify against primary sources/specs/device logs; flag untested OEM/OS variants explicitly as `Unverified`.
3. **Independent context-free review (recommended for high-risk PRs)**: for state machines, permissions, cross-layer telemetry, or hot-path changes, do NOT rely solely on the same long author thread to sign off — either run a fresh zero-context adversarial review (`/interrogate` or an isolated reviewer subagent given only the diff, downstream files, and specs) **or** request an independent human peer review focused on broken legacy assumptions, idealized test fixtures, and unverified platform behavior.

### Inner-Loop Convergence & Exit Gate

- Fix all `Critical`, `High`, and actionable `Medium` findings, then **re-run Pass A + Pass B + Pass C** on the updated diff.
- **Exit when**: `Critical == 0 && High == 0 && actionable Medium == 0`.
- **Residual `Low` rule**: For every accepted `Low` boundary (defense-in-depth assumptions, deliberate non-goals, parser quirks), add a concise 1–2 line inline code comment right at the relevant line so future maintainers see the boundary immediately.
- **Inner circuit breaker**: Max **3 rounds**. If new `Critical`/`High` issues still appear on Round 3, stop and rethink the architecture before proceeding.

## Phase 4.5: Visual & Live-Device Empirical Loop (UI / Mobile Mandatory)

Whenever the change touches UI layout, animations, navigation overlays, gestures, or native runtime wiring, do **NOT** stop at unit tests:

1. **Run the repository's fast empirical loop** (for dual-native mobile repos such as Giddy, prefer `./bin/giddy loop` which executes unified static gates + unit/seam/headless PNG render tests + incremental Debug build + streamed USB install + live screenshot when a device is attached).
2. **Visually inspect rendered pixels directly**: open generated headless PNGs and/or live device screenshots via `read_file` to catch blank/transparent backgrounds, overlapping text, clipped insets, or wrong icons before showing the user.
3. **Verify dynamic interactive round-trips, not only static frames**: check `Push → Pop` root-page retention (zero unmount/reload flicker) and continuous gesture handoffs (dragging a modal down to dismiss never snaps `offset` back to `0` on release).
4. **Inner loop (max 3 rounds)**: fix every visual, gesture, or `logcat`/console defect and re-run until clean.

## Phase 5: Honest Layered Verification & Post-Fix Structural Hardening

1. Run every executable local gate: unified project check CLI (e.g. `./bin/giddy check --json` covering architecture, concurrency, sandbox, host anti-glue, and codegen zero-drift), touched-file lint/typecheck, unit/seam tests, Release 0B audit (when touching release/native boundaries), and `git diff --check`.
2. **Negative process invariants & anti-happy-path runtime checks**: when running device or E2E verification, do NOT check only terminal positive metrics (`no crash`, success rate). Encode automated **negative process invariants** for events that must NEVER occur (e.g., unexpected visual rollback `CONTENT→LOADING == 0`, duplicate feed reload on Back, release offset snap-back to `0`, fallback-timeout release rate) and exercise **negative user paths from clean state**.
3. **Post-Fix Structural Hardening (Mandatory whenever ANY rework or device-caught bug occurred)**:
   Do not stop after patching the symptom — lift the lesson in strict priority order:
   - **L1 (Type / Reusable Component Ceiling)**: narrow the type/interface or extract a shared infra primitive (e.g., MECE `HomeNavStage` + `PresentationMode`, reusable `VerticalDismissContainer`) so the broken pattern cannot even compile or be hand-rolled again.
   - **L2-A (Static Mechanical Gate)**: add a deterministic rule to the repo's unified `check` script (so every future agent & CI run blocks the pattern in <1s).
   - **L2-B (Live Interactive Seam Test)**: add a non-mock round-trip regression test proving the bug stays dead.
4. When an environment constraint blocks full test execution (e.g., private registry auth 401, no mobile simulator, missing AOSP/OEM hardware):
   - Do **NOT** bypass credentials, mock away real auth walls, or claim unrun checks passed.
   - Run valid pure-runtime checks where helpful (e.g., headless Skia/Robolectric render, JSON/config validation, static import closure scripts).
   - Report **Verified** vs **Unverified** items explicitly and factually.

## Phase 6: Commit, Push & PR Delivery

Only execute when authorized by the user (or in explicit autonomous loop mode):

1. Review `git status` and `git diff --staged` for stray files, debug logs, or secrets.
2. Write commit message strictly following the repository's commit contract, citing only actually executed verifications.
3. Push branch and open PR targeting the requested base branch via `gh pr create`.
4. Bookmark the PR with a `.url.json` artifact (`UserFacing: true`).

## Phase 7: CI Self-Healing Loop (Outer Loop)

After pushing or opening a PR (when GitHub CLI `gh` is connected):

1. **Inspect workflow runs reliably**:
   - Prefer `gh run list --branch <branch> --limit 10` and `gh run view <run-id> --log-failed` (note: `gh pr checks` can fail on scoped tokens with GraphQL `statusCheckRollup` permission errors).
   - If runs are still in progress, avoid tight busy-polling loops; report or resume cleanly when results are ready.
2. **Strictly triage EVERY failure before touching code**:
   - **Diff-Induced** (caused by our files, new identifiers in AST-eval tests, changed mocks, type/lint/architecture rules): **MUST FIX**.
   - **Pre-Existing Baseline** (missing files already absent on `origin/<base>` verified via `git ls-tree origin/<base>`, or unrelated suites failing identically on sibling PR runs / untouched dependency paths pulled in by `--findRelatedTests`): **DO NOT silently modify unrelated baseline tests**. Document them with concrete evidence (run ID, error snippet, base-branch proof).
3. **Minimal Repair Cycle**:
   - Apply the smallest scoped fix for diff-induced failures (prefer updating the exact test harness or isolating the symbol rather than weakening assertions).
   - Run a targeted Phase 4 mini-pass (Pass A/B) on the fix diff.
   - Commit, push, and re-check CI runs.
4. **Outer Circuit Breakers**:
   - **Success exit**: `diff-induced CI failures == 0` (and clearly report any pre-existing baseline failures separately).
   - **Max repair rounds**: **3** autonomous push-and-recheck cycles.
   - **Immediate stop & escalate**: credential/token walls, CI infrastructure outages, flaky non-deterministic runners with no diff link, or fixes requiring a product/architecture decision.

## Phase 7.5: Knowledge & Skill Flywheel (Post-Bug Lesson Encoding)

Whenever a real bug escapes unit tests, adversarial review, or device verification, close the cross-session learning loop **in structure first**:
1. **L1 / L2 in repo** (already done in Phase 5): type ceiling + static gate rule + live seam regression test.
2. **L3 Pitfall Memory (`~/project/agent-memory/pitfalls/`)**: when the lesson is reusable across tasks or repos (and user authorizes or asks to persist), add a structured pitfall card + update `INDEX.md` & `TAGS.md` so future sessions' `PreInvocation` hook surfaces it automatically on turn 1.
3. **L3 Skill Back-Propagation (`buyi/agent-kit/skills/`)**: if a recurring design blind spot was exposed (e.g. host glue drift or gesture handoff), tighten `design-hardening-gate` or the relevant domain Skill so every future session starts sharper than the last.

## Non-Negotiable Guardrails

- Never bypass access controls, credentials, sandbox limits, or repository lint/architecture gates.
- Never silently edit unrelated baseline tests to force a green checkmark.
- Never fabricate test results or hide unverified runtime behavior.
- Never stage, commit, push, or open PRs without authorization unless the user explicitly requested autonomous end-to-end delivery.
