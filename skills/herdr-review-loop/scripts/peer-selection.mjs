import fs from 'node:fs';
import path from 'node:path';
import { createHcTransport, isLocalAddress } from './hc-transport.mjs';

const kinds = new Map([
  ['codex', 'codex'],
  ['agy', 'agy'],
  ['antigravity', 'agy'],
  ['claude', 'claude'],
  ['claude-code', 'claude'],
  ['grok', 'grok'],
]);

export function normalizePath(value) {
  if (typeof value !== 'string' || !path.isAbsolute(value)) return '';
  try {
    return fs.realpathSync.native(value);
  } catch {
    return path.resolve(value);
  }
}

export function joinTopology({ workspaces = [], tabs = [], agents = [] }) {
  const wsById = new Map();
  for (const w of workspaces) {
    if (w?.workspace_id) wsById.set(w.workspace_id, w);
  }
  const tabById = new Map();
  for (const t of tabs) {
    if (t?.tab_id) tabById.set(t.tab_id, t);
  }
  return agents.map((a) => {
    const ws = wsById.get(a.workspace_id) || null;
    const tab = tabById.get(a.tab_id) || null;
    return {
      paneId: a.pane_id || '',
      terminalId: a.terminal_id,
      tabId: a.tab_id || '',
      workspaceId: a.workspace_id || '',
      workspaceLabel: ws?.label || '',
      tabLabel: tab?.label || '',
      tabNumber: tab?.number ?? null,
      agent: a.agent || '',
      agentName: a.agent_name || a.name || '',
      status: a.agent_status || 'unknown',
      focused: Boolean(a.focused),
      cwd: a.cwd || a.foreground_cwd || '',
      foregroundCwd: a.foreground_cwd || a.cwd || '',
      terminalTitle: a.terminal_title_stripped || a.terminal_title || '',
    };
  });
}

export function oppositeAgentKind(kind) {
  const k = String(kind || '')
    .trim()
    .toLowerCase();
  if (k === 'agy') return 'codex';
  if (k === 'codex') return 'agy';
  return '';
}

function summarizeCandidate(c) {
  return {
    paneId: c.paneId,
    terminalId: c.terminalId,
    workspaceId: c.workspaceId,
    workspaceLabel: c.workspaceLabel,
    tabId: c.tabId,
    tabLabel: c.tabLabel,
    agent: c.agent,
    agentName: c.agentName || null,
    status: c.status,
    cwd: c.foregroundCwd || c.cwd,
  };
}

export function selectPeerFromTopology(
  enrichedAgents,
  { env = process.env, pane = null, agentName = null, tab = null, workspace = null, peerKind = 'auto' } = {},
) {
  const selfPaneId = String(env.HERDR_PANE_ID || '').trim();
  const scope = String(env.HERDR_WORKSPACE_ID || '').trim();
  const selves = enrichedAgents.filter((a) => a.paneId === selfPaneId);
  if (!selfPaneId || selves.length !== 1 || (scope && scope !== selves[0].workspaceId)) {
    return { ok: false, reason: 'INVALID_HERDR_CALLER', error: 'Expected one live caller in the current workspace.' };
  }
  const [self] = selves;
  const folder = normalizePath(self.foregroundCwd || self.cwd);
  const sameWorkspace = enrichedAgents.filter(
    (a) =>
      a.paneId &&
      a.paneId !== selfPaneId &&
      a.workspaceId === self.workspaceId &&
      folder &&
      normalizePath(a.foregroundCwd || a.cwd) === folder,
  );
  const failure = (reason, error, candidates = sameWorkspace) => ({
    ok: false,
    reason,
    error,
    self: summarizeCandidate(self),
    candidates: candidates.map(summarizeCandidate),
  });
  if (pane === selfPaneId) return failure('TARGET_IS_SELF_PANE', 'Refusing to target the current pane.');
  let pool = sameWorkspace;
  if (workspace) pool = pool.filter((a) => a.workspaceId === workspace || a.workspaceLabel === workspace);
  if (pane) {
    pool = pool.filter((a) => a.paneId === pane);
    if (!pool.length) return failure('PEER_PANE_NOT_FOUND', 'Pane not found in the current workspace and directory.');
  }
  if (agentName) {
    pool = pool.filter((a) => a.agentName === agentName);
    if (!pool.length) return failure('PEER_AGENT_NAME_NOT_FOUND', 'Agent name not found in the current workspace.');
  }
  if (tab) pool = pool.filter((a) => a.tabLabel === tab || a.tabId === tab);
  const kind = String(peerKind).trim().toLowerCase();
  const wanted = kind === 'auto' ? oppositeAgentKind(self.agent) : kind;
  if (!wanted) return failure('PEER_KIND_REQUIRED', 'Specify --peer-kind codex or --peer-kind agy.');
  if (wanted !== 'any') pool = pool.filter((a) => a.agent.toLowerCase() === wanted);
  if (!pool.length) return failure('NO_MATCHING_PEER', 'No matching peer agent in this workspace.');
  if (pool.length !== 1) return failure('AMBIGUOUS_PEER', 'Choose a unique --pane or --tab.', pool);
  const [peer] = pool;
  return { ok: true, self: summarizeCandidate(self), peer: summarizeCandidate(peer) };
}

function problem(reason, error, candidates = []) {
  return { ok: false, status: 'BLOCKED', reason, error, candidates };
}

function record(t) {
  if (
    t.state !== 'live' ||
    !Number.isSafeInteger(t.created_ms) ||
    t.created_ms < 0 ||
    !Number.isSafeInteger(t.pid) ||
    t.pid <= 0 ||
    !Number.isSafeInteger(t.turn) ||
    t.turn < 0
  )
    return null;
  const cwd = normalizePath(t.foreground?.cwd ?? t.cwd);
  if (!cwd) return null;
  const space = t.labels?.['herdr.space'] ?? '';
  const tab = t.labels?.['herdr.tab'] ?? '';
  const name = t.name ?? '';
  if (![space, tab, name].every((s) => typeof s === 'string')) return null;
  return {
    paneId: t.address,
    agent: t.reported === false ? '' : (kinds.get(String(t.status?.app ?? '').toLowerCase()) ?? ''),
    status: t.status?.state ?? 'unknown',
    agentName: name,
    cwd,
    spaceId: space,
    workspaceId: space || cwd,
    workspaceLabel: path.basename(cwd),
    tabId: tab,
    tabLabel: tab,
    createdMs: t.created_ms,
    pid: t.pid,
    foregroundPid: t.foreground?.pid,
    turn: t.turn,
  };
}

function sameIdentity(a, b) {
  return (
    a &&
    b &&
    ['paneId', 'createdMs', 'pid', 'foregroundPid', 'agent', 'agentName', 'spaceId', 'tabId', 'cwd'].every(
      (k) => a[k] === b[k],
    )
  );
}

export function createCoreBackend(runner, env, cwd) {
  const hc = createHcTransport(runner);
  const caller = env.HC_TERMINAL_ID;
  const here = normalizePath(cwd);

  function lookup(id) {
    const response = hc.get(id);
    if (!response.ok) return response;
    const entry = record(response.terminal);
    return entry
      ? { ok: true, entry }
      : problem('CORE_TERMINAL_UNAVAILABLE', 'The Core terminal is not live or lacks identity metadata.');
  }

  function resolve(opts = {}) {
    if (!isLocalAddress(caller)) return problem('INVALID_CORE_CALLER', 'Run inside a local Herdr Core terminal.');
    if (opts.pane === caller) return problem('TARGET_IS_SELF_PANE', 'Refusing to target the caller.');
    if (opts.pane && !isLocalAddress(opts.pane))
      return problem('INVALID_CORE_TARGET', 'Use a local address such as t2.');
    const current = lookup(caller);
    if (!current.ok) return current;
    const self = current.entry;
    if (self.cwd !== here)
      return problem('CORE_CWD_MISMATCH', 'Run in the same project directory as the calling terminal.');
    const listed = hc.list();
    if (!listed.ok) return listed;
    const local = listed.terminals.filter((t) => isLocalAddress(t?.address) && t.state === 'live');
    const ids = new Set(local.map((t) => t.address));
    if (ids.size !== local.length || !ids.has(caller)) {
      return problem(
        'CORE_TOPOLOGY_CHANGED',
        'The caller is missing or terminal addresses are ambiguous. Check hc ls.',
      );
    }

    const candidates = [];
    for (const item of local) {
      if (item.address === caller || (opts.pane && item.address !== opts.pane)) continue;
      if (!opts.pane && !item.status) continue;
      const live = lookup(item.address);
      if (!live.ok) return live;
      const peer = live.entry;
      if (peer.cwd !== self.cwd || peer.spaceId !== self.spaceId) continue;
      if (!peer.agent) {
        if (opts.pane)
          return problem(
            'CORE_AGENT_UNREPORTED',
            'This terminal has no supported OSC 7501 agent. Check hc get ' + item.address + '.',
          );
        continue;
      }
      candidates.push(peer);
    }

    const kind = String(opts.peerKind ?? 'auto').toLowerCase();
    const wanted = kind === 'auto' ? oppositeAgentKind(self.agent) : kind;
    if (!wanted)
      return problem(
        'PEER_KIND_REQUIRED',
        'Cannot infer the peer from this terminal. Specify --peer-kind codex or --peer-kind agy.',
        candidates,
      );
    const matches = candidates.filter(
      (peer) =>
        (!opts.workspace || [peer.workspaceId, peer.workspaceLabel].includes(opts.workspace)) &&
        (!opts.agentName || peer.agentName === opts.agentName) &&
        (!opts.tab || peer.tabId === opts.tab) &&
        (wanted === 'any' || peer.agent === wanted),
    );
    if (matches.length === 0) {
      return problem(
        'NO_MATCHING_PEER',
        'No reporting peer matches in this directory and Core space. Check hc ls, hc get and --peer-kind.',
        candidates,
      );
    }
    if (matches.length !== 1)
      return problem('AMBIGUOUS_PEER', 'Choose one local terminal with --pane t2 or --agent-name.', matches);
    const [peer] = matches;
    return { ok: true, self, peer };
  }

  function inspect(peer, self) {
    if (self) {
      const callerNow = lookup(caller);
      if (!callerNow.ok) return callerNow;
      if (!sameIdentity(self, callerNow.entry))
        return problem('CORE_CALLER_CHANGED', 'The calling terminal changed during this operation.');
    }
    const now = lookup(peer.paneId);
    if (!now.ok) return now;
    if (!sameIdentity(peer, now.entry) || (self && peer.turn !== now.entry.turn)) {
      return problem(
        'CORE_PEER_CHANGED',
        'Peer identity, workspace or turn changed. Inspect hc get ' + peer.paneId + ' before continuing.',
      );
    }
    return { ok: true, status: now.entry.status, turn: now.entry.turn };
  }

  function readAnswer(peer, lines) {
    const check = inspect(peer);
    return check.ok ? hc.read(peer.paneId, lines) : check;
  }

  return {
    ...hc,
    name: 'core',
    resolve,
    inspect,
    readAnswer,
    canSend: (status) => status === 'idle',
    inspectCommand: (id) => 'hc get ' + id + ' && hc read --lines 80 ' + id,
    waitCommand: (id) => 'hc wait ' + id,
  };
}
