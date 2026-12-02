---
name: loopit-rn-architecture
description: Loopit RN architecture and scaffolding skill for /Users/buyi/yongyue/leap_loopit_rn. Use when the user asks where RN pages, components, feature code, data APIs, stores, slices, or segments should live; asks to scaffold a new page/feature/slice; asks to audit or enforce layer dependencies; mentions Feature-Sliced Design/FSD in the Loopit RN app; or asks to expose architecture violations before refactoring.
---

# Loopit RN Architecture

Use this skill as the operational entry point for Loopit RN layer/slice/segment work. It adapts Feature-Sliced Design ideas to the current `leap_loopit_rn` repo without forcing a big-bang migration.

## Default Repo

Use `/Users/buyi/yongyue/leap_loopit_rn` unless the user provides another repo root.

## Task Routing

- For "where should this code go", read `references/architecture.md` and `references/slices.md`, then answer with exact directories.
- For "create/scaffold a page or slice", run `scripts/scaffold_slice.py --repo <repo> --slice <slice> --route <route> --screen <ScreenName>` first without `--write`; show the generated file plan. Add `--write` only when the user explicitly wants files created.
- For "audit/check constraints/how many violations", run `scripts/audit_architecture.py --repo <repo> --sample 20`. Use `--format json` when the result will feed another script.
- For "who wrote this dependency", rerun the audit with `--blame --sample <n>` or run it on the relevant path with `--only <path>`.

## Operating Rules

1. Expose current violations before proposing refactors.
2. Do not mass-move legacy code unless the user asks for migration work.
3. New and touched RN code should follow the target shape in `references/architecture.md`.
4. Treat `app/**` as route shell, `src/features/<slice>/**` as business orchestration, `src/data/<slice>/**` as remote/resource access, `src/store/**` as state SSOT, and `src/components/common/**` as business-free shared UI.
5. Keep domain types pure. If a type/model imports API services, report it as an architecture violation.

## Commands

Audit:

```bash
python3 /Users/buyi/yongyue/skill/shared-skills/loopit-rn-architecture/scripts/audit_architecture.py \
  --repo /Users/buyi/yongyue/leap_loopit_rn \
  --sample 20
```

Audit one area and include blame:

```bash
python3 /Users/buyi/yongyue/skill/shared-skills/loopit-rn-architecture/scripts/audit_architecture.py \
  --repo /Users/buyi/yongyue/leap_loopit_rn \
  --only src/types \
  --sample 20 \
  --blame
```

Preview a scaffold:

```bash
python3 /Users/buyi/yongyue/skill/shared-skills/loopit-rn-architecture/scripts/scaffold_slice.py \
  --repo /Users/buyi/yongyue/leap_loopit_rn \
  --slice create \
  --route 'app/(tabs)/create.tsx' \
  --screen CreateScreen
```

Write scaffold files:

```bash
python3 /Users/buyi/yongyue/skill/shared-skills/loopit-rn-architecture/scripts/scaffold_slice.py \
  --repo /Users/buyi/yongyue/leap_loopit_rn \
  --slice create \
  --route 'app/(tabs)/create.tsx' \
  --screen CreateScreen \
  --write
```
