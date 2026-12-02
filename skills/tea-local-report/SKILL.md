---
name: "tea-local-report"
description: "Use when working on Loopit/TEA local analytics reports from tea-open.loopit.me, including user retention, DAU, online duration, publish rate, birthday/age distribution, weekly overview HTMLs, and daily scheduled snapshots."
---

# TEA Local Report

Use this skill for Loopit TEA Open API reporting work in the local report workspace.

## Workspace

- Report workspace: `/Users/buyi/yongyue/data-analyse/tea`
- Open API host: `https://tea-open.loopit.me`
- Project ID: `3`
- Token source: `TEA_OPEN_TOKEN` environment variable only.

Never write the token into files, prompts, logs, reports, or final answers. If the token is missing, ask the user to configure it locally instead of pasting it into chat.

## Main Daily Snapshot

For the routine daily job, run from `/Users/buyi/yongyue/data-analyse/tea`:

```bash
node scripts/run-daily-snapshot.mjs
```

Default behavior:

- Uses Asia/Shanghai yesterday as the report date.
- Pulls D1/D7/D30 retention from `reports/user-retention.json`.
- Pulls rolling 4-week retention from `reports/user-retention-4w.json`.
- Pulls core metrics from `scripts/run-core-metrics.mjs`.
- Rebuilds `out/weekly-retention-overview.html` and `out/weekly-core-overview.html`.
- Writes birthday age summary to `out/birthday-age-summary-YYYYMMDD.json`.

Useful overrides:

```bash
node scripts/run-daily-snapshot.mjs --date 2026-06-11
node scripts/run-daily-snapshot.mjs --retention-start 2026-04-01 --core-start 2026-02-01
```

## Metric Semantics

Weekly tables use ISO natural weeks, Monday-Sunday. Weekly cell values are simple arithmetic averages of daily values, not cohort-weighted averages.

Retention:

- New users: `#vp@reg_days_utc8 = 0`.
- Existing users: `#vp@reg_days_utc8 > 0`.
- 次留: D1.
- 七留: D7.
- 月留 in overview: rolling 4-week retention (`new_w4`, `existing_w4`), not exact D30.
- D30 raw pulls may still exist for comparison.

Core metrics:

- DAU: `ta@active_reg_user_event.TRIG_USER_NUM`.
- Online minutes: `ta_app_end.#duration.SUM / 60 / ta@active_reg_user_event.TRIG_USER_NUM`.
- New/existing online minutes use the same registration-day filters as retention.
- Creator publish rate: `s_publish_project.TRIG_USER_NUM / s_task_complete.TRIG_USER_NUM`.
- Project publish rate: `s_publish_project.#vp@project_pid.DISTINCT / s_task_complete.#vp@project_pid.DISTINCT`.

Birthday/age:

- Source field: user property `birthday`.
- Do not print or persist raw birthdays.
- `scripts/inspect-birthday.mjs` only writes aggregate, year-masked examples and age bucket rules.
- TEA `birthday` groupBy can hit the 10000 group limit; treat it as field-quality and filter-rule evidence unless a derived backend/user property such as `age_bucket` is available.
- Direct TEA range filters on `birthday` may fail with property type errors; prefer local derivation or a data-side derived `age_bucket`.

## Common Commands

Run retention only:

```bash
node scripts/run-report.mjs reports/user-retention.json --start 2026-04-01 --weekly --all --no-table
node scripts/run-report.mjs reports/user-retention-4w.json --start 2026-04-01 --weekly --all --no-table
```

Run core metrics only:

```bash
node scripts/run-core-metrics.mjs --start 2026-02-01 --no-table
node scripts/build-core-overview.mjs
```

Run birthday age summary only:

```bash
node scripts/inspect-birthday.mjs 2026-06-11
```

## Outputs To Report

Prefer linking the most relevant artifacts:

- `/Users/buyi/yongyue/data-analyse/tea/out/weekly-retention-overview.html`
- `/Users/buyi/yongyue/data-analyse/tea/out/weekly-core-overview.html`
- `/Users/buyi/yongyue/data-analyse/tea/out/core-metrics-YYYYMMDD-YYYYMMDD.json`
- `/Users/buyi/yongyue/data-analyse/tea/out/birthday-age-summary-YYYYMMDD.json`

When summarizing results, include the exact report date/range, row counts or available-day counts, and any caveats such as immature retention windows or TEA group limits.
