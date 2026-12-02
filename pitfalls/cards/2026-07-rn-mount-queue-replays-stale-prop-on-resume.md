# RN 挂载队列在 Activity paused 时停派发，resume 首帧重放陈旧 prop —— 别让 native 靠 RN 转告它自己就知道的事

## Symptom

Android 回前台瞬间，刚恢复的游戏被立刻冻结又恢复，音频闪断：

```
20:03:23.140  onHostResume activeIndex=8 screenVisible=true
20:03:23.140  [audio] cell ACTIVATE pos=8 → setActive + 2 thawScripts     ← 正确恢复
20:03:23.159  setScreenVisible true→false sinceResume=20ms lifecyclePaused=false   ← 陈旧值到货
20:03:23.160  DEACTIVATE caller=screenHidden prevActive=8
20:03:23.163  [audio] cell DEACTIVATE pos=8 → 2 freezeScripts             ← 又停了
20:03:23.338  FREEZE#1:PHASER_PAUSE / FREEZE#2:DEEP_FREEZE                ← 完整冻结跑了一遍
20:03:23.379  setScreenVisible false→true sinceResume=240ms
20:03:23.379  ACTIVATE pos=8 caller=screenVisible                          ← 再恢复
```

一次回前台跑了两轮 freeze/thaw。**13 次前后台循环 100% 复现**，与后台时长无关（1.5 秒也中）。

## Context

- 2026-07-27，`/Users/buyi/yongyue/leap_loopit_rn`，`modules/native-feed`
- RN 0.81.5，`newArchEnabled=true`（Fabric + Bridgeless，日志可见 `BridgelessReact` / `ReactHostImpl`）
- 相关文件：`FeedPagingPresenter.kt`、`app/(tabs)/index.tsx`、
  `src/components/auth/useLoginEntryGamePlaybackGate.ts`

## Root Cause

**「App 是否在前台」这一个事实存在两个真源，其中一个走的通道会重放陈旧值。**

| 真源 | 位置 | 通道 | 可靠性 |
|---|---|---|---|
| A | native `lifecyclePaused` | Activity 生命周期回调 | 同步、准确 |
| B | RN `appState === "active"` | RN prop → native | **Activity paused 期间停派发** |

RN 把 B 揉进 `screenVisible` prop 传给 native：

```ts
isGameScreenVisible = isFocused && appState === "active" && !isGameSurfaceBlocked
nativeFeedScreenVisible = isFocused && isGameScreenVisible && !launchCovering
```

而 RN 的挂载操作靠 Choreographer 帧回调派发，**Activity paused 时回调被摘掉**：

```java
// FabricUIManager.java:1122（Paper 的 UIViewOperationQueue 同理）
public void onHostPause()  { mDispatchUIFrameCallback.pause(); }
public void onHostResume() { mDispatchUIFrameCallback.resume(); }

void pause() {
    ReactChoreographer.getInstance().removeFrameCallback(CallbackType.DISPATCH_UI, this);
    mShouldSchedule = false; mIsScheduled = false;
}
```

于是：进后台算出的 `screenVisible=false` 卡在队列里整个后台时长，**resume 后第一帧被冲出来**。
两个时间差正好互相印证：

| 间隔 | 实测 | 对应 |
|---|---|---|
| resume → 陈旧 false | 7–22ms | 恢复帧回调后的第一个 vsync（60Hz≈16.7ms） |
| false → true | 108–294ms | JS 收 AppState → React 重渲染 → 下一批派发 |

**后果是两头都反**：后台期间 native 的 `screenVisible` 保持 `true`（该 false），
回前台瞬间变 `false`（该 true）。

**为什么潜伏 4 个多月没被发现**：音频停止走的是真源 A（`onPoolHostPause` 里
`activeMgr?.setActive(false)`，**全程不读 `screenVisible`**），一直在正确兜底。
只有靠 `screenVisible` 的那批读取点在后台误判，而后台没有 UI 事件去触发它们——
错误是潜伏的，直到 `screenVisible=false` 的处理逻辑演进出「真的会释放资源」的副作用才爆出来。

## Fix

**消除双真源：前后台只认 native 生命周期，RN 只传它独有的信息。**

native 侧（`FeedPagingPresenter.kt`）：

```kotlin
private var rnScreenVisible: Boolean = false                       // RN 输入：焦点 + 浮层遮挡
val screenVisible: Boolean get() = rnScreenVisible && !lifecyclePaused   // 实际可见

// 副作用收敛到单一出口：两个输入任一变化都必须调用
private fun syncEffectiveVisibility(caller: String) { ... }
// setScreenVisible / onPoolHostPause / onPoolHostResume 各调一次
```

RN 侧（新增一个不含 `appState` 的输出，原值不动以免影响其它消费方）：

```ts
const isGameSurfaceVisibleForNative = isFocused && !isGameSurfaceBlocked;
// index.tsx: nativeFeedScreenVisible = isFocused && isGameSurfaceVisibleForNative && !launchCovering
```

**两步必须一起做**：只改 native，陈旧 false 照样写进 `rnScreenVisible`；
只改 RN，native 失去后台判据，那批只读 `screenVisible` 的地方会误判"可见"。

## Verification

定位判据（加一行即可坐实，不用猜）：

```kotlin
val sinceResume = if (lastHostResumeMs == 0L) -1L else SystemClock.uptimeMillis() - lastHostResumeMs
FeedLog.w(TAG, "[paging] setScreenVisible ... sinceResume=${sinceResume}ms lifecyclePaused=$lifecyclePaused")
```

- 实测 `sinceResume=10ms lifecyclePaused=false` → native 明确知道没暂停，RN 却说不可见 = 铁证
- 修复后：前后台期间 `setScreenVisible(rn)` **0 次**，`effectiveVisible` 每次前后台各翻转一次
- 游戏页 freeze/thaw 往返 **2 轮 → 1 轮**；`cell ACTIVATE` resume 时只 1 次
- 单测 868 例，失败集合与基线逐条一致

## Prevention

1. **同一个事实只保留一个真源。** native 自己能同步获知的状态（前后台、窗口挂载、Activity 生命周期），
   不要再让 RN 传一份副本下来 —— RN 的 prop 通道在 paused 期间不保证送达时序。
2. **RN prop 只该承载 native 不知道的信息**（导航焦点、业务浮层遮挡、用户配置）。
3. **判断"信号是否可信"看它的通道**：会在生命周期变化时停摆/重放的通道，
   不能用来驱动有副作用的动作（冻结资源、释放 WebView、停音频）。
4. 一个信号从"只读提示"演进成"会释放资源的指令"时，**必须重审它的通道可靠性**——
   本例三次提交单看都合理，跨 4 个月、2 个作者，review 时不可能看出来。
5. 排查前先确认**新旧架构**：本次曾引用 Paper 的 `UIViewOperationQueue` 当依据，
   而该 App 跑的是 Fabric/Bridgeless，源码根本不在执行路径上（行为一致纯属巧合）。

## Keywords

React Native, Fabric, Bridgeless, FabricUIManager, UIViewOperationQueue, DispatchUIFrameCallback,
ReactChoreographer, onHostPause, onHostResume, AppState, screenVisible, 双真源, 陈旧值重放,
挂载队列, native-feed, FeedPagingPresenter, lifecyclePaused, freeze thaw 往返
