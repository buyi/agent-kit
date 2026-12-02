# Playbook · 用 CDP 验尸 Android WebView（含第三方 SDK 自己创建的）

> 工具：[`tools/webview-cdp.mjs`](../tools/webview-cdp.mjs)（零依赖，Node 18+ 的 fetch + Node 22 的全局 WebSocket）
> 首次实战：2026-08-20 定位 Google Swipeable Interstitial 广告黑屏（SIMID creative 音频解码崩）
> 关键词：CDP, DevTools Protocol, WebView, adb forward, localabstract, abstract socket, 广告黑屏, video error

## 什么时候用

- WebView 里的东西「不出来」，但 native 侧日志全绿（View 挂上了、尺寸对了、埋点全发了）
- 需要看**第三方 SDK 自己 new 的 WebView**（广告 / 支付 / 地图），Kotlin 代码根本摸不到它
- 想拿 `<video>.error.message`、DOM 计算样式、页面自身截图这类 native 侧永远拿不到的证据

判据：**「View 挂上了」≠「用户看得见」。宿主链路全绿时，下一层证据必须取到渲染层。**

## 前提

进程里有人调过 `WebView.setWebContentsDebuggingEnabled(true)` —— 这是**进程级静态开关**，
一旦有人打开，全进程所有 WebView 都可 inspect，**包括别人家 SDK 的**。

本仓两处（都按 debuggable 门控，release 包不开）：

```
android/app/src/main/java/com/seedleap/loopitapp/MainApplication.kt:116   if (BuildConfig.DEBUG)
modules/native-feed/.../core/WebViewFactory.kt:1170                       if (flags and FLAG_DEBUGGABLE)
```

## 工具用法

```bash
cd ~/yongyue/memory/pitfalls/tools

./webview-cdp.mjs list                       # 列出所有 WebView（● = 可见且有尺寸）
./webview-cdp.mjs media 0                    # 打 video/audio 状态（穿 shadowRoot）← 排查"画面不出来"首选
./webview-cdp.mjs dom 0 '#adContainer'       # 打 DOM 树（矩形 / display / 背景）
./webview-cdp.mjs eval 0 'document.title'    # 执行任意 JS
./webview-cdp.mjs shot 0 out.png             # 截该页面（不受宿主遮挡影响）
./webview-cdp.mjs console 0 30               # 实时 tail console 30s

# 选项
--pkg com.xxx    默认 com.seedleap.loopitapp
--pid 12345      跳过 pidof
--port 9333      本地转发端口
--serial <s>     多设备
```

`<target>` 可以是 `list` 的序号，也可以是对 `location.href` 的子串匹配（如 `mads/gma`）；
匹配到多个时优先取 visible 且有尺寸的那个，并把候选打到 stderr。

## 原理（手工做一遍等于工具的四步）

```bash
# 1. pid（每次重启都变，别写死）
PID=$(adb shell pidof com.seedleap.loopitapp)

# 2. 确认 socket 存在。abstract socket 显示为 @ 开头（实际首字节是 \0）
adb shell cat /proc/net/unix | grep devtools
#   → @webview_devtools_remote_20474
#   查不到 = 该包没开 debug，release 包压根不 bind 这个 socket

# 3. 打隧道：电脑本地端口 → 手机上的 abstract socket（写 localabstract: 时要去掉 @）
adb forward tcp:9333 localabstract:webview_devtools_remote_$PID

# 4. 列目标，拿 webSocketDebuggerUrl（Chromium 自己吐的，不用编）
curl -s http://127.0.0.1:9333/json/list
```

拿到 `webSocketDebuggerUrl` 后，所有能力都靠往它发 CDP 命令：
`Runtime.evaluate` / `Page.captureScreenshot` / `Runtime.enable`+`consoleAPICalled` / `Network.enable`。

### 概念速查

| 概念 | 一句话 |
|---|---|
| **CDP** | Chrome DevTools Protocol，F12 面板 / Puppeteer / Playwright 说的同一套 JSON-RPC。架在 WebSocket 上，因为要双向推事件 |
| **unix domain socket** | 同机进程通信，不走网络栈，没有 IP/端口，靠「名字」碰头 |
| **abstract socket** | UDS 的一种命名方式：`sun_path[0] == '\0'`，名字只在内核表里，文件系统上什么都没有。显示成 `@xxx`。无权限位（靠 SELinux/UID 管），进程死了名字自动回收，沙箱里没可写目录也能用 —— 所以 Android/Chromium 爱用 |
| **`adb forward LOCAL REMOTE`** | 电脑监听 → 转给手机。本次场景 |
| **`adb reverse REMOTE LOCAL`** | 手机监听 → 转给电脑。Metro 8081 / 本地 mock / 抓包代理 |
| 记忆法 | **第一个参数永远是「谁监听」**。forward 电脑听所以本地在前，reverse 手机听所以远端在前 |

## 三个坑

1. **`/json/list` 的 `url`/`title` 不可信**。`loadDataWithBaseURL` 加载的页面一律显示 `about:blank`。
   → 见 [card](../cards/2026-08-cdp-json-list-url-unreliable.md)。工具的 `list` 已经代你连上去问 `location.href`。
2. **`adb forward` 会掉**（`kill-server`、拔线、App 重启换 pid）。工具每次都重新解析 pid + 重建转发，幂等安全。
3. **别装 `ws`**。Node 22 自带全局 `WebSocket` 和 `fetch`，零依赖。
   （若确实在 Node < 22：仓库 `node_modules` 里有 `ws`（react-native/metro 的传递依赖），
   脚本放仓库外时用 `NODE_PATH=<repo>/node_modules node x.js`。）

## 实战范例：广告黑屏 → 5 分钟定位到 `<video>` 解码错误

native 侧全绿（`sdk/attached` + `ad_impression` + `ad_paid` + `hold_started`，
`view/adview overflow=0`，uiautomator 确认 WebView 在树上尺寸正确），屏幕却是黑的：

```bash
$ ./webview-cdp.mjs list
[0] ● visible 392x704  complete  https://googleads.g.doubleclick.net/mads/gma?caps=...mraid1_mraid2_

$ ./webview-cdp.mjs dom 0 '#adContainer'
DIV#adContainer  [0,0 392x704]  block
  DIV.simidVideoPlayerTopBar     [0,0 392x50]  grid bg=rgb(45,43,49)   ← 只有这条在画
    DIV.simidProgressBarBar      [2,4 1x4]                            ← 进度≈0，从没播起来
  DIV.singleAdContainer          [0,0 0x0]  none                      ← 画面容器被藏了
    LIMA-VIDEO                   [0,0 0x0]  none
      #shadow-root
        VIDEO

$ ./webview-cdp.mjs media 0
{ "readyState": 4, "paused": true, "currentTime": 0.046, "duration": 13.18,
  "errCode": 3,
  "errMsg": "PipelineStatus::PIPELINE_ERROR_DECODE: Failed to send audio packet for decoding: ..." }
```

**结论：音频解码在开播 46ms 崩了 → Chromium 媒体管线整条挂 → SIMID 把画面容器置 `display:none`。**
这句 `errMsg` 在 native 侧永远拿不到。

## 副产品认知：Google 广告 adView 本质是 WebView

`ad.getView()` 返回原生 ViewGroup（混淆名 `zw0`），但创意是网页：

```
zw0 (ViewGroup)
 └── android.webkit.WebView   ←─ AFMA / GMSG JS 桥 ─→ 原生 SDK
      └── sdk-core-android.html 壳
           └── mads/gma?caps=...mraid1_mraid2  创意页
                └── #adContainer → SIMID 播放器 → <lima-video> → #shadow-root → <video>
```

- **AFMA**：SDK 注入创意页的 JS API（`window.AFMA_ReceiveMessage`），
  `onshow` / `onhide` / `onAdVisibilityChanged` / `onDefaultPositionReceived` 都走它
- **GMSG**：创意 → 原生的反向消息，走 `gmsg://mobileads.google.com/...` 伪协议
- **MRAID**：IAB 的富媒体广告 JS 标准，请求参数里的 `caps=...mraid1_mraid2` 就是能力声明

推论：**广告创意和 App 自己的 WebView 共享同一套 Chromium 进程组与媒体资源** ——
排查「广告偶发不出画面」时，同进程其他 WebView 的媒体占用是合法怀疑对象。
