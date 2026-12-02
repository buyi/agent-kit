# 手动复现 Android WebView 渲染进程崩溃（测 onRenderProcessGone 恢复链）

要验「系统内存压力杀掉 WebView renderer 后 app 能否自愈」，前两条直觉路径都会撞墙，第三条才通。

> 本文里手搓的 CDP 连接步骤，现在有现成工具：[`tools/webview-cdp.mjs`](../tools/webview-cdp.mjs)
> （`list` 选目标 / `eval` 执行 JS），原理与坑见 [CDP playbook](2026-08-android-webview-cdp.md)。

## 两条不通的路（别浪费时间）

```bash
adb shell "kill <renderer_pid>"
# → /system/bin/sh: kill: 1208: Operation not permitted
```
WebView renderer 跑在 **isolated UID 的沙箱进程**（`sandboxed_process*`）里，非 root adb shell 无权限。`am kill` 只杀后台 app 进程、`am crash` 杀的是 app 自己，都不是 renderer。

```js
// Chrome DevTools Console 里
location.href = 'chrome://crash'
// → Not allowed to load local resource: chrome://crash/
```
**页面自发起的导航**禁止跳 `chrome://` scheme。

## 通的路：CDP `Page.navigate`（浏览器层导航，不受上面限制）

前提：app 是 debuggable 构建（代码里 `WebView.setWebContentsDebuggingEnabled(true)` 通常挂在 `FLAG_DEBUGGABLE` 判断下）。

```bash
# 1. 找 devtools socket（名字带 app pid）
adb shell "cat /proc/net/unix | grep -o 'webview_devtools_remote_[0-9]*'" | head -1

# 2. 映射到本机端口（localabstract = Linux 抽象命名空间 socket）
adb forward tcp:9223 localabstract:webview_devtools_remote_<pid>

# 3. 列 target，挑当前可见的那个（app 里常有多颗 WebView 预加载）
curl -s http://localhost:9223/json/list

# 4. 对目标发 Page.navigate → chrome://crash
```

第 4 步需要 WebSocket（CDP 是 WS 协议）。Node ≥21 自带全局 `WebSocket`，可无依赖一行脚本：

```js
const list = await (await fetch(`http://localhost:9223/json/list`)).json();
const t = list.filter(x => x.type === "page" && /^https?:/.test(x.url))
              .sort((a,b) => (JSON.parse(b.description||"{}").visible?1:0)
                           - (JSON.parse(a.description||"{}").visible?1:0))[0];
const ws = new WebSocket(t.webSocketDebuggerUrl);
ws.onopen = () => ws.send(JSON.stringify({
  id: 1, method: "Page.navigate", params: { url: "chrome://crash" }
}));
// 连接会随 renderer 死亡断开 → 加 2.5s 超时兜底退出，别等 onmessage
```

## crash 与 kill 两条分支都要跑

| 地址 | `detail.didCrash()` | 模拟的真实场景 |
|---|---|---|
| `chrome://crash` | **true** | renderer 真崩（JS OOM、Chromium 内部错误） |
| `chrome://kill` | **false** | **系统为回收内存主动杀**（更贴近线上分布：用户切后台去刷别的 app） |

两者在 Android 侧走同一个 `onRenderProcessGone(view, detail)` 回调。**必须两条都跑**——否则漏掉「某段逻辑只判了 `didCrash == true`」这类缺陷。

## 注意

- 只影响当前可见那颗 WebView，app 进程不受影响，是安全的测试工具。
- 端口被占时换一个（`adb forward --remove tcp:9223` 或直接换号）；`adb forward --list` 看现有映射。
- 抓恢复链日志（Loopit 示例）：
  ```bash
  adb logcat -s newnativefeed newnativefeed-GameMgr newnativefeed-Pool newnativefeed-Audio \
    | grep -E "RENDER PROCESS GONE|handleRenderProcessGone|clearActiveIfMatch|dead renderer|transition"
  ```
- 池化 WebView 共享 renderer 进程时，一次 `chrome://crash` 会**同时崩掉多颗**——正好顺带验证批量恢复（实测三颗同崩，415ms 当前页自动复活）。

## 关联

- 具体缺陷与修法：`cards/2026-07-webview-renderprocessgone-two-layer-zombie.md`
