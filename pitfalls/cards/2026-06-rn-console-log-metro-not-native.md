# RN/Expo JS `console.log` 只到 Metro，不进 Xcode / os_log / idevicesyslog / simctl

## Symptom

加了 `__DEV__`-gated 的 `console.log("[cmtvid] ...")` 验证日志，真机/模拟器上「一行都没打」。
用户在 **Xcode console** 里看不到；试 `xcrun simctl spawn booted log stream`、`idevicesyslog`、
Console.app 也抓不到。一度以为是「新 bundle 没跑到」或日志被 strip。

## Context

- React Native / Expo（dev client，自带原生模块、非 Expo Go），iOS 真机 + 模拟器。
- 日志范式：`if (!__DEV__) return; console.log("[tag] " + JSON.stringify(...))`（对齐项目 `[imgchk]`）。
- 2026-06，调 Loopit 评论视频预览音频，加 `[cmtvid]` 验证日志时遇到。

## Root Cause

RN 的 JS `console.log` 在 **dev 构建**里是通过 packager 桥走到 **Metro/Expo dev server 终端**的，
**不写 iOS 系统日志（os_log/NSLog）**。所以一切读「原生系统日志」的工具——Xcode console、
`xcrun simctl log stream`、`idevicesyslog`、Console.app——默认都看不到 JS `console.log`。
只有**原生** `NSLog`/`os_log`（如各 Swift 模块内部打的 `[VC_INSERT]`/`[NativeFeedModule]`）才进系统日志。

（release 构建里 console.log 可能经 RCTLog 落到 os_log，但 dev 构建一定走 Metro。）

## Fix

- **dev 构建看 JS 日志 = 看 `npx expo start --dev-client` / Metro 的那个终端**，真机和模拟器都打在这。
- 要 grep / 存档：`npx expo start --dev-client 2>&1 | tee /tmp/expo.log`，另开终端 `grep -i tag /tmp/expo.log`；
  或 live：`... 2>&1 | grep --line-buffered -i tag`（会丢掉 r/i 交互快捷键）。
- **Android** 例外：RN 的 console.log 会进 logcat（tag=`ReactNativeJS`），所以 `adb logcat -s ReactNativeJS:V | grep -i tag` 能抓。
- 想让某条 JS 日志**也**进 iOS 系统日志被 `idevicesyslog` 抓 → 必须加一个 JS 可调的原生 `Function` 走 `NSLog/os_log`，
  但要重编原生（pod + xcode build），dev 热重载不够，通常不值当。

## Verification

切到 Metro 终端后立刻看到 `[cmtvid] {...}` 流式输出，且每条对得上操作。用户确认「xcode 没打」「Metro 打了」。

## Prevention

- 给「真机看 JS 日志」的指引时，**默认 Metro/Expo 终端**；不要写 Xcode/simctl/idevicesyslog（那是原生日志）。
- `npx react-native log-ios` 只抓**模拟器**，不抓真机——别推荐给真机场景。
- 排「日志没打」先分清：是 **JS console.log（找 Metro）** 还是 **原生 NSLog（找 idevicesyslog/Console）**。
- 加验证日志时顺手在注释里写清「JS console.log 走 Metro，不进 Xcode」，省得下次又绕。

## Keywords

react native, expo, console.log, metro, 真机日志, idevicesyslog, simctl, xcode console, os_log, NSLog, ReactNativeJS, logcat, __DEV__, [imgchk], 日志一行都没打
