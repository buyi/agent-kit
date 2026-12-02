---
name: slocal-db-triage
description: Use when diagnosing Slock Local SQLite state in /Users/buyi/.slock-local/slock-local.db, especially stale agents, missing replies, daemon disconnects, stuck deliveries, empty/idle turns, task/thread delivery issues, Web UI status mismatches, or questions about agent_message_deliveries, agent_delivery_events, agent_activity_events, local_daemons, agent_delivery_state, and Slock delivery watchdog behavior.
---

# Slock Local DB Triage

Read-only diagnosis of the local Slock runtime. Goal: explain what is happening **from evidence**, not mutate the DB or restart processes unless the user asks.

Default DB: `/Users/buyi/.slock-local/slock-local.db` · Server: `http://127.0.0.1:3001` · Web UI: `http://127.0.0.1:5173`

## Fast Path

1. Confirm the runtime is up:

```bash
corepack pnpm --dir /Users/buyi/yongyue/SLocal slock:status   # project-native status
curl -sS http://127.0.0.1:3001/api/server
lsof -nP -iTCP:3001 -iTCP:5173
ps -ef | rg "slock-local|\.slock-local|@slock-local|packages/(daemon|server|web-ui)|vite.*5173|tsx.*src/index" | rg -v "rg|Code Helper"
```

2. Run the bundled read-only triage script:

```bash
/Users/buyi/.claude/skills/slocal-db-triage/scripts/slock_db_triage.sh
/Users/buyi/.claude/skills/slocal-db-triage/scripts/slock_db_triage.sh --channel mobile
/Users/buyi/.claude/skills/slocal-db-triage/scripts/slock_db_triage.sh --db /Users/buyi/.slock-local/slock-local.db --channel general
```

3. If the script points to a specific seq/agent, trace the full event history (read-only):

```bash
sqlite3 -readonly -header -column /Users/buyi/.slock-local/slock-local.db \
  "SELECT agent_id, seq, event_type, activity, substr(detail,1,160) AS detail,
          status_before, status_after, launch_id, created_at
   FROM agent_delivery_events
   WHERE agent_id='<agent-id>' AND seq=<seq>
   ORDER BY created_at;"
```

## What To Check

- `local_daemons.last_seen_at` and `/api/server` `daemon.connected`: control-plane alive? (last_seen_at can lag minutes even when connected — cross-check fresh acks + `/api/server`.)
- `agent_message_deliveries`: per-delivery summary — `status`, `acked_at`, `launch_id`, `stale_at`, `last_detail`.
- `agent_delivery_events`: monotonic transition history for one delivery.
- `agent_activity_events`: latest runtime activity and whether tied to a `delivery_seq`.
- `agent_delivery_state`: `last_delivered_seq` vs `last_acked_seq` per channel/agent (gap = backlog).
- `messages` (cols: `sender_id`, `sender_type`, `content`, `seq`, `thread_id`): does the reply exist? who sent it, which channel/thread.
- `agent_sessions`: runtime launches and `session_id` (multiple stale `status='active'` rows can linger — take the most-recent `updated_at`).
- `members` (`status`, `desired_status`, `autostart_enabled`): is the agent supposed to be running? `desired_status='disabled'` ⇒ watchdog won't relaunch on death.
- `channel_members` + `channel_agent_roles`: should this agent have participated at all?

## Diagnostic Rules

- `daemon.connected=0` + stale `last_seen_at` + new deliveries with no `acked_at`/`launch_id` ⇒ daemon control-plane disconnect, **not** model quota or role logic.
- Rows `dispatched` but never `acked` ⇒ "Sent to daemon" is only a server-side dispatch record; the daemon never confirmed receipt.
- Many `Delivery stale pending ... no daemon probe response` ⇒ inspect the daemon socket/process first, then recovery scheduling. Don't assume the model hung.
- Delivery has `acked_at` + `launch_id` + recent activity but later goes stale ⇒ inspect `agent:activity_probe` and long-tool-activity handling.
- Many `queued behind active delivery <seq>` ⇒ find that active seq first; it may be a single-agent runtime queue, not a whole-channel failure.
- **Empty/idle turns:** delivery `completed` with `last_detail='Idle'` is the NORMAL terminal state — by itself it is not a fault. The fault signature is an agent that keeps **completing deliveries but stops sending messages** while peers stay chatty, and whose `thinking` event count is tiny vs peers (sub-second `working → thinking → Idle`). That session is wedged (bloated context / "Prompt is too long" / empty model output), not the whole service. See the script's "acks-but-silent" section.
- Messages exist in `messages` but not visible in UI ⇒ check the `/api/events` WebSocket path and front-end channel/thread filtering before blaming delivery.
- Reply shows in a task drawer but not the channel list ⇒ compare `messages.thread_id`, channel query filters, and virtual-list merge behavior.

## Reporting Shape

Keep it short and evidence-first:

- Current daemon/server state.
- Affected agents and delivery seqs.
- Whether the issue is control-plane, runtime, state-machine, routing, or UI display.
- Highest-confidence root cause.
- Suggested next action, clearly marked **read-only vs mutating**.

## Mutating Actions (only when the user asks)

Do not change code, restart agents, or edit the DB during triage. When the user approves a fix, the project ships a targeted recovery for stuck #mobile agents (`stop → reset-session → bind → start`, fresh CLI session):

```bash
cd /Users/buyi/yongyue/SLocal
node scripts/recover-mobile-agents.mjs --agent mobile-dev   # one agent
node scripts/recover-mobile-agents.mjs                      # all in #mobile
node scripts/recover-mobile-agents.mjs --reset-workspace    # also re-materialize ROLE/MEMORY/CHANNELS
```

Prefer recovering the single wedged agent over `slock:down && slock:up` — a full restart is rarely the right fix for a single empty-turn session.
