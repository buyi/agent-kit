# logcat 被自家 GPU/gralloc 日志刷屏 → 「代码根本没打日志」的假象（先数 tag 行数再怀疑代码）

## Symptom

排查 Android feed 广告不出画面，第一步想看广告链路日志。

```bash
$ adb logcat -d -t 3000 | grep -c '\[ads\]'
0
$ adb logcat -d -t 20000 | grep -c newnativefeed
0
$ adb logcat -d -t 20000 | grep -icE "GoogleMobileAds|admob"
0
```

三种关键词全 0，结论看着很硬：**「日志一直出不来」**。差点回头去查
`FeedAdLog` 是不是没接线、`FeedLog.enabled` 是不是没初始化。

同一时刻加上 pid 过滤，122 行 `[ads]` + 241 行 `GoogleMobileAds` 好端端在那儿。

## Context

- Xiaomi `M2104K10AC` / Android 13（MediaTek），`com.seedleap.loopitapp` v1.3.35 debuggable 包
- 2026-08-20，排查 Google Swipeable Interstitial 广告黑屏
- App 是 RN + 多 WebView（3 个游戏 WebView 常驻）+ 原生 feed，GPU 合成压力大

## Root Cause

`adb logcat -t N` 取的是**全局环形缓冲区最后 N 行**，不是「该应用最后 N 行」。
这台设备的图形层日志量碾压一切：

| tag | 行数（同一采样窗口） |
|---|---|
| `gralloc4` | 9034 |
| `GPUAUX` | 8505 |
| `newnativefeed`（含 `[ads]` 122 行） | 804 |
| `GoogleMobileAds` | 241 |
| `GoogleMobileAdsNetwork` | 153 |
| `ReactNativeJS` | 206 |

`gralloc4` + `GPUAUX` 吃掉 17.5k / 20k ≈ **88%**。业务日志早被顶出窗口，
grep 自然是 0。这两个 tag 由 ROM 的图形栈打，跟你的代码无关，也关不掉。

**「grep 不到」有两种完全不同的原因：没打，和被冲走。默认假设错了就会回头改无辜的代码。**

## Fix

```bash
PID=$(adb shell pidof com.seedleap.loopitapp)
adb logcat -d --pid=$PID | grep -vE "gralloc4|GPUAUX" > app.log
```

`--pid` 让筛选发生在 logcat 侧（取该进程最后 N 行），噪声 tag 再 `grep -v` 掉。
实时跟：

```bash
adb logcat --pid=$PID | grep -vE "gralloc4|GPUAUX" | grep --line-buffered "\[ads\]"
```

也可以只留白名单 tag（注意 `-s` 会屏蔽掉未列出的一切，容易漏掉隔壁模块的关键行）：

```bash
adb logcat -s newnativefeed:V GoogleMobileAds:V GoogleMobileAdsNetwork:I
```

缓冲区还可以放大（重启 adbd 后失效，属于治标）：`adb logcat -G 16M`

## Verification

同一台设备、同一时刻：

- `adb logcat -d -t 20000 | grep -c '\[ads\]'` → **0**
- `adb logcat -d --pid=$PID | grep -c '\[ads\]'` → **122**

且捞到的 122 行完整覆盖 `load/pool_poll → sdk/loaded → sdk/attached → evt/ad_impression` 全链路。

## Prevention

**排查任何 Android 日志问题前，先跑一次 tag 直方图，别先读代码：**

```bash
PID=$(adb shell pidof <pkg>)
adb logcat -d --pid=$PID | awk '{print $6}' | sort | uniq -c | sort -rn | head -25
```

一眼就能看出「有没有打」和「谁在刷屏」。这条同样适用于 `ReactNativeJS`、`chromium` 等
高频 tag 淹没低频业务日志的场景。

第二层门（同一次排查连带踩到）：日志级别可能被 debuggable 门控挡掉 →
见 [debuggable 门控卡片](2026-08-feedlog-debuggable-gate-test-package.md)。

## Keywords

adb logcat, gralloc4, GPUAUX, --pid, 日志抓不到, tag 刷屏, 环形缓冲区, logcat -G, tag 直方图
