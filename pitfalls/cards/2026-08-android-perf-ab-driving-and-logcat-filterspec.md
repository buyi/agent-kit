# Android 端侧 A/B 性能实验：logcat filterspec 吞日志 + H5 画布吞翻页手势

日期：2026-08-25
环境：macOS / Android 模拟器 Probe_A16 (API 36, arm64) + Redmi Note 10S (Android 13)
项目：leap_loopit_rn，native-feed WebView loadtime 排查

## 症状

1. 探针明明在 Release 包里跑起来了（`[wvperf] switches log=true` 这条 I 级日志能看到），
   但 `adb logcat -s wvperf:I wvperf:W > run.log` 抓下来的文件里**只有 W 级的行**，
   I 级的链路日志一条不见。以为是代码没生效，差点回去改插桩。
2. `adb shell input swipe` 驱动 feed 翻页，翻着翻着就不动了，连续 20 次 swipe 产生 0 条加载日志。
   截图看 app 活着、feed 也正常显示，就是停在同一条内容上。

## 根因

1. **`logcat -s` 的 filterspec 同 tag 只有最后一条生效。**
   `-s wvperf:I wvperf:W` 里后面的 `wvperf:W` 覆盖了前面的 `wvperf:I`，
   最终等价于只放行 W 及以上，Log.i 全被滤掉。
   （直觉以为是「两个条件取并集」，实际是同 tag 后者覆盖前者。）
2. **H5 画布类游戏吃掉竖向拖拽。** Loopit feed 的 cell 里嵌的是游戏 WebView，
   画布类游戏（如 Draw Something）自己处理 touchmove，swipe 落在游戏区就变成「在画布上画线」，
   传不到外层 pager。tap 类游戏（如 Spin the Bottle）不吃，所以现象是「有时能翻有时不能」。

## 修复

1. 写单条：`adb logcat -s wvperf:I`（I 已经包含 W/E）。
   要多 tag 就 `-s tagA:I tagB:I`，**同一个 tag 只写一次**。
2. 从 cell 底部的**原生 action 区**起手滑，绕开 WebView：
   `adb shell input swipe 540 2050 540 1100 150`（1080x2400 屏）。
   在游戏区内起手的 `swipe 540 1600 540 700` 不可靠。

## 验证

改完后同样的驱动脚本，25 次翻页稳定产出 50–69 条加载链路日志（此前 0–5 条）。

## 预防

- 用 logcat 抓自定义 tag 时，先跑一次 `adb logcat -d | grep <tag>` 确认全量 buffer 里有几种级别，
  再和抓到的文件比对条数；对不上先怀疑 filterspec，不要先怀疑代码。
- Release 包上的自定义日志不要走项目里「只在 debuggable 才输出」的 logger
  （leap_loopit_rn 的 `FeedLog` 就是这样），要自带一条不依赖 debuggable 的通道。
- 端侧 A/B 性能实验优先「同一个 APK + 开关翻档」，开关用 `Settings.Global`
  （`adb shell settings put global <key> <0|1>`，读不需要权限、Release 可用、无需后端），
  而不是编两个包 —— 跨包对比归因不到具体改动，还要对齐设备/系统/WebView 版本。

## 关键词

adb logcat, filterspec, -s tag:level, 日志被吞, Log.i 不输出, input swipe, 翻页无效,
WebView 吞手势, H5 canvas touchmove, Settings.Global 开关, Release 包插桩, A/B 性能实验
