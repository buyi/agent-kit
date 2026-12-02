---
name: loopit-focus-storm-triage
description: 通用「起火/灭火」native 日志抓取-分析闭环，双端各用自己工具抓（android=adb logcat / ios-sim=simctl log stream / ios-device=idevicesyslog），灭火后针对当前对话上下文里的问题分析日志。触发：起火（开始后台抓日志）/ 灭火（停止并分析）/ 点击没反应 / 点不开大图 / 白屏黑屏 / 莫名刷新 / 周期性 pause resume / onHostPause onHostResume 反复 / appState 反复 active background / freeze thaw 风暴 / 谁抢焦点 focus storm / GrantPermissionsActivity / getUserMedia 权限循环 / 抓 iOS 真机日志 / 抓 logcat / loopit-focus-storm-triage。
---

# Loopit native 日志「起火/灭火」抓取与分析

通用闭环：**用户说「起火」→ 后台抓 native 日志 → 用户复现那个操作 → 说「灭火」→ 停抓 + 针对【当前对话上下文里的问题】分析日志。** 双端各用自己的原生工具，分析对象不限于某一类故障——focus-storm 只是其中一个已知应用（见 §5）。**只读排查；JS 插桩是临时的，定位完即撤，不改业务代码。**

核心心法：**JS/业务日志只能定性「现象在不在」；要找元凶（谁 pause、谁盖上来、native 报了啥、tap 有没有到 native view）必须看系统/native 层日志**，那一层 feed 自己的 tag 看不到。

## 自动模式：起火 / 灭火（首选交互）

用户说「**起火**」(或"开始抓/抓日志") → **立刻**后台起抓取，然后停手等用户操作：
```bash
bash ~/.claude/skills/loopit-focus-storm-triage/capture.sh start [android|ios|ios-sim|ios-device]
```
- 不带平台参数会自动探测（adb 设备→android；真机+idevicesyslog→ios-device；booted 模拟器→ios-sim）。**机器上同时有多端时务必显式传平台**，别让它抓错端。
- 输出 `CAPTURING platform=.. pid=.. file=..` → 回一句「🔥 在抓 <平台> 了，去复现那个操作，完事说『灭火』」。**不要再跑别的命令、不要分析**，把屏幕让给用户。
- 输出 `NO_DEVICE` / `NO_TOOL` / `NO_ADB` → 按提示补设备/装工具，别空抓（尤其别在该抓真机时抓成模拟器）。
- 脚本自带 600s 安全上限（忘了灭火也不会无限抓）。

用户说「**灭火**」(或"停/分析") → 停抓 + **针对上下文里的问题**分析：
```bash
bash ~/.claude/skills/loopit-focus-storm-triage/capture.sh stop   # → STOPPED platform=.. file=.. lines=..
f=$(readlink /tmp/focus_storm_latest.log)
```
然后**看当前对话在查什么问题**，从 `$f` 里 grep 对应信号、按 §3/§4 决断、对照 §5 已知目录给结论。不要套固定模板——分析对象由上下文决定（焦点风暴、点击没反应、权限循环、图片加载、白屏…）。

> 自动模式靠你（本 skill 上下文）听「起火/灭火」驱动；中途想手动深挖看 §2–§4。

## 0. 前提
- 设备/构建按平台不同（见 §1）。debug + Metro 活着才有 RN 的 `console.log`（受 `__DEV__` 守卫）。
- shell 是 **zsh**；adb 在循环里吃 stdin → 命令加 `</dev/null`；`for x in $VAR` 不分词 → 用数组。macOS 无 `timeout`（脚本用 nohup sleep+kill 看门狗，不依赖它）。

## 1. 各端「自己的工具」抓什么、怎么抓

| 平台 | 工具 | 命令（脚本已封装） | 系统/native 层看什么 |
|---|---|---|---|
| **android** | `adb logcat` | `adb logcat -v time` | `ActivityTaskManager`(START u0/谁盖上来)、`WindowManager`(Changing focus/setParent)、`cr_media`/`Permission failure`、`ReactNativeJS` |
| **ios-sim** | `xcrun simctl` | `simctl spawn booted log stream --predicate 'processImagePath CONTAINS[c] "loopit"'` | os_log 里的应用日志、RN `RCTLog`、UIKit 生命周期/presentation、权限 TCC |
| **ios-device** | `idevicesyslog`（`brew install libimobiledevice`） | `idevicesyslog \| grep loopit/RN` | 同 ios-sim，真机 syslog；无 idevicesyslog 时退而用 Console.app（GUI，不可脚本） |

> iOS 真机 syslog **没有现成 CLI 流工具开箱即用**：`idevicesyslog`(libimobiledevice) 需 brew 装；`devicectl` 无 console 流子命令；`cfgutil` 需 Apple Configurator。脚本 ios-device 走 idevicesyslog，缺则报 `NO_TOOL`。

## 2. JS 定性插桩（可选，判断「是不是 appState/状态在抖」）
临时加带去重的 `__DEV__` 日志，用完 `git checkout` 撤回。例（focus-storm 场景）：
- `useFileChooserSafeAppState.ts` 的 `AppState change` 里打 `RRX appState A→B`；
- `useLoginEntryGamePlaybackGate.ts` 的 `isGameScreenVisible` 去重 effect 打 `RRX visible→.. focused=.. appState=.. overlay=..`。
reload JS 后 grep `RRX`。判读：appState 真抖 → 进 §3 抓系统层；只有 visible/overlay 抖 → 是浮层/导航 focus，不在 native 层。
> 其它问题按需插自己的临时日志（如「tap 有没有进 handler」「native view 收没收到事件」），原则一样：带去重、`__DEV__` 守卫、定位完撤回。

## 3. 系统/native 层切窗（量大，先框时间窗再 grep）
```bash
f=$(readlink /tmp/focus_storm_latest.log)
# android：谁被 START / 焦点给谁（框到那几秒）
awk '/17:48:30\./,/17:48:33\./' "$f" | grep -iE "ActivityTaskManager|WindowManager" \
  | grep -iE "START u0|Changing focus|setParent .*new=null|Displayed" | grep -v getRecentTasks
# ios：应用生命周期 / 弹层 / 权限 / 错误
grep -iE "didBecomeActive|willResignActive|UIScene|presentViewController|dismiss|TCC|denied|RCTFatal|Galeria|error" "$f" | head -40
```

## 4. 决断（按上下文问题选信号）
- **android「谁抢焦点/反复 pause」**：`ActivityTaskManager: START u0 {cmp=<X>} from pid <P> callingPackage <pkg>`（谁盖上来+谁发起）；`WindowManager: Changing focus … to null … to <MainActivity>` 反复（焦点丢/回=pause 源）；`setParent … new=null`（盖上来的窗口秒关=被即时判定）。
- **android「权限/媒体循环」**：`cr_media RECORD_AUDIO` + `Permission failure CAMERA` 高频 = H5 getUserMedia 在开摄像头/麦克风。
- **ios「点击没反应/点不开」**：看 tap 时段有没有对应的 UIKit 手势/presentation 日志；native view（如 Galeria）有没有收到事件、有没有报错；RN 层 handler 有没有打印。**没有任何 native presentation 日志 = 点击没到 native（可能被上层 RN 手势/Pressable 吞）**。
- **通用**：先确认「该出现的日志出现没有」——出现了就追它的参数，没出现就往上一层找谁拦了。

## 5. 已知根因目录（Loopit · android 系统层签名）
| 系统层签名 | 根因 | 备注 |
|---|---|---|
| 反复 `START GrantPermissionsActivity from callingPackage=app` + 秒关 + `cr_media RECORD_AUDIO`/`Permission failure CAMERA` | H5 getUserMedia → WebView onPermissionRequest → App requestPermissions 死循环 | pitfall `2026-06-loopit-webview-getusermedia-permission-loop`；修在 `WebViewFactory.kt handlePermissionRequest` 加「已永久拒绝短路 + 去重」 |
| 反复 `START …ChooserActivity/DocumentsUI` | 文件 picker 被重复拉 | 看 `useFileChooserSafeAppState` suppression |
| 反复 `START …Settings/PermissionsEditor` | `permissions.openSettings` 重入 | permission_bridge 分支编排 |
| `appState` 不抖、只有 `RRX visible→` 抖 | 登录浮层 / 导航 focus | 不在 native 焦点层，查 JS |

> iOS 签名目录待补：随用随积累（如「点头像放大无任何 presentation 日志 → tap 被 RN Pressable 吞，没到 Galeria native」）。命中新根因 → 在 `~/yongyue/memory/pitfalls` 加 card，并把签名补进本目录。

## 收尾
- **撤插桩**：`git checkout -- <临时加日志的文件>`。
- **存档**：把 `/tmp/focus_storm_*` 拷到 `~/yongyue/loopit-verify-runs/<date>-<platform>/`（repo 外，别入 git）。

## 关键坑
- 别只盯业务 tag（`newnativefeed*` 等）——元凶在 `ActivityTaskManager`/`WindowManager`(android) 或 UIKit/os_log(ios)，被过滤就永远找不到。
- 系统弹窗（权限/IME/picker）也会 onPause，且不算业务「页面切换」；用户说「没做导航」不代表没窗口盖上来。
- 多端同连时 `start` 自动探测按 android>ios-device>ios-sim 取第一个——**要抓哪端就显式传**，别空抓错端。
- logcat/syslog 几十万行，先用 `awk '/HH:MM:SS\./,/HH:MM:SS\./'` 框时间窗再 grep，别全量 grep。
