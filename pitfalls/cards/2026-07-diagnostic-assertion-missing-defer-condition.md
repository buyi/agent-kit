# 诊断断言漏判一个 DEFER 条件 = 每次前后台必报 Error，污染监控数月

## Symptom

`newnativefeed` tag 里每次前后台切换必然出现一条 Error 级日志：

```
[!!!!] AUDIO MISMATCH after setActive: expected=dd329272 actual=null — audio may not switch!
```

三次前后台循环 3/3 必现。看起来像"音频恢复失败"，实际**音频每次都正常恢复**。

## Context

- 2026-07-27，`/Users/buyi/yongyue/leap_loopit_rn/modules/native-feed/android`
- `CellWebViewManager.kt:399`（断言）、`AudioController.kt:387`（DEFER 判据）

## Root Cause

`AudioController.setActive` 的延迟条件是**两个**：

```kotlin
if (reservation != null && (lifecyclePaused || overlayPaused)) {
    pendingActiveReservation = reservation      // 存票，稍后 replay
    return@Runnable                             // activeReservation 不更新
}
```

而调用方的断言守卫**只挡了一个**：

```kotlin
val audioActive = pool.getActiveWebViewId()
if (audioActive != wvId && !pool.isLifecyclePaused()) {   // ← 漏了 overlayPaused
    FeedLog.e(TAG, "[!!!!] AUDIO MISMATCH ...")
}
```

实测时序（进后台 `blockAllAudio` 置 `overlayPaused=true`，回前台 `resumeActiveAudio` 才解除）：

```
21:16:40.328  overlayPaused=true snapshot=dd329272          进后台，主动置真
21:16:34.641  onHostResume → cell ACTIVATE → setActive
21:16:34.641  [thaw] DEFERRED by overlayPaused              正确推迟
21:16:34.641  [!!!!] AUDIO MISMATCH expected=... actual=null  ← 断言在此误报
21:16:34.653  replay pending → 仍 DEFERRED by overlayPaused
21:16:34.962  overlayPaused=false, restored active=dd329272 (from pending)   ← 321ms 后正常恢复
```

**约 300ms 的窗口内，请求被正常延迟，断言当成异常。** 从未代表真实故障。

## Fix

断言分级，延迟路径降级为 debug 留痕，保留真异常的 Error 灵敏度：

```kotlin
val audioActive = pool.getActiveWebViewId()
if (audioActive != wvId) {
    if (pool.isLifecyclePaused() || pool.isOverlayPaused()) {
        FeedLog.d(TAG, "[audio] setActive DEFERRED (expected) wv=${wvId.take(8)} " +
            "lifecyclePaused=${pool.isLifecyclePaused()} overlayPaused=${pool.isOverlayPaused()}")
    } else {
        FeedLog.e(TAG, "[!!!!] AUDIO MISMATCH ...")
    }
}
```

配套在 `WebViewPool` 补 `fun isOverlayPaused() = audioController.isOverlayPaused()`
（对齐已有的 `isLifecyclePaused()`）。

**不要直接把条件加进 skip 里**——那样连真异常也不会报了。

## Verification

- `./gradlew :native-feed:compileDebugKotlin` → SUCCESSFUL
- 868 例单测，失败集合与基线逐条一致
- 定位判据：抓日志时必须带 `newnativefeed-Audio` tag，才能看到 `DEFERRED by overlayPaused`
  与 `AUDIO MISMATCH` 在**同一毫秒**成对出现

## Prevention

1. **诊断断言的守卫条件必须与被观测方法的分支条件逐条对齐。**
   被观测方 `if (A || B) return`，断言就得 `if (!A && !B)`；漏一个就是稳定误报。
   写断言时把两边的条件并排贴出来核对。
2. **误报的代价不是"多一条日志"，是稀释真信号。** 这条 Error 存在数月，
   每次前后台必报，导致真正的音频问题淹没在噪音里没人看。
3. **修误报要分级而不是加 skip**：延迟/预期路径降 debug 留痕，真异常保留 Error，
   否则等于把探针的灵敏度清零。
4. 排查这类"看起来是 bug 的日志"时，**先确认它是不是误报**再去找根因——
   本次曾据此推出"`overlayPaused` 置真后没复位"的错误结论，而完整日志显示 321ms 后正常复位。

## Keywords

AUDIO MISMATCH, 诊断断言, 误报, false positive, overlayPaused, lifecyclePaused,
AudioController, CellWebViewManager, DEFERRED, pendingActiveReservation, native-feed,
错误监控污染, 断言分级
