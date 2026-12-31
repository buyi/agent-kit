import fs from 'node:fs';
import path from 'node:path';
import { createHash } from 'node:crypto';
import { createHcTransport, isLocalAddress } from './hc-transport.mjs';

export const roles = ['ui', 'qa', 'review', 'dev'];

export function guard(condition, code, message = code) {
  if (!condition) throw Object.assign(new Error(message), { code });
}

export function withBudget(io, ms) {
  const end = io.now() + ms;
  function remaining() {
    const left = Math.floor(end - io.now());
    guard(left > 0, 'TIMEOUT');
    return left;
  }
  const bounded = key => (args, options = {}) => {
    const timeoutMs = Math.min(remaining(), options.timeoutMs ?? 15000);
    const result = io[key](args, { ...options, timeoutMs });
    guard(!result.timedOut, 'TIMEOUT');
    remaining();
    return result;
  };
  return { ...io, remaining, hc: bounded('hc'), app: bounded('app'), git: bounded('git') };
}

function json(result, name) {
  guard(!result.error && result.status === 0, name, result.error || result.stderr || name);
  try {
    return JSON.parse(result.stdout);
  } catch {
    guard(false, name);
  }
}

export function validateConfig(cfg) {
  const text = value => typeof value === 'string' && value.trim() && !/[\x00-\x1f\x7f]/.test(value);
  guard([cfg?.repo, cfg?.branch, cfg?.core, cfg?.space, cfg?.tab].every(text) &&
    path.isAbsolute(cfg.repo) && fs.realpathSync(cfg.repo) === cfg.repo, 'INVALID_CONFIG');
  guard(roles.every(role => {
    const p = cfg.roles?.[role];
    return p && isLocalAddress(p.terminal) && text(p.pane) && text(p.title) &&
      Number.isSafeInteger(p.createdMs) && p.createdMs > 0;
  }), 'INVALID_ROLE_BINDING');
  for (const key of ['terminal', 'pane', 'title']) {
    guard(new Set(roles.map(role => cfg.roles[role][key])).size === roles.length, 'DUPLICATE_ROLE');
  }
}

function layout(io, cfg) {
  const server = json(io.hc(['server','status','--json']), 'HC_STATUS_FAILED');
  guard(server?.core?.id === cfg.core, 'CORE_CHANGED');
  const input = JSON.stringify({ jsonrpc:'2.0', id:1, method:'doc.get', params:{name:'herdr-app'} }) + '\n';
  const doc = json(io.hc(['connect'], { input }), 'LAYOUT_READ_FAILED');
  const items = doc?.result?.value?.spaces?.filter(s => s.id === cfg.space);
  guard(items?.length === 1 && fs.realpathSync(items[0].folder) === cfg.repo, 'SPACE_CHANGED');
  const tabs = items[0].tabs.filter(t => t.id === cfg.tab);
  guard(tabs.length === 1, 'TAB_CHANGED');
  function panes(n) {
    return n.type === 'block' ? [n] : n.children.flatMap(panes);
  }
  const blocks = panes(tabs[0].root);
  for (const role of roles) {
    const ref = cfg.roles[role];
    const found = blocks.filter(b => b.id === ref.pane || b.content?.terminal === ref.terminal);
    guard(found.length === 1 && found[0].id === ref.pane &&
      found[0].content?.terminal === ref.terminal && found[0].title === ref.title,
      'PANE_CHANGED', role + ': expected ' + ref.terminal + ' in ' + ref.title);
  }
}

function readOnlyReviewer(args) {
  if (!Array.isArray(args) || !args.includes('--no-daemon')) return false;
  const flags = new Map();
  const names = { '-s':'sandbox', '--sandbox':'sandbox', '-a':'approval', '--ask-for-approval':'approval',
    '-m':'model', '--model':'model', '-c':'effort', '--config':'effort' };
  for (let i=1; i<args.length; i++) {
    if (args[i] === '--no-daemon') continue;
    const key = names[args[i]];
    if (!key || flags.has(key) || typeof args[i+1] !== 'string' || args[i+1].startsWith('-')) return false;
    flags.set(key,args[++i]);
  }
  return flags.get('sandbox') === 'read-only' && flags.get('approval') === 'never' &&
    (!flags.has('effort') || /^model_reasoning_effort="[a-z]+"$/.test(flags.get('effort')));
}

export function inspectRole(io, cfg, role) {
  const ref = cfg.roles[role];
  const result = createHcTransport(io).get(ref.terminal);
  guard(result.ok, result.reason, result.error);
  const t = result.terminal;
  const fg = t.foreground;
  guard(t.created_ms === ref.createdMs && t.state === 'live' && t.reported === true &&
    t.labels?.['herdr.space'] === cfg.space && t.labels['herdr.tab'] === cfg.tab &&
    Number.isSafeInteger(t.pid) && t.pid > 0 && Number.isSafeInteger(fg?.pid) && fg.pid > 0 &&
    Number.isSafeInteger(t.turn) && t.turn >= 0 && fs.realpathSync(t.cwd) === cfg.repo &&
    fs.realpathSync(fg.cwd) === cfg.repo, 'TERMINAL_CHANGED', role + ' identity or folder changed');
  const kind = role === 'review' ? 'codex' : 'agy';
  const app = t.status?.app;
  guard((kind === 'codex' ? app === 'codex' : ['antigravity','agy'].includes(app)) &&
    fg.name === kind && path.basename(fg.argv?.[0] ?? '') === kind, 'WRONG_AGENT', role + ' requires ' + kind);
  if (role === 'review') guard(readOnlyReviewer(fg.argv), 'REVIEW_NOT_READ_ONLY',
    'Start Codex with --no-daemon -s read-only -a never and no permission overrides.');
  return { paneId:t.address, createdMs:t.created_ms, pid:t.pid, foregroundPid:fg.pid, turn:t.turn,
    state:t.status.state, permission:t.status.state === 'blocked' && t.status.kind === 'permission',
    unrestricted:fg.argv.includes('--dangerously-skip-permissions') };
}

export function inspectTeam(io,cfg,target) {
  layout(io,cfg);
  const order = target ? [...roles.filter(role => role !== target),target] : roles;
  return Object.fromEntries(order.map(role => [role,inspectRole(io,cfg,role)]));
}

export function verifyIdentity(role, expected, current, turn = expected.turn) {
  guard(['paneId','createdMs','pid','foregroundPid'].every(k => expected[k] === current[k]),
    'PROCESS_CHANGED', role + ' process changed');
  guard(current.turn === turn, 'TURN_CHANGED', role + ' expected turn ' + turn + ', got ' + current.turn);
}

export function requireSettled(role, peer) {
  guard(['idle','done'].includes(peer.state), 'PEER_NOT_READY',
    role + ' (' + peer.paneId + ') is ' + peer.state);
}

export function prepareTarget(io, cfg, role, expected) {
  const current = inspectRole(io,cfg,role);
  verifyIdentity(role,expected,current);
  requireSettled(role,current);
  if (current.state === 'idle') return;
  const visible = json(io.app(['status']), 'APP_NOT_AVAILABLE');
  guard(visible.space === cfg.space && visible.tab === cfg.tab && !visible.overlays?.length &&
    !visible.errors?.length, 'VIEW_REQUIRED', 'Open the pinned Herdr tab and view ' + current.paneId);
  const pane = cfg.roles[role].pane;
  const focus = json(io.app(['do','pane.focus',JSON.stringify({pane})]), 'FOCUS_FAILED');
  guard(focus.ok !== false, 'FOCUS_FAILED');
  const after = json(io.app(['status']), 'APP_NOT_AVAILABLE');
  guard(after.space === cfg.space && after.tab === cfg.tab && after.focused_pane === pane &&
    !after.overlays?.length && !after.errors?.length, 'FOCUS_FAILED');
  const until = io.now()+6000;
  do {
    io.sleep(Math.min(200,io.remaining()));
    const next = inspectRole(io,cfg,role);
    verifyIdentity(role,expected,next);
    requireSettled(role,next);
    if (next.state === 'idle') return;
  } while (io.now() < until);
  guard(false,'VIEW_REQUIRED','Wait for ' + current.paneId + ' to report idle in Herdr, then resume.');
}

function untrackedHash(io, file, info) {
  const hash = createHash('sha256');
  if (info.isSymbolicLink()) return hash.update(fs.readlinkSync(file,{encoding:'buffer'})).digest();
  const fd = fs.openSync(file,fs.constants.O_RDONLY | fs.constants.O_NOFOLLOW | fs.constants.O_NONBLOCK);
  try {
    const st = fs.fstatSync(fd);
    guard(st.isFile() && st.ino === info.ino && st.dev === info.dev, 'FILE_CHANGED', file);
    const chunk = Buffer.allocUnsafe(Math.min(st.size + 1,1024*1024));
    let size = 0;
    for (;;) {
      io.remaining();
      const bytes = fs.readSync(fd,chunk);
      if (!bytes) break;
      size += bytes;
      guard(size <= st.size, 'FILE_CHANGED', file);
      hash.update(chunk.subarray(0,bytes));
    }
    const after = fs.fstatSync(fd);
    guard(size === st.size && st.mtimeMs === after.mtimeMs && st.ctimeMs === after.ctimeMs,
      'FILE_CHANGED', file);
    return hash.digest();
  } finally {
    fs.closeSync(fd);
  }
}

export function snapshot(io, repo) {
  function git(...args) {
    const res = io.git(['--no-optional-locks', ...args],{cwd:repo});
    guard(!res.error && res.status===0, 'GIT_READ_FAILED', res.error || res.stderr || args[0]);
    return res.stdout;
  }
  guard(git('rev-parse','--show-toplevel').trim() === repo, 'REPO_CHANGED');
  const gitDir = git('rev-parse','--absolute-git-dir').trim();
  const branch = git('symbolic-ref','--short','HEAD').trim();
  const head = git('rev-parse','--verify','HEAD').trim();
  for (const marker of ['MERGE_HEAD','REVERT_HEAD','CHERRY_PICK_HEAD','rebase-merge','rebase-apply','sequencer']) {
    guard(!fs.existsSync(path.join(gitDir,marker)), 'GIT_IN_PROGRESS', marker);
  }
  const diff = ['diff','--binary','--no-ext-diff','--no-textconv','--no-color'];
  const staged = git(...diff,'--cached','HEAD','--');
  const delta = git(...diff,'HEAD','--');
  const hash = createHash('sha256').update(head).update('\0').update(delta);
  const untracked = git('ls-files','--others','--exclude-standard','-z').split('\0').filter(Boolean);
  for (const name of untracked) {
    io.remaining();
    guard(!name.includes('\ufffd') && path.resolve(repo,name).startsWith(repo+path.sep), 'INVALID_GIT_PATH');
    const file = path.join(repo,name);
    const meta = fs.lstatSync(file);
    guard(meta.isFile() || meta.isSymbolicLink(),'UNSUPPORTED_UNTRACKED_FILE');
    hash.update('\0'+name+'\0'+meta.mode+'\0').update(untrackedHash(io,file,meta));
  }
  guard(git('rev-parse','--verify','HEAD').trim() === head &&
    git('symbolic-ref','--short','HEAD').trim() === branch, 'GIT_BASE_CHANGED');
  return { branch,head,diffHash:hash.digest('hex'), stagedHash:createHash('sha256').update(staged).digest('hex'),
    dirty:Boolean(delta || staged || untracked.length) };
}
