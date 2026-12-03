# Git Worktree 打 Android `stagingRelease` 包两连坑（`node_modules` 软链炸 Metro / release 无视 `setprop`）+ NativeFeed 切页与超时边界红线

- Date: `2026-12-03`
- Scope: `leap_loopit_rn`（git worktree Android release 构建、Compass 控制面门控、MIUI 真机自动化、`native-feed` 静音拖拽与后台超时）

## Symptom

1. **Worktree 打 `stagingRelease` 在 Metro 打包阶段直接失败**：
   - `Error: Unable to resolve module native-request-context from .../src/shared/network/nativeRequestContextAdapter.ts: native-request-context could not be found within the project.`
2. **`stagingRelease` 包执行 `adb shell setprop debug.loopit.control_plane_mode unified` 不起作用**：
   - Release 包未开启 `FLAG_DEBUGGABLE`，系统属性覆写被静默跳过，实际控制面分组完全取决于 Compass 远端下发。
3. **MIUI 真机冷启与调试探针陷阱**：
   - `stagingRelease` 覆盖安装后首次冷启 `session_restore` + `route_ready` 实测耗约 **17.5s**（8~10s 等待会过早发手势打空）；
   - 调试包按 `KEYCODE_HOME` 回桌面后，MIUI 会断掉或挂起 CDP WebSocket，回前台继续发探针会超时卡死。
4. **NativeFeed 控制面两个边界回归（PR #1263 `df201fac94` 审查检出并在 `8f68a6f678` 真机实测修复）**：
   - 静音状态下拖拽滑走旧游戏，新增的 `preferDeferredHandoff` 让旧页跳过 `freezeScripts` / `loopitFreeze`，偏离原容器冻结契约；
   - 前台点重载立即切后台后，`TIMER_LOAD_TIMEOUT`（10s）与 `TIMER_ACTIVATE_STUCK`（3s×3）仍在后台持续触发并上报 Sentry/Crashlytics。

## Context

- 日期：2026-12-03
- 仓库与设备：`/Users/buyi/yongyue/loopit-worktrees/fix-reload-generation-sync`（PR #1263 `8f68a6f678`）、Redmi `M2104K10AC`（Android 13，`1080x2400`）。
- 相关源码：
  - `modules/native-feed/android/src/main/java/expo/modules/nativefeed/shared/webview/NativeFeedCompass.kt`
  - `modules/native-feed/android/src/main/java/expo/modules/nativefeed/entities/playback/api/PlaybackExecutor.kt`
  - `modules/native-feed/android/src/main/java/expo/modules/nativefeed/pages/feed/model/FeedSession.kt`

## Root Cause

1. **Worktree `node_modules` 整目录软链导致相对路径逃逸**：
   - 把 worktree 的 `node_modules` 整个软链到主仓 `leap_loopit_rn/node_modules` 后，里面 23 个本地模块（`native-feed`、`native-request-context` 等）的相对软链 `../modules/<name>` 会解引用到**主仓的 `modules/`**，既越出当前 worktree 的 Metro `watchFolders` 触发解析失败，又有静默打入主仓旧代码的隐患。
2. **`NativeFeedCompass.controlPlaneMode()` 的 `isDebuggable` 门控**：
   - `NativeFeedCompass.kt:99` 仅在 `isDebuggable(context) == true` 时读取 `debug.loopit.control_plane_mode` 与 dev SharedPreferences 覆写；release 包严格回落 Compass 配置。
3. **NativeFeed 切页与计时器边界**：
   - `PlaybackExecutor.kt:218` 原逻辑未按 `lastAudioState == AudioState.PLAYING` 收窄 `preferDeferredHandoff`，把静音页也带进了 180ms 延迟交接分支；
   - `FeedSession.kt` 在 `onHostPause()` 未取消加载超时与激活卡死看门狗，仅在回调里判 `if (isHostPaused) return` 还会导致一次性回调被消费后回前台失去监控。

## Fix

1. **Worktree `node_modules` 正确构建法**：
   - 在 worktree 内创建真实 `node_modules/` 目录：所有指向 `modules/*` 的本地包全部软链到 worktree 自身的 `../modules/<name>`，其余第三方依赖项软链到主仓 `node_modules/<entry>`。
   - 打完 release 包立即用 `trap 'rm -f android/key.properties' EXIT INT TERM` 确保临时签名配置文件不落库。
2. **`stagingRelease` 控制面核验**：
   - 启动后先做 1 次简短交互并查 ThinkData `v_event_3` 确认 `control_plane_version` 与 `control_plane` 字段真实落库值，再跑正式 A/B；冷启后等待 `>=22~24s` 再开始自动化手势。
   - 调试包脚本在 `KEYCODE_HOME` 回前台后自动重连 CDP WebSocket。
3. **NativeFeed 边界修复（提交 `8f68a6f678`）**：
   - `PlaybackExecutor.kt:218` 将 `preferDeferredHandoff` 收窄为仅 `lastAudioState == AudioState.PLAYING`（保留有声 180ms 交接，静音拖拽恢复 `freezeScripts` / `loopitFreeze`）；
   - `FeedSession.kt` 在 `onHostPause()` 取消 `TIMER_LOAD_TIMEOUT` / `TIMER_ACTIVATE_STUCK`，`onHostResume()` 对仍是当前代次且 `LOADING` 的页重新挂起（后续如需防多次切前后台重复记 Sentry，再补按代次已报标记）。

## Verification

- Worktree 独立打包：`APP_ENV=test ./gradlew :app:assembleStagingRelease -PreactNativeArchitectures=arm64-v8a`（PR #1263 与 `dev` 基线均 `BUILD SUCCESSFUL`，93M）。
- Redmi 真机复测 `8f68a6f678`：
  - 静音拖拽：`hasHandoffDeferred=false`，`scripts=7`，实测收到 `loopitFreeze`；
  - 有声拖拽：`audio=DUCKED -> hasHandoffDeferred=true (delayMs=180)`，`scripts=5`；
  - 卡住重载立刻 `KEYCODE_HOME` 后台 12.5s：`0` 次 `activate_stuck_retry` / `load_timeout`；回前台 11.5s 后按 `+3s/+6s/+9s` 与 `+10s` 正常恢复触发。
- 单测与门禁：`./gradlew :native-feed:testDebugUnitTest`（118 suites / 1,701 tests / 0 failures）+ `npm run lint:native-feed-contracts`（5/5 OK）。

## Prevention

1. **在 git worktree 跑 Metro / Android Release 构建前**，先检查 `realpath node_modules/native-feed` 是否落在当前 worktree 目录内；绝不再直接 `ln -s <main>/node_modules node_modules`。
2. **跑 `stagingRelease` / `prodRelease` 实验前**，先验 ThinkData 首条事件的 `control_plane_version` 与 `route_ready` 冷启耗时，不靠 `setprop` 假设分组生效，不拿 debug 的 8s 等待时间直接套 release 包。
3. **改 `PlaybackExecutor` 音频交接或 `FeedSession` 前台计时器时**，必测「静音 vs 有声拖拽」与「加载中切后台再回前台」两条负向边界路径。

## Keywords

worktree, metro, node_modules, symlink, native-request-context, stagingRelease, compass, setprop, miui, cdp-reconnect, native-feed, preferDeferredHandoff, loopitFreeze, load_timeout, activate_stuck, 2026-12-03
