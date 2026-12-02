# ReplayKit + WKWebView 录音的三个反直觉真相（appAudio 静音 / BGM=漏音 / 人声被淹）

## Symptom

iOS ReplayKit in-app 录屏（页面内容为 WKWebView 游戏）：成片 BGM 音质糊、人声"完全没有"、关掉 ReplayKit mic 后成片彻底无声。

## Context

Project: leap_loopit_rn。`ReplayKitScreenCaptureService` 写 screen.mp4 三轨：h264 视频 + aac 双声道（`.audioApp`）+ aac 单声道（`.audioMic`，replayd 开麦）。
验证手段：`xcrun devicectl device copy from` 拉沙盒文件 + `ffmpeg volumedetect/showspectrumpic` + 真机对照实验。

## Root Cause（三个事实）

1. **`.audioApp` 采不到 WKWebView 的声音**：tap 只覆盖 App 自己进程渲染的音频；WebKit GPU 是独立兄弟 session。实测整轨 mean=max=**-91.0dB**（每个采样=0，纯数字静音）。代码里 `// Keep mic capture enabled for app-audio stability` 的真实含义：mic 轨是唯一有内容的音轨，关 mic = 成片无声。
2. **成片里的 BGM 一直是麦克风收的扬声器漏音**：所以路由掉听筒→成片没 BGM；用户戴耳机录→必然没 BGM；媒体音量小→BGM 小。
3. **人声不是没录到，是被声学淹没**：底部扬声器距底部麦克风约 1cm，嘴距 30-50cm，BGM 外放时人声被压 20-30dB。对照实验：BGM 静音录制→人声清晰。该问题自功能上线起即存在，从未在"响 BGM"场景验收过人声。

## Fix / 终态方向（待排期）

- 人声：mic 采集换 `AVAudioEngine` + `setVoiceProcessingEnabled(true)`（VPIO 回声消除，减掉扬声器内容）
- BGM：接通 bridge 预留的 `web_to_native_audio_fallback`（H5 经 WebRTC 推页面音频给 native 写独立轨；需验证不触发 VideoChat）
- 自采 mic 备用链路已验证可行：`MicrophoneRecordingConfig.enabled` + `cameraConfig.includeAudio`（正式启用需录制时动态加输入，避免预览期橙点）

## Verification（判别工具）

- `ffmpeg -map 0:a:N -af volumedetect`：-91dB=数字静音（信号源问题）；-44dB≈房间底噪（物理 mic 在工作）
- 频谱图区分语音（不规则+低频谐波）vs 音乐（规律节拍竖条）
- 对照实验优先于盯电平数字：漏音也能把电平打到 -15dB

## Keywords

ReplayKit, audioApp 静音, WKWebView 录不到声音, app-audio stability, 漏音, mic bleed, 人声被淹没, AEC, VoiceProcessing, VPIO, devicectl, volumedetect, -91dB, web_to_native_audio_fallback
