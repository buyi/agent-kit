<!-- ENGINEERING_INVARIANTS_START -->
## Engineering Invariants (Anti-Patch Constitution)

- **No Symptom Patches**: Before fixing a non-trivial bug or state/concurrency defect, state the root invariant (valid state domain, single source of truth, conflict-absorbing predicate) and make illegal states unconstructible by type/FSM—never mask ambiguity with `firstOrNull()`, loose `||` over explicit conflicts, or silent fallback defaults.
- **Full-Repo Derivation Rescan**: Whenever adding or changing a field, enum, pricing/data source, or lifecycle mode, rescan every consumer and legacy derivation (`rg`/CodeGraph across Reducer, Checkout, UI, Persistence) and converge onto one authoritative SSOT—zero shadow copies.
- **Multi-Hop Async `EpochFence` & 5 Exits**: Any async flow spanning multiple `suspend`/await hops before a side effect (storage write, network call, sheet/dialog launch) must enforce an atomic `EpochFence` before every side-effect hop and close all 5 exits (normal/override/cancel/timeout/destroy) + hang watchdog.
- **Verify Live External Baselines**: Before pinning or upgrading platform SDKs, store billing libraries, or external protocols, verify live official deprecation schedules and latest stable versions, and enforce a mechanical minimum-version check in build/release audits.
- **Ratchet Every Defect Class**: Every structural bug caught in review or production must leave behind either an L1 compile-time type constraint or an L2 mechanical guard/regression test so the same class fails closed automatically next time.
<!-- ENGINEERING_INVARIANTS_END -->
