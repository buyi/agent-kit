# CDP `/json/list` 的 `url`/`title` 不可信：SDK 的 WebView 一律显示 `about:blank`，目标身份只能问 `location.href`

## Symptom

用 CDP 排查 Google 广告 WebView，先按 url 过滤目标：

```js
const t = list.find(x => x.url.includes('sdk-core-android'));   // 以为这是广告页
```

连上去一看：`document.body.innerHTML.length === 2`、`children.length === 0`、
`documentElement.clientWidth === 0`。**差点据此下结论「creative 根本没加载」** ——
而真正的创意页在另一个目标里，好端端地 392×704、body 523KB、5 个 iframe。

反过来，`/json/list` 里那三个显示成 `about:blank` 的条目，连上去问 `location.href`
才发现全是 `https://googleads.g.doubleclick.net/mads/gma?caps=...`。

## Context

- 2026-08-20，Android WebView CDP（Chrome/151），`com.seedleap.loopitapp`
- 进程内 7 个 WebView：3 个 GMA 创意 + 3 个自家游戏 + 1 个 `sdk-core-android.html` SDK 壳

## Root Cause

`/json/list` 里的 `url` / `title` 是 **DevTools 目标的元数据**，反映的是「这个 target 是怎么建的」，
而不是当前文档的实际地址。SDK 用 `loadDataWithBaseURL` / `loadData` 把创意 HTML 直接灌进 WebView，
**导航栈里没有真实 URL**，元数据就退化成 `about:blank`。

同时 `sdk-core-android.html` 是 SDK 的辅助壳页（空 body、0×0），
**名字最像广告，恰恰不是广告** —— 按名字挑目标会挑反。

结论：**`/json/list` 只能当「有几个目标 + 各自的 webSocketDebuggerUrl」用，不能当身份依据。**

## Fix

连上每个目标，用 `Runtime.evaluate` 问它自己：

```js
const info = await ev(`JSON.stringify({
  href: location.href,
  vis:  document.visibilityState,
  w: innerWidth, h: innerHeight,
  ready: document.readyState
})`);
```

挑「用户正在看的那个」的判据：**`visibilityState === 'visible'` 且 `innerWidth > 0`**。
只看 `visible` 不够 —— 本次 `sdk-core-android.html` 也是 `visible`，但尺寸 0×0。

`tools/webview-cdp.mjs` 的 `list` 已经内建这一步，并用 `●/○` 标出可见且有尺寸的目标。

## Verification

同一批 7 个目标，两种口径对照：

| /json/list 的 url | 真实 location.href | vis | 尺寸 |
|---|---|---|---|
| `about:blank` | `.../mads/gma?caps=...` | visible | **392×704** ← 真身 |
| `about:blank` | `.../mads/gma?caps=...` | hidden | 0×0（池内预载） |
| `about:blank` | `.../mads/gma?caps=...` | hidden | 0×0（池内预载） |
| `.../sdk-core-android.html` | 同左 | visible | **0×0**（SDK 壳，空 body） |

按真实 href + 尺寸挑中第一个后，一条 `media` 命令就打出了
`PIPELINE_ERROR_DECODE`，案子当场破。

## Prevention

- **CDP 选目标一律「连上去问」，不看列表元数据。** 这条对 Puppeteer/Playwright 连既有 target 同样成立。
- 目标筛选条件写成 `visible && innerWidth > 0`，别只写 `visible`。
- 名字最像的那个往往是壳页；SDK 的辅助 WebView（空 body / 0×0）要能一眼识别并跳过。

## Keywords

CDP, /json/list, webSocketDebuggerUrl, about:blank, loadDataWithBaseURL, WebView 目标识别, location.href, sdk-core-android.html
