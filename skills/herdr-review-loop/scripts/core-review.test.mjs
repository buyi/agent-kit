import assert from 'node:assert/strict';
import test from 'node:test';
import { createReviewLoopClient } from './herdr-review-loop.mjs';

const cwd = '/projects/game';
const env = { HC_TERMINAL_ID: 't1' };
const ok = (json) => ({ status: 0, stdout: JSON.stringify(json), stderr: '' });

function terminal(address, app, state = 'idle', overrides = {}) {
  return {
    address,
    name: app,
    cwd,
    state: 'live',
    created_ms: 1732324,
    pid: 870,
    labels: { 'herdr.space': 's1', 'herdr.tab': 'tab-' + address },
    status: { app, state },
    turn: 2,
    ...overrides,
  };
}

function fixture({
  self = terminal('t1', 'antigravity', 'working'),
  peers = [terminal('t2', 'codex')],
  environment = env,
  onGet,
  onSend,
  onWait,
  transcript = '',
  files = {},
} = {}) {
  const all = [self, ...peers];
  const sends = [];
  const requests = [];
  let clock = 1_800_000_000_000;
  const runner = {
    hc(args) {
      requests.push(args);
      const verb = args[0];
      if (verb === 'ls')
        return ok({
          terminals: all.map((row) => ({
            address: row.address,
            state: row.state,
            agent: row.status?.app ?? 'zsh',
            name: row.name,
            cwd: row.cwd,
            status: row.status?.state,
            turn: row.turn,
          })),
        });
      const target = all.find((t) => args.includes(t.address));
      if (!target) return { status: 3, stdout: '', stderr: JSON.stringify({ error: { kind: 'not_found' } }) };
      const id = target.address;
      if (verb === 'get') {
        onGet?.(target, requests, sends);
        return ok(target);
      }
      if (verb === 'read') return ok({ text: transcript, complete: true, how: 'history' });
      if (verb === 'wait') {
        assert.ok(onWait, 'unexpected wait');
        return onWait(target);
      }
      assert.equal(verb, 'send');
      const text = args.at(-1);
      sends.push({ id, text });
      const result = onSend?.(target, text, files, sends);
      if (result) return result;
      const turn = target.turn++;
      return ok({
        started: true,
        status: 'idle',
        turn,
        wait: { terminal: id, turn: target.turn, status: 'idle', reason: 'status', ended: true, children: [] },
      });
    },
    herdr() {
      assert.fail('Core must never dispatch to the old TUI');
    },
    git(args) {
      const result = args.includes('--show-toplevel') ? cwd : args[0] === 'rev-parse' ? 'abc123' : '';
      return { status: 0, stdout: result, stderr: '' };
    },
    now: () => clock,
    sleep: (ms) => {
      clock += ms;
    },
    readFile: (file) => files[file] ?? null,
    writeFile: (file, text) => {
      files[file] = text;
    },
    randomBit: () => 1,
  };
  return {
    client: createReviewLoopClient({ runner, env: environment, cwd, reportDir: '/reports' }),
    sends,
    requests,
    files,
    runner,
  };
}

test('Core status, roles and dry runs resolve antigravity vs Codex without touching a terminal', () => {
  const { client, sends, files } = fixture();
  const status = client.status();
  assert.equal(status.reason, 'STATUS_READY');
  assert.equal(status.backend, 'core');
  assert.equal(status.self.agent, 'agy');
  assert.equal(status.peer.paneId, 't2');
  assert.equal(status.peerReadyForPrompt, true);
  assert.equal(client.assign({ role: 'self-dev', dryRun: true }).verifier.paneId, 't2');
  assert.equal(client.review({ dryRun: true, pane: 't2' }).reason, 'DRY_RUN_READY');
  assert.equal(client.delegate({ dryRun: true, task: 'test' }).reason, 'DRY_RUN_READY');
  assert.deepEqual(sends, []);
  assert.deepEqual(files, {});
});

test('Core resolves a unique local peer, respects names and tabs, never guesses between two', () => {
  const peers = [
    terminal('t2', 'codex', 'idle', { name: 'main' }),
    terminal('t3', 'codex', 'idle', { name: 'review' }),
    terminal('t4', 'codex', 'idle', { state: 'finished' }),
    terminal('vm/t4', 'codex'),
  ];
  const { client, sends, requests } = fixture({ peers });
  assert.equal(client.resolve().reason, 'AMBIGUOUS_PEER');
  assert.equal(client.resolve({ agentName: 'review' }).peer.paneId, 't3');
  assert.equal(client.resolve({ tab: 'tab-t2' }).peer.paneId, 't2');
  assert.equal(client.resolve({ pane: 't1' }).reason, 'TARGET_IS_SELF_PANE');
  for (const options of [
    { workspace: 's2' },
    { pane: 't2', agentName: 'review' },
    { pane: 'vm/t4' },
    { pane: 't4' },
    { pane: 't3', peerKind: 'agy' },
    { tab: 'nothing' },
  ]) {
    assert.equal(client.review(options).ok, false);
  }
  assert.equal(
    requests.some((args) => args.includes('vm/t4')),
    false,
  );
  assert.equal(sends.length, 0);
});

test('Core rejects unrelated cwd, space, missing status, shell, and aliases that target the caller', () => {
  for (const invalid of [
    { cwd: '/another/repo' },
    { foreground: { cwd: '/different-worktree' } },
    { labels: { 'herdr.space': 's2' } },
    { status: null },
    { status: { app: 'zsh', state: 'idle' } },
    { state: 'finished' },
    { address: 'other/t2' },
    { address: 't1' },
  ]) {
    const { client, sends } = fixture({ peers: [terminal('t2', 'codex', 'idle', invalid)] });
    const review = client.review({ pane: 't2' });
    assert.equal(review.ok, false, JSON.stringify(invalid));
    assert.equal(sends.length, 0);
  }
  const { client } = fixture({ peers: [terminal('t2', 'codex', 'idle', { cwd: '/old', foreground: { cwd } })] });
  assert.equal(client.resolve().ok, true);
});

test('Core works with plain hc terminals sharing a directory and no app labels', () => {
  const { client, files } = fixture({
    self: terminal('t1', 'codex', 'working', { labels: {} }),
    peers: [terminal('t2', 'antigravity', 'idle', { labels: {} })],
  });
  const assigned = client.assign({ role: 'peer-dev' });
  assert.equal(assigned.developer.agent, 'agy');
  assert.match(assigned.sessionFile, /^\/reports\/session-core-[^/]+\.json$/);
  assert.equal(JSON.parse(files[assigned.sessionFile]).verifier.paneId, 't1');
});

test('Unmanaged, incomplete and conflicting environments never try either CLI', () => {
  for (const environment of [
    {},
    { HERDR_ENV: '1' },
    { HC_TERMINAL_ID: 'other/t2' },
    { HC_TERMINAL_ID: 't1', HERDR_ENV: '1', HERDR_PANE_ID: 'w1:p1' },
  ]) {
    const { client, requests } = fixture({ environment });
    assert.equal(client.review().ok, false);
    assert.equal(requests.length, 0);
  }
});

test('Core requires idle and rechecks project and peer identity before each send', () => {
  for (const state of ['working', 'blocked', 'error', 'done', 'unknown']) {
    const { client, sends } = fixture({ peers: [terminal('t2', 'codex', state)] });
    assert.notEqual(client.status().peerReadyForPrompt, true);
    assert.equal(client.review().ok, false);
    assert.deepEqual(sends, []);
  }
  for (const mutation of [
    (t) => {
      t.foreground = { cwd: '/drift' };
    },
    (t) => {
      t.turn++;
    },
    (t) => {
      t.status.app = 'antigravity';
    },
    (t) => {
      t.foreground = { pid: 4444, cwd };
    },
    (t) => {
      t.created_ms++;
    },
    (t) => {
      t.labels['herdr.space'] = 's2';
    },
  ]) {
    let inspected = 0;
    const { client, sends } = fixture({
      onGet(t) {
        if (t.address === 't2' && ++inspected === 2) mutation(t);
      },
    });
    assert.equal(client.review().ok, false);
    assert.deepEqual(sends, []);
  }
});

test('Core review and handoff share exact ID checks, prefer file and can recover via terminal', () => {
  const { client, sends } = fixture({
    transcript: 'REVIEW_ID: old\nVERDICT: REJECT\nHANDOFF_ID: hnd-2\nSTATUS: READY_FOR_REVIEW\n',
    onSend(_target, text, files) {
      if (text.includes('rev-1')) files['/reports/rev-1.md'] = 'REVIEW_ID: rev-1\nVERDICT: APPROVE\n';
    },
  });
  const result = client.review({ reviewId: 'rev-1' });
  assert.equal(result.verdict, 'APPROVE');
  assert.equal(result.reportSource, 'report_file');
  const handoff = client.delegate({ task: 'demo', handoffId: 'hnd-2' });
  assert.equal(handoff.handoffStatus, 'READY_FOR_REVIEW');
  assert.equal(handoff.reportSource, 'terminal');
  assert.equal(client.parseHandoff({ pane: 't2', handoffId: 'hnd-2' }).ok, true);
  assert.equal(client.parseVerdict({ pane: 't2', reviewId: 'different' }).ok, false);
  assert.deepEqual(
    sends.map((s) => s.id),
    ['t2', 't2'],
  );
});

test('Core refuses a requested context reset before it can turn into a regular tagged message', () => {
  const { client, sends } = fixture();
  for (const method of ['review', 'delegate']) {
    const result = client[method]({ freshSession: true, task: 'demo' });
    assert.equal(result.ok, false);
    assert.equal(result.reason, 'CORE_FRESH_SESSION_UNSUPPORTED');
  }
  assert.deepEqual(sends, []);
});

test('A Core timeout or stalled turn never resends or trusts stale terminal success', () => {
  for (const [reason, status] of [
    ['timeout', 'TIMEOUT'],
    ['not_started', 'STALLED'],
  ]) {
    const { client, sends } = fixture({
      transcript: 'REVIEW_ID: test\nVERDICT: APPROVE',
      onSend(t) {
        return ok({
          started: reason === 'timeout',
          turn: t.turn,
          status: 'idle',
          wait: { ended: false, reason, status: 'idle', terminal: t.address, turn: t.turn },
        });
      },
    });
    const result = client.review({ reviewId: 'test' });
    assert.equal(result.status, status);
    assert.equal(result.ok, false);
    assert.equal(sends.length, 1);
    assert.doesNotMatch(result.nextAction, /herdr agent/);
  }
});

test('Real Codex bullet output parses without relying on a copy of the request', () => {
  const { client } = fixture({ transcript: '• REVIEW_ID: sample-1\n  VERDICT: REJECT\n\n  Worked for <1s • 11:24\n' });
  assert.equal(client.parseVerdict({ reviewId: 'sample-1', pane: 't2' }).verdict, 'REJECT');
});

test('An ID in an echo cannot borrow approval from a different review or an unbound sentence', () => {
  for (const transcript of [
    'REVIEW_ID: expected\nVERDICT: <APPROVE or REJECT>\n• REVIEW_ID: other\nVERDICT: APPROVE',
    'REVIEW_ID: expected\nplease check this\nVERDICT: APPROVE',
    'REVIEW_ID: expected\nHANDOFF_ID: unrelated\nVERDICT: APPROVE',
    'REVIEW_ID: expected\nVERDICT: APPROVE\nVERDICT: REJECT',
    'REVIEW_ID: expected\nVERDICT: APPROVE\nREVIEW_ID: expected\nVERDICT: REJECT',
  ]) {
    const { client } = fixture({ transcript });
    assert.equal(client.parseVerdict({ pane: 't2', reviewId: 'expected' }).ok, false);
  }
});

test('A report from a previous run cannot approve a new dispatch or trigger a reset', () => {
  const { client, sends } = fixture({ files: { '/reports/duplicate.md': 'REVIEW_ID: duplicate\nVERDICT: APPROVE' } });
  const result = client.review({ reviewId: 'duplicate' });
  assert.equal(result.reason, 'REPORT_ALREADY_EXISTS');
  assert.deepEqual(sends, []);
  assert.equal(client.parseVerdict({ reviewId: 'duplicate', reportFile: '/reports/duplicate.md' }).ok, true);
});

test('Core serializes no invalid timeouts, duplicate flags, or selectors from the CLI', async () => {
  const { spawnSync } = await import('node:child_process');
  const { fileURLToPath } = await import('node:url');
  const script = fileURLToPath(new URL('./herdr-review-loop.mjs', import.meta.url));
  for (const args of [
    ['--pane'],
    ['--pn', 't3'],
    ['--pane', 't2', '--pane', 't3'],
    ['--pane', '--dry-run'],
    ['--timeout-ms', 'NaN'],
    ['--timeout-ms', '0'],
    ['--timeout-ms', '4.2'],
    ['--timeout-ms', '-50'],
    ['--timeout-ms', '2147483648'],
    ['--dryrun'],
    ['--agent-name', ''],
  ]) {
    const run = spawnSync(process.execPath, [script, 'review', ...args], {
      env: { PATH: '/nonexistent', HC_TERMINAL_ID: 't1' },
      encoding: 'utf8',
    });
    assert.equal(run.status, 1);
    assert.match(JSON.parse(run.stdout).reason, /^INVALID_(LIMIT|ARGUMENT)$/, args.join(' '));
  }
});

test('A real folder/workspace mismatch never uses the current agent as a fallback target', () => {
  for (const self of [
    terminal('t1', 'agy', 'idle', { foreground: { cwd: '/other' } }),
    terminal('t9', 'agy'),
    terminal('t1', 'agy', 'idle', { state: 'finished' }),
  ]) {
    const { client, sends } = fixture({ self });
    assert.equal(client.review().ok, false);
    assert.deepEqual(sends, []);
  }
});

test('Only one review can submit to a Core terminal, even across two clients', () => {
  const other = fixture({ transcript: 'REVIEW_ID: second\nVERDICT: APPROVE' });
  let competing;
  const { client, sends } = fixture({
    transcript: 'REVIEW_ID: first\nVERDICT: APPROVE',
    onSend() {
      competing = other.client.review({ reviewId: 'second' });
    },
  });
  assert.equal(client.review({ reviewId: 'first' }).ok, true);
  assert.equal(competing.reason, 'PEER_IN_FLIGHT');
  assert.deepEqual(other.sends, []);
  assert.equal(sends.length, 1);
  assert.equal(other.client.review({ reviewId: 'second' }).ok, true);
});

test('A timeout releases the dispatch lock and preserves the ID for recovery', () => {
  let once = true;
  const { client, sends } = fixture({
    onSend() {
      if (!once) return;
      once = false;
      return { timedOut: true, status: 1, stdout: '', stderr: '', error: 'ETIMEDOUT' };
    },
    transcript: 'HANDOFF_ID: first\nSTATUS: BLOCKED\nHANDOFF_ID: next\nSTATUS: READY_FOR_REVIEW',
  });
  const failed = client.delegate({ task: 'first', handoffId: 'first' });
  assert.equal(failed.status, 'TIMEOUT');
  assert.equal(failed.handoffId, 'first');
  assert.equal(sends.length, 1);
  assert.equal(client.parseHandoff({ pane: 't2', handoffId: 'first' }).handoffStatus, 'BLOCKED');
  assert.equal(client.delegate({ task: 'next', handoffId: 'next' }).ok, true);
});

test('One deadline covers discovery, Git, the final preflight and the post-send read', () => {
  for (const delay of ['ls', 'git_before', 'preflight', 'send', 'read', 'git_after']) {
    const { client, runner, sends } = fixture({ transcript: 'REVIEW_ID: bound\nVERDICT: APPROVE' });
    const originalHc = runner.hc;
    const originalGit = runner.git;
    let seen = 0;
    runner.hc = (args, opts) => {
      const phase = args[0] === 'get' && args.includes('t2') && ++seen === 2 ? 'preflight' : args[0];
      if (phase === delay) runner.sleep(51);
      return originalHc(args, opts);
    };
    runner.git = (args, opts) => {
      if ((sends.length ? 'git_after' : 'git_before') === delay) runner.sleep(51);
      return originalGit(args, opts);
    };
    const result = client.review({ reviewId: 'bound', timeoutMs: 50 });
    const sent = ['send', 'read', 'git_after'].includes(delay);
    assert.equal(result.status, 'TIMEOUT', delay);
    assert.equal(result.reviewId, 'bound');
    assert.equal(sends.length, sent ? 1 : 0, delay);
    assert.equal(result.promptState, !sent ? 'not_sent' : delay === 'send' ? 'unconfirmed' : 'sent', delay);
    assert.equal(runner.now(), 1_800_000_000_051);
  }
});

test('A second budget is never granted after a slow discovery or Git operation', () => {
  const { client, runner } = fixture({ transcript: 'HANDOFF_ID: budget\nSTATUS: READY_FOR_REVIEW' });
  const originalHc = runner.hc;
  const originalGit = runner.git;
  runner.hc = (args, opts) => {
    assert.ok(opts.timeoutMs > 0 && opts.timeoutMs <= 500, 'unbounded hc ' + args[0]);
    if (args[0] === 'ls') runner.sleep(125);
    if (args[0] === 'send') assert.equal(opts.timeoutMs, 320);
    return originalHc(args, opts);
  };
  runner.git = (args, opts) => {
    assert.ok(opts.timeoutMs > 0 && opts.timeoutMs <= 375, 'unbounded Git');
    if (args.includes('--show-toplevel')) runner.sleep(55);
    return originalGit(args, opts);
  };
  assert.equal(client.delegate({ task: 'demo', handoffId: 'budget', timeoutMs: 500 }).ok, true);
});

test('If the second Git snapshot fails, a terminal approval cannot pass a read-only check', () => {
  const { client, runner, sends } = fixture({ transcript: 'REVIEW_ID: bound\nVERDICT: APPROVE' });
  const originalGit = runner.git;
  runner.git = (args, opts) =>
    sends.length && args[0] === 'status' ? { status: 1, stderr: 'status failed', stdout: '' } : originalGit(args, opts);
  const result = client.review({ reviewId: 'bound' });
  assert.equal(result.ok, false);
  assert.equal(result.reason, 'GIT_SNAPSHOT_FAILED');
  assert.equal(result.reviewId, 'bound');
  assert.equal(result.promptState, 'sent');
  assert.equal(sends.length, 1);
});

test('Core tab IDs cannot select a terminal with a matching name from a different tab', () => {
  const { client, sends } = fixture({
    peers: [
      terminal('t2', 'codex', 'idle', { name: 'tab-t3' }),
      terminal('t3', 'codex', 'idle', { labels: { 'herdr.space': 'elsewhere', 'herdr.tab': 'tab-t3' } }),
    ],
  });
  assert.equal(client.review({ tab: 'tab-t3' }).reason, 'NO_MATCHING_PEER');
  assert.equal(client.resolve({ tab: 'tab-t2' }).peer.paneId, 't2');
  assert.equal(client.resolve({ agentName: 'tab-t3' }).peer.paneId, 't2');
  assert.deepEqual(sends, []);
});

test('An ordinary shell cannot auto-pair; explicit peer kind still supports managed scripts', () => {
  const { client, sends } = fixture({ self: terminal('t1', 'zsh', 'idle', { status: null }) });
  assert.equal(client.review({ pane: 't2' }).reason, 'PEER_KIND_REQUIRED');
  assert.equal(client.status({ pane: 't2', peerKind: 'codex' }).peer.paneId, 't2');
  assert.deepEqual(sends, []);
});

test('An unavailable process identity cannot be used as a live peer', () => {
  const { client, sends } = fixture({ peers: [terminal('t2', 'codex', 'idle', { pid: undefined })] });
  assert.equal(client.review().reason, 'CORE_TERMINAL_UNAVAILABLE');
  assert.deepEqual(sends, []);
});

test('Switching to a branch on the same commit invalidates read-only approval', () => {
  const { client, runner, sends } = fixture({ transcript: 'REVIEW_ID: branch\nVERDICT: APPROVE' });
  const git = runner.git;
  runner.git = (args, opts) =>
    args.includes('--abbrev-ref')
      ? { status: 0, stdout: sends.length ? 'other\n' : 'main\n', stderr: '' }
      : git(args, opts);
  const result = client.review({ reviewId: 'branch' });
  assert.equal(result.reason, 'REVIEWER_MUTATED_WORKSPACE');
  assert.equal(result.mutationDetails.branchChanged, true);
  assert.equal(result.ok, false);
});

test('A new turn between the final lookup and delivery never validates an unrelated approval', () => {
  const { client, sends } = fixture({
    transcript: 'REVIEW_ID: raced\nVERDICT: APPROVE',
    onSend(peer) {
      return ok({
        started: true,
        status: 'idle',
        turn: peer.turn + 1,
        wait: { terminal: peer.address, turn: peer.turn + 2, status: 'idle', reason: 'status', ended: true },
      });
    },
  });
  const result = client.review({ reviewId: 'raced' });
  assert.equal(result.reason, 'DELIVERY_TURN_CHANGED');
  assert.equal(result.promptState, 'unconfirmed');
  assert.equal(result.ok, false);
  assert.equal(sends.length, 1);
});

test('A Core peer must still be the same process when reading its answer', () => {
  const { client, sends } = fixture({
    transcript: 'HANDOFF_ID: changed\nSTATUS: READY_FOR_REVIEW',
    onSend(peer) {
      peer.pid++;
    },
  });
  const result = client.delegate({ task: 'code', handoffId: 'changed' });
  assert.equal(result.reason, 'CORE_PEER_CHANGED');
  assert.equal(result.promptState, 'sent');
  assert.equal(result.ok, false);
  assert.equal(sends.length, 1);
});

test('An explicit false agent report cannot be treated as an idle target', () => {
  const { client, sends } = fixture({ peers: [terminal('t2', 'codex', 'idle', { reported: false })] });
  assert.equal(client.review({ pane: 't2' }).reason, 'CORE_AGENT_UNREPORTED');
  assert.deepEqual(sends, []);
});

test('A dead client releases its slot on the next attempt without blocking independent terminals', async () => {
  const { spawnSync } = await import('node:child_process');
  const { withPeerLock } = await import('./peer-lock.mjs');
  const source = new URL('./peer-lock.mjs', import.meta.url).href;
  const peer = { paneId: 'test-' + process.pid, createdMs: Date.now() };
  const child = () =>
    spawnSync(
      process.execPath,
      [
        '--input-type=module',
        '-e',
        'import {withPeerLock} from ' +
          JSON.stringify(source) +
          ';\n' +
          'const r=withPeerLock(' +
          JSON.stringify(peer) +
          ',()=>process.exit(42));\n' +
          'process.exit(r.reason==="PEER_IN_FLIGHT"?43:44);',
      ],
      { timeout: 3000 },
    );
  const first = child();
  assert.equal(first.status, 42);
  const result = withPeerLock(peer, () => {
    assert.equal(child().status, 43);
    return withPeerLock({ ...peer, paneId: peer.paneId + '-other' }, () => 'other idle');
  });
  assert.equal(result, 'other idle');
  assert.throws(
    () =>
      withPeerLock(peer, () => {
        throw new Error('cancelled');
      }),
    /cancelled/,
  );
  assert.equal(
    withPeerLock(peer, () => true),
    true,
  );
});

test('Recovery on a non-regular report returns JSON without waiting for a writer', async () => {
  const { spawnSync } = await import('node:child_process');
  const { fileURLToPath } = await import('node:url');
  const script = fileURLToPath(new URL('./herdr-review-loop.mjs', import.meta.url));
  const run = spawnSync(process.execPath, [script, 'parse-verdict', '--review-id', 'bad-path', '--report-file', '.'], {
    env: { PATH: '/nonexistent' },
    encoding: 'utf8',
    timeout: 2500,
  });
  assert.equal(run.status, 1);
  const result = JSON.parse(run.stdout);
  assert.equal(result.reason, 'IO_FAILED');
  assert.equal(result.reviewId, 'bad-path');
});

test('Read-only recovery preserves identity when the terminal can no longer be reached', () => {
  const { client, sends } = fixture();
  const result = client.parseHandoff({ handoffId: 'hnd-123', reportFile: '/reports/lost.md', pane: 't9' });
  assert.equal(result.ok, false);
  assert.equal(result.handoffId, 'hnd-123');
  assert.equal(result.reportFile, '/reports/lost.md');
  assert.deepEqual(sends, []);
});
