# Loopit 相机/相册权限：两套互不相通的管线 + Picker 免权限（"Create 页弹框没生效"误判）

## Symptom

- 给游戏内相机加了「Create 页同款『去设置』引导」（`ensureCameraPermission` 收口），真机点拍照却**没弹引导**，直接秒拒。H5 debugger 显示 `camera.takePhoto → PERMISSION_DENIED (-1)`，三次连点全一样、无系统请求框、无引导。
- 一开始极易误判成"新逻辑写错了 / gate 没生效"。

## Context

- 仓库 `leap_loopit_rn`，分支 `feature/permission_bridge_support`。RN 0.81 / Expo / `expo-image-picker ~17.0.9` / 自研 `modules/native-feed`。
- MIUI 真机（权限中心 `com.lbe.security.miui`）。
- 关键文件：
  - JS bridge 路径：`src/core/bridge/modules/CameraBridge.ts:88 takePhoto` → `src/core/permissions/ensureCameraPermission.ts`（getCameraPermissionsAsync→request→`showPermissionDeniedAlert("camera")`）。
  - H5 getUserMedia 路径：`modules/native-feed/android/.../core/WebViewFactory.kt onPermissionRequest/handlePermissionRequest` → `WebViewPoolModule.kt:147 [permission] short-circuit deny (permanently denied)`。
  - 相册闸：`src/core/permissions/ensurePhotoLibraryAccess.ts ensureFullPhotoLibraryAccess`（`getMediaLibraryPermissionsAsync` 驱动）。
- 发现于 2026-06-04。关联 [[2026-06-loopit-webview-getusermedia-permission-loop]]（同一 native 短路，那张讲死循环，本张讲架构/诊断）。

## Root Cause

**Loopit 相机权限有两套完全不相通的管线，游戏拍照走的根本不是 bridge：**

| 入口 | 处理层 | 永久拒绝时 |
|---|---|---|
| `camera.takePhoto` bridge | **JS** `ensureCameraPermission` | `showPermissionDeniedAlert` ✅ Create 页引导 |
| H5 `navigator.mediaDevices.getUserMedia` | **native** `WebViewPoolModule.requestAndroidPermissions` | 静默 `callback(false)` + 一行日志 ❌ 无引导（633886e2e 故意做成静默，杜绝死循环）|

`loopit-focus-storm-triage` 抓 logcat 实证：整段只有 `newnativefeed-PoolModule [permission] short-circuit deny`，**零** `takePhoto`/`ensureCamera`/`showPermissionDeniedAlert` JS 痕迹 → 这次复现走的是 getUserMedia，JS 闸根本没执行。getUserMedia 在 native 层（JS 之前）就被止血层短路，永远到不了 Create 页引导。

**诊断信号 `-1` vs `-1004`**：bridge 抛 `PERMISSION_DENIED` 经 `BridgeCore.sendCallback` 富集为 `codeNumber=-1004`（`BridgeTypes.ts`）。debugger 显示 `-1`（=`FAIL`）→ 跑的 bundle 和当前源码对不上（旧构建 / debugger 拿不到 codeNumber 退回默认）。**`-1` 说明设备没跑上未提交的改动**——本次所有改动都是工作区未提交态，需 Metro reload（新文件首次加入要 `expo start -c`）或重新出包。

## Fix

- 不是改 bug，是定级正确：游戏拍照若走 getUserMedia，想要 Create 页同款引导**必须改 native 短路分支**（`WebViewPoolModule.kt:147`），不是 JS。且必须**节流**（每个"永久拒绝 episode"只弹一次），否则把 633886e2e 杜绝的死循环又招回来。
- "弹框没生效"先用 triage 抓日志确认走哪条管线，再决定改 JS 还是 native。

## Verification

- `bash ~/.claude/skills/loopit-focus-storm-triage/capture.sh start android` → 复现 → `stop` → grep `short-circuit deny` / `ReactNativeJS.*takePhoto`：前者有、后者无 = getUserMedia 路径坐实。
- bridge 路径是否生效：看 debugger code 是 `-1004`（新代码生效）还是 `-1`（旧 bundle）。

## Prevention（含相册关键结论）

- **相机拍照（`launchCameraAsync`）本质必须有 `CAMERA` 运行时权限**，没有"免权限拍照"。所以 `ensureCameraPermission`（查+请求+引导）正确且必要。
- **相册选图（`launchImageLibraryAsync`，无 `legacy`/`allowsEditing=true`）走系统 Photo Picker**（Android `ACTION_PICK_IMAGES`/`PickVisualMedia`，iOS `PHPickerViewController`）→ **两端都不需要 read 权限**（app 只拿到用户选的几张）。
  - 故 `ensureFullPhotoLibraryAccess` 这个 read 权限 gate 对 Picker 路径是**多余闸**，理论上有"picker 本可打开却被 `getMediaLibraryPermissionsAsync` 返回非 granted 挡去设置"的 false-block 风险（待真机确认返回值）。
  - **相机要权限闸、相册（Picker）不该要**——两者"口径不一致"不是 bug，是底层访问模型本就不同。
- 代码里 MediaStore↔Photo Picker 映射：
  - Photo Picker = `expo-image-picker.launchImageLibraryAsync`（所有选图入口：useImagePicker / remixUploadService / MediaBridge.pickImage / CameraBridge.pickImage / ImagePickerService / useAudioImport）。
  - MediaStore 写 = `expo-media-library.createAssetAsync`（仅 MediaBridge.saveImage / ScreenshotSharePanel，**保存**到相册，要 WRITE 权限）。
  - MediaStore 读/枚举 = **无**（app 不自研相册 grid，没有 `getAssetsAsync`）。
- Android 媒体读权限按版本分三套（`maxSdkVersion` 在 merged manifest，源 manifest 看不到）：≤12=`READ_EXTERNAL_STORAGE`(maxSdk32)、13=`READ_MEDIA_IMAGES`(maxSdk33)、14+ 多 `READ_MEDIA_VISUAL_USER_SELECTED`(partial)。但 Picker 路径一概不消费。

## Keywords

camera permission, getUserMedia, takePhoto bridge, ensureCameraPermission, showPermissionDeniedAlert, WebViewPoolModule short-circuit, Photo Picker, MediaStore, launchImageLibraryAsync, ensureFullPhotoLibraryAccess, READ_MEDIA_IMAGES, PERMISSION_DENIED -1004 -1, 两套权限管线, 弹框没生效, Picker 免权限, loopit, permission_bridge_support
