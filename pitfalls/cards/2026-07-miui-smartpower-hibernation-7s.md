# MIUI SmartPower 切后台 7 秒就把进程推进 hibernation —— 「后台时长」类 bug 的复现阈值远比想象的短

## Symptom

Android 真机上，广告 WebView「回前台后白屏、占位图一直显示」，用户报"几乎必现"。
但按 1 秒 / 3 秒 / 8 秒后台去复现，**每次都正常恢复**，得出"偶发、无法复现"的错误结论。

## Context

- 2026-07-27，小米真机（MIUI），`com.seedleap.loopitapp`
- 现象页面：Home Feed 的 Google Swipeable Interstitial 广告位
- 判据：`uiautomator dump` 显示广告 `android.webkit.WebView` 仍在层级、
  bounds 正确（`[0,214][1078,2166]`），但 `NAF="true"` 且无任何子节点 = 内容空了

## Root Cause

**MIUI 的 SmartPower 在切后台 7 秒后就把进程推进 `hibernation`（cgroup freezer 级冻结）。**

```
19:16:33.050  App visible→invisible → background            切后台
19:16:35.202  App move to inactive  "resource inactive ... audio"
19:16:36.050  webview renderer  background→idle             ← 后台 3 秒
19:16:38.203  App(13812) background→idle  adj=700           ← 后台 5 秒
19:16:40.203  App(13812) idle→HIBERNATION                   ← 后台 7 秒
   ...冻结 6.7 分钟...
19:23:21.802  App idle→invisible(403599ms) become foreground
19:23:21.804  webview renderer idle→background  add to whitelist
```

关键：**渲染进程没有被杀**。

```bash
adb shell ps -A | grep sandboxed_process0
# pid 13972 启动于 18:40:54，App 主进程 18:40:52 —— 跨过 7 分钟后台一直活着
adb logcat -d | grep -iE "Render process .* exited|renderer.*(died|crashed)"
# 空 —— 无任何 renderProcessGone
```

所以 `WebViewClient.onRenderProcessGone()` **不会触发**，靠它做恢复的方案不成立。

复现阈值对照：

| 后台时长 | 是否进入 hibernation | 结果 |
|---|---|---|
| 1 / 3 / 8 秒 | ❌ 来不及（阈值 7 秒） | 正常恢复 |
| 12.7 秒（冻结 7.5s） | ✅ | 白屏 |
| 6.8 分钟 | ✅ | 白屏 |

## Fix

（本次未修复业务问题，此卡记录的是**排查方法**的坑。）

冻结→WebView 内容丢失之间的因果**尚未证实**——搜不到 GPU/Surface/EGL 相关日志，
「冻结期间 GPU 上下文被回收」只是合理猜测。SDK 侧广告过期逻辑也未排除。

可行方向（未验证）：按后台时长兜底释放广告并在回前台重新加载
（`SwipeableInterstitialAd` 不暴露 `VideoController`，无 `play()`/`reload()` 入口，
只能 `destroy()` + 重新 `load()`，代价是多一次 impression 计费 + 4–12 秒加载）。

## Verification

```bash
# 冻结时间线（关键字 SmartPower，MIUI 专有）
adb logcat -d | grep -iE "SmartPower.*(<pkg>|webview:sandboxed)" \
  | grep -iE "hibernation|idle|whitelist"

# 渲染进程是否真的死了（区分冻结 vs 被杀）
adb shell ps -A | grep sandboxed_process0
adb shell "stat -c %y /proc/<pid>"     # 启动时间 vs App 主进程启动时间

# WebView 内容是否为空
adb shell uiautomator dump /sdcard/u.xml && adb shell cat /sdcard/u.xml \
  | tr '<' '\n<' | grep -i webview      # NAF="true" 且无子节点 = 空
```

## Prevention

1. **「后台时长」类 bug 的复现测试，起步就用 15 秒以上**，不要从 1–3 秒试。
   国产 ROM 的冻结阈值可能只有几秒，短后台根本触发不到。
2. **先测出触发阈值再下"无法复现"的结论。** 本次因为测试条件全部卡在阈值之下，
   一度把用户的"几乎必现"误判成"自己好了"。
3. **进程活着 ≠ 没被系统处理。** 冻结（hibernation/freezer）和被杀（LMK）是两回事，
   前者不触发 `onRenderProcessGone`，任何依赖该回调的恢复逻辑都无效。
4. 判断"渲染进程有没有死"：比对 `/proc/<pid>` 的启动时间与 App 主进程启动时间，
   不要只看进程还在不在（`webview_zygote` 的子进程是全系统共享的，别的 App 的也在列表里）。

## Keywords

MIUI, SmartPower, hibernation, cgroup freezer, adj=700, WebView 白屏, renderProcessGone,
sandboxed_process0, webview_zygote, 后台冻结, 复现阈值, uiautomator NAF, Swipeable Interstitial
