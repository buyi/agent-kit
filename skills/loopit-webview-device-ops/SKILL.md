---
name: loopit-webview-device-ops
description: Android 真机上操作、调试与压测 Loopit WebView 的标准工作流：负责 stagingE2eRelease 构包安装、ADB CDP 常驻端口转发（localhost:9223）与 chrome-devtools-redmi MCP 接线、loopit-panels / device-mirror (:8787) 原生 logcat 联动、真机手势与 Deep Link 操控，以及可复跑连滑基准对比。适用于真机 WebView 实时联调、LCP/连滑验证和双层日志对账；深度帧率/CPU 热点归因转 loopit-webview-performance，功能验收合同转 loopit-device-harness。
---

# Loopit WebView 真机操作与实时联调

本技能把 Android 真机上 **WebView（Chromium 内核）** 与 **原生壳（WebViewPool / SlotManager / NativePerfLog）** 两条链路接通，做到随时可操作、可观测、可复跑对比。

## 1. 环境前置与铁律

1. **必须用 `stagingE2eRelease` 变体抓 CDP**
   - 构建命令（需 JDK 17）：
     ```bash
     JAVA_HOME=/opt/homebrew/opt/openjdk@17 ./android/gradlew -p android :app:assembleStagingE2eRelease
     ```
   - 产物：`android/app/build/outputs/apk/staging/e2eRelease/app-staging-e2eRelease.apk`
   - 原因：兼具 Release 优化与内嵌 JS bundle、`debuggable=true`（暴露 `webview_devtools_remote_<pid>`）及 debug 签名（无需 `android/key.properties`）。`assembleStagingRelease` 会因缺 release keystore 失败。
2. **CDP 端口避开 `9222`，固定用 `127.0.0.1:9223`**
   - 宿主机桌面 Chrome 常占用 `9222`；统一用 `9223` 绑定红米 `com.seedleap.loopitapp.test` 的 `localabstract:webview_devtools_remote_<pid>`。
   - 使用 [keep_cdp_forward.py](scripts/keep_cdp_forward.py) 常驻守护：App 重启（PID 变化）或 USB 重插后 ~2s 自动重绑。
3. **Chrome DevTools MCP 必须带 `--experimentalIncludeAllPages`**
   - 全局配置位置：`~/.gemini/config/mcp_config.json` 与 `~/.gemini/antigravity/mcp_config.json`：
     ```json
     "chrome-devtools-redmi": {
       "command": "/Users/buyi/.local/bin/npx",
       "args": [
         "-y", "chrome-devtools-mcp@latest",
         "--browserUrl", "http://127.0.0.1:9223",
         "--experimentalIncludeAllPages",
         "--usageStatistics=false"
       ]
     }
     ```
   - 漏掉 `--experimentalIncludeAllPages` 会导致 Android WebView target 不可见。
4. **原生 Logcat 优先用 `loopit-panels`（`device-mirror :8787`），并核对真活度**
   - 检查命令：`~/yongyue/loopit-panels/status.sh`
   - **真活度必查**：不要只看 `http=200`；连续两次请求 `curl -s http://localhost:8787/api/status` 确认 `logs` 字段在递增。USB 重新枚举后旧 `device-mirror` 进程可能僵死（`logs` 停住、`frameBuffer.running=false`），此时杀掉旧 `device-mirror` 进程再执行 `~/yongyue/loopit-panels/up.sh` 恢复。
   - 开启原生 WebView 性能埋点：
     ```bash
     adb -s <serial> shell setprop log.tag.LoopitNativePerf DEBUG
     ```
   - **定向抓 logcat 铁律**：红米联发科 GPU（`gralloc4`/`GPUAUX`）高频刷屏，数秒就会冲爆默认 256K ring buffer：
     - 离线采集必须先 `adb -s <serial> logcat -G 16M`，并采用**流式子进程（`stdout=PIPE` 逐行读）**，禁止跑完再 `logcat -d`。
     - 禁止 `-s Tag1:I Tag2:D *:S` 混写（尾部 `*:S` 会覆盖前面所有 Tag 导致输出 0 行）；用 `-s Tag1:I Tag2:D` 即可。

## 2. 双层观测分工

| 观测层 | 工具入口 | 适用问题 | 边界 |
| --- | --- | --- | --- |
| **WebView Chromium 内核** | `chrome-devtools-redmi` MCP（交互式）/ `http://127.0.0.1:9223` + `tools/android/webview-perf/`（批量 Trace/Lighthouse） | 当前 3 槽页面 URL、Console 报错、Network 瀑布、DOM/样式、JS `performance.getEntries()`、Performance Trace、截图 | 仅覆盖 WebView 内核；Network/Console 仅记录 MCP 连上之后的事件；App 被杀重建 PID 时需重连一次 |
| **Android 原生壳层** | `device-mirror :8787` / `panels-android :8083` / 流式 `adb logcat -s LoopitNativePerf:I newnativefeed:D VendorResourceCache:I` | `WebViewPool` 分配/回收、`SlotManager` `REASSIGN`/驱逐、`CellWebViewManager` 状态机、`NativePerfLog` 毫秒级阶段耗时、`[!!!!]` 异常 | 看不到网页内部 JS 执行栈与子资源解析细节，需与 CDP 对齐时间轴 |

## 3. 真机操作与 Deep Link 规范

1. **Deep Link 必须整段单引号传给 Android `sh`**
   - 正确：
     ```bash
     adb -s <serial> shell "am start -W -a android.intent.action.VIEW -d 'leaprn://feed/tag_feed?feedSourceKind=live&feedId=01a1f1bf-b64d-7f83-a009-c34e6beaa650&initialIndex=0&entry_page=%2Fmultiplayer&home_multiplayer_new=true' com.seedleap.loopitapp.test"
     ```
   - 错误：把含 `&` 的 URL 拆成多参数传给 `adb shell am start ...`（Android `sh` 会把 `&` 解析成后台运行符，截断参数）。
2. **竖向滑页手势坐标（红米 `1080×2260`）**
   - WebView 区域 `[0,214][1080,1883]` 拦截触摸给游戏，不能在其上划 Feed。
   - 底部标题文字 `[154,2026][770,2125]` 可点击，在其上起滑会误触弹出详情面板中断连滑。
   - **安全起滑区**：底部右侧空白操作区 `(680, 1950) → (680, 950)`，时长 `180ms`：
     ```bash
     adb -s <serial> shell input swipe 680 1950 680 950 180
     ```
3. **等待目标 Feed 就绪**
   - 监听 `LoopitNativePerf` 的 `"ev":"set_feed_data"` 时，必须校验目标列表长度或 `targetGameId`（如 Playing Now `itemCount >= 15`），避免误把 Home Feed（`itemCount = 3`）当成目标页过早开滑。

## 4. 常用一键操作

### A. 启动/核对常驻 CDP 通道
```bash
python3 ~/yongyue/skill/shared-skills/loopit-webview-device-ops/scripts/keep_cdp_forward.py --port 9223
# 验证通道：
curl -s http://127.0.0.1:9223/json/version
curl -s http://127.0.0.1:9223/json/list
```

### B. 一键跑可复跑 15 滑基准对照（Before vs After）
```bash
# 安装前（旧包）
python3 ~/yongyue/skill/shared-skills/loopit-webview-device-ops/scripts/swipe_benchmark.py \
  --out /tmp/swipe15_before.logcat.txt --swipes 15 --pause 1.8

# 编译安装新包后
adb -s <serial> install -r android/app/build/outputs/apk/staging/e2eRelease/app-staging-e2eRelease.apk
python3 ~/yongyue/skill/shared-skills/loopit-webview-device-ops/scripts/swipe_benchmark.py \
  --out /tmp/swipe15_after.logcat.txt --swipes 15 --pause 1.8

# 仅汇总已有日志
python3 ~/yongyue/skill/shared-skills/loopit-webview-device-ops/scripts/swipe_benchmark.py \
  --out /tmp/swipe15_after.logcat.txt --summarize-only
```

核心对照指标（固定同节奏、同列表）：
- 预载健康度：`settled_pages`、`ready_swipes`（预载命中）vs `chase_swipes`（追赶滑）、`[!!!!]` 错误数
- 原生调度税：`recycle_to_queued_ms`（目标 `≤ 2 ms`）、`user_to_reload_ms`
- Chromium 导航与首绘：`load_exec_to_nav_started_ms`（关注 `≥ 450 ms` 的 `BeforeUnload` 握手）、`nav_started_to_committed_ms`、`load_to_fcp_ms`、`user_to_page_start_ms`、`user_to_sdk_init_ms`

### C. 单游戏深度 LCP + Trace + Lighthouse 采样
需要单款游戏多轮冷启 Trace 争抢分析与 Lighthouse 审计时，使用仓库内工具链：
`tools/android/webview-perf/run_top8_session.py` + `analyze.py` + `verify_invariants.py`。

## 5. 收尾与安全边界
- 仅在用户明确要求时停掉常驻 CDP 守护进程或 `loopit-panels`；不全局 `killall node/adb/Chrome`。
- 汇报真机数据时必须注明：设备型号/序列号、实际安装 APK 对应的提交或变体、滑动节奏、样本量与原始日志路径；未二次装机复测的改动明确标注为「未在真机复测」。
- 不输出或提交 token、cookie、JWT、keystore 或 `~/yongyue/loopit-panels/wg/` 私钥。
