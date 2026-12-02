# Loopit native-feed：H5 getUserMedia 触发 WebView 权限弹窗 flicker → Activity 反复 pause/resume → 全局「冗余刷新」storm

## Symptom

- 在 native-feed 游戏页**只点了 H5 游戏里一个按钮**（无任何导航/页面切换），App 就开始持续「冗余刷新」：
  - native 日志 `onHostPause`/`onHostResume` 以 ~300ms 周期反复，每轮 `[paging] DEACTIVATE`/`ACTIVATE` + `[audio] freeze/thaw` 脚本对 3 个 WebView 全量注入 + `reconcile`。
  - `[paging] setScreenVisible true→false` / `false→true` 成对抖动，跟在 `onHostResume` 后面。
- 用户主观「什么都没干 / 没有页面切换逻辑」，所以一开始极易误判成 feed 刷新/导航 focus/overlay 的锅。

## Context

- 仓库：`leap_loopit_rn`，分支 `feature/permission_bridge_support`（H5 权限桥 + 授权跳设置/重启回锚）。RN 0.81，Expo，自研 `modules/native-feed`（WebViewPool + FeedPagingPresenter）。
- 设备：MIUI 真机（`jrrk8thawg55rkqg`），权限中心走 `com.lbe.security.miui` / `com.miui.securitycenter`。
- 关键文件：
  - `modules/native-feed/android/.../core/WebViewFactory.kt:1379 onPermissionRequest` → `:1514 handlePermissionRequest`
  - `modules/native-feed/android/.../core/WebViewPoolModule.kt:107 requestAndroidPermissions` → `:130 activity.requestPermissions(...)`
  - JS 下游：`src/components/auth/useLoginEntryGamePlaybackGate.ts:23`（`isGameScreenVisible = isFocused && appState==="active" && !overlay`）、`src/components/pool/hooks/useFileChooserSafeAppState.ts:17`（`AppState change` → appState）。
- 发现于 2026-06-01。

## Root Cause

**根因不在 feed / 刷新逻辑，在 WebView 权限桥。** 一个自激反馈环：

```
H5 按钮 → navigator.mediaDevices.getUserMedia（要 摄像头/麦克风）
  → App 缺 CAMERA / RECORD_AUDIO 运行时权限（已永久拒绝）
    → WebView WebChromeClient.onPermissionRequest 触发（H5 在此断线，碰不到 Android API）
      → handlePermissionRequest 算 missingPermissions 非空 → 调 requester
        → WebViewPoolModule.requestAndroidPermissions → activity.requestPermissions
          → 系统拉起 GrantPermissionsActivity（权限弹窗）
            → 已永久拒绝 → 弹窗不等用户点就被系统秒关（~140ms，WindowManager `setParent ... new=null`）
              → callback granted=false → request.deny() → getUserMedia reject
                → 游戏 JS 自动重试 getUserMedia → onPermissionRequest 再触发 …… 死循环
```

每次弹窗开/关 = `MainActivity` 真·`onPause`/`onResume`（调用栈到 `ActivityThread.handlePauseActivity` 系统 transaction）：
- native：`WebViewPoolModule.onHostPause/Resume` → `AudioController` freeze/thaw 全量 + `pool.pauseAllRendering/resume` = **振荡器 B**。
- RN AppState：`onHostPause≡'background'`、`onHostResume≡'active'` → `isGameScreenVisible` 翻转 → `setScreenVisible` prop 抖 → presenter ACTIVATE/DEACTIVATE + 脚本注入 = **振荡器 A（B 的下游）**。

**放大成 storm 的责任在 App native**：`handlePermissionRequest`（WebViewFactory.kt:1514-1553）只用 `checkSelfPermission != GRANTED` 判 missing，**没有「已永久拒绝」短路（缺 `shouldShowRequestPermissionRationale` 判断），也没有 in-flight 去重/节流**。所以哪怕弹窗会被秒关，只要 H5 一重试就又拉一次系统弹窗。

**归因分工（用户最关心的点）**：Android `requestPermissions`（→GrantPermissionsActivity）是 **App native 自己调的**（H5 无 Android API 能力）；但**每一轮由 H5 的 getUserMedia 重试触发**。H5 负责「不停按门铃」，App native 负责「每次都真拉系统弹窗」。

## 关键判别证据（怎么从一坨日志里锁死）

1. **JS 侧临时插桩（RRX tag，用完已 revert）**：在 `AppState change` 和 `isGameScreenVisible` 翻转处各打一行带输入的日志：
   - 现象：`RRX appState active→background→active…` 周期反复，而 `focused=true`、`overlay=false` **全程不变** → 一刀排除导航 focus / 登录浮层 / JS render loop，锁定「App 真·前后台抖」。pid 全程不变 → 不是进程重启，是同进程反复 pause/resume。
2. **全量 logcat 抓系统层**（`adb logcat -v time > f`，复现一次后 grep）：
   - `ActivityTaskManager: START u0 {act=android.content.pm.action.REQUEST_PERMISSIONS cmp=com.lbe.security.miui/...GrantPermissionsActivity} from pid <app> callingPackage com.seedleap.loopitapp` —— **调用方=App 进程**，每 ~300ms 一次。
   - `WindowManager: setParent ... new=null ... GrantPermissionsActivity` —— 弹窗秒关、没等用户。
   - `cr_media: Requires MODIFY_AUDIO_SETTINGS and RECORD_AUDIO` + `ServiceManager: Permission failure: android.permission.CAMERA from uid=<app>` 高频刷屏 —— 实锤是 H5 `getUserMedia` 在开设备驱动整条环。

## Fix（方案，2026-06-01 仅记录未实施）

在 `handlePermissionRequest` 把「无条件再拉系统弹窗」改成有守卫：
- **已永久拒绝短路**：missing 且 `activity.shouldShowRequestPermissionRationale(perm)==false`（且非首次）→ 直接 `request.deny()`，**不再 startActivity 拉系统弹窗**。这能在「App 控不了 H5 重试」的前提下从根上掐断 GrantPermissionsActivity flicker。
- **in-flight / 已拒绝缓存去重**：同一 WebView/同一组权限正在请求或本会话已被拒，后续 `onPermissionRequest` 直接 deny，不重复发起。
- 可选节流：对同源短时间内的重复权限请求加最小间隔。
- （H5 侧治本是 getUserMedia 失败别无限重试，但多数 AI 生成游戏不可控，所以 native 守卫是必须的防御层。）

## Verification

- 复现同一按钮点击后：`adb logcat` 不再周期性 `START ... GrantPermissionsActivity`；RRX（若临时打回）不再 `active↔background` storm；native 不再刷 `onHostPause/onHostResume` + freeze/thaw。
- 正常授权路径（首次弹窗、用户授权）不受影响：首次仍应弹一次系统权限框。

## Prevention

- **任何 WebView `onPermissionRequest` / 会 `startActivity`（系统权限弹窗、文件 picker、设置页）的回调，永远要有「已永久拒绝/已 in-flight」短路**，否则 H5 的无限重试会把单次请求放大成 Activity flicker / pause-resume storm。
- 排查「周期性 pause/resume / 莫名刷新」类问题：先用 JS 的 `AppState change` 打点确认是不是 `active↔background` 在抖（同时打 `focused`/`overlay` 排除导航与浮层）；确认后**必须看系统层 `ActivityTaskManager START` + `WindowManager` focus**，JS/native feed 日志看不到「谁盖上来」。别只盯被过滤的 `newnativefeed*` tag。
- 别被「我没做导航」带偏：系统弹窗（权限/IME/picker）也会 onPause，且不算业务「页面切换」。

## Keywords

loopit, native-feed, WebView, onPermissionRequest, handlePermissionRequest, getUserMedia, RECORD_AUDIO, CAMERA, GrantPermissionsActivity, requestPermissions, shouldShowRequestPermissionRationale, onHostPause, onHostResume, AppState, screenVisible, isGameScreenVisible, 冗余刷新, 权限弹窗 flicker, Activity pause resume storm, MIUI, lbe.security, permission_bridge_support
