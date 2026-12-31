import { isAbsolute, normalize, sep } from 'node:path';

const outcomes = {
  ui: ['PASS', 'FAIL'],
  qa: ['PASS', 'FAIL'],
  review: ['APPROVE', 'REJECT'],
  dev: ['READY'],
};

function inputsFor(role, current, prior) {
  const fixes = prior ? [prior.dev, prior.review] : [];
  if (role === 'review') return [current.ui, current.qa, ...fixes];
  if (role === 'dev') return [current.ui, current.qa, current.review];
  return prior ? [prior[role], ...fixes] : [];
}

const identity = value => typeof value === 'string' && value.length > 0 &&
  value.trim() === value && !/[\x00-\x1f\x7f]/.test(value);
const hasText = value => typeof value === 'string' && value.trim().length > 0;
const blocker = issue => issue.severity === 'P0' || issue.severity === 'P1';

function reportError({ role, status, summary, issues }) {
  if (!hasText(summary)) return 'missing summary';
  if (!Array.isArray(issues)) return 'missing issues';
  const ids = new Set();
  for (const issue of issues) {
    if (!identity(issue?.id) || !hasText(issue.detail) ||
        !['P0', 'P1', 'P2', 'P3'].includes(issue.severity)) return 'invalid issue';
    const id = issue.id.toLowerCase();
    if (ids.has(id)) return 'duplicate issue ID';
    ids.add(id);
  }
  if (status === 'BLOCKED') return;
  if (!outcomes[role].includes(status)) return 'invalid status';
  if (status === 'FAIL' && !issues.length) return 'FAIL requires an issue';
  if (status === 'PASS' && issues.some(blocker)) return 'PASS conflicts with a P0/P1 issue';
  if (status === 'REJECT' && !issues.some(blocker)) return 'REJECT requires a P0/P1 issue';
  if ((status === 'APPROVE' || status === 'READY') && issues.length) return `${status} conflicts with issues`;
}

function reviewStep(options) {
  const { history, maxRounds } = options ?? {};
  let build = options?.build;
  let round = 1;
  let index = 0;
  const blocked = reason => ({ status: 'BLOCKED', reason, round, build: typeof build === 'string' ? build : '' });
  if (!identity(build)) return blocked('Invalid initial build');
  if (![1, 2, 3].includes(maxRounds)) return blocked('maxRounds must be 1, 2 or 3');
  if (!Array.isArray(history)) return blocked('Invalid history');
  const finish = (status, reason) => index === history.length
    ? { status, reason, round, build }
    : blocked(`Unexpected history after ${status}`);

  const files = new Set();
  const builds = new Set([build]);
  const hashes = new Set();
  let lastHash;
  let prior;
  let priorBlockers = new Set();
  for (;;) {
    const current = {};
    for (const role of Object.keys(outcomes)) {
      if (index === history.length) return { role, round, build, inputs: inputsFor(role, current, prior) };
      const record = history[index++];
      if (record?.role !== role || record.round !== round) return blocked(`Expected ${role} in round ${round}`);
      const { file, status, beforeHash, afterHash } = record;
      if (!identity(file) || !isAbsolute(file) || file.endsWith(sep) || normalize(file) !== file) {
        return blocked(`${role} has an invalid evidence file`);
      }
      if (files.has(file)) return blocked(`${role} reused an evidence file`);
      files.add(file);
      if (!identity(beforeHash) || !identity(afterHash)) return blocked(`${role} has an invalid diff hash`);
      if (lastHash !== undefined && beforeHash !== lastHash) return blocked(`Diff hash changed before ${role}`);
      const error = reportError(record);
      if (error) return blocked(`${role} ${error}`);
      if (!identity(record.build)) return blocked(`${role} has an invalid build`);
      if (status === 'READY') {
        if (builds.has(record.build)) return blocked('dev reused a build');
        if (beforeHash === afterHash) return blocked('dev left the diff unchanged');
        if (hashes.has(afterHash)) return blocked('dev reverted to a prior diff');
        build = record.build;
        builds.add(build);
      } else {
        if (record.build !== build) return blocked(`${role} reported the wrong build`);
        if (beforeHash !== afterHash) return blocked(`${role} changed the diff without a READY fix`);
      }
      lastHash = afterHash;
      hashes.add(afterHash);
      if (status === 'BLOCKED') return finish(status, `${role} blocked. ${record.summary}`);
      current[role] = { role, round, status, file };
      if (role !== 'review') continue;
      if (status === 'APPROVE') {
        if (current.ui.status !== 'PASS' || current.qa.status !== 'PASS') {
          return blocked('APPROVE conflicts with UI or QA failure');
        }
        return finish(status, record.summary);
      }
      const blockers = record.issues.filter(blocker).map(issue => issue.id.toLowerCase());
      const repeat = blockers.find(id => priorBlockers.has(id));
      if (repeat) return finish(status, `Repeated P0/P1 issue ${repeat} in consecutive reviews`);
      if (round === maxRounds) return finish(status, 'Review round limit reached');
      priorBlockers = new Set(blockers);
    }
    prior = current;
    round++;
  }
}

function inputFor({role,round,status,file}) {
  return {role,round,status,file};
}

export function nextTeamStep(options) {
  if (options?.preset !== 'p0p1') return reviewStep(options);
  const {history,build,maxRounds} = options;
  const [base,...rest] = history;
  const stop = (reason,round = 1,version = build) => ({status:'BLOCKED',reason,round,build:version});
  if (!base) return {role:'dev',phase:'prepare',round:1,build,inputs:[]};
  if (base.phase !== 'prepare' || base.role !== 'dev' || base.round !== 1 || base.status !== 'BASELINE' ||
    !identity(base.build) || base.build === build || base.beforeHash !== base.afterHash ||
    !isAbsolute(base.file) || !hasText(base.evidence) || !hasText(base.instructions)) {
    return stop(base.summary || 'Missing verified main build');
  }
  if (rest.length && rest[0].beforeHash !== base.afterHash) return stop('Baseline changed before verification');
  const sync = rest.at(-1)?.phase === 'sync' ? rest.pop() : null;
  const next = reviewStep({history:rest,build:base.build,maxRounds});
  if (next.status === 'APPROVE' && rest.some(r => r.role === 'dev' && r.status === 'READY')) {
    if (!sync) return {role:'ui',phase:'sync',round:next.round,build:next.build,inputs:history.map(inputFor)};
    if (sync.role !== 'ui' || sync.round !== next.round || sync.build !== next.build ||
      sync.beforeHash !== rest.at(-1).afterHash || sync.afterHash !== sync.beforeHash ||
      sync.status !== 'SYNCED' || !hasText(sync.evidence)) {
      return stop(sync.summary || 'Unconfirmed status update',next.round,next.build);
    }
  } else if (sync) {
    return stop('Unexpected status update');
  }
  if (next.role && next.round === 1) next.inputs.push(inputFor(base));
  return next;
}
