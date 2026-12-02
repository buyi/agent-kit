# Loopit iOS 录屏路由被钉到听筒（replayd 开麦 + session 互踢）

> 2026-06-11 修订：根因与修复经全量 syslog + 对照实验钉死，取代本卡早期版本的推测。
> 完整文档：`/Users/buyi/yongyue/newer/doc/2026-06-11-recording-bgm-earpiece-audio-architecture.md`

## Symptom

iOS 录屏点击「开始录制」瞬间，游戏 BGM 从扬声器切到听筒（Receiver），持续到录制结束才恢复。App 自己的 routeChange 日志可能仍报 Speaker（看的是自己 session，不是实际出声的 WebKit session）。

## Context

Project: leap_loopit_rn，分支 feature/video_share_comment。
录制时在场的三条 audio session：App 主 session（唯一可配）、WebKit GPU session（BGM 实际播放方）、replayd session（ReplayKit 开麦，`PlayAndRecord_WithBluetooth` **无 defaultToSpeaker**，默认路由=听筒）。

## Root Cause

`85d655b9b`（06-05 #638）把录制音频配置迁到 `LoopitAudioSessionCoordinator` scene 目录时，`.screenRecordingExclusive` 丢了 3 月初版就有的 `.mixWithOthers`：

1. NonMixable 的 App session 与 WebKit BGM session（也是 NonMixable）互相打断（syslog 连串 `cmsInterruptSession` 乒乓）
2. replayd 开麦（`RPMicAudioCaptureManager`，`SetIsRecording: Client ... has started recording`）那一刻 App session 正处于被打断的 inactive 状态
3. 仲裁场上无人声明 `defaultToSpeaker` → 按 replayd 默认值路由进听筒，直到录制 stop replayd 松手

实测：听筒窗口起止 = replayd 录音起止，秒级吻合。

## Failed Fixes（实测无效，勿再试）

- `overrideOutputAudioPort(.speaker)`（apply 后 + routeChange 守卫双管齐下）：打不过另一进程**活跃录音 session** 的路由偏好，override 反复触发反复被拽回
- 关 `RPScreenRecorder.isMicrophoneEnabled`：听筒依旧（还有 WebKit VideoChat 因素），且**成片彻底无声**（mic 通道是唯一有内容的音轨，见姊妹卡）

## Fix

`.screenRecordingExclusive` options 加回 `.mixWithOthers`（commit `d98216f75`）：App session 与人无争 → 全程稳定 active → `defaultToSpeaker` 声明永远在场压阵 → replayd 开麦也拽不走路由。

## Verification

idevicesyslog：录制全程 `New device routes = [SpeakerAndMicrophone~Speaker~]`，零 Receiver；mic 开启状态下复测通过。

## Prevention

- 录制场景的 `mixWithOthers` 是硬依赖（BGM 在 WebKit 兄弟 session 上，独占必打断自己人）——代码注释已写明，建议在 `playbackAudioSessionArchitecture.test.ts` 加断言
- 副作用知情：录屏期间不打断第三方 App 音频（3 月起的原始行为）

## Keywords

ReplayKit, replayd, RPMicAudioCaptureManager, Receiver, 听筒, mixWithOthers, NonMixable, cmsInterruptSession, defaultToSpeaker, 路由仲裁, audiomxd, overrideOutputAudioPort 无效
