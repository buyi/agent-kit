import test from 'node:test';
import assert from 'node:assert/strict';
import cp from 'node:child_process';
import fs from 'node:fs';
import os from 'node:os';
import path from 'node:path';
import { fileURLToPath } from 'node:url';
import {
  buildReviewPrompt,
  buildDelegatePrompt,
  capOutputEnvelope,
  createReviewLoopClient,
  joinTopology,
  parseBoundMarker,
  sanitizeNeutralQaText,
  selectPeerFromTopology,
} from './herdr-review-loop.mjs';

const SAMPLE_WORKSPACES = [
  { workspace_id: 'w1', label: 'leap_loopit_rn' },
  { workspace_id: 'w5', label: 'Giddy' },
];

const SAMPLE_TABS = [
  { tab_id: 'w1:t0', workspace_id: 'w1', label: '对标', number: 32 },
  { tab_id: 'w5:t6', workspace_id: 'w5', label: '精简', number: 6 },
  { tab_id: 'w5:t7', workspace_id: 'w5', label: '全局掌控', number: 7 },
];

const SAMPLE_AGENTS = [
  {
    pane_id: 'w1:p0',
    tab_id: 'w1:t0',
    workspace_id: 'w1',
    agent: 'codex',
    agent_status: 'idle',
    cwd: '/repo/leap_loopit_rn',
    focused: false,
  },
  {
    pane_id: 'w5:p6',
    tab_id: 'w5:t6',
    workspace_id: 'w5',
    agent: 'codex',
    agent_status: 'idle',
    cwd: '/repo/Giddy',
    focused: false,
  },
  {
    pane_id: 'w5:p7',
    tab_id: 'w5:t7',
    workspace_id: 'w5',
    agent: 'agy',
    agent_status: 'working',
    cwd: '/repo/Giddy',
    focused: true,
  },
];

function makeMockRunner({
  workspaces = SAMPLE_WORKSPACES,
  tabs = SAMPLE_TABS,
  agents = SAMPLE_AGENTS,
  getStatusByPane = {},
  promptHandler = null,
  readByPane = {},
  files = {},
  gitStatusSeq = [' M apps/foo.kt\n'],
  gitHeadSeq = ['aaaa1111bbbb2222'],
  gitDiffSeq = ['diff --git a/apps/foo.kt b/apps/foo.kt\n+val x = 1\n'],
  randomBitValue = 0,
} = {}) {
  let clock = 1_766_546_400_000;
  let gitStatusIdx = 0;
  let gitHeadIdx = 0;
  let gitDiffIdx = 0;
  const herdrCalls = [];
  const memFiles = { ...files };

  return {
    herdrCalls,
    memFiles,
    herdr(args) {
      herdrCalls.push(args);
      const key = args.slice(0, 2).join(' ');
      if (key === 'workspace list') {
        return { status: 0, stdout: JSON.stringify({ result: { workspaces } }), stderr: '' };
      }
      if (key === 'tab list') {
        return { status: 0, stdout: JSON.stringify({ result: { tabs } }), stderr: '' };
      }
      if (key === 'agent list') {
        return { status: 0, stdout: JSON.stringify({ result: { agents } }), stderr: '' };
      }
      if (key === 'agent get') {
        const pane = args[2];
        const st = typeof getStatusByPane[pane] === 'function'
          ? getStatusByPane[pane]()
          : (getStatusByPane[pane] || agents.find((a) => a.pane_id === pane)?.agent_status || 'idle');
        const ag = agents.find((a) => a.pane_id === pane)?.agent || 'codex';
        return { status: 0, stdout: JSON.stringify({ result: { agent: { pane_id: pane, agent: ag, agent_status: st } } }), stderr: '' };
      }
      if (key === 'agent prompt') {
        if (promptHandler) return promptHandler(args, memFiles);
        return { status: 0, stdout: JSON.stringify({ result: { agent: { pane_id: args[2], agent_status: 'idle' } } }), stderr: '' };
      }
      if (key === 'agent wait') {
        clock += 500;
        return { status: 0, stdout: JSON.stringify({ result: { agent: { pane_id: args[2], agent_status: 'idle' } } }), stderr: '' };
      }
      if (key === 'agent read') {
        const pane = args[2];
        const out = typeof readByPane[pane] === 'function' ? readByPane[pane]() : (readByPane[pane] || '');
        return { status: 0, stdout: out, stderr: '' };
      }
      return { status: 1, stdout: '', stderr: `unexpected herdr args: ${args.join(' ')}` };
    },
    git(args) {
      if (args[0] === 'rev-parse' && args[1] === '--show-toplevel') return { status: 0, stdout: '/repo/Giddy\n', stderr: '' };
      if (args[0] === 'rev-parse' && args[1] === '--abbrev-ref') return { status: 0, stdout: 'main\n', stderr: '' };
      if (args[0] === 'rev-parse' && args[1] === '--short') {
        const cur = gitHeadSeq[Math.min(gitHeadIdx, gitHeadSeq.length - 1)];
        return { status: 0, stdout: `${cur.slice(0, 8)}\n`, stderr: '' };
      }
      if (args[0] === 'rev-parse' && args[1] === 'HEAD') {
        const cur = gitHeadSeq[Math.min(gitHeadIdx++, gitHeadSeq.length - 1)];
        return { status: 0, stdout: `${cur}\n`, stderr: '' };
      }
      if (args[0] === 'status') {
        const cur = gitStatusSeq[Math.min(gitStatusIdx++, gitStatusSeq.length - 1)];
        return { status: 0, stdout: cur, stderr: '' };
      }
      if (args[0] === 'diff') {
        const cur = gitDiffSeq[Math.min(gitDiffIdx++, gitDiffSeq.length - 1)];
        return { status: 0, stdout: cur, stderr: '' };
      }
      if (args[0] === 'diff-tree') return { status: 0, stdout: 'apps/foo.kt\n', stderr: '' };
      return { status: 0, stdout: '', stderr: '' };
    },
    readFile(p) {
      return Object.prototype.hasOwnProperty.call(memFiles, p) ? memFiles[p] : null;
    },
    writeFile(p, content) {
      memFiles[p] = content;
    },
    sleep(ms) {
      clock += ms;
    },
    now() {
      return clock;
    },
    randomBit() {
      return randomBitValue;
    },
  };
}

test('3-way join resolves sibling peer symmetrically (agy -> codex and codex -> agy) and never crosses workspaces', () => {
  const enriched = joinTopology({ workspaces: SAMPLE_WORKSPACES, tabs: SAMPLE_TABS, agents: SAMPLE_AGENTS });

  // AGY (w5:p7) auto-finds Codex (w5:p6, tab 精简), NOT w1:p0
  const fromAgy = selectPeerFromTopology(enriched, {
    env: { HERDR_ENV: '1', HERDR_WORKSPACE_ID: 'w5', HERDR_PANE_ID: 'w5:p7' },
  });
  assert.equal(fromAgy.ok, true);
  assert.equal(fromAgy.peer.paneId, 'w5:p6');
  assert.equal(fromAgy.peer.tabLabel, '精简');
  assert.equal(fromAgy.peer.agent, 'codex');

  // Codex (w5:p6) symmetrically auto-finds AGY (w5:p7, tab 全局掌控)
  const fromCodex = selectPeerFromTopology(enriched, {
    env: { HERDR_ENV: '1', HERDR_WORKSPACE_ID: 'w5', HERDR_PANE_ID: 'w5:p6' },
  });
  assert.equal(fromCodex.ok, true);
  assert.equal(fromCodex.peer.paneId, 'w5:p7');
  assert.equal(fromCodex.peer.tabLabel, '全局掌控');
  assert.equal(fromCodex.peer.agent, 'agy');

  // Explicit --tab 精简 works
  const byTab = selectPeerFromTopology(enriched, {
    env: { HERDR_ENV: '1', HERDR_WORKSPACE_ID: 'w5', HERDR_PANE_ID: 'w5:p7' },
    tab: '精简',
  });
  assert.equal(byTab.ok, true);
  assert.equal(byTab.peer.paneId, 'w5:p6');
});

test('selectPeerFromTopology fails closed on self-pane, ambiguous peers, and missing peers', () => {
  const extraTabs = [...SAMPLE_TABS, { tab_id: 'w5:t8', workspace_id: 'w5', label: '精简2', number: 8 }];
  const extraAgents = [
    ...SAMPLE_AGENTS,
    { pane_id: 'w5:p8', tab_id: 'w5:t8', workspace_id: 'w5', agent: 'codex', agent_status: 'idle', cwd: '/repo/Giddy' },
  ];
  const enriched = joinTopology({ workspaces: SAMPLE_WORKSPACES, tabs: extraTabs, agents: extraAgents });

  const selfErr = selectPeerFromTopology(enriched, {
    env: { HERDR_ENV: '1', HERDR_WORKSPACE_ID: 'w5', HERDR_PANE_ID: 'w5:p7' },
    pane: 'w5:p7',
  });
  assert.equal(selfErr.ok, false);
  assert.equal(selfErr.reason, 'TARGET_IS_SELF_PANE');

  const ambig = selectPeerFromTopology(enriched, {
    env: { HERDR_ENV: '1', HERDR_WORKSPACE_ID: 'w5', HERDR_PANE_ID: 'w5:p7' },
  });
  assert.equal(ambig.ok, false);
  assert.equal(ambig.reason, 'AMBIGUOUS_PEER');
  assert.equal(ambig.candidates.length, 2);

  const missing = selectPeerFromTopology(enriched, {
    env: { HERDR_ENV: '1', HERDR_WORKSPACE_ID: 'w5', HERDR_PANE_ID: 'w5:p7' },
    tab: 'nonexistent',
  });
  assert.equal(missing.ok, false);
  assert.equal(missing.reason, 'NO_MATCHING_PEER');
});

test('refuses execution when HERDR_ENV != 1', () => {
  const runner = makeMockRunner();
  const client = createReviewLoopClient({ runner, env: {} });
  const res = client.resolve();
  assert.equal(res.ok, false);
  assert.equal(res.reason, 'NOT_IN_HERDR');
});

test('assign --role random strictly splits 1 Developer + 1 Verifier for both coin-flip outcomes', () => {
  const env = { HERDR_ENV: '1', HERDR_WORKSPACE_ID: 'w5', HERDR_PANE_ID: 'w5:p7' };

  const c0 = createReviewLoopClient({ runner: makeMockRunner({ randomBitValue: 0 }), env, reportDir: '/tmp/test-hrl' });
  const a0 = c0.assign({ role: 'random', dryRun: true });
  assert.equal(a0.ok, true);
  assert.equal(a0.selfRole, 'developer');
  assert.equal(a0.developer.paneId, 'w5:p7');
  assert.equal(a0.verifier.paneId, 'w5:p6');

  const c1 = createReviewLoopClient({ runner: makeMockRunner({ randomBitValue: 1 }), env, reportDir: '/tmp/test-hrl' });
  const a1 = c1.assign({ role: 'random', dryRun: true });
  assert.equal(a1.ok, true);
  assert.equal(a1.selfRole, 'verifier');
  assert.equal(a1.developer.paneId, 'w5:p6');
  assert.equal(a1.verifier.paneId, 'w5:p7');
});

test('parseBoundMarker ignores prompt echo and prior-round APPROVE, matching only exact REVIEW_ID tail', () => {
  const promptText = buildReviewPrompt({
    reviewId: 'rev-20261224-r2-beef',
    reportFile: '/tmp/herdr-review/rev-20261224-r2-beef.md',
    round: 2,
    maxRounds: 3,
    gitSnap: {
      repoRoot: '/repo/Giddy',
      branch: 'main',
      headShort: 'a0c3c2e5',
      dirty: true,
      trackedModified: ['apps/foo.kt'],
      untrackedFiles: [],
      commitChangedFiles: [],
    },
  });

  // 1. Prompt echo alone + stale round-1 APPROVE MUST NOT produce APPROVE for round 2
  const staleTerminal = [
    'REVIEW_ID: rev-20261224-r1-aaaa',
    'VERDICT: APPROVE',
    '--- next turn ---',
    promptText,
    'Still investigating...',
  ].join('\n');
  const staleParsed = parseBoundMarker(staleTerminal, {
    idKey: 'REVIEW_ID',
    expectedId: 'rev-20261224-r2-beef',
    verdictKey: 'VERDICT',
    allowedValues: ['APPROVE', 'REJECT'],
  });
  assert.equal(staleParsed.value, null);

  // 2. Real round-2 final lines with ANSI codes match strictly
  const freshTerminal = `${staleTerminal}\n\x1b[32mREVIEW_ID: rev-20261224-r2-beef\x1b[0m\n**VERDICT: REJECT**\n`;
  const freshParsed = parseBoundMarker(freshTerminal, {
    idKey: 'REVIEW_ID',
    expectedId: 'rev-20261224-r2-beef',
    verdictKey: 'VERDICT',
    allowedValues: ['APPROVE', 'REJECT'],
  });
  assert.equal(freshParsed.matchedId, true);
  assert.equal(freshParsed.value, 'REJECT');
});

test('review refuses submission when peer is busy or blocked', () => {
  const env = { HERDR_ENV: '1', HERDR_WORKSPACE_ID: 'w5', HERDR_PANE_ID: 'w5:p7' };

  const busyClient = createReviewLoopClient({
    runner: makeMockRunner({ getStatusByPane: { 'w5:p6': 'working' } }),
    env,
  });
  const busyRes = busyClient.review({ round: 1 });
  assert.equal(busyRes.ok, false);
  assert.equal(busyRes.reason, 'PEER_WORKING');

  const blockedClient = createReviewLoopClient({
    runner: makeMockRunner({ getStatusByPane: { 'w5:p6': 'blocked' } }),
    env,
  });
  const blockedRes = blockedClient.review({ round: 1 });
  assert.equal(blockedRes.ok, false);
  assert.equal(blockedRes.reason, 'PEER_BLOCKED');
});

test('review reads report file preferentially, enforces prompt --wait, and flags reviewer workspace mutations', () => {
  const env = { HERDR_ENV: '1', HERDR_WORKSPACE_ID: 'w5', HERDR_PANE_ID: 'w5:p7' };

  // Clean APPROVE via report file
  const runnerClean = makeMockRunner({
    promptHandler(args, memFiles) {
      assert.ok(args.includes('--wait'), 'MUST pass --wait to herdr agent prompt');
      memFiles['/tmp/hrl-r1.md'] = '# Review\nNo P0/P1 found.\n\nREVIEW_ID: rev-fixed-r1\nVERDICT: APPROVE\n';
      return { status: 0, stdout: JSON.stringify({ result: { agent: { pane_id: 'w5:p6', agent_status: 'idle' } } }), stderr: '' };
    },
  });
  const cleanClient = createReviewLoopClient({ runner: runnerClean, env });
  const cleanRes = cleanClient.review({ reviewId: 'rev-fixed-r1', reportFile: '/tmp/hrl-r1.md' });
  assert.equal(cleanRes.ok, true);
  assert.equal(cleanRes.verdict, 'APPROVE');
  assert.equal(cleanRes.reportSource, 'report_file');
  assert.equal(cleanRes.workspaceMutated, false);

  // Reviewer illegally mutated tracked file -> ERROR REVIEWER_MUTATED_WORKSPACE even if VERDICT=APPROVE
  const runnerMutated = makeMockRunner({
    gitStatusSeq: [' M apps/foo.kt\n', ' M apps/foo.kt\n M apps/bar.kt\n'],
    promptHandler(_args, memFiles) {
      memFiles['/tmp/hrl-r2.md'] = 'REVIEW_ID: rev-fixed-r2\nVERDICT: APPROVE\n';
      return { status: 0, stdout: JSON.stringify({ result: { agent: { pane_id: 'w5:p6', agent_status: 'idle' } } }), stderr: '' };
    },
  });
  const mutatedClient = createReviewLoopClient({ runner: runnerMutated, env });
  const mutatedRes = mutatedClient.review({ reviewId: 'rev-fixed-r2', reportFile: '/tmp/hrl-r2.md' });
  assert.equal(mutatedRes.ok, false);
  assert.equal(mutatedRes.status, 'ERROR');
  assert.equal(mutatedRes.reason, 'REVIEWER_MUTATED_WORKSPACE');
  assert.equal(mutatedRes.workspaceMutated, true);
});

test('review waits out AGY background-idle lag until report file arrives', () => {
  // Codex (w5:p6) sends review to AGY (w5:p7); AGY reports idle immediately while background task writes report on 2nd poll
  const env = { HERDR_ENV: '1', HERDR_WORKSPACE_ID: 'w5', HERDR_PANE_ID: 'w5:p6' };
  let getCalls = 0;
  const runner = makeMockRunner({
    getStatusByPane: {
      'w5:p7': () => {
        getCalls += 1;
        // call 1 = preflight (idle); call 2 = settle check #1 (idle, no report yet); call 3 = report written!
        if (getCalls === 3) {
          runner.memFiles['/tmp/hrl-agy.md'] = 'P0: none\nREVIEW_ID: rev-agy-1\nVERDICT: APPROVE\n';
        }
        return 'idle';
      },
    },
  });
  const client = createReviewLoopClient({ runner, env });
  const res = client.review({
    reviewId: 'rev-agy-1',
    reportFile: '/tmp/hrl-agy.md',
    agyGraceMs: 10_000,
    agyPollMs: 100,
  });
  assert.equal(res.ok, true);
  assert.equal(res.verdict, 'APPROVE');
  assert.equal(res.reportSource, 'report_file');
});

test('review detects PEER_OUTPUT_FILTERED immediately and continues waiting when codex flickers back to working', () => {
  const env = { HERDR_ENV: '1', HERDR_WORKSPACE_ID: 'w5', HERDR_PANE_ID: 'w5:p7' };

  // 1. Output filter detection (Daybreak message) returns BLOCKED / PEER_OUTPUT_FILTERED without silent UNKNOWN
  const filteredRunner = makeMockRunner({
    readByPane: {
      'w5:p6': 'REVIEW_ID: rev-filt-1\nThis content can’t be shown\nWe take extra care with some cybersecurity requests.\n',
    },
  });
  const filteredRes = createReviewLoopClient({ runner: filteredRunner, env }).review({
    reviewId: 'rev-filt-1',
    reportFile: '/tmp/nonexistent-filt.md',
  });
  assert.equal(filteredRes.ok, false);
  assert.equal(filteredRes.status, 'BLOCKED');
  assert.equal(filteredRes.reason, 'PEER_OUTPUT_FILTERED');

  // 2. Codex flickers idle -> working -> completes with report file
  let getCalls = 0;
  const flickerRunner = makeMockRunner({
    getStatusByPane: {
      'w5:p6': () => {
        getCalls += 1;
        if (getCalls === 1) return 'idle'; // preflight
        if (getCalls === 2) {
          flickerRunner.memFiles['/tmp/hrl-codex-flicker.md'] = 'All good.\nREVIEW_ID: rev-flicker-1\nVERDICT: APPROVE\n';
          return 'working';
        }
        return 'idle';
      },
    },
  });
  const flickerRes = createReviewLoopClient({ runner: flickerRunner, env }).review({
    reviewId: 'rev-flicker-1',
    reportFile: '/tmp/hrl-codex-flicker.md',
    timeoutMs: 30_000,
  });
  assert.equal(flickerRes.ok, true);
  assert.equal(flickerRes.verdict, 'APPROVE');
});

test('delegate enforces HANDOFF_ID, observes diff changes, and blocks empty re-review / maxRounds exceeded', () => {
  const env = { HERDR_ENV: '1', HERDR_WORKSPACE_ID: 'w5', HERDR_PANE_ID: 'w5:p7' };
  const runner = makeMockRunner({
    gitDiffSeq: ['diff1\n', 'diff2-updated\n'],
    promptHandler(_args, memFiles) {
      memFiles['/tmp/hnd-1.md'] = 'Fixed P0-1.\nHANDOFF_ID: hnd-1\nSTATUS: READY_FOR_REVIEW\n';
      return { status: 0, stdout: JSON.stringify({ result: { agent: { pane_id: 'w5:p6', agent_status: 'idle' } } }), stderr: '' };
    },
  });
  const client = createReviewLoopClient({ runner, env });
  const delRes = client.delegate({
    handoffId: 'hnd-1',
    reportFile: '/tmp/hnd-1.md',
    task: 'Fix P0-1',
  });
  assert.equal(delRes.ok, true);
  assert.equal(delRes.handoffStatus, 'READY_FOR_REVIEW');
  assert.equal(delRes.changesObserved, true);

  // maxRounds guard
  const overMax = client.review({ round: 4, maxRounds: 3 });
  assert.equal(overMax.ok, false);
  assert.equal(overMax.reason, 'MAX_ROUNDS_EXCEEDED');

  // Empty re-review guard
  const snapRes = client.status();
  const sameHash = client.review({ round: 2, prevDiffHash: snapRes.git.diffHash });
  assert.equal(sameHash.ok, false);
  assert.equal(sameHash.reason, 'NO_NEW_CHANGES_SINCE_LAST_ROUND');

  // Prompt never includes standalone VERDICT: APPROVE or STATUS: READY_FOR_REVIEW
  const delPrompt = buildDelegatePrompt({
    handoffId: 'hnd-check',
    reportFile: '/tmp/hnd-check.md',
    round: 1,
    maxRounds: 3,
    gitSnap: { repoRoot: '/r', branch: 'main', headShort: '12345678' },
    task: 'demo',
  });
  assert.equal(
    parseBoundMarker(delPrompt, {
      idKey: 'HANDOFF_ID',
      expectedId: 'hnd-check',
      verdictKey: 'STATUS',
      allowedValues: ['READY_FOR_REVIEW', 'BLOCKED'],
    }).value,
    null,
  );
});

test('capOutputEnvelope keeps oversized payloads strictly within 16KB', () => {
  const huge = {
    ok: false,
    status: 'FAIL',
    reason: 'REVIEW_REJECTED_P0_P1',
    reportPreview: 'x'.repeat(50_000),
    terminalTail: 'y'.repeat(20_000),
  };
  const capped = capOutputEnvelope(huge, 16_384);
  assert.ok(Buffer.byteLength(JSON.stringify(capped), 'utf8') <= 16_384);
  assert.equal(capped.truncated, true);
});

test('CLI executes main() even when invoked through a symlinked skill directory', () => {
  const realScript = path.resolve(path.dirname(fileURLToPath(import.meta.url)), 'herdr-review-loop.mjs');
  const tmpDir = fs.mkdtempSync(path.join(os.tmpdir(), 'hrl-symlink-test-'));
  try {
    const linkDir = path.join(tmpDir, 'linked-skill');
    fs.symlinkSync(path.dirname(path.dirname(realScript)), linkDir);
    const linkedScript = path.join(linkDir, 'scripts', 'herdr-review-loop.mjs');
    const res = cp.spawnSync(process.execPath, [linkedScript, '--help'], { encoding: 'utf8' });
    assert.equal(res.status, 0);
    const parsed = JSON.parse(res.stdout);
    assert.equal(parsed.cli, 'herdr-review-loop');
    assert.ok(Array.isArray(parsed.commands) && parsed.commands.length >= 6);
  } finally {
    fs.rmSync(tmpDir, { recursive: true, force: true });
  }
});

test('sanitizeNeutralQaText neutralizes security phrasing while preserving code filenames', () => {
  const input = '检查 audit-bypass-guards.mjs 防止密码学绕过、订单劫持、anti-tamper 与 cryptographic bypass exploit';
  const clean = sanitizeNeutralQaText(input);
  assert.ok(clean.includes('audit-bypass-guards.mjs'), `Filename must stay intact: ${clean}`);
  for (const forbidden of ['密码学', '绕过', '劫持', 'cryptographic', 'exploit', 'anti-tamper']) {
    assert.ok(!clean.toLowerCase().includes(forbidden), `Expected '${forbidden}' neutralized in: ${clean}`);
  }
  const prompt = buildReviewPrompt({
    reviewId: 'rev-qa-1',
    reportFile: '/tmp/rev-qa-1.md',
    round: 1,
    maxRounds: 3,
    gitSnap: { repoRoot: '/r', branch: 'feat', headShort: '12345678', dirty: true, worktreeFiles: [] },
    focus: '核查密码学签名与绕过风险',
    prevFixes: 'Fixed cryptographic hijack',
  });
  assert.ok(prompt.includes('中性 QA 措辞'));
  assert.ok(prompt.includes('先落盘后总结'));
  assert.ok(!prompt.includes('绕过'));
  assert.ok(!prompt.includes('cryptographic'));
});

test('review --fresh-session sends /new before review prompt on codex peer', () => {
  const promptsSent = [];
  const runner = makeMockRunner({
    promptHandler(args, memFiles) {
      promptsSent.push({ paneId: args[2], text: args[3] });
      if (args[3] !== '/new') {
        memFiles['/tmp/rev-fresh.md'] = 'All good\nREVIEW_ID: rev-fresh\nVERDICT: APPROVE\n';
      }
      return { status: 0, stdout: JSON.stringify({ result: { agent: { pane_id: args[2], agent_status: 'idle' } } }), stderr: '' };
    },
  });
  const env = { HERDR_ENV: '1', HERDR_PANE_ID: 'w5:p7', HERDR_WORKSPACE_ID: 'w5' };
  const client = createReviewLoopClient({ runner, env });
  const res = client.review({
    reviewId: 'rev-fresh',
    reportFile: '/tmp/rev-fresh.md',
    round: 2,
    maxRounds: 3,
    freshSession: true,
    focus: '状态机边界检查',
  });
  assert.equal(res.ok, true);
  assert.equal(res.verdict, 'APPROVE');
  assert.equal(promptsSent.length, 2);
  assert.equal(promptsSent[0].text, '/new');
  assert.ok(promptsSent[1].text.includes('REVIEW_ID: rev-fresh'));
});

test('An explicit TUI name, workspace or pane never overrides the caller workspace', () => {
  const agents = SAMPLE_AGENTS.map((a) => ({ ...a, agent_name: a.workspace_id === 'w1' ? 'external' : undefined }));
  const env = { HERDR_ENV: '1', HERDR_WORKSPACE_ID: 'w5', HERDR_PANE_ID: 'w5:p7' };
  const runner = makeMockRunner({ agents });
  const client = createReviewLoopClient({ runner, env });
  for (const selector of [
    { pane: 'w1:p0' },
    { workspace: 'w1' },
    { agentName: 'external' },
    { pane: 'w5:p6', tab: 'unknown' },
  ]) {
    assert.equal(client.review(selector).ok, false);
  }
  assert.equal(
    runner.herdrCalls.some(([kind, action]) => kind === 'agent' && action === 'prompt'),
    false,
  );
});

test('TUI preflight after /new catches an agent that became busy', () => {
  const prompts = [];
  const runner = makeMockRunner({
    getStatusByPane: { 'w5:p6': () => (prompts.length ? 'working' : 'idle') },
    promptHandler(args) {
      prompts.push(args[3]);
      return {
        status: 0,
        stdout: JSON.stringify({ result: { agent: { pane_id: args[2], agent_status: 'idle' } } }),
        stderr: '',
      };
    },
  });
  const env = { HERDR_ENV: '1', HERDR_PANE_ID: 'w5:p7', HERDR_WORKSPACE_ID: 'w5' };
  const res = createReviewLoopClient({ runner, env }).review({ freshSession: true });
  assert.equal(res.reason, 'PEER_WORKING');
  assert.deepEqual(prompts, ['/new']);
});

test('A TUI pane in the same workspace cannot receive a review for a different directory', () => {
  const agents = SAMPLE_AGENTS.map((a) => (a.pane_id === 'w5:p6' ? { ...a, foreground_cwd: '/repo/unrelated' } : a));
  const runner = makeMockRunner({ agents });
  const env = { HERDR_ENV: '1', HERDR_PANE_ID: 'w5:p7', HERDR_WORKSPACE_ID: 'w5' };
  const client = createReviewLoopClient({ runner, env });
  assert.equal(client.review({ pane: 'w5:p6' }).ok, false);
  assert.equal(
    runner.herdrCalls.some(([, action]) => action === 'prompt'),
    false,
  );
});

test('TUI checks the target process, tab and reported directory again before sending', () => {
  const agents = SAMPLE_AGENTS.map((a) => ({ ...a, terminal_id: 'term-' + a.pane_id }));
  const env = { HERDR_ENV: '1', HERDR_PANE_ID: 'w5:p7', HERDR_WORKSPACE_ID: 'w5' };
  for (const change of [
    { terminal_id: 'new' },
    { tab_id: 'another' },
    { foreground_cwd: '/unrelated' },
    { pane_id: 'other' },
  ]) {
    const runner = makeMockRunner({ agents });
    const original = runner.herdr;
    runner.herdr = (args, opts) => {
      if (args[1] !== 'get') return original(args, opts);
      const base = agents.find((a) => a.pane_id === args[2]);
      const agent = args[2] === 'w5:p6' ? { ...base, ...change } : base;
      return { status: 0, stdout: JSON.stringify({ result: { agent } }), stderr: '' };
    };
    assert.equal(createReviewLoopClient({ runner, env }).review({ pane: 'w5:p6' }).ok, false);
    assert.equal(
      runner.herdrCalls.some(([, action]) => action === 'prompt'),
      false,
    );
  }
});

test('A script launched in a different Git project cannot dispatch through inherited TUI identity', () => {
  const runner = makeMockRunner();
  const git = runner.git;
  runner.git = (args, opts) =>
    args.includes('--show-toplevel') ? { status: 0, stdout: '/repo/unrelated', stderr: '' } : git(args, opts);
  const env = { HERDR_ENV: '1', HERDR_PANE_ID: 'w5:p7', HERDR_WORKSPACE_ID: 'w5' };
  const client = createReviewLoopClient({ runner, env, cwd: '/repo/unrelated' });
  assert.equal(client.review({ pane: 'w5:p6' }).reason, 'HERDR_CWD_MISMATCH');
  assert.equal(
    runner.herdrCalls.some(([, action]) => action === 'prompt'),
    false,
  );
});
