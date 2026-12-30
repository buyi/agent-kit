import test from 'node:test';
import assert from 'node:assert/strict';
import { createHcTransport, isLocalAddress } from './hc-transport.mjs';

const settled = {
  children: [],
  ended: true,
  exit_code: null,
  reason: 'status',
  signal: null,
  status: 'idle',
  terminal: 't2',
  turn: 1,
};
const sent = { started: true, status: 'idle', turn: 0, wait: settled };

function mock(json, overrides = {}) {
  const calls = [];
  const hc = createHcTransport({
    hc(args, options) {
      calls.push({ args, options });
      return { status: 0, stdout: JSON.stringify(json), stderr: '', ...overrides };
    },
  });
  return { hc, calls };
}

function fails(result, status = 'ERROR') {
  assert.equal(result.ok, false);
  assert.equal(result.status, status);
  assert.match(result.reason, /^[A-Z][A-Z0-9_]*$/);
  assert.equal(typeof result.error, 'string');
  assert.ok(result.error.length);
}

test('preserves compact and full terminal metadata, and decodes history text once', () => {
  const terminals = [
    { address: 't1', agent: 'agy', cwd: '/tmp/repo1', name: 'dev', state: 'live', status: 'idle', turn: 1 },
  ];
  const terminal = {
    address: 't2',
    argv: ['codex'],
    cwd: '/tmp/repo1',
    foreground: { cwd: '/private/tmp/repo1' },
    created_ms: 1234,
    status: { app: 'codex', state: 'idle' },
    labels: { 'herdr.space': 's1', 'herdr.tab': 'a2' },
    name: 'review',
    state: 'live',
    turn: 1,
  };
  const text = 'ready\n{"verdict":"pass"}\n';
  const list = mock({ hidden_finished: 0, terminals });
  const get = mock(terminal);
  const read = mock({ complete: true, how: 'history', text });
  assert.deepEqual(list.hc.list(), { ok: true, terminals });
  assert.deepEqual(get.hc.get('t2'), { ok: true, terminal });
  assert.deepEqual(read.hc.read('t2', 250), { ok: true, text });
  assert.deepEqual(list.calls[0].args, ['ls', '--json']);
  assert.deepEqual(get.calls[0].args, ['get', '--json', 't2']);
  assert.deepEqual(read.calls[0].args, ['read', '--json', '--lines', '250', 't2']);
});

test('sends a single literal prompt and waits for a new turn with a bounded watchdog', () => {
  const { hc, calls } = mock(sent);
  const text = '--force\n"hello" $HOME';
  assert.deepEqual(hc.send('t2', text, 2001), { ok: true, status: 'idle', turn: 1 });
  assert.deepEqual(calls, [
    {
      args: ['send', '--json', '--if', 'idle', '--wait', '--timeout', '3', '--', 't2', text],
      options: { timeoutMs: 2001 },
    },
  ]);
  const wait = mock({ ...settled, status: 'done' });
  assert.deepEqual(wait.hc.wait('t2', 500), { ok: true, status: 'done', turn: 1 });
  assert.deepEqual(wait.calls, [{ args: ['wait', '--json', '--timeout', '1', 't2'], options: { timeoutMs: 500 } }]);
});

test('rejects selectors, remote addresses and invalid bounds before invoking hc', () => {
  const { hc, calls } = mock(sent);
  assert.ok(isLocalAddress('t1ac'));
  for (const id of ['t', 'host/t2', 't2@host', '--all', 't2\n', 't2,t1', null, ['t2']]) {
    assert.equal(isLocalAddress(id), false);
    fails(hc.get(id));
    fails(hc.read(id, 10));
    fails(hc.wait(id, 1000));
    fails(hc.send(id, 'review', 1000));
  }
  for (const ms of [undefined, 0, -1, Infinity, NaN, '1']) {
    fails(hc.send('t2', 'review', ms));
    fails(hc.wait('t2', ms));
  }
  fails(hc.read('t2', 0));
  for (const prompt of [undefined, '', '  ', 'a\0b']) fails(hc.send('t2', prompt, 1000));
  assert.deepEqual(calls, []);
});

test('malformed output and mismatched addresses cannot yield data', () => {
  fails(mock({ terminals: {} }).hc.list());
  fails(mock({ terminals: [null] }).hc.list());
  fails(mock({ address: 't1' }).hc.get('t2'));
  fails(mock({ text: [] }).hc.read('t2', 100));
  for (const stdout of ['', 'unexpected', 'null', '[]', '{}']) {
    fails(mock(null, { stdout }).hc.send('t2', 'review', 1000));
  }
});

test('exit zero alone never proves that a send started or settled, and never triggers a retry', () => {
  for (const [response, status] of [
    [{ ...sent, started: false, turn: 1, wait: { ...settled, ended: false, reason: 'not_started' } }, 'STALLED'],
    [{ ...sent, wait: { ...settled, ended: false, reason: 'timeout', status: 'working', turn: 0 } }, 'TIMEOUT'],
    [{ ...sent, started: false }, 'ERROR'],
    [{ ...sent, status: 'error' }, 'ERROR'],
    [{ ...sent, turn: 1 }, 'ERROR'],
    [{ ...sent, turn: null }, 'ERROR'],
    [{ ...sent, wait: { ...settled, status: 'blocked' } }, 'BLOCKED'],
    [{ ...sent, wait: { ...settled, terminal: 't3' } }, 'ERROR'],
  ]) {
    const { hc, calls } = mock(response);
    fails(hc.send('t2', 'review', 1000), status);
    assert.equal(calls.length, 1);
  }
});

test('requires an unambiguous completed wait for the requested terminal', () => {
  for (const fields of [
    { reason: 'message' },
    { reason: 'exit' },
    { reason: 'unknown' },
    { status: 'working' },
    { exit_code: 0 },
    { signal: 'SIGTERM' },
    { status: 'error' },
    { ended: false },
    { terminal: 't3' },
    { turn: -1 },
    { turn: '1' },
  ]) {
    fails(mock({ ...settled, ...fields }).hc.wait('t2', 1000));
  }
});

test('preserves CLI failure categories even on nonzero exits or a killed process', () => {
  for (const [kind, code, expected] of [
    ['status_mismatch', 10, 'BUSY'],
    ['blocked', 9, 'BLOCKED'],
    ['not_found', 3, 'ERROR'],
  ]) {
    const response = { error: { kind, message: 'rejected', hint: 'nothing was typed' } };
    fails(mock(response, { status: code }).hc.send('t2', 'review', 1000), expected);
  }
  fails(mock(sent, { timedOut: true, status: null, error: 'ETIMEDOUT' }).hc.send('t2', 'review', 1000), 'TIMEOUT');
  fails(mock(sent, { stdout: '', stderr: JSON.stringify(sent) }).hc.send('t2', 'review', 1000));
  fails(
    mock(sent, { status: 10, stdout: '', stderr: '{"error":{"kind":"status_mismatch"}}' }).hc.send(
      't2',
      'review',
      1000,
    ),
    'BUSY',
  );
  fails(mock(sent, { status: 1 }).hc.send('t2', 'review', 1000));
  fails(mock(sent, { error: 'spawn failed' }).hc.send('t2', 'review', 1000));
});
