---
name: loopit-webview-perf-loop
description: Loopit Android WebView 性能诊断、消融优化与六红线持续验收的标准闭环工作流。覆盖 For You 主 Feed、Multiplayer 联机 Feed、个人主页作品 Feed 与全屏借用四大场景，通过 Logcat（LoopitNativePerf / newnativefeed-Audio / gfxinfo）、CDP（localhost:9223 MCP / Chromium Trace / Network 瀑布）与 ThinkingData v_event_3 联合取证，改前做 MECE/TLA+ 状态机收敛，改后严格按六条红线（声音控制时序不变、WebView 生命周期不变、TD & Sentry 埋点不变、JS 脚本执行时序不变、ok/exp 渲染成功率不退化、通知权限埋点 a_push_perm_exp / a_push_perm_clk / a_push_perm_result 与之前保持一致）执行自动化单测与真机回归。设备连线、构包与端口转发配合 loopit-webview-device-ops 使用。
---

# Loopit WebView 性能优化与六红线持续验收闭环

本技能固化 Loopit Android WebView（`modules/native-feed` + H5 运行时）**从场景取证 → 根因归因 → 边界收敛 → 单项消融 → 六红线回归**的完整工程闭环。底层设备连接、构包与 CDP 转发见 `loopit-webview-device-ops`。

---

## 1. 四大核心业务场景矩阵

任何 WebView 池、调度、缓存、生命周期或渲染优化，均不得只在单一页面下结论，必须覆盖以下 4 类入口与交叉交互：

| 编号 | 业务场景 | 入口 / Deep Link | 关键风险点 |
|---|---|---|---|
| **S1** | **For You 主 Feed 流** | `leaprn://home` | 冷启首屏、长连滑、评论半屏避让、全屏借还、Tab 切换 |
| **S2** | **Multiplayer 联机 Feed 流** | `leaprn://feed/tag_feed?feedSourceKind=live&...` | 重 3D WebGL、Colyseus 多人入房、1.8s 高频连滑、三槽 `CrRendererMain` 争抢 |
| **S3** | **个人主页作品 Feed 流** | `profile_feed`（二级页 push/pop） | 跨 scope 共享 3 槽池、`LIVE_HIDDEN` 抢占与自吞风险、返回底层 Home 恢复 |
| **S4** | **全屏借用 / 单游戏页** | `/game/fullscreen/[id]`、`/game/[id]` | `detachForFullscreenBorrow` / `restoreFromFullscreenBorrow`、`resumeActiveAudio(null)` 不得误唤醒离屏槽 |

**必测交叉交互**：冷启首屏、**首屏骨架屏期直接拖拽翻页**、1.8s 连滑、慢拖露边与取消回弹、回滑已离屏 `cur-1`、**快速连续开关评论/阻塞浮层（防异步 pause / 同步 resume 乱序冻结）**、阻塞浮层/录音期间打开独立游戏页或全屏、全屏进出、Tab 切换、二级页进出、App 切前后台、**失焦 + 修改系统 `font_scale` 触发真实 Activity 重建不冻屏**。

---

## 2. 双层联合取证（Logcat 壳层 + CDP 内核层同轴对账）

单看任何一层都会误判根因，必须把两层对齐到同一毫秒时间轴：

1. **Android 壳层（Logcat / `gfxinfo`）**
   - 性能埋点：`adb shell setprop log.tag.LoopitNativePerf DEBUG`
   - 音频对账：`adb shell setprop log.tag.newnativefeed-Audio DEBUG`
   - **禁止长期开启 `newnativefeed DEBUG`**：高频全量日志会刷爆 `logd` 并加剧 LMK 内存抖动；仅在 30s 短压测时临时开启，用完立即 `setprop log.tag.newnativefeed INFO`。
   - 关注事件：`pool_init`、`wv_create`、`recycle_and_load`、`load_game_queued/exec`、`navigation_started/committed`、`on_page_started/finished`、`cell_visual_ready`、`cell_render_pause`、`native_timing_emit`、`ACTIVATE STUCK`、`LOAD STUCK`、`addView failed`、`Choreographer`、`lowmemorykiller`、`dumpsys gfxinfo`。
2. **Chromium 内核层（CDP `localhost:9223` / `chrome-devtools-redmi` MCP / `tools/android/webview-perf/`）**
   - **实时 3 槽并发探针**：对 3 个 attached 页面同步挂 rAF 计数 + 读 `window.__trackedAudioContexts__`（`state`、`currentTime`）、`window.__loopitAudioBlocked`、`window.__LoopitPlaybackGain`。稳态目标：`cur ≈ 60 FPS`、`cur-1 = 0 FPS`、`cur+1 = 0 FPS`。
   - **网络瀑布（`all-resources.csv`）**：排查 `INIT` 卡住（`ACTIVATE STUCK > 3s` / `LOAD STUCK > 10s`）时，优先核对 `html_domInteractive → html_domDclStart → html_loadEnd`，重点检查是否被外域 `<script defer>`（如 `static.cloudflareinsights.com/beacon.min.js`）或 H3 拥塞卡死 `window.load`。
   - **Chromium Trace（`run_top8_session.py --with-trace`）**：量化 `Foreign MainThread`（异源 WebView 主线程抢占）与 LoAF 脚本归因。

---

## 3. 设计与消融铁律

1. **高风险状态机改动前先做 MECE 决策树 + TLA+ 穷举**：
   - 把 `onPause/onResume`、音频焦点、全屏借用、前后台与浮层交错收敛为单一真源（如 `PooledWebView.isWebViewRenderPaused` + 正交标记 `isRenderPausedByCell`），禁止在 Cell 与 Pool 两头各自缓存状态导致漂移。
2. **单项消融、同口径对照**：
   - 同一台真机、同 Deep Link、同节奏脚本，每次只变一个变量；若在 1.8s 连滑反噬 `ready_swipes` 或命中率，立即回退该项，不靠主观体感拍板。
3. **本轮已验证的 4 条核心真机经验**：
   - **激活顺序铁律**：切入曾被 `onPause()` 的槽位时，必须**先 `wv.onResume()`（`resumeBeforeAudioActivate`），再 `pool.setActive()`**，否则 `#1 thaw` 注入时 WebView 仍挂起，`AudioContext` 无法恢复。
   - **离屏预载暂停锚点**：绝不能在 `postVisualStateCallback` 刚回调时立即暂停 `cur+1`，也**不得**在 `visualReadyHeuristic` / `gameStart` / 不支持 SDK 的 `interactive` 提前暂停；必须等满足 **`p_exp_ok` 权威终态信号**（`PerfTimingEvent.isRenderSuccessSignal()`：H5 SDK `>= 0.2.6` 只认 `assetsCriticalLoaded`，旧/无 SDK 只认 `native_compatible_runtime` `interactive`）或 `12s` 兜底后再 `onPause()`；滑入仍在预载中的页面（`emitPreloadHitIfNeeded` 复用 `existing` trace）必须重置 10s 超时定时器。
   - **`cur-1` 平滑切音窗口**：划走旧页后必须等 `180ms` `smoothAudioSwitch` `silent previous` 落盘后再 `handoffPause`（`300ms`），不动 `AudioController` 协议。
   - **全屏/浮层/前后台批量恢复**：`resumeAttachedRendering`、`resumeActiveAudio`、`releaseAudioBlockForExternalAudio` 必须跳过 `isRenderPausedByCell == true` 的离屏槽位，且 `performRelease`/`unbind`/`detachForFullscreenBorrow` 必须清零该标记。

---

## 4. 六条不可违背的验收红线（a / b / c / d / e / f）

每次优化合入前，必须通过以下全部六项验收，缺一不可：

### 红线 a · 声音控制时序不变（与 `dev` 逐毫秒对账）
- **必测交互**：上划/下划（含回滑已暂停 `cur-1`）、评论弹框、阻塞浮层/录音、全屏借用与归还、Tab 切换、二级页 push/pop、App 前后台。
- **自动化验证**：
  - 单测：`P0LifecycleAndTelemetryInvariantTest`（`#7`、`#8`、`#9`）
  - 真机一键矩阵：
    ```bash
    python3 tools/android/webview-perf/verify_audio_matrix.py --out /tmp/audio_matrix.logcat.txt
    ```
- **PASS 条件**：`activations_while_paused == 0`、`activations_under_overlay_pause == 0`、`overlay_tokens_leaked == []`、`premature_handoff_pauses == 0`、`audio_mismatches == 0`、目标有声游戏 `AudioContext.state == "running"`、矩阵结束后离屏槽 `0 FPS`。

### 红线 b · WebView 生命周期不变
- **自动化验证**：
  - 全量 Android 单测：`./android/gradlew -p android :native-feed:testReleaseUnitTest`
  - 仓内契约门禁：`npm run lint:native-feed-contracts`
  - 真机捕获审计：`python3 tools/android/webview-perf/verify_invariants.py <artifacts_dir>`
- **PASS 条件**：
  - `INIT → READY → ACTIVE` 单调无 `TRANSITION DENIED`、无新增 `ACTIVATE/LOAD STUCK`、无 `staleParent addView` 异常、无 `renderProcessGone`/Adreno 崩溃、`loadGeneration` 与 `LIVE_HIDDEN` 守卫完好；
  - **门禁分级与作用域完整**：独立 `NativeGameView` / 全屏借用仅受系统级门禁 `isSystemRenderPaused()`（后台/失焦）约束，不被 JS 业务浮层票锁死；短命宿主（`MainActivity` / `NativeFeedModule`）销毁必归还单例池票据；
  - **负向过程不变量（必扫 logcat）**：同文档非 reload / 跨文档导航期间，`[shimmer] applyVisualState CONTENT→LOADING` 必须 **`== 0`**；`clearFirstLoadNeighborGate` 的 `reason=fallbackTimeout` 不得成为正常首屏常态；`overlay_token_leak_holders == []`；`deferred_shell_settled_without_flush_count == 0`。

### 红线 c · TD & Sentry 埋点不变
- **自动化验证**：`P0LifecycleAndTelemetryInvariantTest`（`#4`）+ `verify_invariants.py`（pillar 4）
- **PASS 条件**：`native_timing_emit`（`entry` / `visibility` / `abandonState` / `pageShownTs` / `vendorCacheDelivered`）与 `dev` 口径一致，无漏报、无虚优；**真机须抽检有效载荷质量**（如 `__native_feed_lcp` 图片/视频候选的 `resourceMatched` 命中率与三段耗时非空率，不得只查事件条数）。

### 红线 d · JS 脚本执行时序不变
- **自动化验证**：`P0LifecycleAndTelemetryInvariantTest`（`#1`、`#3`）+ `verify_invariants.py`（pillar 3）
- **PASS 条件**：`onPageStarted` 严格按 `audioBlocker → baseScripts → bootstrap → loadStart`；FCP 提前揭示绝不提前发 `thawScripts`；`onPageFinished` 先 `pauseAll` 后 `loadFinish`；失活/激活 `freeze/thaw` 顺序与 `dev` 一致。

### 红线 e · `ok/exp`（`p_exp_ok / p_exp`）核心渲染成功率不退化
- **必测 5 场景**：冷启动、Feed 上下滑（含预载命中与回滑）、切 Tab（Home↔Me）、打开二级页（`tag_feed` / `profile_feed` / `/game/[id]` 进出）、App 前后台切换。
- **自动化与真机验证**：
  - 单测：`P0LifecycleAndTelemetryInvariantTest`（`#15`：离屏 `onPause` 仅认 `isRenderSuccessSignal()`、滑入预载重置 10s trace 超时、`native_compatible_runtime` 补发 `perfBridge`）+ JS `src/components/native-feed/tracking/__tests__/`。
  - 真机核账：与当前线上基线版本同机同节奏对照跑满 5 场景，通过 **ThinkingData `v_event_3`**（不单靠容易满 3MB 静默截断的 `RKStorage` 本地缓存）核对分场景 `p_exp_ok / p_exp`、`p_exp_ok.#duration`、`exp_ok_source`、`p_leave` 配对与原生 `cell_render_pause` 日志。
- **PASS 条件**：
  - 5 场景整体及按 `load_type`（`load` / `preload` / `reuse`）拆解的 `ok/exp` **不得劣于线上基线**；
  - `0` 次在 `assetsCriticalLoaded` / `native_compatible_runtime interactive` 之前因非终态信号触发 `cell_render_pause (preloadReady:...)`；
  - `0` 孤儿 `p_exp_ok`、`0` 重复 `p_exp_ok`、`p_exp` 与 `p_leave` 严格成对闭合。

### 红线 f · 通知权限相关埋点不变（`a_push_perm_exp` / `a_push_perm_clk` / `a_push_perm_result` 与之前保持一致）
- **必测场景**：
  1. Android 13+ 干净首询（`not_determined`）实际弹框 → 完整上报 `a_push_perm_exp` + `a_push_perm_clk`（`allow` / `not_allow`）+ `a_push_perm_result`；
  2. 首次弹窗划掉（**必须同时覆盖标准 AOSP/Google PermissionController 返回非空 `[PERMISSION_DENIED] + rationale=false` 与部分 OEM 返回空 `grantResults` 两种形态**）→ 杀进程冷启恢复重询再次实际弹框（点允许或拒绝）→ **不得误判永久拒绝，且同样完整上报 `a_push_perm_exp` + `a_push_perm_clk` + `a_push_perm_result`**，不可漏报曝光和点击；
  3. 已授权或经状态跃迁确认的真实永久拒绝设备冷启 → 跳过透明 `GrantPermissionsActivity`（`GrantPermissionsActivity = 0`、`reason=hostPause = 0`），保留 `a_push_perm_result`，**0 误报 `a_push_perm_exp` / `a_push_perm_clk`**；
  4. 老版本升级存量永久拒绝设备首启静默自决 → 仅报 `a_push_perm_result`，0 误报 `a_push_perm_exp` / `a_push_perm_clk`，且确认永久拒绝后跳过系统权限请求。
- **自动化与真机验证**：
  - 单测：`NotificationPermissionDenialStoreTest` + `FirebaseProvider.test.ts` + `notificationPermissionCompat.test.ts`；
  - 真机核账：**禁止只在已授权测试机上跳过负向路径**，至少执行一轮清状态/撤销权限后的真实 Back/点外部划掉弹窗 → 二次冷启复弹验证，并通过 **ThinkingData `v_event_3`**（单设备过滤）核对 `a_push_perm_exp` / `a_push_perm_clk` / `a_push_perm_result` 成对与属性口径；仅在 MIUI 跑过而未覆盖 AOSP（Pixel/Samsung）实机时必须显式标注 `Unverified`。

---

## 5. 标准验收命令清单（改完即跑）

```bash
# 1. Android 全量单元与五红线回归（CI 必跑，禁止只跑单类跳过 resourcecache 等同包测试）
JAVA_HOME="/Applications/Android Studio.app/Contents/jbr/Contents/Home" ./android/gradlew -p android :native-feed:testReleaseUnitTest --continue
npm run lint:native-feed-contracts
python3 -m unittest discover -s tools/android/webview-perf -p "test_*.py" -v

# 2. 增量构包安装至真机
JAVA_HOME="/Applications/Android Studio.app/Contents/jbr/Contents/Home" ./android/gradlew -p android :app:assembleStagingE2eRelease
adb -s <serial> install -r android/app/build/outputs/apk/staging/e2eRelease/app-staging-e2eRelease.apk

# 3. 真机 15 连滑对照（Before vs After）
python3 ~/yongyue/skill/shared-skills/loopit-webview-device-ops/scripts/swipe_benchmark.py \
  --out /tmp/swipe15_after.logcat.txt --swipes 15 --pause 1.8

# 4. 真机红线 a（声音控制时序 + 3 槽 FPS 矩阵）
python3 tools/android/webview-perf/verify_audio_matrix.py --out /tmp/audio_matrix.logcat.txt

# 5. 真机冷启 + Trace + 红线 b/c/d 审计
python3 tools/android/webview-perf/run_top8_session.py \
  --games-json /tmp/games-3-5.json --out artifacts/webview-perf-check --route live --rounds 3 --with-trace --vendor-cache true
python3 tools/android/webview-perf/verify_invariants.py artifacts/webview-perf-check
```
