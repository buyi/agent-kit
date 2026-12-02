#!/usr/bin/env node
// Steady-state CPU/rAF collector. Device navigation belongs to the existing controller.
import { execFileSync } from 'node:child_process';
import { createRequire } from 'node:module';
import { mkdir, writeFile, open } from 'node:fs/promises';
import { resolve, join } from 'node:path';
import { fileURLToPath } from 'node:url';
import { parseArgs } from 'node:util';
import { randomUUID } from 'node:crypto';
import { summarizeProfile, summarizeFrames } from './summary.mjs';

const help = `Usage:
  node capture.mjs --mode android --serial SERIAL --package PACKAGE --out NEW_DIR
    [--socket webview_devtools_remote_PID] [--target-id ID | --url-match TEXT]
  node capture.mjs --mode headless --url URL --out NEW_DIR [--chrome PATH]
  Options: --seconds 15 (1..60), --warmup 2 (headless only), --trace
  Dependencies: LOOPIT_PERF_NODE_DIR points to a tools dir containing package.json
  and node_modules/ws (Android), node_modules/playwright (headless).
  Emits capture-ready before the observation window. Does not click, reload or reset Android.
  --trace enables a separate Chrome trace; use a dedicated pass if it conflicts with Perfetto.`;
const { values: a } = parseArgs({ options: {
  mode: { type: 'string' }, serial: { type: 'string' }, package: { type: 'string' },
  socket: { type: 'string' }, 'target-id': { type: 'string' }, 'url-match': { type: 'string' },
  url: { type: 'string' }, out: { type: 'string' }, chrome: { type: 'string' },
  seconds: { type: 'string', default: '15' }, warmup: { type: 'string', default: '2' },
  trace: { type: 'boolean', default: false }, help: { type: 'boolean', default: false },
} });
if (a.help) { console.log(help); process.exit(0); }
const seconds = Number(a.seconds), warmup = Number(a.warmup);
if (!['android', 'headless'].includes(a.mode) || !a.out || !Number.isFinite(seconds)
  || seconds < 1 || seconds > 60 || !Number.isFinite(warmup) || warmup < 0 || warmup > 60) {
  throw new Error(help);
}
if (a.mode === 'android' && (!a.serial || !a.package)) throw new Error('Android needs serial and package');
if (a.mode === 'headless' && !a.url) throw new Error('headless needs url');
const requireTool = createRequire(join(resolve(process.env.LOOPIT_PERF_NODE_DIR ||
  fileURLToPath(new URL('..', import.meta.url))), 'package.json'));
const out = resolve(a.out);
await mkdir(out, { recursive: false, mode: 0o700 });
const save = (name, value) => writeFile(join(out, name), JSON.stringify(value, null, 2) + '\n', { mode: 0o600 });
const sleep = ms => new Promise(r => setTimeout(r, ms));
function deadline(promise, ms, label) {
  let timer;
  return Promise.race([promise, new Promise((_, reject) => {
    timer = setTimeout(() => reject(new Error(`Timeout: ${label}`)), ms);
  })]).finally(() => clearTimeout(timer));
}
const adb = (...args) => execFileSync('adb', ['-s', a.serial, ...args], {
  encoding: 'utf8', timeout: 20000, maxBuffer: 8 * 1024 * 1024,
}).trim();

class RawCDP {
  constructor(ws) {
    this.ws = ws; this.id = 0; this.pending = new Map(); this.listeners = new Map();
    ws.on('message', data => {
      const m = JSON.parse(String(data));
      if (m.id && this.pending.has(m.id)) {
        const p = this.pending.get(m.id); this.pending.delete(m.id); clearTimeout(p.timer);
        if (m.error) p.reject(new Error(`${p.method}: ${m.error.message}`));
        else p.resolve(m.result || {});
      } else if (m.method) {
        for (const fn of this.listeners.get(m.method) || []) fn(m.params || {});
      }
    });
    const rejectPending = () => {
      for (const p of this.pending.values()) { clearTimeout(p.timer); p.reject(new Error('CDP disconnected')); }
      this.pending.clear();
    };
    ws.on('close', rejectPending); ws.on('error', rejectPending);
  }
  send(method, params = {}) {
    const id = ++this.id;
    return new Promise((resolve, reject) => {
      const timer = setTimeout(() => { this.pending.delete(id); reject(new Error(`Timeout: ${method}`)); }, 20000);
      this.pending.set(id, { resolve, reject, timer, method });
      this.ws.send(JSON.stringify({ id, method, params }), error => {
        if (error) { clearTimeout(timer); this.pending.delete(id); reject(error); }
      });
    });
  }
  on(event, fn) {
    const list = this.listeners.get(event) || []; list.push(fn); this.listeners.set(event, list);
  }
  async detach() { this.ws.terminate(); }
}

let cdp, browser, port, profiling = false, tracing = false, metricsEnabled = false;
let windowTimer;
const key = '__loopit_perf_' + randomUUID().replaceAll('-', '');
const meta = { schema_version: 1, mode: a.mode, host_started_utc: new Date().toISOString(),
  seconds, source: a.mode === 'android' ? 'device-webview' : 'desktop-headless',
  status: 'incomplete', gaps: [], cleanup: [], instrumentation: ['CPU Profiler 1000us', 'rAF', 'Long Tasks'],
  clock_domains: ['host UTC', 'CDP profile monotonic microseconds', 'document performance milliseconds'],
  coverage: 'Selected target default JS context; workers/OOPIF and native/ART stacks not collected.' };
const evaluate = async expression => {
  const r = await cdp.send('Runtime.evaluate', { expression, returnByValue: true });
  if (r.exceptionDetails) throw new Error('Runtime.evaluate raised an exception');
  return r.result?.value;
};
let interrupted = false, interruptWait;
const signalHandler = () => { interrupted = true; interruptWait?.(); };
process.on('SIGINT', signalHandler); process.on('SIGTERM', signalHandler);
try {
  if (a.mode === 'android') {
    const probeFile = join(out, 'device.json');
    execFileSync('python3', [fileURLToPath(new URL('android_probe.py', import.meta.url)),
      'probe', '--serial', a.serial, '--package', a.package, '--out', probeFile],
      { timeout: 260000, stdio: ['ignore', 'pipe', 'pipe'] });
    const { readFile } = await import('node:fs/promises');
    const probe = JSON.parse(await readFile(probeFile, 'utf8'));
    if (interrupted) throw new Error('Interrupted during probe');
    const candidates = probe.owned_socket_candidates;
    const socket = a.socket || (candidates.length === 1 ? candidates[0] : undefined);
    if (!socket || !candidates.includes(socket)) {
      throw new Error('No unique verified app-owned WebView socket; inspect device.json. Nonstandard sockets need manual ownership validation and a custom adapter.');
    }
    meta.serial = a.serial; meta.package = a.package; meta.socket = socket;
    port = adb('forward', 'tcp:0', `localabstract:${socket}`);
    if (!/^\d+$/.test(port)) throw new Error('adb did not return allocated port');
    const response = await fetch(`http://127.0.0.1:${port}/json/list`, { signal: AbortSignal.timeout(10000) });
    if (!response.ok) throw new Error(`Target discovery HTTP ${response.status}`);
    const targets = await response.json();
    // Raw URLs may contain credentials. Keep discovery details only in this private run.
    await save('targets.json', targets);
    const matches = targets.filter(t => t.type === 'page' && t.webSocketDebuggerUrl &&
      (!a['target-id'] || t.id === a['target-id']) && (!a['url-match'] || t.url.includes(a['url-match'])));
    if (matches.length !== 1) throw new Error(`Expected one target; got ${matches.length}. Supply target-id or url-match from targets.json.`);
    const target = matches[0], wsURL = new URL(target.webSocketDebuggerUrl);
    wsURL.hostname = '127.0.0.1'; wsURL.port = port;
    if (wsURL.protocol !== 'ws:') throw new Error('Expected local WebSocket transport');
    meta.target = { id: target.id, url: target.url, title: target.title };
    const WebSocket = requireTool('ws');
    const ws = new WebSocket(wsURL, { handshakeTimeout: 10000 });
    cdp = new RawCDP(ws);
    await deadline(new Promise((r, j) => { ws.once('open', r); ws.once('error', j); }), 12000, 'CDP open');
  } else {
    const { chromium } = requireTool('playwright');
    browser = await chromium.launch({ headless: true, ...(a.chrome ? { executablePath: a.chrome } : {}) });
    const context = await browser.newContext({ viewport: { width: 390, height: 844 } });
    const page = await context.newPage();
    await page.goto(a.url, { waitUntil: 'domcontentloaded', timeout: 30000 });
    await sleep(warmup * 1000);
    cdp = await context.newCDPSession(page);
    meta.target = { url: page.url() }; meta.viewport = { width: 390, height: 844 }; meta.warmup_seconds = warmup;
    meta.gaps.push('Desktop headless environment; not Android WebView or device GPU evidence.');
  }
  // Bound even Playwright CDPSession sends, including abrupt disconnections.
  const sendOriginal = cdp.send.bind(cdp);
  cdp.send = (method, params) => deadline(sendOriginal(method, params), 25000, method);
  if (interrupted) throw new Error('Interrupted during connection');
  await cdp.send('Runtime.enable');
  meta.page = await evaluate(`({url:location.href,userAgent:navigator.userAgent,timeOrigin:performance.timeOrigin,
    visibility:document.visibilityState,width:innerWidth,height:innerHeight,dpr:devicePixelRatio})`);
  if (meta.page.visibility !== 'visible') throw new Error('Selected target is hidden; foreground the actual game before measuring');
  await cdp.send('Profiler.enable');
  await cdp.send('Profiler.setSamplingInterval', { interval: 1000 });
  try {
    await cdp.send('Performance.enable'); metricsEnabled = true;
    await save('metrics-before.json', await cdp.send('Performance.getMetrics'));
  } catch (e) { meta.gaps.push(`Performance metrics unavailable: ${e.message}`); }
  await evaluate(`(() => {
    const s = {start:performance.now(),timeOrigin:performance.timeOrigin,intervals:[],longTasks:[],
      visibility:[{at:performance.now(),state:document.visibilityState}],supported:PerformanceObserver.supportedEntryTypes || []};
    let last, id, observer, failsafe;
    const tick = t => { if(last !== undefined) s.intervals.push(t-last); last=t; id=requestAnimationFrame(tick); };
    const changed = () => s.visibility.push({at:performance.now(),state:document.visibilityState});
    document.addEventListener('visibilitychange', changed);
    if(s.supported.includes('longtask')) { observer=new PerformanceObserver(list => {
      for(const x of list.getEntries()) s.longTasks.push({start:x.startTime,duration:x.duration});
    }); observer.observe({type:'longtask',buffered:false}); }
    id=requestAnimationFrame(tick);
    s.stop=()=> { clearTimeout(failsafe); cancelAnimationFrame(id); document.removeEventListener('visibilitychange',changed);
      if(observer) { for(const x of observer.takeRecords()) s.longTasks.push({start:x.startTime,duration:x.duration}); observer.disconnect(); }
      s.end=performance.now(); delete s.stop; delete globalThis[${JSON.stringify(key)}]; return s; };
    globalThis[${JSON.stringify(key)}]=s;
    failsafe=setTimeout(()=>s.stop?.(), ${(seconds + 60) * 1000});
  })()`);
  let traceComplete;
  if (a.trace) {
    traceComplete = new Promise(r => cdp.on('Tracing.tracingComplete', r));
    await cdp.send('Tracing.start', { transferMode: 'ReturnAsStream', streamFormat: 'json',
      categories: 'devtools.timeline,v8,blink.user_timing,disabled-by-default-devtools.timeline' });
    tracing = true; meta.instrumentation.push('Chrome Tracing');
  }
  await cdp.send('Profiler.start'); profiling = true;
  if (interrupted) throw new Error('Interrupted during setup');
  meta.ready_host_utc = new Date().toISOString();
  console.log(JSON.stringify({ event: 'capture-ready', source: meta.source, out, seconds }));
  await Promise.race([new Promise(r => { windowTimer = setTimeout(r, seconds * 1000); }), new Promise((_, reject) => {
    interruptWait = () => reject(new Error('Interrupted'));
  })]);
  const { profile } = await cdp.send('Profiler.stop'); profiling = false;
  await save('cpu.cpuprofile', profile);
  const frames = await evaluate(`globalThis[${JSON.stringify(key)}]?.stop()`);
  if (!frames) throw new Error('Observation context was destroyed/navigated; use a new run');
  await save('web-observations.json', frames);
  if (metricsEnabled) await save('metrics-after.json', await cdp.send('Performance.getMetrics'));
  if (tracing) {
    await cdp.send('Tracing.end'); tracing = false;
    const result = await deadline(traceComplete, 30000, 'Tracing.tracingComplete');
    if (!result.stream) throw new Error('Chrome trace did not return a stream');
    const f = await open(join(out, 'chrome-trace.json'), 'wx', 0o600);
    try {
      const end = Date.now() + 60000;
      while (true) {
        if (Date.now() > end) throw new Error('Trace stream drain exceeded 60s');
        const chunk = await cdp.send('IO.read', { handle: result.stream, size: 1024 * 1024 });
        await f.write(Buffer.from(chunk.data, chunk.base64Encoded ? 'base64' : 'utf8'));
        if (chunk.eof) break;
      }
    } finally { await f.close(); await cdp.send('IO.close', { handle: result.stream }); }
    if (result.dataLossOccurred) meta.gaps.push('Chrome trace reported data loss.');
  }
  const summary = { cpu: summarizeProfile(profile), raf: summarizeFrames(frames),
    long_tasks: { supported: frames.supported.includes('longtask'), count: frames.longTasks.length,
      total_ms: frames.longTasks.reduce((s, t) => s + t.duration, 0) } };
  await save('summary.json', summary);
  if (summary.cpu.sample_count === 0) meta.gaps.push('CPU profiler returned no samples.');
  if (summary.raf.sample_count === 0) meta.gaps.push('No rAF intervals observed.');
  if (frames.visibility.some(v => v.state !== 'visible')) meta.gaps.push('Page visibility changed; do not treat rAF as a valid foreground performance baseline.');
  meta.status = meta.gaps.some(g => !g.startsWith('Desktop headless')) ? 'partial' : 'collected';
} catch (e) {
  meta.status = 'failed'; meta.error = e.message; process.exitCode = 1;
} finally {
  clearTimeout(windowTimer);
  const cleanup = async (name, fn) => {
    try { await fn(); meta.cleanup.push({ name, ok: true }); }
    catch (e) { meta.cleanup.push({ name, ok: false, error: e.message }); }
  };
  if (signalHandler) { process.off('SIGINT', signalHandler); process.off('SIGTERM', signalHandler); }
  if (cdp) {
    if (profiling) await cleanup('stop-owned-profiler', async () => save('partial.cpuprofile', (await cdp.send('Profiler.stop')).profile));
    if (tracing) await cleanup('end-owned-tracing', () => cdp.send('Tracing.end'));
    await cleanup('remove-observer', () => evaluate(`globalThis[${JSON.stringify(key)}]?.stop()`));
    await cleanup('detach', () => cdp.detach());
  }
  if (browser) await cleanup('close-owned-headless', () => deadline(browser.close(), 15000, 'browser close'));
  if (port && /^\d+$/.test(port)) await cleanup('remove-owned-forward', async () => adb('forward', '--remove', `tcp:${port}`));
  meta.host_finished_utc = new Date().toISOString();
  await save('capture.json', meta);
  console.log(JSON.stringify({ status: meta.status, out, error: meta.error, gaps: meta.gaps, cleanup: meta.cleanup }));
}
