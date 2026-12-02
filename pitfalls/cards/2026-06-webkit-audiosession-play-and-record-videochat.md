# 页面 navigator.audioSession.type='play-and-record' 触发 WebKit 通话模式（听筒+采集丢失）

## Symptom

给 WKWebView 页面注入 `navigator.audioSession.type = 'play-and-record'` 后：页面音频（BGM）物理输出到**听筒**，且 ReplayKit 录屏成片里**采不到**这部分声音。系统侧 App session 的路由日志可能仍显示 Speaker（按 session 各自路由，误导性极强）。

## Context

Project: leap_loopit_rn。录制页通过 `WebViewScripts.recordingPageCaptureAudibleRuntime()` 给页面注入 audioSession 声明，取值来自 `LoopitAudioPolicyCatalog` 的 `LoopitWebAudioPolicy.audioSessionType`。
`'play-and-record'` 值 06-05（`85d655b9b`）入目录但无人注入；06-10 17:23（`08f39e2a7`）capture 态 runtime 接电后当天引爆，且覆盖了同日上午 `0f71fa653` 的 ambient 修复。

## Root Cause

W3C Audio Session API 的 `'play-and-record'` 对 WebKit 的语义是「**页面在打音视频电话**」：WebKit GPU 进程 session 切 `PlayAndRecord + VideoChat`（syslog 实锤 `Mode = VideoChat, Active = YES, Playing = YES`），页面音频改走回声消除语音单元（VPIO）——该通道①输出在听筒（通话行为）②不属于普通媒体输出，ReplayKit app-audio tap 采不到。
**页面 audioSession.type 不是 native category 的镜像**，"与 native playAndRecord 对称"的直觉是错的。

## Fix

录制态页面声明改 `'ambient'`（或 `'playback'`），commit `d98216f75`。两者差异是产品取舍：ambient 跟随硬件静音拨片（拨片状态 iOS **无公开 API 可读**，别试图条件判断；App 自己的 playbackMuted 是另一回事、可读）；playback 不跟拨片、不易被打断。

## Verification

idevicesyslog grep `setting mode to 'VideoChat'`：修复前每次录制必现，修复后 0 次；BGM 恢复扬声器且重新进成片。

## Prevention

- 目录注释已写死禁令；建议架构测试断言 web 声明 ≠ 'play-and-record'
- 给页面选 audioSession type 时只问「页面自己干什么」（播放=playback/ambient），不要镜像 native 的录制需求

## Keywords

navigator.audioSession, play-and-record, WebKit, VideoChat, VPIO, 听筒, earpiece, WKWebView 音频, ReplayKit 采不到, audioSessionType, W3C Audio Session API
