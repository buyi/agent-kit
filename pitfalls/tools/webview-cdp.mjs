#!/usr/bin/env node
/**
 * webview-cdp —— 把 Chrome DevTools Protocol 接到任意 debuggable Android App 的 WebView 上。
 *
 * 零依赖：只用 Node 18+ 的 fetch 与 Node 22 的全局 WebSocket，不需要 npm install ws。
 *
 * 为什么需要它：第三方 SDK（Google 广告、支付、地图…）自己 new 出来的 WebView，
 * 你的 Kotlin 代码摸不到，native 侧堆再多日志也拿不到 DOM / <video>.error 这种证据。
 * 只要进程里有人调过 WebView.setWebContentsDebuggingEnabled(true)（进程级静态开关），
 * 全进程所有 WebView 都可 inspect —— 包括别人家的。
 *
 * 用法：
 *   webview-cdp list                                   列出所有 WebView（按真实 location.href）
 *   webview-cdp dom  <target> [selector]               打 DOM 树（含矩形 / display / 背景）
 *   webview-cdp media [target]                         打所有 video/audio 状态（含 shadowRoot）
 *   webview-cdp eval <target> '<js>'                   执行任意 JS
 *   webview-cdp shot <target> [out.png]                截该页面（不受宿主遮挡影响）
 *   webview-cdp console <target> [seconds]             实时 tail console
 *
 *   <target> = list 里的序号，或对 location.href 的子串匹配（如 doubleclick / mads/gma）
 *
 * 选项：
 *   --pkg <包名>     默认 com.seedleap.loopitapp
 *   --pid <pid>      直接指定 pid，跳过 pidof
 *   --port <n>       本地转发端口，默认 9333
 *   --serial <s>     多设备时指定 adb -s
 */
import { execFileSync } from 'node:child_process';
import { writeFileSync } from 'node:fs';

// ── 参数 ────────────────────────────────────────────────
const argv = process.argv.slice(2);
const opt = (name, dflt) => {
  const i = argv.indexOf('--' + name);
  if (i === -1) return dflt;
  const v = argv[i + 1];
  argv.splice(i, 2);
  return v;
};
const PKG = opt('pkg', 'com.seedleap.loopitapp');
const PORT = Number(opt('port', '9333'));
const SERIAL = opt('serial', null);
let PID = opt('pid', null);
const [cmd, ...rest] = argv;

const die = (msg) => { console.error('✗ ' + msg); process.exit(1); };

/**
 * adb 包一层：`pidof` 在进程没跑时 exit 1，execFileSync 会抛原始 Error 把栈打一屏。
 * soft=true 时把非零退出降级成空串，由调用方给人话报错。
 */
const adb = (args, soft = false) => {
  try {
    return execFileSync('adb', SERIAL ? ['-s', SERIAL, ...args] : args, {
      encoding: 'utf8', stdio: ['ignore', 'pipe', soft ? 'ignore' : 'pipe'],
    }).trim();
  } catch (e) {
    if (soft) return '';
    die(`adb ${args.join(' ')} 失败：${(e.stderr || e.message).toString().trim().slice(0, 200)}`);
  }
};

// ── 建立隧道 ─────────────────────────────────────────────
// pid → /proc/net/unix 验 socket 存在 → adb forward。
// pid 会随 App 重启变化，所以每次都重新解析，不缓存。
function connectTunnel() {
  if (!PID) {
    PID = adb(['shell', 'pidof', PKG], true).split(/\s+/)[0];
    if (!PID) die(`${PKG} 没在跑（adb shell pidof 无输出）\n` +
        `  → 确认包名：adb shell pm list packages | grep -i <关键词>\n` +
        `  → 或用 --pkg <包名> 指定`);
  }
  const sock = `webview_devtools_remote_${PID}`;
  // /proc/net/unix 里 abstract socket 以 @ 开头显示（实际首字节是 \0）；
  // 查不到 = 这个包没开 setWebContentsDebuggingEnabled（release 包压根不 bind）。
  const unix = adb(['shell', 'cat', '/proc/net/unix']);
  if (!unix.includes('@' + sock)) {
    die(`找不到 @${sock}\n` +
        `  → 该包多半不是 debuggable，或没调用 WebView.setWebContentsDebuggingEnabled(true)\n` +
        `  → 查：adb shell dumpsys package ${PKG} | grep pkgFlags`);
  }
  // 幂等，重复执行安全；adb forward 会随 kill-server / 拔线失效，所以每次都跑一遍。
  adb(['forward', `tcp:${PORT}`, `localabstract:${sock}`]);
  return { pid: PID, sock };
}

// ── CDP 会话 ─────────────────────────────────────────────
class Session {
  constructor(ws) { this.ws = ws; this.id = 0; this.pend = new Map(); this.listeners = []; }
  static async open(target) {
    const ws = new WebSocket(target.webSocketDebuggerUrl);
    await new Promise((res, rej) => { ws.onopen = res; ws.onerror = rej; });
    const s = new Session(ws);
    ws.onmessage = (e) => {
      const m = JSON.parse(e.data);
      if (m.id && s.pend.has(m.id)) { s.pend.get(m.id)(m); s.pend.delete(m.id); }
      else if (m.method) s.listeners.forEach((f) => f(m));
    };
    return s;
  }
  send(method, params = {}) {
    const id = ++this.id;
    return new Promise((res) => { this.pend.set(id, res); this.ws.send(JSON.stringify({ id, method, params })); });
  }
  /** 返回值走 returnByValue，异常转成字符串而不是静默变 undefined。 */
  async eval(expression) {
    const r = await this.send('Runtime.evaluate', { expression, returnByValue: true, awaitPromise: true });
    if (r.result?.exceptionDetails) return '⚠ ' + (r.result.exceptionDetails.exception?.description || r.result.exceptionDetails.text);
    return r.result?.result?.value;
  }
  on(fn) { this.listeners.push(fn); }
  close() { this.ws.close(); }
}

// ── 目标枚举 ─────────────────────────────────────────────
/**
 * ⚠️ /json/list 里的 url/title **不可信**：SDK 用 loadDataWithBaseURL 加载的页面
 * 一律显示成 about:blank。真身只能连上去问 location.href。
 */
async function enumerate() {
  const list = await (await fetch(`http://127.0.0.1:${PORT}/json/list`)).json();
  const out = [];
  for (const t of list) {
    let info = { href: '(unreachable)', vis: '?', w: 0, h: 0, ready: '?' };
    try {
      const s = await Session.open(t);
      info = await s.eval('JSON.stringify({href:location.href,vis:document.visibilityState,w:innerWidth,h:innerHeight,ready:document.readyState})')
        .then((v) => JSON.parse(v));
      s.close();
    } catch { /* 目标可能刚被销毁 */ }
    out.push({ ...t, ...info });
  }
  return out;
}

function pick(targets, sel) {
  if (sel === undefined) die('缺少 <target>（序号或 href 子串），先跑 list');
  if (/^\d+$/.test(sel)) {
    const t = targets[Number(sel)];
    if (!t) die(`序号 ${sel} 越界（共 ${targets.length} 个）`);
    return t;
  }
  const hit = targets.filter((t) => t.href.includes(sel));
  if (!hit.length) die(`没有 href 含 "${sel}" 的目标`);
  if (hit.length > 1) {
    console.error(`⚠ "${sel}" 命中 ${hit.length} 个，取第一个（可见优先）：`);
    hit.forEach((t) => console.error(`    ${t.vis} ${t.w}x${t.h} ${t.href.slice(0, 70)}`));
    return hit.find((t) => t.vis === 'visible' && t.w > 0) || hit[0];
  }
  return hit[0];
}

// ── 页内探针（字符串形式注入，避免序列化闭包）────────────
const PROBE_MEDIA = `(() => {
  const seen = new Set(); const out = [];
  const scan = (root, path) => {
    for (const el of root.querySelectorAll('video,audio')) {
      if (seen.has(el)) continue; seen.add(el);
      out.push({ where: path, tag: el.tagName,
        src: (el.currentSrc || el.src || '').slice(0, 90),
        readyState: el.readyState, networkState: el.networkState,
        paused: el.paused, muted: el.muted, currentTime: el.currentTime, duration: el.duration,
        w: el.videoWidth, h: el.videoHeight,
        errCode: el.error && el.error.code, errMsg: el.error && el.error.message });
    }
    // shadowRoot 里的 media 元素 querySelectorAll 穿不透（lima-video 就藏在这儿）
    for (const el of root.querySelectorAll('*')) if (el.shadowRoot) scan(el.shadowRoot, path + ' > ' + el.tagName.toLowerCase() + '#shadow');
  };
  scan(document, 'document');
  return JSON.stringify(out, null, 2);
})()`;

const probeDom = (selector) => `(() => {
  const root = document.querySelector(${JSON.stringify(selector)});
  if (!root) return 'no match: ' + ${JSON.stringify(selector)};
  const lines = [];
  const walk = (n, d) => {
    if (d > 8) return;
    const b = n.getBoundingClientRect(), s = getComputedStyle(n);
    lines.push('  '.repeat(d) + n.tagName
      + (n.id ? '#' + n.id : '')
      + (n.className && n.className.toString ? '.' + n.className.toString().trim().split(/\\s+/)[0].slice(0, 28) : '')
      + '  [' + (b.x|0) + ',' + (b.y|0) + ' ' + (b.width|0) + 'x' + (b.height|0) + ']'
      + '  ' + s.display
      + (s.visibility !== 'visible' ? ' vis=' + s.visibility : '')
      + (s.opacity !== '1' ? ' op=' + s.opacity : '')
      + (s.backgroundColor !== 'rgba(0, 0, 0, 0)' ? ' bg=' + s.backgroundColor : '')
      + (n.tagName === 'IMG' ? ' src=' + (n.currentSrc || '').slice(0, 50) : ''));
    for (const k of n.children) walk(k, d + 1);
    if (n.shadowRoot) { lines.push('  '.repeat(d + 1) + '#shadow-root'); for (const k of n.shadowRoot.children) walk(k, d + 2); }
  };
  walk(root, 0);
  return lines.join('\\n');
})()`;

// ── 子命令 ───────────────────────────────────────────────
const CMDS = {
  async list(targets) {
    console.log(`# ${PKG} pid=${PID}  port=${PORT}  共 ${targets.length} 个 WebView\n`);
    targets.forEach((t, i) => {
      const flag = t.vis === 'visible' && t.w > 0 ? '●' : '○';
      console.log(`[${i}] ${flag} ${t.vis.padEnd(7)} ${String(t.w + 'x' + t.h).padEnd(9)} ${t.ready.padEnd(11)} ${t.href.slice(0, 90)}`);
    });
    console.log('\n● = 可见且有尺寸（多半是用户正在看的那个）');
  },
  async eval(targets) {
    const t = pick(targets, rest[0]);
    const expr = rest.slice(1).join(' ');
    if (!expr) die("缺少 JS 表达式，例：webview-cdp eval mads/gma 'document.title'");
    const s = await Session.open(t);
    const v = await s.eval(expr);
    console.log(typeof v === 'string' ? v : JSON.stringify(v, null, 2));
    s.close();
  },
  async dom(targets) {
    const t = pick(targets, rest[0]);
    const s = await Session.open(t);
    console.log(`# ${t.href.slice(0, 90)}\n`);
    console.log(await s.eval(probeDom(rest[1] || 'body')));
    s.close();
  },
  async media(targets) {
    const cands = rest[0] ? [pick(targets, rest[0])] : targets;
    for (const t of cands) {
      const s = await Session.open(t);
      const v = await s.eval(PROBE_MEDIA);
      s.close();
      if (v && v !== '[]') { console.log(`\n# ${t.vis} ${t.w}x${t.h}  ${t.href.slice(0, 80)}`); console.log(v); }
    }
  },
  async shot(targets) {
    const t = pick(targets, rest[0]);
    const out = rest[1] || 'webview-shot.png';
    const s = await Session.open(t);
    const r = await s.send('Page.captureScreenshot', { format: 'png' });
    s.close();
    if (!r.result?.data) die('截图失败：' + JSON.stringify(r).slice(0, 200));
    writeFileSync(out, Buffer.from(r.result.data, 'base64'));
    console.log('→ ' + out);
  },
  async console(targets) {
    const t = pick(targets, rest[0]);
    const secs = Number(rest[1] || 30);
    const s = await Session.open(t);
    s.on((m) => {
      if (m.method === 'Runtime.consoleAPICalled')
        console.log(`[${m.params.type}]`, m.params.args.map((a) => a.value ?? a.description ?? JSON.stringify(a.preview || {})).join(' '));
      if (m.method === 'Log.entryAdded')
        console.log(`[${m.params.entry.level}]`, m.params.entry.text);
    });
    await s.send('Runtime.enable'); await s.send('Log.enable');
    console.error(`# tail ${secs}s：${t.href.slice(0, 80)}`);
    await new Promise((r) => setTimeout(r, secs * 1000));
    s.close();
  },
};

// ── main ─────────────────────────────────────────────────
if (!cmd || !CMDS[cmd]) {
  console.log(`webview-cdp <list|dom|media|eval|shot|console> [args] [--pkg P] [--port N] [--pid N] [--serial S]

  list                        列出所有 WebView（按真实 location.href，不信 /json/list 的 url）
  dom     <target> [selector] 打 DOM 树，默认 body
  media   [target]            打所有 video/audio 状态（穿 shadowRoot），排查"画面不出来"首选
  eval    <target> '<js>'     执行任意 JS
  shot    <target> [out.png]  截该页面
  console <target> [seconds]  实时 tail console，默认 30s

  <target> = list 的序号，或对 location.href 的子串匹配`);
  process.exit(cmd ? 1 : 0);
}
const { pid } = connectTunnel();
const targets = await enumerate();
await CMDS[cmd](targets);
process.exit(0);
