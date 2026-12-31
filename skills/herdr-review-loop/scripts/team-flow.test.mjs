import assert from 'node:assert/strict';
import test from 'node:test';
import { nextTeamStep } from './team-flow.mjs';

const issue = (id, severity = 'P1') => ({ id, severity, detail: 'Reproduced on device' });

function report(role, round, status, issues = []) {
  const version = role === 'dev' && status === 'READY' ? round + 1 : round;
  return {
    role, round, status, issues, summary: 'Evidence recorded',
    file: `/reports/${round}-${role}.json`, build: `build-${version}`,
    beforeHash: `hash-${round}`, afterHash: `hash-${version}`,
  };
}

function rejected(round, id) {
  return [
    report('ui', round, 'FAIL', [issue(id)]),
    report('qa', round, 'PASS'),
    report('review', round, 'REJECT', [issue(id)]),
  ];
}

function fixed(round, id) {
  return [...rejected(round, id), report('dev', round, 'READY')];
}

function passed(round) {
  return [report('ui', round, 'PASS'), report('qa', round, 'PASS'), report('review', round, 'APPROVE')];
}

const next = (history, maxRounds = 3) => nextTeamStep({ build: 'build-1', maxRounds, history });

function terminal(result, status, round, reason) {
  assert.deepEqual(result, { status, round, build: `build-${round}`, reason: result.reason });
  assert.match(result.reason, reason);
}

test('UI and QA start independently, review sees both, dev gets the rejected evidence only', () => {
  const [ui, qa, review] = rejected(1, 'a');
  const uiRef = { role: 'ui', round: 1, status: 'FAIL', file: ui.file };
  const qaRef = { role: 'qa', round: 1, status: 'PASS', file: qa.file };
  const reviewRef = { role: 'review', round: 1, status: 'REJECT', file: review.file };
  const base = { round: 1, build: 'build-1' };
  assert.deepEqual(next([]), { ...base, role: 'ui', inputs: [] });
  assert.deepEqual(next([ui]), { ...base, role: 'qa', inputs: [] });
  assert.deepEqual(next([ui, qa]), { ...base, role: 'review', inputs: [uiRef, qaRef] });
  assert.deepEqual(next([ui, qa, review]), { ...base, role: 'dev', inputs: [uiRef, qaRef, reviewRef] });
});

test('revalidation shows each tester their own previous report and the fix evidence', () => {
  const ref = ({ role, round, status, file }) => ({ role, round, status, file });
  const history = [];
  for (const round of [1, 2]) {
    const prior = fixed(round, `defect-${round}`);
    history.push(...prior);
    const [ui, qa, review, dev] = prior.map(ref);
    const base = { round: round + 1, build: `build-${round + 1}` };
    const [newUI, newQA] = passed(round + 1);
    assert.deepEqual(next(history), { ...base, role: 'ui', inputs: [ui, dev, review] });
    assert.deepEqual(next([...history, newUI]), { ...base, role: 'qa', inputs: [qa, dev, review] });
    assert.deepEqual(next([...history, newUI, newQA]), {
      ...base, role: 'review', inputs: [ref(newUI), ref(newQA), dev, review],
    });
    if (round === 1) {
      const current = rejected(2, 'defect-2');
      assert.deepEqual(next([...history, ...current]), { ...base, role: 'dev', inputs: current.map(ref) });
    }
  }
});

test('approval requires both checks on the current build, including at the last allowed round', () => {
  const history = [];
  for (const round of [1, 2, 3]) {
    terminal(next([...history, ...passed(round)], round), 'APPROVE', round, /\S/);
    terminal(next([...history, ...rejected(round, `new-${round}`)], round), 'REJECT', round, /limit|maximum/i);
    history.push(...fixed(round, `new-${round}`));
  }
});

test('an independent reviewer can reject two passes, but cannot approve any failure', () => {
  for (const ui of ['PASS', 'FAIL']) {
    for (const qa of ['PASS', 'FAIL']) {
      const checks = [report('ui', 1, ui, ui === 'FAIL' ? [issue('a')] : []),
        report('qa', 1, qa, qa === 'FAIL' ? [issue('b')] : [])];
      assert.equal(next([...checks, report('review', 1, 'REJECT', [issue('c', 'P0')])]).role, 'dev');
      const result = next([...checks, report('review', 1, 'APPROVE')]);
      assert.equal(result.status, ui === 'PASS' && qa === 'PASS' ? 'APPROVE' : 'BLOCKED');
    }
  }
});

test('a recurring reviewer blocker stops work even after severity or ordering changes', () => {
  const history = [...fixed(1, 'a'), ...rejected(2, 'b')];
  history.at(-1).issues.push(issue('a', 'P0'));
  terminal(next(history), 'REJECT', 2, /\ba\b/);
  const distinct = [...fixed(1, 'a'), ...rejected(2, 'b')];
  distinct[4].issues.push(issue('a'));
  assert.equal(next(distinct).role, 'dev');
  terminal(next([...fixed(1, 'a'), ...fixed(2, 'b'), ...rejected(3, 'a')]), 'REJECT', 3, /limit|maximum/i);
});

test('any role can block, and no terminal result can be extended', () => {
  const history = fixed(1, 'a');
  for (const [index, { role }] of history.entries()) {
    const stopped = [...history.slice(0, index), report(role, 1, 'BLOCKED')];
    terminal(next(stopped), 'BLOCKED', 1, new RegExp(role));
    terminal(next([...stopped, history[index]]), 'BLOCKED', 1, /after BLOCKED/i);
  }
  terminal(next([...passed(1), history[3]]), 'BLOCKED', 1, /after APPROVE/i);
  terminal(next(history, 1), 'BLOCKED', 1, /after REJECT/i);
  terminal(next([...history, ...fixed(2, 'a')]), 'BLOCKED', 2, /after REJECT/i);
});

test('invalid invocations return BLOCKED without throwing or scheduling work', () => {
  const start = { history: [], build: 'build-1', maxRounds: 3 };
  for (const input of [null, undefined, {}, ...[0, 4, -1, '3', 2.5, NaN, undefined].map(maxRounds => ({ ...start, maxRounds })),
    ...[undefined, 3, ' ', 'x\n', ' x'].map(build => ({ ...start, build })),
    ...[undefined, '[]', {}, [null], new Array(1)].map(history => ({ ...start, history }))]) {
    const result = nextTeamStep(input);
    assert.equal(result.status, 'BLOCKED');
    assert.match(result.reason, /\S/);
    assert.equal(result.round, 1);
    assert.equal(typeof result.build, 'string');
  }
});

test('every history prefix checks role, round, evidence identity and hashes before proceeding', () => {
  const history = [...fixed(1, 'a'), ...fixed(2, 'b'), ...passed(3)];
  for (const [index, item] of history.entries()) {
    const invalid = (patch, reason) => terminal(
      next([...history.slice(0, index), { ...item, ...patch }]), 'BLOCKED', item.round, reason,
    );
    invalid({ role: item.role === 'ui' ? 'qa' : 'ui' }, /expected/i);
    invalid({ round: item.round + 1 }, /round/i);
    invalid({ status: 'UNKNOWN' }, /status/i);
    invalid({ status: item.role === 'dev' ? 'PASS' : 'READY' }, /status/i);
    invalid({ summary: ' ' }, /summary/i);
    invalid({ issues: null }, /issues/i);
    for (const file of [undefined, 'r.json', '/', '/x/../r', '/r/', '/x\0y']) invalid({ file }, /file/i);
    invalid({ beforeHash: '' }, /hash/i);
    invalid({ afterHash: null }, /hash/i);
    invalid({ build: '' }, /build/i);
    if (index > 0) {
      invalid({ file: history[0].file }, /reused/i);
      invalid({ beforeHash: 'drift' }, /hash/i);
    }
    if (item.role !== 'dev') {
      invalid({ afterHash: 'unexpected' }, /diff/i);
      invalid({ build: 'unrelated' }, /build/i);
    }
  }
});

test('a fix must advance both build and diff, including across earlier iterations', () => {
  const history = [...fixed(1, 'a'), ...rejected(2, 'b')];
  const ready = report('dev', 2, 'READY');
  const invalid = (patch, reason) => terminal(next([...history, { ...ready, ...patch }]), 'BLOCKED', 2, reason);
  invalid({ build: 'build-2' }, /build/i);
  invalid({ build: 'build-1' }, /build/i);
  invalid({ afterHash: 'hash-2' }, /unchanged/i);
  invalid({ afterHash: 'hash-1' }, /reverted/i);
  assert.equal(next([...history, ready]).build, 'build-3');
});

test('malformed evidence and undocumented rejection never unlock a fix', () => {
  const [ui, qa, review, dev] = fixed(1, 'a');
  for (const issues of [[], [null], [issue('')], [issue('b', 'P9')], [issue('b'), issue('B')],
    [{ ...issue('b'), detail: '' }], [issue('b', 'P2')], [issue('c', 'P3')]]) {
    terminal(next([ui, qa, { ...review, issues }]), 'BLOCKED', 1, /issue/i);
  }
  terminal(next([{ ...ui, issues: [] }]), 'BLOCKED', 1, /FAIL/);
  terminal(next([{ ...ui, status: 'PASS' }]), 'BLOCKED', 1, /PASS/);
  terminal(next([ui, qa, { ...review, status: 'APPROVE' }]), 'BLOCKED', 1, /APPROVE/);
  terminal(next([ui, qa, review, { ...dev, issues: [issue('b')] }]), 'BLOCKED', 1, /READY/);
  assert.equal(next([{ ...ui, status: 'PASS', issues: [issue('b', 'P2')] }]).role, 'qa');
});

test('replay is deterministic and returns detached file references', () => {
  const history = fixed(1, 'a');
  const original = structuredClone(history);
  const result = next(history);
  result.inputs[0].file = '/other';
  assert.deepEqual(history, original);
  assert.deepEqual(next(history), next(original));
});
