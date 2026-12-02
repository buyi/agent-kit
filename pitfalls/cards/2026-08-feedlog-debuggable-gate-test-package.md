# `FeedLog.d/w` 按 FLAG_DEBUGGABLE 门控，而 `.test` 包没有这个位 → 用 test 包抓日志必然是空的

## Symptom

想抓 native-feed 的 `[ads]` / `[pager]` / `[paging]` 调试日志，
在 `com.seedleap.loopitapp.test` 上怎么抓都只有零星几行 `E` 级别的，
`d` / `w` 一条不出。看着像「日志接线断了」。

## Context

- 2026-08-20，Loopit Android，`modules/native-feed`
- 仓库有两个 applicationId（`android/app/build.gradle`）：
  - `com.seedleap.loopitapp`（release/dev 主包）
  - `com.seedleap.loopitapp.test`（测试包，`versionName=1.3.35-test`）

## Root Cause

`modules/native-feed/.../core/FeedLog.kt`：

```kotlin
object FeedLog {
    @Volatile var enabled: Boolean = false
    fun init(context: Context) {
        // library module 的 BuildConfig.DEBUG 编译期恒 false，
        // 所以改用宿主 App 的 runtime debuggable 位
        enabled = (context.applicationInfo.flags and ApplicationInfo.FLAG_DEBUGGABLE) != 0
    }
    fun d(tag: String, msg: String) { if (enabled) Log.d(tag, msg) }
    fun w(tag: String, msg: String) { if (enabled) Log.w(tag, msg) }
    fun e(tag: String, msg: String) { Log.e(tag, msg) }   // ← 只有 e 恒输出
}
```

`FeedAdLog.d/w/e` 全部转发到这里。所以**能不能看到日志，取决于装在机器上的那个 APK
有没有 DEBUGGABLE 位**，跟代码里写没写 `Log.d` 无关。

实测这台机器：

```
$ adb shell dumpsys package com.seedleap.loopitapp | grep pkgFlags
    pkgFlags=[ DEBUGGABLE HAS_CODE ALLOW_CLEAR_USER_DATA ALLOW_BACKUP ]   ← 有

$ adb shell dumpsys package com.seedleap.loopitapp.test | grep pkgFlags
    pkgFlags=[ HAS_CODE ALLOW_CLEAR_USER_DATA ALLOW_BACKUP ]              ← 没有
```

同一个连带影响：`WebViewFactory.kt` 里的
`WebView.setWebContentsDebuggingEnabled(true)` 也按同一个位门控 —— 所以
**test 包既抓不到 `d/w` 日志，也连不上 WebView CDP**。

## Fix

抓日志前先验包，别验代码：

```bash
adb shell dumpsys package <pkg> | grep pkgFlags
```

- 有 DEBUGGABLE → 直接抓
- 没有 → 换 debuggable 包；或临时把要看的那条降级成 `FeedLog.e`（**只做临时排查，别提交**）

多包共存时确认你连的是哪个：

```bash
adb shell pm list packages | grep -i loopit
adb shell dumpsys activity activities | grep -m1 mResumedActivity   # 当前前台是谁
```

## Verification

`com.seedleap.loopitapp`（有 DEBUGGABLE）上，同一次采样捞到 122 行 `[ads]` 的 `D` 级日志：

```
D newnativefeed: [ads] sdk/attached attempt=ad_7tNaJnLs5 sdkWDp=392 ...
```

## Prevention

- **runtime 门控的日志，先验「装的是哪个包」，再验代码。** 一条 `dumpsys package | grep pkgFlags` 只要 1 秒。
- 新增这类 `enabled` 门控时，在门控函数的注释里写清「怎么验证它是开的」，
  否则半年后没人知道日志为什么不出来。
- 同一个 DEBUGGABLE 位还管着 WebView CDP，排查 WebView 问题时一并确认 →
  见 [WebView CDP playbook](../playbooks/2026-08-android-webview-cdp.md)。

## Keywords

FLAG_DEBUGGABLE, pkgFlags, FeedLog, FeedAdLog, dumpsys package, 日志不输出, test 包, BuildConfig.DEBUG library module
