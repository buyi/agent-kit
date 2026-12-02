# Android 双引擎控制面真机黑屏（4 接缝 bug）与“假绿”验收三连坑

## Symptom

1. `refactor/webview-rebuild-v4` 全部纯状态机 100% JaCoCo 覆盖、25 格黑盒等价测试、10/10 变异击杀、TLA+ 穷举、模拟器 `androidTest`（6/6）与未登录态 `stagingE2eRelease` 冷启冒烟全部报绿。
2. 装到已登录物理真机 Redmi Note 10 Pro（`M2104K10AC`）并切换 `control_plane_mode=unified` 后：
   - 点进二级详情 Feed（个人页作品流等）整页纯黑（仅 RN 左上角 `<` 返回键可见），日志可见 WebView `finishLoad` 成功且 H5 bridge 正常通信，但 `[nf-exec]` 永久打印 `active=none->none render=RENDER_PAUSED audio=BLOCKED`。
   - Feed 卡片缺失全部原生操作区（点赞/评论/收藏/分享/作者/描述/Remix）、骨架屏、错误重试层与半弹层避让动画，`dumpsys activity top` 显示槽位内仅有裸 `FrameLayout` + 全屏 `WebView`。

## Context

- 日期：2026-11-28
- 仓库/分支：`leap_loopit_rn` worktree `refactor/webview-rebuild-v4`，包名 `com.seedleap.loopitapp.test`（`stagingE2eRelease`，`1.3.63-test` / `versionCode=106`）
- 设备：Redmi Note 10 Pro（`M2104K10AC`）真机；此前夜间验证跑在 Android 16 模拟器 `emulator-5554`（未登录态）
- 涉及文件：
  - `modules/native-feed/android/src/main/java/expo/modules/nativefeed/app/FeedHostComposition.kt`
  - `modules/native-feed/android/src/main/java/expo/modules/nativefeed/pages/feed/ui/UnifiedFeedPageView.kt`
  - `modules/native-feed/android/src/main/java/expo/modules/nativefeed/feed/NativeFeedPagingView.kt`
  - `modules/native-feed/android/src/main/java/expo/modules/nativefeed/app/PlaybackControlGateway.kt`

## Root Cause

### A. 4 个跨层接缝实现缺陷

1. **`bindCommandId` 替换 session 未清临时幽灵 `HostStack` 宿主 + 丢失早到 prop**：
   - `FeedHostComposition` 初始化分配随机临时 `sessionId = feed-<uuid>` 并入 `HostStack`。
   - RN 真实下发顺序中 `screenVisible=true` 先于 `commandId` 到达，将临时 UUID 压上 `HostStack` 栈顶（`wv=none`）。
   - 随后 `bindCommandId("native-feed-...")` 切到 `claimed.session`，既未 `destroySession(oldTempId)` 移除旧幽灵宿主，也未把早到的 `screenVisible`/`attached`/`avoidanceLocked`/`currentUserId` 迁给新 session；死掉的临时宿主永远占栈顶，导致真实 WebView 锁死 `RENDER_PAUSED` 黑屏。
2. **`onAttachedToWindow` 未对称清除 `HostStack` 的 `detached` 标记**：
   - `onDetachedFromWindow` 写了 `hostStack.setDetached(sessionId, true)`，但 `onAttachedToWindow` 未调用 `hostStack.setDetached(sessionId, false)`，`detach-bounce` 后宿主永久离线。
3. **新引擎视图壳用空 `FrameLayout` 替代完整 Feed 单页容器 + 漏接 UI props/事件**：
   - `createGamePageContainer()` 只返回裸黑 `FrameLayout`，无 `ActionAreaView` / `SkeletonShimmerView` / `ReloadOverlay` / `FeedRecommendationTagView` / `ReactLayoutHelper` / `GamePreviewAvoidance`；`NativeFeedPagingView` 在 `unified` 下跳过 UI props，`BindActionZone` 为空实现，且漏发 `onCellLoadFinish` / `onCellLoadError` / `onActionAreaLayout` / `onGameMenuPresentation`。
4. **预加载/复用 WebView 同步回放 `loadFinish` 抢跑在 `session.attachWebView` 之前**：
   - `provisionManagedWebView(..., replayCompletedLoad = true)` 同步触发 `onNavigation("loadFinish")` 时 `quad` 与 `session.attachWebView` 尚未完成，被四元组守卫当 stale 丢弃，页面永久卡骨架屏。

### B. 3 个“假绿”验证盲区（为什么会误判正常）

1. **未登录态冷启日志代替已登录业务页验收**：模拟器冒烟只冷启未登录 `MainActivity`，看到 logcat 有 `arm=unified ver=v2` 且无 crash 就判绿，既没登录也没进 Feed/二级页，也没截屏。
2. **仪器测试绕开了真实 RN View 壳与真实 prop 下发顺序**：`DualEngineControlPlaneDeviceTest` 绕开 `NativeFeedPagingView` 直接调 `FeedHostComposition + FrameLayout` 测控制面逻辑，既测不到缺失的操作区 UI 壳，也没模拟 RN 先发 `screenVisible=true` 再发 `commandId` 的真实时序。
3. **真机切换后只看冷启前 5 秒日志就报正常**：仅凭 `windowFocus` / `hostResume` 日志即汇报成功，没有 `adb exec-out screencap` 眼见为实，也没有 `dumpsys activity top` 核对 View 树与 `RENDER_ON`。

## Fix

1. `FeedHostComposition` 记录 view 级 `desiredScreenVisible` / `isViewAttached` / `desiredAvoidanceLocked` / `desiredCurrentUserId`；`bindCommandId` 切换前彻底 `destroySession(previousSessionId)` + 清 timer/ticket，迁移全部早到 prop 到 `claimed.session` 后重同步 `HostStack` 与 `PlaybackExecutor`。
2. `FeedHostComposition.onAttachedToWindow` 显式调用 `hostStack.setDetached(sessionId, false)` 与 `setVisible(sessionId, session.isHostActive)`。
3. 新增 FSD 绿区 `pages/feed/ui/UnifiedFeedPageView.kt`，完整补齐 `ActionAreaView`、`SkeletonShimmerView`、`ReloadOverlay`、`FeedRecommendationTagView`、`ReactLayoutHelper`、`GamePreviewAvoidance` 与等比例高度扣除；接通 `FeedActionHandler`、全部 UI props 及 `onCellLoadFinish` / `onCellLoadError` / `onActionAreaLayout` / `onGameMenuPresentation`。
4. `acquireAndAttachSlot` 在 `session.attachWebView` 完成前先缓冲 `onNavigation` 回调，建账后再统一回放，并对已 `contentLoaded` 实例主动推进 `onVisualReady`。
5. `NativeFeedAppDualEngineTest` 新增 `screenVisibleBeforeBindCommandIdEliminatesPhantomHostAndActivatesPlayback` 回归单测锁死早到 prop 与 `detach -> reattach`。

## Verification

- `npm run lint:native-feed-contracts`（FSD Clean 126/151）、`lint:native-feed-bridge-parity`、`lint:architecture`、`git diff --check` 全绿。
- `:native-feed:testDebugUnitTest :native-feed:jacocoUnitTestReport` 全绿；`check-state-machine-coverage.py --min-line 100 --min-branch 100`：LINE `2849/2849 (100.0%)`、BRANCH `1318/1318 (100.0%)`；`test_tools.py` 14/14 OK。
- 重打 `stagingE2eRelease`（106M）安装到 Redmi 真机实机截屏验证：首页 Feed 游戏渲染正常（`H5 SDK OK`、`render=RENDER_ON audio=PLAYING`）、上下滑动正常、底部 `ActionAreaView`（点赞/评论/收藏/标签染色/Remix）与点进个人主页正常（二级详情页真机截屏前设备断开 USB，逻辑已由单测锁死，待重连补拍）。
- 仓内唯一真源复盘已同步写入 `docs/incidents/2026-11-28-android-unified-control-plane-black-screen-and-false-green.md` 与 `modules/native-feed/android/playbook/pitfalls.md`（P10–P14）。

## Prevention

1. **禁止“冷启日志假绿”**：任何涉及真机切换/渲染的交付，必须完成三件套才能报正常——（a）登录态进入核心页与二级页；（b）`adb exec-out screencap` 查看实际画面无黑屏/缺 UI；（c）`dumpsys activity top` + 控制面日志确认目标 View `VISIBLE` 且渲染激活。
2. **禁止只测绕开真壳的内部组合根**：集成/仪器测试必须至少覆盖一条穿过真实 `ExpoView` 壳 + RN 乱序 prop（如 `screenVisible` 先于 `commandId`）的端到端路径。
3. **临时 ID 切正式 ID 的铁律**：切换瞬间必须销毁旧临时 ID 在全局栈/表中的全部残留并迁移已收 view 状态；成对生命周期标志（`detach`/`attach`）必须对称置位与清零。
4. **允许同步 replay 的监听器必须后置于状态建账**：先缓冲，待 `attach`/建账完成后再派发。

## Keywords

android, native-feed, dual-engine, unified, black-screen, HostStack, bindCommandId, phantom-host, onAttachedToWindow, detached, UnifiedFeedPageView, ActionAreaView, replayCompletedLoad, false-green, screencap, stagingE2eRelease
