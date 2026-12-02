# Loopit 预览播放器「播完/暂停就释放音频场景」→ 焦点回交唤醒背景游戏出声

## Symptom

评论列表里点开视频预览（盖在正在出声的 feed 游戏上），**视频播到结尾后，背景游戏自己复活出声**。
另一处类似：录屏分享预览（`NativeRecordingPreviewView`）播完也唤醒背景游戏。用户一度以为「都是 Android 的」，
但机制双端不同。

## Context

- `VideoPreviewModal.tsx`（expo-video）在 play 时 `acquireExclusiveAudioSceneAsync("camera-video-preview", ...)`，
  `playToEnd` 时 `releasePreviewAudioScene()` 释放。
- audio-session 模块 + 双端 native coordinator（`AndroidAudioFocusOwnerCoordinator` / `LoopitAudioSessionCoordinator`）。
- 2026-06，feature/video_share_comment。

## Root Cause

预览**视频播到结尾这种「瞬态停止」**就释放了独占音频场景，而释放会触发**焦点回交给上一个 owner（背景游戏）**：

- **Android**：`camera-video-preview` 在 `AndroidAudioFocusOwnerCoordinator` 里映射成
  `AUDIOFOCUS_GAIN_TRANSIENT`（瞬态焦点）。瞬态焦点的语义就是「我临时用，放手时系统把焦点还给上一个 owner」→
  一 release，系统给背景 feed 游戏发 `AUDIOFOCUS_GAIN` → 游戏 resume 出声。
- **iOS**：`camera-video-preview` 的 release policy 是 `external-audio` →
  `LoopitAudioSessionCoordinator.deactivateForExternalPlayback` → `setActive(false, [.notifyOthersOnDeactivation])` →
  `notifyOthersOnDeactivation` 主动通知被打断的 WebKit 媒体「可以恢复了」→ 背景游戏出声。
- 共因：**预览其实还开着**（用户只是看完了视频），不该在「视频播完/暂停」这种瞬态事件上把音频会话放给「别人」。
  iOS 原生录屏预览（`NativeRecordingModule.swift`）的 `handlePlaybackEnded`/`userPause` 也有同一类
  `deactivate(notifyOthers)`。

## Fix

- 预览盖在出声游戏上时（用 prop 标记，如 `overlaysActiveGame`），**playToEnd 只 `player.pause()`、保留 lease**，
  不 release；等用户真正**关闭浮层**（visible=false / cleanup）才释放。
- 顺带：全局静音时根本**不抢**这个独占场景（用 silent player policy 静音播放）→ 没抢就没焦点回交可言。
- 决策（静音 vs 有声、抢不抢场景）收进 audio-session 模块（`resolveCapturedPreviewPlayerScene`），组件只消费（见 DESIGN.md）。

## Verification

`__DEV__`-gated `[cmtvid]` 日志（Metro 看）：`playToEndHold heldLease=true`（有声态播完保留 lease 不释放）；
真机听感确认背景游戏播完不复活。双端各自机制：Android 看 focus owner、iOS 看 setActive notify。

## Prevention

- 任何「预览/临时播放器」释放独占音频场景前，先问：**界面还在前台吗？** 在 → 别因「内容播完/暂停」就 release，
  只该在「真正离开/关闭」时 release。
- Android `AUDIOFOCUS_GAIN_TRANSIENT` 的语义=放手即回交上一 owner；iOS `notifyOthersOnDeactivation` 同义。
  「释放音频焦点」≈「主动唤醒背景播放」，不是中性操作。
- 「背景音乐/游戏莫名复活」先查：是不是某个前台预览在播完/暂停时 release/deactivate 了音频会话。
- 同类 bug 双端机制可能不同（Android 瞬态焦点 vs iOS notifyOthers），别因为「Android 没在那个文件管音频」
  就断定无关——往焦点 owner 仲裁层 + CaptureKit 找。

## Keywords

loopit, 音频焦点, AUDIOFOCUS_GAIN_TRANSIENT, 焦点回交, notifyOthersOnDeactivation, setActive false, 背景游戏复活出声, VideoPreviewModal, camera-video-preview, exclusive audio scene, playToEnd, AndroidAudioFocusOwnerCoordinator, LoopitAudioSessionCoordinator, NativeRecordingModule, 预览播完释放场景
