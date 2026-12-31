import { parseArgs } from 'node:util';
import { createHcTransport } from './hc-transport.mjs';
import { guard, inspectTeam, prepareTarget, requireSettled, roles, snapshot, validateConfig,
  verifyIdentity, withBudget } from './team-core.mjs';
import { digest, journal, locked, newId, readRegular, validId } from './team-journal.mjs';
import { nextTeamStep } from './team-flow.mjs';
import { parseTeamReply, teamPrompt } from './team-protocol.mjs';

const usage = [
  'team check --config FILE',
  'team p0p1 --platform android --device real --config FILE [--dry-run]',
  'team run --config FILE --task TEXT --build ID [--platform android --device real] [--ui TEXT] [--qa TEXT] [--dry-run] [--max-rounds 1..3] [--timeout-ms MS]',
  'team status --config FILE',
  'team resume --config FILE --run-id ID',
  'team abandon --config FILE --run-id ID',
];

function argumentsFor(action, args) {
  const fields = { check:[], status:[], p0p1:['dry-run','platform','device'], run:['build','task','ui','qa','timeout-ms','max-rounds','dry-run','platform','device'],
    resume:['run-id'], abandon:['run-id'] };
  guard(Object.hasOwn(fields, action), 'INVALID_COMMAND');
  const options = Object.fromEntries(['config', ...fields[action]].map(key =>
    [key,{ type:key === 'dry-run' ? 'boolean' : 'string', multiple:true }]));
  const { values } = parseArgs({args, options});
  const valuesFor = {};
  for (const [key,entries] of Object.entries(values)) {
    guard(entries.length === 1, 'DUPLICATE_OPTION', key);
    valuesFor[key] = entries[0];
  }
  const opt = valuesFor;
  guard(opt.config, 'CONFIG_REQUIRED');
  if (fields[action].includes('run-id')) guard(validId(opt['run-id']), 'INVALID_RUN_ID');
  if (action !== 'run') return opt;
  function line(value, key, max) {
    guard(typeof value === 'string' && value.trim() && value === value.trim() && value.length <= max &&
      !/[\x00-\x1f\x7f-\x9f]/.test(value), 'INVALID_OPTION', key);
  }
  line(opt.task,'task',4000);
  line(opt.build,'build',200);
  guard(/[\p{L}\p{N}]/u.test(opt.build) &&
    !/^(?:实际构建号|构建号|待填|unknown|todo|none|n\/?a|latest|<.*>)$/i.test(opt.build), 'INVALID_BUILD');
  for (const key of ['ui','qa']) if (key in opt) line(opt[key],key,2000);
  const maxRounds = opt['max-rounds'] ?? '3';
  const timeout = opt['timeout-ms'] ?? '1800000';
  guard(/^[1-3]$/.test(maxRounds), 'INVALID_ROUND_LIMIT');
  guard(/^[1-9]\d{3,7}$/.test(timeout) && Number(timeout) <= 7200000, 'INVALID_TIMEOUT');
  opt.settings = { task:opt.task, build:opt.build, focus:{ui:opt.ui, qa:opt.qa},
    maxRounds:Number(maxRounds), timeoutMs:Number(timeout) };
  if ('platform' in opt || 'device' in opt) {
    guard(opt.platform === 'android' && opt.device === 'real', 'ANDROID_REAL_ONLY',
      'Specify --platform android --device real together.');
    opt.settings.platform = opt.platform;
    opt.settings.device = opt.device;
  }
  return opt;
}

function preflight(io,cfg,active) {
  const team = inspectTeam(io,cfg);
  const git = snapshot(io,cfg.repo);
  const blockers = [];
  if (active && !active.final) blockers.push('RUN_IN_PROGRESS ' + active.id);
  if (git.branch !== cfg.branch) blockers.push('BRANCH_REQUIRED ' + cfg.branch);
  for (const role of roles) {
    if (!['idle','done'].includes(team[role].state)) blockers.push(role + ' ' + team[role].state);
    if (team[role].paneId === process.env.HC_TERMINAL_ID) blockers.push('USE_SEPARATE_TERMINAL');
  }
  io.remaining();
  const done = roles.filter(role => team[role].state === 'done').map(role => team[role].paneId);
  const permission = roles.filter(role => team[role].permission).map(role => team[role].paneId);
  const hints = [];
  if (git.branch !== cfg.branch) hints.push('当前分支 ' + git.branch + '，需要 ' + cfg.branch + '。工具不会切分支。');
  if (permission.length) hints.push('请先在 Herdr 处理 ' + permission.join('、') + ' 正在等待的确认。');
  if (done.length) hints.push('请在 Herdr 查看 ' + done.join('、') + ' 的上一轮结果。只有 Core 报告 idle 后才会派发。');
  return {ok:!blockers.length, status:blockers.length ? 'BLOCKED':'READY', blockers, repo:cfg.repo,
    hints,
    expectedBranch:cfg.branch, git, team, promptState:'not_sent'};
}

function summary(store,state) {
  if (!state) return {ok:true,status:'NO_RUN'};
  const {id,final,pending,history} = state;
  const next = final ?? nextTeamStep(state);
  const status = final?.status ?? (state.pause ? 'PAUSED' : pending ? 'AWAITING_RESULT' : 'IN_PROGRESS');
  return {
    ok:!final || status === 'APPROVE' || status === 'ABANDONED',
    status, reason:final?.reason ?? state.pause?.reason, runId:id, directory:store.dir(id),
    promptState:pending?.promptState, recovery:final ? undefined : state.pause?.recovery,
    round:next.round, build:next.build, task:state.task, platform:state.platform, device:state.device,
    next:final ? undefined : next.role,
    pending:pending && { id:pending.id, role:pending.role, round:pending.round,
      terminal:state.team[pending.role].paneId, turn:state.team[pending.role].turn,
      reportFile:pending.role === 'review' ? undefined : store.report(id,pending) },
    steps:history.map(({round,role,status,summary,build,file}) => ({round,role,status,summary,build,file})),
  };
}

function checkTeam(io,cfg,state,completedRole,target = completedRole) {
  const peers = inspectTeam(io,cfg,target);
  for (const role of roles) {
    const peer = peers[role];
    const expected = state.team[role];
    requireSettled(role,peer);
    if (role === completedRole && state.pending?.promptState === 'unconfirmed' && peer.turn === expected.turn) {
      verifyIdentity(role,expected,peer);
      guard(false,'AWAITING_TURN','No new turn for ' + peer.paneId + '. Nothing was resent.');
    }
    verifyIdentity(role,expected,peer,expected.turn + Number(role === completedRole));
  }
  return peers;
}

function checkGit(io,cfg,state,mayEdit) {
  const current = snapshot(io,cfg.repo);
  const {git} = state;
  guard(git.branch === cfg.branch && current.branch === git.branch && current.head === git.head &&
    current.stagedHash === git.stagedHash, 'GIT_BASE_CHANGED');
  guard(mayEdit || git.diffHash === current.diffHash, 'WORKTREE_CHANGED');
  return current;
}

function makeStep(state,next,store,id) {
  const {role} = next;
  const {branch,head,diffHash} = state.git;
  const task = state.preset === 'p0p1' ? [state.task,state.focus[next.phase ?? role]].join(' / ') : role === 'ui' || role === 'qa'
    ? [state.task,state.focus[role]].filter(Boolean).join(' / ')
    : [state.task, ...['ui','qa'].filter(key => state.focus[key]).map(key => key + ' ' + state.focus[key])].join(' / ');
  const step = { ...next,platform:state.platform,device:state.device,id,branch,head,diffHash,task,maxRounds:state.maxRounds };
  return { ...step,reportFile:store.report(state.id,step) };
}

function dispatch(io,cfg,state,step,store) {
  const {role} = step;
  const peer = state.team[role];
  const prompt = teamPrompt(step);
  checkTeam(io,cfg,state);
  checkGit(io,cfg,state,false);
  prepareTarget(io,cfg,role,peer);
  checkGit(io,cfg,state,false);
  const peers = checkTeam(io,cfg,state,undefined,role);
  guard(peers[role].state === 'idle','PEER_NOT_IDLE');
  store.verify(state);
  guard(!io.exists(step.reportFile),'REPORT_ALREADY_EXISTS');
  io.remaining();
  state.pending = {id:step.id,role,phase:step.phase,round:step.round,build:step.build,beforeHash:step.diffHash,promptState:'unconfirmed'};
  store.save(state);
  io.progress?.('[' + state.id + '] ' + step.round + '/' + step.maxRounds + ' → ' + role + ' (' + peer.paneId + ')');
  const result = createHcTransport(io).send(peer.paneId,prompt,io.remaining(),peer.turn);
  guard(result.ok,result.reason,result.error);
  guard(result.turn === peer.turn+1,'TURN_CHANGED');
  store.verify(state);
  state.pending.promptState = 'sent';
  store.save(state);
}

function collect(io,cfg,state,step,store) {
  const {role,id,round,reportFile} = step;
  checkTeam(io,cfg,state,role);
  const raw = io.exists(reportFile) ? readRegular(reportFile) : null;
  let terminal;
  if (role === 'review') {
    const result = createHcTransport(io).read(state.team[role].paneId,240);
    guard(result.ok,result.reason,result.error);
    terminal = result.text;
  }
  const parsed = parseTeamReply(step,{report:raw,terminal});
  const git = checkGit(io,cfg,state,role === 'dev' && parsed.status === 'READY');
  const peers = checkTeam(io,cfg,state,role);
  store.verify(state);
  io.remaining();
  const receipt = store.record(state,{...parsed,role,phase:step.phase,id,round,beforeHash:step.diffHash,afterHash:git.diffHash});
  state.history.push(receipt);
  state.team = peers;
  state.git = git;
  state.pending = null;
  const next = nextTeamStep(state);
  if (next.status) state.final = next;
  store.save(state);
  io.progress?.('[' + state.id + '] ' + role + ' → ' + receipt.status);
}

function advance(runner,cfg,state,store) {
  guard(state.configHash === digest(cfg), 'BINDINGS_CHANGED');
  guard(!roles.some(role => cfg.roles[role].terminal === process.env.HC_TERMINAL_ID), 'USE_SEPARATE_TERMINAL');
  if (state.pause) {
    guard(state.pause.recovery !== 'abandon','CONFLICT_REQUIRES_ABANDON',state.pause.reason);
    store.verify(state);
    delete state.pause;
    store.save(state);
  }
  while (!state.final) {
    const io = withBudget(runner,state.timeoutMs);
    store.verify(state);
    const next = nextTeamStep(state);
    guard(!next.status,'INVALID_JOURNAL');
    const pending = state.pending;
    const step = makeStep(state,next,store,pending?.id ?? newId());
    if (pending) {
      guard(pending.role === next.role && pending.phase === next.phase && pending.round === next.round && pending.build === next.build &&
        pending.beforeHash === step.diffHash && validId(pending.id), 'INVALID_PENDING');
    } else {
      dispatch(io,cfg,state,step,store);
    }
    collect(io,cfg,state,step,store);
  }
  return summary(store,state);
}

function failure(error) {
  return {ok:false,status:'BLOCKED',reason:error.code ?? 'ERROR',error:error.message};
}

const conflicts = new Set(['TERMINAL_MISMATCH','TURN_CHANGED','DELIVERY_TURN_CHANGED','PROCESS_CHANGED','GIT_BASE_CHANGED',
  'WORKTREE_CHANGED','INVALID_PENDING','INVALID_JOURNAL','JOURNAL_CHANGED','EVIDENCE_CHANGED']);

function operate(action,opt,runner,cfg,store) {
  let state = store.latest();
  if (action === 'run' || action === 'p0p1') {
    const ready = preflight(withBudget(runner,opt.settings.timeoutMs),cfg,state);
    if (action === 'p0p1') {
      ready.platform = opt.settings.platform;
      ready.device = opt.settings.device;
      runner.progress?.('仅 Android 真机 · main APK · UI + QA · 双端条目仅验 Android 侧');
    }
    if (!ready.ok) return ready;
    if (action === 'p0p1') {
      guard(!ready.git.dirty,'MAIN_NOT_CLEAN');
      opt.settings.build = 'main@'+ready.git.head;
    }
    state = {version:1,id:newId(),configHash:digest(cfg), ...opt.settings,
      team:ready.team,git:ready.git,history:[],pending:null,final:null};
    store.start(state);
  } else {
    guard(state?.id === opt['run-id'],'RUN_ID_MISMATCH');
    guard(!state.final,'RUN_FINISHED');
    if (action === 'abandon') {
      const {round,build} = nextTeamStep(state);
      state.final = {status:'ABANDONED',reason:'Stopped tracking. No terminal was interrupted.',round,build};
      store.save(state);
      return summary(store,state);
    }
  }
  try {
    return advance(runner,cfg,state,store);
  } catch (error) {
    const persisted = store.latest();
    if (persisted?.id === state.id && !persisted.final && !persisted.pause &&
        JSON.stringify(persisted) === JSON.stringify(state)) {
      const recovery = conflicts.has(error.code) ? 'abandon' : 'resume';
      persisted.pause = {reason:error.code ?? 'ERROR',recovery};
      store.save(persisted);
    }
    return { ...summary(store,persisted), ...failure(error),
      promptState:persisted?.pending?.promptState ?? 'not_sent' };
  }
}

export function teamCli(args, runner) {
  try {
    const [action='help', ...rest] = args;
    if (['-h','--help','help'].includes(action)) return {ok:true,usage};
    const opt = argumentsFor(action,rest);
    const cfg = JSON.parse(readRegular(opt.config));
    validateConfig(cfg);
    if (action === 'p0p1') {
      guard((opt.platform ?? 'android') === 'android' && (opt.device ?? 'real') === 'real',
        'ANDROID_REAL_ONLY','giddy-review p0p1 --platform android --device real');
      const plan=cfg.p0p1;
      guard(cfg.branch === 'main' && plan?.task && [...roles,'prepare','sync'].every(k =>
        typeof plan.focus?.[k] === 'string' && plan.focus[k].trim()),'INVALID_PRESET');
      opt.settings = {preset:'p0p1',platform:'android',device:'real',task:plan.task,focus:plan.focus,maxRounds:3,timeoutMs:3600000};
    }
    const store = journal(cfg,runner);
    if (action === 'status') return summary(store,store.latest());
    if (action === 'check' || opt['dry-run']) {
      const preview = preflight(withBudget(runner,30000),cfg,store.latest());
      if (action === 'check') return preview;
      if (action === 'p0p1') {
        if (preview.git.dirty) {
          preview.ok=false;
          preview.status='BLOCKED';
          preview.blockers.push('MAIN_NOT_CLEAN');
        }
        return {...preview,dryRun:true,...opt.settings,sequence:['dev.prepare','ui','qa','review','dev on REJECT','retest both','ui.sync after approval of fixes']};
      }
      return { ...preview, dryRun:true, ...opt.settings,
        sequence:opt.settings.maxRounds === 1 ? ['ui','qa','review'] :
          ['ui','qa','review','dev only on REJECT','repeat ui + qa + review'] };
    }
    return locked(cfg, () => operate(action,opt,runner,cfg,store));
  } catch (error) {
    return { ...failure(error), usage };
  }
}
