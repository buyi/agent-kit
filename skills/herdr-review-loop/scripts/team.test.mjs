import assert from 'node:assert/strict';
import fs from 'node:fs';
import os from 'node:os';
import path from 'node:path';
import { execFileSync } from 'node:child_process';
import test from 'node:test';
import { defaultRunner } from './herdr-review-loop.mjs';
import { withPeerLock } from './peer-lock.mjs';
import { teamCli } from './team.mjs';
import { snapshot, withBudget } from './team-core.mjs';

const json = value => ({status:0,stdout:JSON.stringify(value),stderr:''});
const roleNames = ['ui','qa','review','dev'];
const issue = {id:'SAVE',severity:'P1',detail:'Save is missing on mobile'};

function fixture(t) {
  const home = fs.realpathSync(fs.mkdtempSync(path.join(os.tmpdir(),'team-')));
  t.after(() => fs.rmSync(home,{recursive:true,force:true}));
  const repo = path.join(home,'repo');
  fs.mkdirSync(repo);
  const file = path.join(home,'profile.json');
  const cfg = {repo,space:'space',tab:'tab',branch:'main',core:'fixture',roles:{}};
  const peers = {};
  const children = [];
  for (const [i,role] of roleNames.entries()) {
    const terminal = 'ttest'+i;
    const argv = role === 'review'
      ? ['codex','--no-daemon','-s','read-only','-a','never','-c','model_reasoning_effort="xhigh"']
      : ['agy','--dangerously-skip-permissions'];
    cfg.roles[role] = {terminal,pane:role,title:role,createdMs:100+i};
    children.push({type:'block',id:role,title:role,content:{terminal}});
    peers[role] = {address:terminal,state:'live',created_ms:100+i,cwd:repo,pid:40+i,reported:true,
      turn:10+i,labels:{'herdr.space':cfg.space,'herdr.tab':cfg.tab},
      foreground:{argv,name:argv[0],pid:i+80,cwd:repo},
      status:{state:'idle',app:role === 'review' ? 'codex':'antigravity'}};
  }
  fs.writeFileSync(file,JSON.stringify(cfg));
  const layout = {spaces:[{id:cfg.space,folder:repo,tabs:[{id:cfg.tab,root:{type:'split',children}}]}]};
  const h = {home,repo,file,cfg,peers,children,layout,now:1,branch:'main',head:'a'.repeat(40),delta:'',
    staged:'', sent:[],focused:[],term:'',core:cfg.core,commands:[],appTab:cfg.tab};
  const find = terminal => Object.values(peers).find(p => p.address === terminal);
  const runner = { ...defaultRunner(), home, now:() => h.now, sleep:ms => { h.now+=ms; },
    git(args) {
      assert.equal(args[0],'--no-optional-locks');
      const value = {
        'rev-parse':args[2]==='--show-toplevel' ? repo : args[2]==='--absolute-git-dir' ? path.join(repo,'.git') : h.head,
        'symbolic-ref':h.branch, diff:args.includes('--cached') ? h.staged:h.delta, 'ls-files':'',
      }[args[1]];
      assert.notEqual(value,undefined);
      return {status:0,stdout:value};
    },
    app(args) {
      if (args[0]==='status') return json({space:cfg.space,tab:h.appTab,focused_pane:h.focused.at(-1),overlays:[],errors:[]});
      assert.deepEqual(args.slice(0,2),['do','pane.focus']);
      const role = JSON.parse(args[2]).pane;
      h.focused.push(role);
      if (!h.keepDone) peers[role].status.state='idle';
      return json({ok:true});
    },
    hc(args,opts) {
      h.commands.push(args[0]);
      assert.ok(opts.timeoutMs>0);
      if (args[0]==='server') return json({core:{id:h.core}});
      if (args[0]==='connect') {
        assert.equal(JSON.parse(opts.input).method,'doc.get');
        return json({result:{value:layout}});
      }
      if (args[0]==='get') return json(find(args.at(-1)));
      if (args[0]==='read') {
        assert.equal(args.at(-1),peers.review.address);
        return json({text:h.term});
      }
      assert.deepEqual(args.slice(0,6),['send','--json','--if','idle','--wait','--timeout']);
      assert.equal(args.at(-3),'--');
      const text = args.at(-1);
      const meta = JSON.parse(text.split('\n')[0].slice(6));
      const {role,id,build,round,reportFile} = meta;
      const target = peers[role];
      assert.equal(args.at(-2),target.address);
      assert.equal(target.status.state,'idle');
      h.sent.push({...meta,text});
      const turn = target.turn++;
      const reject = h.fix && round===1;
      if (role==='review') {
        h.term = ['• BEGIN '+id,reject ? 'REJECT\nP1 SAVE app:1 save button missing':'APPROVE\nSUMMARY Verified both devices','END '+id].join('\n');
      } else {
        const base = {role,id,build,summary:'verified on iPhone',evidence:'screenshot 431',issues:[]};
        const report = role==='dev'
          ? {...base,build:'V2',status:'READY',changes:'Show save',checks:'PASS',instructions:'Open save'}
          : {...base,status:reject && role==='ui' ? 'FAIL':'PASS',issues:reject && role==='ui' ? [issue]:[],planned:2,executed:2};
        if (role==='dev' && !meta.phase) h.delta+='change';
        const result = meta.phase==='prepare'
          ? {...base,status:'BASELINE',build:'V1',instructions:'Use fixture build V1'}
          : meta.phase==='sync' ? {...base,status:'SYNCED'} : report;
        if (meta.device==='real' && !meta.phase && ['ui','qa'].includes(role)) {
          result.androidDevice={kind:'real',model:'Fixture Phone',os:'Android 15',proof:'ADB fixture screenshot /tmp/'+id+'.png'};
        }
        fs.writeFileSync(reportFile,JSON.stringify(result),{flag:'wx'});
      }
      const response = {started:true,turn,status:'idle',wait:{terminal:target.address,reason:'status',
        status:'idle',turn:target.turn,ended:true}};
      return h.onSend?.(meta,response) ?? json(response);
    },
  };
  h.cli = (...args) => teamCli([...args,'--config',file],runner);
  h.run = (...args) => h.cli('run','--task','Save','--build','V1',...args);
  return h;
}

function preset(t) {
  const h=fixture(t);
  h.cfg.p0p1={task:'P0/P1',focus:Object.fromEntries([...roleNames,'prepare','sync'].map(k=>[k,'work-'+k]))};
  fs.writeFileSync(h.file,JSON.stringify(h.cfg));
  return h;
}

test('p0p1 verifies the main package, hands off scoped tasks, syncs only after verified fixes',t=>{
  const h=preset(t);
  h.fix=true;
  assert.equal(h.cli('p0p1','--dry-run').promptState,'not_sent');
  assert.deepEqual(h.sent,[]);
  assert.equal(h.cli('p0p1','--platform','ios').reason,'ANDROID_REAL_ONLY');
  assert.equal(h.cli('p0p1','--device','emulator').reason,'ANDROID_REAL_ONLY');
  const r=h.cli('p0p1','--platform','android','--device','real');
  assert.ok(h.sent.every(s=>s.device==='real' && s.platform==='android'));
  assert.equal(r.status,'APPROVE');
  assert.deepEqual(r.steps.map(s=>s.status),['BASELINE','FAIL','PASS','REJECT','READY','PASS','PASS','APPROVE','SYNCED']);
  assert.deepEqual(h.sent.map(s=>s.phase??s.role),['prepare','ui','qa','review','dev','ui','qa','review','sync']);
  for (const s of h.sent) assert.ok(s.text.includes('work-'+(s.phase??s.role)));
  assert.ok(h.sent[1].text.includes(r.steps[0].file));
  assert.ok(h.sent[2].text.includes(r.steps[0].file));
  assert.equal(h.sent.at(-1).role,'ui');
  assert.ok(h.sent.at(-1).text.includes(r.steps[7].file));
});

test('p0p1 leaves the table alone for no fixes, blocked review, or an unverified package',t=>{
  const h=preset(t);
  assert.equal(h.cli('p0p1').status,'APPROVE');
  assert.deepEqual(h.sent.map(s=>s.phase??s.role),['prepare','ui','qa','review']);
  h.delta='unrelated';
  assert.equal(h.cli('p0p1').reason,'MAIN_NOT_CLEAN');
  h.delta='';
  h.onSend=({reportFile,phase,build})=>{
    if (phase==='prepare') {
      const report=JSON.parse(fs.readFileSync(reportFile));
      fs.writeFileSync(reportFile,JSON.stringify({...report,build}));
    }
  };
  assert.equal(h.cli('p0p1').reason,'INVALID_REPORT');
  assert.equal(h.sent.length,5);
});

test('preview is read-only even for a done agent, branch and busy errors are both visible',t => {
  const h=fixture(t);
  h.peers.ui.status.state='done';
  h.peers.qa.status.state='working';
  h.branch='topic';
  assert.deepEqual(h.cli('check').blockers,['BRANCH_REQUIRED main','qa working']);
  assert.equal(h.run('--dry-run').promptState,'not_sent');
  assert.equal(h.run().status,'BLOCKED');
  assert.equal(h.cli('status').status,'NO_RUN');
  assert.deepEqual(h.focused,[]);
  assert.deepEqual(h.sent,[]);
  assert.equal(fs.existsSync(path.join(h.home,'.local')),false);
});

test('strict flags and IDs prevent accidental launches',t => {
  const h=fixture(t);
  for (const args of [['--task','Other'],['--dryrun'],['--dry-run=false'],['--max-rounds','4'],
    ['--timeout-ms','-1'],['--qa','line\nbreak'],['--config','/tmp/other'],['--ui','']]) {
    assert.equal(h.run(...args).ok,false);
  }
  assert.equal(h.cli('run','--task','test','--build','实际构建号').reason,'INVALID_BUILD');
  assert.equal(h.cli('resume','--run-id','../x').reason,'INVALID_RUN_ID');
  assert.deepEqual(h.commands,[]);
});

test('a one-round Android retest enforces real-device proof without dispatching fixes or table sync', t => {
  const h = fixture(t);
  const flags = ['--platform','android','--device','real','--max-rounds','1'];
  for (const args of [['--device','real'], ['--platform','android'], ['--platform','ios','--device','real'],
    ['--platform','android','--device','emulator']]) {
    assert.equal(h.run(...args).reason, 'ANDROID_REAL_ONLY');
  }
  assert.deepEqual(h.commands, []);
  h.delta = 'local repair';
  h.fix = true;
  const preview = h.run(...flags, '--dry-run');
  assert.deepEqual(preview.sequence, ['ui','qa','review']);
  assert.equal(preview.device, 'real');
  assert.deepEqual(h.sent, []);
  const real = h.run(...flags);
  assert.equal(real.status, 'REJECT');
  assert.deepEqual(h.sent.map(s => s.role), ['ui','qa','review']);
  assert.ok(h.sent.every(s => s.platform === 'android' && s.device === 'real'));
  const guard = fixture(t);
  guard.onSend = ({ reportFile }) => {
    const data = JSON.parse(fs.readFileSync(reportFile));
    delete data.androidDevice;
    fs.writeFileSync(reportFile,JSON.stringify(data));
  };
  assert.equal(guard.run(...flags).reason, 'ANDROID_PHYSICAL_EVIDENCE_REQUIRED');
  assert.deepEqual(guard.sent.map(s => s.role), ['ui']);
});

test('pinned Core, labels, command permissions and terminal creation must all match',t => {
  const h=fixture(t);
  h.core='other';
  assert.equal(h.run().reason,'CORE_CHANGED');
  h.core=h.cfg.core;
  h.layout.spaces[0].tabs[0].id='another';
  assert.equal(h.run().reason,'TAB_CHANGED');
  h.layout.spaces[0].tabs[0].id=h.cfg.tab;
  h.children[0].title='qa';
  assert.equal(h.run().reason,'PANE_CHANGED');
  h.children[0].title='ui';
  h.peers.qa.labels['herdr.tab']='other';
  assert.equal(h.run().reason,'TERMINAL_CHANGED');
  h.peers.qa.labels['herdr.tab']=h.cfg.tab;
  h.peers.ui.created_ms++;
  assert.equal(h.run().reason,'TERMINAL_CHANGED');
  h.peers.ui.created_ms--;
  h.peers.dev.foreground.name='zsh';
  assert.equal(h.run().reason,'WRONG_AGENT');
  h.peers.dev.foreground.name='agy';
  h.peers.review.foreground.argv.push('--dangerously-bypass-approvals-and-sandbox');
  assert.equal(h.run().reason,'REVIEW_NOT_READ_ONLY');
  h.cfg.roles.ui.terminal=h.cfg.roles.dev.terminal;
  fs.writeFileSync(h.file,JSON.stringify(h.cfg));
  assert.equal(h.run().reason,'DUPLICATE_ROLE');
  assert.deepEqual(h.sent,[]);
});

test('one run delivers distinct UI and QA instructions, then repairs and retests both with fresh IDs',t => {
  const h=fixture(t);
  h.fix=true;
  h.peers.ui.status.state='done';
  const result=h.run('--ui','pathA','--qa','suiteB');
  assert.equal(result.status,'APPROVE');
  assert.deepEqual(h.focused,['ui']);
  assert.deepEqual(result.steps.map(s=>s.status),['FAIL','PASS','REJECT','READY','PASS','PASS','APPROVE']);
  assert.deepEqual(h.sent.map(m=>m.build),['V1','V1','V1','V1','V2','V2','V2']);
  assert.equal(new Set(h.sent.map(m=>m.id)).size,7);
  assert.match(h.sent[0].text,/pathA/);
  assert.doesNotMatch(h.sent[0].text,/suiteB/);
  assert.match(h.sent[1].text,/suiteB/);
  assert.doesNotMatch(h.sent[1].text,/pathA/);
  assert.ok(h.sent[2].text.includes(result.steps[0].file) && h.sent[2].text.includes(result.steps[1].file));
  assert.ok(h.sent[4].text.includes(result.steps[3].file));
  assert.equal(fs.statSync(result.directory).mode & 0o077,0);
  assert.equal(h.cli('resume','--run-id',result.runId).reason,'RUN_FINISHED');
  assert.deepEqual(h.cli('status'),result);
});

test('a peer already reserved by ordinary review cannot be addressed by team',t => {
  const h=fixture(t);
  const {terminal,createdMs}=h.cfg.roles.dev;
  const result=withPeerLock({paneId:terminal,createdMs},h.run);
  assert.equal(result.reason,'PEER_IN_FLIGHT');
  assert.deepEqual(h.sent,[]);
  assert.equal(h.cli('status').status,'NO_RUN');
});

test('an unseen pane cannot be sent input, resume once viewing is possible',t => {
  const h=fixture(t);
  h.peers.ui.status.state='done';
  h.appTab='other';
  const result=h.run();
  assert.equal(result.reason,'VIEW_REQUIRED');
  assert.equal(result.promptState,'not_sent');
  assert.deepEqual(h.focused,[]);
  h.appTab='tab';
  h.keepDone=true;
  assert.equal(h.cli('resume','--run-id',result.runId).reason,'VIEW_REQUIRED');
  assert.deepEqual(h.sent,[]);
  h.keepDone=false;
  assert.equal(h.cli('resume','--run-id',result.runId).status,'APPROVE');
});

test('a send timeout survives restart and a second run cannot duplicate the pending developer job',t => {
  const h=fixture(t);
  h.fix=true;
  h.onSend=({role})=>{ if (role==='dev') return {timedOut:true}; };
  const first=h.run();
  assert.equal(first.reason,'TIMEOUT');
  assert.equal(first.promptState,'unconfirmed');
  assert.equal(first.pending.role,'dev');
  assert.equal(h.run().blockers[0],'RUN_IN_PROGRESS '+first.runId);
  assert.equal(h.cli('resume','--run-id','0000000000000000').reason,'RUN_ID_MISMATCH');
  assert.equal(h.cli('resume','--run-id',first.runId).status,'APPROVE');
  assert.equal(h.sent.filter(s=>s.role==='dev').length,1);
});

test('an unconfirmed send without a new turn or report never retries or guesses',t => {
  const h=fixture(t);
  h.onSend=({role,reportFile})=>{
    fs.unlinkSync(reportFile);
    h.peers[role].turn--;
    return {timedOut:true};
  };
  const run=h.run();
  assert.equal(h.cli('resume','--run-id',run.runId).reason,'AWAITING_TURN');
  h.peers.ui.turn++;
  assert.equal(h.cli('resume','--run-id',run.runId).reason,'MISSING_REPORT');
  assert.equal(h.cli('abandon','--run-id',run.runId).status,'ABANDONED');
  assert.equal(h.cli('resume','--run-id',run.runId).reason,'RUN_FINISHED');
  assert.equal(h.sent.length,1);
});

test('a changed peer or intervening human turn blocks the next prompt',t => {
  for (const [key,reason] of [['pid','PROCESS_CHANGED'],['turn','TURN_CHANGED']]) {
    const h=fixture(t);
    h.onSend=()=>{ h.peers.dev[key]++; };
    const result=h.run();
    assert.equal(result.reason,reason);
    assert.equal(h.cli('resume','--run-id',result.runId).reason,'CONFLICT_REQUIRES_ABANDON');
    assert.equal(h.sent.length,1);
  }
});

test('a mismatch between delivery and wait never advances',t => {
  const h=fixture(t);
  h.onSend=(_,response)=>{ response.wait.terminal=h.peers.dev.address; };
  const result=h.run();
  assert.equal(result.reason,'TERMINAL_MISMATCH');
  assert.equal(h.cli('status').recovery,'abandon');
  assert.equal(h.cli('resume','--run-id',result.runId).reason,'CONFLICT_REQUIRES_ABANDON');
  assert.equal(h.sent.length,1);
});

test('Git branch, staged and worktree changes in a read-only phase block review',t => {
  for (const [key,reason] of [['branch','GIT_BASE_CHANGED'],['staged','GIT_BASE_CHANGED'],
    ['head','GIT_BASE_CHANGED'],['delta','WORKTREE_CHANGED']]) {
    const h=fixture(t);
    h.onSend=()=>{ h[key]+='altered'; };
    const result=h.run();
    assert.equal(result.reason,reason);
    assert.equal(h.sent.length,1);
  }
});

test('a later agent cannot swap the prior validated report or redirect an incoming receipt',t => {
  const h=fixture(t);
  h.onSend=({role,reportFile})=>{
    if (role==='qa') {
      const ui=h.cli('status').steps[0];
      fs.writeFileSync(ui.file,'{}');
    }
  };
  assert.equal(h.run().reason,'EVIDENCE_CHANGED');
  assert.equal(h.sent.length,2);
  const other=fixture(t);
  other.onSend=({reportFile})=>{
    fs.renameSync(reportFile,reportFile+'.old');
    fs.symlinkSync(reportFile+'.old',reportFile);
  };
  assert.equal(other.run().reason,'ELOOP');
  assert.equal(other.sent.length,1);
});

test('a planning timeout cannot fall through to send and a completed turn after deadline is recoverable',t=>{
  const h=fixture(t);
  h.peers.ui.status.state='done';
  h.keepDone=true;
  const result=h.run('--timeout-ms','1000');
  assert.equal(result.reason,'TIMEOUT');
  assert.equal(result.promptState,'not_sent');
  assert.equal(h.sent.length,0);
  h.keepDone=false;
  h.onSend=()=>{ h.now+=2000; };
  const late=h.cli('resume','--run-id',result.runId);
  assert.equal(late.reason,'TIMEOUT');
  assert.equal(late.pending.role,'ui');
  h.onSend=null;
  assert.equal(h.cli('resume','--run-id',result.runId).status,'APPROVE');
  assert.equal(h.sent.length,3);
});

test('snapshot detects edits of the same untracked path, including an ignored file boundary',t=>{
  const h=fixture(t);
  const git=(...args)=>execFileSync('git',['-c','core.hooksPath=/dev/null','-c','commit.gpgSign=false',
    '-c','user.email=test@example.invalid','-c','user.name=Test',...args],{cwd:h.repo});
  git('init','-q');
  git('config','--local','core.excludesFile','/dev/null');
  fs.writeFileSync(path.join(h.repo,'.gitignore'),'out\n');
  git('add','--','.gitignore');
  git('commit','-qm','Fixture');
  const capture=()=>snapshot(withBudget(defaultRunner(),10000),h.repo);
  const before=capture();
  const file=path.join(h.repo,'local.js');
  fs.writeFileSync(file,'aa');
  const added=capture();
  assert.notEqual(added.diffHash,before.diffHash);
  fs.writeFileSync(file,'bb');
  const changed=capture();
  assert.notEqual(changed.diffHash,added.diffHash);
  fs.writeFileSync(path.join(h.repo,'out'),'artifact');
  assert.deepEqual(capture(),changed);
  git('add','--','local.js');
  assert.notEqual(capture().stagedHash,before.stagedHash);
});

test('Android-only acceptance refuses absent or emulator evidence before review and never syncs',t=>{
  for (const mode of ['missing','virtual','invalid-kind']) {
    const h=preset(t);
    h.onSend=({role,phase,reportFile})=>{
      if (role!=='ui' || phase) return;
      const r=JSON.parse(fs.readFileSync(reportFile));
      if (mode==='missing') delete r.androidDevice;
      if (mode==='virtual') r.androidDevice.model='sdk_gphone64_arm64';
      if (mode==='invalid-kind') r.androidDevice.kind='emulator';
      fs.writeFileSync(reportFile,JSON.stringify(r));
    };
    const result=h.cli('p0p1','--platform','android','--device','real');
    assert.equal(result.reason,'ANDROID_PHYSICAL_EVIDENCE_REQUIRED');
    assert.deepEqual(h.sent.map(s=>s.phase??s.role),['prepare','ui']);
  }
});
