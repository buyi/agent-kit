# useDeferredValue 拖慢 native 生命周期信号 → 顶 tab 切回黑闪 ~1s

## Symptom

Loopit RN 发现页顶 tab（Play↔Following 横滑），从 Play 滑回 Following 时页面**黑一下约 1 秒**（Android 明显，iOS 因原生保帧仅轻微）。冷启动骨架正常，问题只在「滑出再滑回」。

## Context

- 仓库 `/Users/buyi/yongyue/leap_loopit_rn`，分支 feature/discover-picks-module，2026-07-18
- `ExploreScreen.tsx`：顶 tab pager 的页面激活信号 `pageActive = isActive && deferredActiveTagId === item.tag_id`，其中 `deferredActiveTagId = useDeferredValue(activeTagId)`
- `pageActive` 一路传成 `FollowingView.isActive` → `screenVisible` prop → native-feed 的 cell freeze/thaw（Android 冻结的 WebView surface 显示为黑帧）

## Root Cause

`useDeferredValue` 在渲染繁忙时（横滑期间 Play 页大量卡片渲染）**延迟提交**——logcat 三组实测：`tag_commit`（手势落定）到 `setScreenVisible false→true` 滞后 **0.9 / 0.92 / 1.4 秒**。期间页面已在屏幕上但 cell 仍是冻结态 → Android 黑帧裸露 ~1s，之后 thaw 本身只需 ~170ms。

机制层教训：**deferred 光标适合「渲染优先级」（懒挂载重内容、让 indicator 高亮不被堵），绝不能驱动「native 生命周期控制信号」（freeze/thaw、screenVisible、音频 setActive）**——控制信号被 defer 的代价不是"晚一点渲染"，而是用户直视故障态（黑帧/静音/错误内容）整整一个繁忙期。

## Fix

`ExploreScreen.tsx` 一行：`pageActive` 改用即时 `activeTagId`；懒挂载的 `activeIndex` 计算仍走 `deferredActiveTagId`（保留 deferred 的本职）。commit `d88535487`。黑窗 ~1.1s → ~170ms（thaw 本身）。

彻底消黑（含 thaw 窗口）需 Android freeze 截帧盖层（对齐 iOS `releaseForCoveredState` 保帧），另立 native 专项。

## Verification

- logcat 起火/灭火抓真机：`grep "tag_commit\|setScreenVisible"` 比对时间差（修前 0.9~1.4s，修后应 <100ms）
- 走查项：横滑动画有无新增掉帧（thaw 注入提前到动画期是代价项）；快速连滑中间页误激活（thaw/freeze 对 + 埋点噪声）

## Prevention

1. 给任何会传到 native props / 生命周期 effect 的布尔加 deferred 前先问：**它是渲染优先级还是控制信号？** 控制信号（visible/active/freeze/audio）一律走即时值。
2. 排查「切回才出现、时长约一秒、繁忙期更糟」的 UI 故障时，优先怀疑 deferred/transition 类调度滞后——抓「手势事件 vs native 状态翻转」的 logcat 时间差即可实锤，无需插桩（native-feed 的 `[paging] setScreenVisible` 日志现成）。
3. 双端表现差异（iOS 轻 Android 重）≠ 平台 bug，先查两端在故障窗口里"裸露的是什么"（iOS 保帧 vs Android 黑 surface）。

## Keywords

useDeferredValue, screenVisible, freeze thaw, 黑闪, black flash, tab switch, native-feed, ExploreScreen, pageActive, deferred lag, 生命周期信号, WebView black surface
