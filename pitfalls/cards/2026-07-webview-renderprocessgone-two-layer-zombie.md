# WebView renderProcessGone 两层都「早退/吞事件」→ 白屏僵尸页无自救入口（standalone 与 pooled 是两条独立路径，必须各自接线）

## Symptom

Android 游戏详情页（standalone WebView）在系统内存压力下渲染进程被杀后：**页面白屏冻住，没有错误浮层、没有 shimmer、没有任何提示**，用户唯一出路是退出重进。同时该页若是音频 active，app 继续攥着系统音频焦点——后台音乐/播客也恢复不了播放。

feed 内的池化 cell 反而正常（会走 evict → current-only 自动恢复），所以问题长期被误认为「偶发白屏」而非可定位缺陷。

## Context

- `modules/native-feed`（Loopit RN），WebView 分两类：`pool` map 里的池化 cell（feed 翻页复用）+ `standaloneWebViews` map 里的独立实例（游戏详情页，由 `GameWebViewManager` 全权拥有）。
- 崩溃信号来自 `WebViewClient.onRenderProcessGone` → `WebViewFactory` → `notifyNavigation(id, "renderProcessGone", …)`，同时广播给 pool 与该 id 的 navigation listener。
- 发现于 2026-07-28 对抗式审计（三 agent 全量审读四层），定级 P1。

## Root Cause

**同一个事件，两层各自早退，谁都没兜住：**

1. Pool 层 `handleRenderProcessGone` 第一行就是 `val pooled = pool[webViewId] ?: return` —— standalone 不在 `pool` map 里（在 `standaloneWebViews`），**直接 return**：不销毁、不发 evict、不清音频票据、不还焦点。
2. View 层 `GameWebViewManager.handleNavigationEvent` 的 `when(event)` 只有 `loadStart/loadFinish/loadError` 三个分支，`"renderProcessGone"` **落进空洞被静默吞掉**：不转 INIT、不 `onErrorChanged(true)`，于是错误浮层永远不亮。

对照组 `CellWebViewManager` 有 renderProcessGone 分支、pool 对池化路径也有完整销毁+evict —— 正是这种**「一类实现全、另一类零」的不对称**让问题长期隐身：跑 feed 一切正常，只有详情页会中招。

附带的第三个洞：`clearActiveIfMatch` 清票时不释放系统音频焦点（`clearReservationsForReclaimedWebView` 有、它没有），所以崩溃后焦点无限期泄漏。

## Fix

**两层必须一起改，缺一个都不成立：**

```kotlin
// Pool 层：standalone 分支只止血，不接管恢复
internal fun handleRenderProcessGone(webViewId: String) {
    standaloneWebViews[webViewId]?.let { standalone ->
        standalone.isDestroyed = true                       // reload-on-dead 的判据
        audioController.clearActiveIfMatch(webViewId, abandonFocusIfActiveCleared = true)
        return                                              // 不摘 listener！否则 View 层收不到事件
    }
    /* 池化路径原逻辑：销毁 + evict + 补池 */
}

// View 层：补 case，降态 + 亮错误浮层
"renderProcessGone" -> {
    loadStartGen++
    state = NativeWebViewState.INIT
    onLoadingChanged?.invoke(false)
    onErrorChanged?.invoke(true)        // 用户唯一自救入口
    callback.onLoadError(wv.id, "renderProcessGone")
}

// 恢复：崩溃后的 WebView 不能 reload（renderer 没了，loadUrl 落在尸体上）
fun reload(url: String? = null) {
    if (wv.isDestroyed) {
        val recoveredUrl = currentGameUrl; val recoveredGameId = currentGameId  // load() 首行 destroy() 会清空，先捕获
        load(recoveredUrl, recoveredGameId)   // 走全循环：destroy 清尸 → 全新 WebView 冷加载
        return
    }
    /* 正常 reload */
}
```

关键设计取舍：**pool 侧刻意不摘 navigation listener、不销毁尸体**——恢复主导权归 owner（manager），尸体在用户点 reload 走 `load()` 时经 `destroyStandaloneWebView` 清掉。若 pool 顺手摘了 listener，View 层永远收不到崩溃事件，浮层就永远不亮（这是修复过程中差点踩进去的二次坑）。

## Verification

真机实测（`chrome://crash` 触发，见 playbook `android-webview-renderer-crash-repro`）日志七步全链：

```
14:31:03.492 [!!!!] GAME RENDER PROCESS GONE wv=4c0af350 — INIT + error overlay
14:31:03.505 [!!!!] handleRenderProcessGone standalone wv=4c0af350 — marked dead, owner drives recovery
14:31:03.507 [thaw] clearActiveIfMatch 4c0af350 cleared=1 aliases         ← 清票 + 还焦点
（屏幕出现错误浮层，用户点 reload）
14:31:13.771 [game-mgr] reload on dead renderer wv=4c0af350 → full recreate
14:31:13.788 [game-mgr] load wv=afdc904f  ← 新 id，非尸体
14:31:14.167 [game-mgr] transition wv=afdc904f INIT→READY                 ← 380ms 复活
```

池化路径同轮验证：三颗同崩 → `clearActiveIfMatch` → `onSlotEvicted ×3` → pool 补 3 颗 → `acquireCurrentOnly` → **415ms 当前页自动复活**（无需用户操作）；邻居 slot 如实记 `no auto refill`（设计取舍，滑动时 reconcile 补齐）。

音频焦点：崩溃前后台放音乐被压 → 崩溃后音乐自行恢复播放。

## Prevention

- **同一事件有多条承载路径时（pooled / standalone、A 树 / B 树），逐条问「这条路径上谁接了」**——不要因为主路径能跑就认为覆盖完整。`?: return` 型早退是这类漏洞的典型形态：它对「不属于我管的对象」静默放行，而调用方以为已处理。
- **Kotlin `when` 缺分支不报错**，事件字符串型分发天然容易漏 case。可对照兄弟实现（此处 `CellWebViewManager` vs `GameWebViewManager`）做逐方法 diff，不对称处逐条判定"是设计还是漏"。
- **崩溃恢复必须给用户可见的自救入口**，且入口后的动作要走「全重建」而非 reload——Android 契约要求 renderer 死亡的 WebView 必须 destroy 后重建。
- **清票与还焦点是两件事**：清了 active 却不 abandon 系统音频焦点，外部音乐 App 会被无限期压住；给清票 API 加显式的 `abandonFocusIfActiveCleared` 参数区分「瞬时 handoff 清票」与「崩溃/销毁清票」。

## Keywords

onRenderProcessGone, renderProcessGone, didCrash, WebView 渲染进程被杀, 白屏僵尸, standaloneWebViews, pool map 早退, `?: return`, when 缺分支静默吞事件, GameWebViewManager, CellWebViewManager, 不对称实现, ReloadOverlay, 错误浮层, isDestroyed, reload on dead renderer, full recreate, clearActiveIfMatch, abandonFeedAudioFocus, 音频焦点泄漏, native-feed, Loopit, 2026-07-28 对抗审计 P1
