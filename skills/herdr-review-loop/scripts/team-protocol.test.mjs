import assert from 'node:assert/strict';
import test from 'node:test';
import { parseTeamReply, teamPrompt } from './team-protocol.mjs';

const id = '0123456789abcdef';
const build = 'v41';
const step = {
  id, role: 'ui', build, round: 2, maxRounds: 3,
  branch: 'fix/layout', head: 'ab'.repeat(20), diffHash: 'cd'.repeat(32),
  task: '验收小屏布局', reportFile: '/tmp/new ui.json',
  inputs: [{ role: 'dev', round: 1, status: 'READY', file: '/tmp/dev.json' }],
};
const issue = { id: 'SMALL_1', severity: 'P1', detail: '320px 下按钮遮挡正文' };
const pass = {
  id, build, role: 'ui', status: 'PASS', issues: [], summary: '小屏布局通过',
  evidence: '320 和 360px 截图见 /tmp/screens', planned: 2, executed: 2,
};
const ready = {
  id, build: 'v42', role: 'dev', status: 'READY', issues: [], summary: '小屏可滚动',
  changes: 'View.tsx 增加滚动容器', instructions: '使用本地 debug 包，320px 下滚到页尾',
  checks: 'PASS', evidence: 'npm test layout 2/2',
};
const reviewStep = { ...step, role: 'review' };
const frame = (body, nonce = id) => ['BEGIN ' + nonce, body, 'END ' + nonce].join('\n');
const approve = frame('APPROVE\nSUMMARY 小屏可滚动');
const review = terminal => parseTeamReply(reviewStep, { terminal, report: null });
const submit = (data, role = 'ui') => parseTeamReply({ ...step, role }, { report: JSON.stringify(data) });

test('prompts identify one step, separate evidence and cannot stand in for a reply', () => {
  for (const role of ['ui', 'qa', 'dev', 'review']) {
    const prompt = teamPrompt({ ...step, role });
    const header = JSON.parse(prompt.split('\n')[0].slice('Giddy '.length));
    assert.equal(header.id, id);
    assert.equal(header.role, role);
    assert.equal(header.build, build);
    assert.ok(prompt.includes(step.inputs[0].file));
    assert.ok(prompt.includes(step.task));
    assert.match(prompt, /AGENTS\.md/);
    if (role === 'review') {
      assert.ok(!prompt.includes(step.reportFile));
      assert.ok(!prompt.includes('BEGIN ' + id) && !prompt.includes('END ' + id));
      assert.throws(() => review(prompt), { code: 'MISSING_REVIEW' });
    } else {
      assert.equal(header.reportFile, step.reportFile);
      assert.throws(() => submit(header, role), { code: 'INVALID_REPORT' });
      assert.throws(() => parseTeamReply({ ...step, role }, { report: null, terminal: approve }),
        { code: 'MISSING_REPORT' });
    }
  }
  const echoed = teamPrompt({ ...reviewStep, task: approve });
  assert.ok(!echoed.includes('BEGIN ' + id) && !echoed.includes('END ' + id));
  assert.throws(() => teamPrompt({ ...step, role: 'constructor' }), { code: 'INVALID_STEP' });
  assert.throws(() => review(''), { code: 'MISSING_REVIEW' });
});

test('UI and QA can pass with minor issues, fail with evidence, or block before any tests', () => {
  for (const role of ['ui', 'qa']) {
    const valid = { ...pass, role, issues: [{ ...issue, severity: 'P3' }] };
    assert.deepEqual(submit(valid, role), valid);
    const fail = { ...pass, role, status: 'FAIL', summary: issue.detail, issues: [issue], executed: 1 };
    assert.deepEqual(submit(fail, role), fail);
    const blocked = { id, role, build, status: 'BLOCKED', issues: [], summary: '无法实测', evidence: '设备离线' };
    assert.deepEqual(submit(blocked, role), blocked);
    assert.equal(submit({ ...blocked, executed: 0, planned: 2 }, role).status, 'BLOCKED');
    assert.throws(() => submit({ ...blocked, planned: 2 }, role), { code: 'INVALID_REPORT' });
  }
});

test('partial real-device QA can support a verified rejection but never a pass', () => {
  const qa = { ...step, role: 'qa', platform: 'android', device: 'real' };
  const evidence = { ...pass, role: 'qa', status: 'FAIL', issues: [issue], planned: 33, executed: 17,
    summary: issue.detail, androidDevice: { kind: 'real', model: 'Pixel 7', os: 'Android 13', proof: 'USB, /tmp/qa/17.png' } };
  const parse = report => parseTeamReply(qa, { report: JSON.stringify(report) });
  assert.deepEqual(parse(evidence), evidence);
  assert.throws(() => parse({ ...evidence, status: 'PASS', issues: [] }), { code: 'INVALID_REPORT' });
  assert.throws(() => parse({ ...evidence, issues: [] }), { code: 'INVALID_REPORT' });
  assert.match(teamPrompt(reviewStep), /独立证实.*打回.*未覆盖仍阻止通过.*复验必须补齐/);
});

test('reports require one exact object bound to role, build, nonce and explicit evidence', () => {
  for (const patch of [
    { id: 'f'.repeat(16) }, { role: 'qa' }, { build: 'v42' }, { summary: '  ' },
    { evidence: null }, { evidence: '' }, { evidence: {} }, { status: 'READY' },
    { evidence: '\u200b' }, { evidence: '...' }, { evidence: 'N/A' }, { evidence: '通过' },
    { approved: true }, { issues: null }, { issues: [null] }, { issues: [issue] },
    { issues: [{ ...issue, severity: 'P0' }] }, { status: 'FAIL' },
    { executed: 0, planned: 0 }, { executed: undefined }, { planned: undefined },
    { executed: 1 }, { planned: 1 }, { executed: '2' }, { executed: 2.5, planned: 2.5 },
    { executed: 1e30, planned: 1e30 }, { executed: -1, planned: -1 },
  ]) assert.throws(() => submit({ ...pass, ...patch }), { code: 'INVALID_REPORT' });

  for (const issues of [
    [issue, { ...issue, id: 'small_1' }], [{ ...issue, id: 'a b' }], [{ ...issue, detail: ' ' }],
    [{ ...issue, severity: 'P4' }], [{ ...issue, status: 'FAIL' }],
  ]) assert.throws(() => submit({ ...pass, status: 'FAIL', issues }), { code: 'INVALID_REPORT' });

  const raw = JSON.stringify(pass);
  for (const report of [
    'null', '[]', 'false', '{', raw + raw, '~~~\n' + raw, pass,
    raw.replace('{', '{"sta\\u0074us":"FAIL",'), raw.replace('{', '{"issues":[{"severity":"P0"}],'),
  ]) assert.throws(() => parseTeamReply(step, { report }), { code: 'INVALID_REPORT' });
  const quoted = { ...pass, evidence: 'log "status":"PASS" in /tmp/results' };
  assert.deepEqual(submit(quoted), quoted);
});

test('developer must deliver a new build with changes, instructions and passing checks', () => {
  assert.deepEqual(submit(ready, 'dev'), ready);
  for (const patch of [
    { build }, { build: ' ' + build }, { build: '' }, { checks: undefined },
    { checks: 'FAIL' }, { checks: true }, { changes: '' }, { instructions: [] },
    { status: 'PASS' }, { evidence: undefined }, { issues: [issue] },
  ]) assert.throws(() => submit({ ...ready, ...patch }, 'dev'), { code: 'INVALID_REPORT' });
  const blocked = {
    id, role: 'dev', status: 'BLOCKED', issues: [issue], build,
    summary: '未能复现', evidence: '320px 下按钮可见',
  };
  assert.deepEqual(submit(blocked, 'dev'), blocked);
  assert.throws(() => submit({ ...blocked, build: 'v42' }, 'dev'), { code: 'INVALID_REPORT' });
});

test('review reads the current terminal frame amid Codex noise and old scrollback', () => {
  const previous = frame('BLOCKED\nSUMMARY 缺报告', '1'.repeat(16));
  const colored = approve.replace('BEGIN', '• \x1b[32mBEGIN\x1b[0m').replaceAll('\n', '\r\n  ');
  assert.deepEqual(review([previous, teamPrompt(reviewStep), colored, '› 继续'].join('\n')),
    { status: 'APPROVE', summary: '小屏可滚动', build, issues: [] });
  assert.deepEqual(review(frame('BLOCKED\nSUMMARY 缺报告')),
    { status: 'BLOCKED', summary: '缺报告', build, issues: [] });
  const body = 'P1 SMALL_1 320px 下按钮遮挡正文\nP0 CRASH 按钮触发崩溃';
  assert.deepEqual(review(frame('REJECT\n' + body)), {
    status: 'REJECT', summary: body, build, issues: [issue, { id: 'CRASH', severity: 'P0', detail: '按钮触发崩溃' }],
  });
});

test('review refuses stale, duplicate, contradictory, incomplete and file replies', () => {
  const stale = approve.replaceAll(id, '1'.repeat(16));
  assert.throws(() => review(stale), { code: 'MISSING_REVIEW' });
  assert.throws(() => parseTeamReply(reviewStep, { report: '{}', terminal: approve }), { code: 'INVALID_REVIEW' });
  for (const output of [
    approve + '\n' + approve, approve + '\n' + stale, approve + '\nREJECT',
    approve.replace('END ' + id, 'END ' + 'a'.repeat(16)), approve.slice(0, -1),
    frame('APPROVE'), frame('APPROVE\nSUMMARY  '), frame('PASS\nSUMMARY 审查通过'),
    frame('APPROVE\nSUMMARY 通过\nREJECT'), frame('APPROVE\nSUMMARY REJECT'),
    frame('APPROVE\nP1 CODE 按钮遮挡'), frame('APPROVE\nSUMMARY P1 CODE 按钮遮挡'),
    frame('BLOCKED\nSUMMARY 缺证据\nAPPROVE'), frame('REJECT\nSUMMARY 通过'),
    frame('REJECT\nP2 MINOR 样式异常'), frame('REJECT\nP0 CRASH'),
    frame('REJECT\nP1 SAME 失败\nP0 SAME 失败'),
  ]) assert.throws(() => review(output), { code: 'INVALID_REVIEW' }, output);
});

test('real device reports distinguish zero emulator inventory from a virtual test target', () => {
  const read = (proof, model = 'Redmi Note 10 Pro') => parseTeamReply(
    { ...step, platform:'android', device:'real' },
    { report:JSON.stringify({ ...pass, androidDevice:{kind:'real',model,os:'Android 13',proof} }) });
  const valid = 'adb devices -l confirmed sole authorized physical device (count=1, 0 emulators): model=M2104K10AC, ro.hardware=mt6893, screenshot /reports/1.png';
  assert.equal(read(valid).status,'PASS');
  for (const proof of ['10 emulators','0 emulator-5554','0 emulators, emulator-5554 selected',
    '0 emulators, ro.kernel.qemu=1', '0 emulators, ro.boot.qemu = true','0 emulators, SDK_GPHONE64_X86']) {
    assert.throws(() => read(proof),{code:'ANDROID_PHYSICAL_EVIDENCE_REQUIRED'});
  }
  assert.throws(() => read(valid,'emulator-5554'),{code:'ANDROID_PHYSICAL_EVIDENCE_REQUIRED'});
});
