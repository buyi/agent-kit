# Android Fabric 动态无障碍属性触发 Unflatten + Reanimated 同帧提交 → `Unable to find viewState` 销毁 ReactInstance 露出纯粉屏僵死

## Symptom

- 2026-12-02，Redmi M2104K10AC（Android 13，`com.seedleap.loopitapp.test` stagingRelease 包）在游客态首页点登录完成 Google OAuth 返回 `MainActivity` 后，屏幕瞬间变成**整屏纯粉（`#FF4180`）完全僵死**，无任何 UI 响应、也不闪退；`adb shell pidof` 进程仍存活（PID 4521），`uiautomator dump` 返回空节点，必须强杀重启 App 才能恢复。
- `adb logcat -d --pid=4521` 精确报错：
  ```text
  E/unknown:MountItemDispatcher: com.facebook.react.bridge.RetryableMountingLayerException:
    Unable to find viewState for tag 264. Surface stopped: false
    at com.facebook.react.fabric.mounting.SurfaceMountingManager.getViewState(SurfaceMountingManager.java:1108)
    at com.facebook.react.fabric.mounting.SurfaceMountingManager.addViewAt(SurfaceMountingManager.java:354)
    at com.facebook.react.fabric.mounting.mountitems.IntBufferBatchMountItem.execute(IntBufferBatchMountItem.kt:111)
    ...
    at com.swmansion.reanimated.NodesManager.performOperations(NodesManager.java:125)
    at com.swmansion.worklets.AndroidUIScheduler.triggerUI(Native Method)
  W/unknown:BridgelessReact: ReactHost{0}.handleHostException(message = "Unable to find viewState for tag 264. Surface stopped: false")
  W/unknown:BridgelessReact: ReactHost{0}.getOrCreateDestroyTask(): Destroying ReactInstance
  I/ExpoModulesCore: ✅ ModuleRegistry was destroyed
  ```

## Context

- 仓库：`leap_loopit_rn`（RN New Architecture / Bridgeless / Fabric + `react-native-reanimated@4.1.7` + `patches/react-native-reanimated+4.1.7.patch`）。
- 触发节点经 `SurfaceMountingManager` 视图树快照反推：`RNSScreenStack id=226` → `RNSScreen id=224` (`(tabs)`) → `RNSScreenContentWrapper id=220` → `RCTView id=216` (`CommercePanelLayer` overlay，`src/_app/commerce/CommerceHost.tsx:66`) → `tag 264` (`CommerceHost.tsx:68` page 容器 `<View>`) → `tag 262` (`OwnedCommerceSheets` overlay)。
- 崩溃批处理中出现 3 条典型「解平（unflatten）」指令，却缺少 `CREATE [264]`：
  ```text
  REMOVE [262]->[216] @1
  INSERT [264]->[216] @0
  INSERT [262]->[264] @0
  ```

## Root Cause

1. **Fabric View Flattening 现场解平（Unflatten）**：
   - `src/_app/commerce/CommerceHost.tsx:68-70` 的 page 容器 `<View>` 写了动态无障碍与显隐属性（`accessibilityElementsHidden={!page.focused}`、`importantForAccessibility={page.focused ? "auto" : "no-hide-descendants"}`、`!page.visible && styles.hidden`），但**漏写了 `collapsable={false}`**。
   - 当 `(tabs)` 处于 focused 态时，该 `<View>` 无 opacity、无隐藏无障碍属性，Fabric View Flattening 把 `tag 264` 压平省略，直接把子节点 `262` 挂在祖父 `216` 下；而失焦的兄弟容器 `268` 因一直带 `no-hide-descendants` + `opacity: 0` 没有被压平。
   - Google 登录返回后根栈推入新页面（`RNSScreen id=3482`），`(tabs)` 失焦导致 `page.focused: true -> false`，无障碍属性翻转迫使 Fabric 现场把 `tag 264` 解平为真实原生 View（`REMOVE 262 -> INSERT 264 -> INSERT 262 into 264`）。
2. **Reanimated Worklets 同帧提交竞态**：
   - 同一帧里游客登录半屏（`src/_app/auth/GuestLoginSheetHost.tsx:125` `if (!sheetState.visible) return null` 直接硬卸载带 Reanimated 动画的 `<BottomSheetPanel>`），触发 `AndroidUIScheduler → NodesManager.performOperations` 抢先刷 Fabric MountItem，导致批次里 `INSERT [264]->[216]` 找不到 `viewState`。
3. **为什么是纯粉屏僵死而不是闪退**：
   - Release 包（Bridgeless）无 RedBox，`ReactHostImpl.handleHostException` 捕获 mounting 异常后的默认动作是调用 `getOrCreateDestroyTask()` 拆毁整个 `ReactInstance`、`ReactSurfaceView` 和 `ExpoModulesCore`。Android 进程与 `MainActivity` 窗口仍存活，但里面 React 视图已清空，露出原生窗口兜底底色 `#FF4180`。
4. **仓内前车之鉴**：
   - `src/components/overlay/OverlayProvider.tsx:235-237` 曾因完全相同的 Fabric flatten/unflatten 问题专门加了 `collapsable={false}` 并留有注释「固定原生父层级：无障碍属性切换不能使 Fabric flatten/unflatten 整个来源页面」。

## Fix

1. 对任何会动态切换 `importantForAccessibility`、`accessibilityElementsHidden`、`pointerEvents` 或 `opacity` 的容器 `<View>`，显式声明 `collapsable={false}`（优先修复 `src/_app/commerce/CommerceHost.tsx:68` 以及同模式的 `src/features/remix/presentation/OfficialTemplateRemixScope.tsx:62`），从根上禁止 Fabric 对该容器做运行期 flatten/unflatten。
2. 避免用 `if (!visible) return null` 硬卸载仍在执行 Reanimated 动画的 `<BottomSheetPanel>`，改由 `visible` prop 驱动正常退场或稳定宿主。

## Verification

- 现象定位已通过真机 `adb logcat -d --pid=4521`、`SurfaceMountingManager` 视图树快照及截图验证。
- 修复落码后需执行：
  1. 单测断言 `CommercePanelLayer` 动态无障碍容器显式带 `collapsable={false}`。
  2. 真机安装 stagingRelease 包，复现「游客首页 → 点登录 → Google OAuth 返回转正切页」路径，确认不再出现 `Unable to find viewState` 或纯粉屏。

## Prevention

- **红线（Android Fabric）**：只要 `<View>` 上挂了动态切换的 `importantForAccessibility` / `accessibilityElementsHidden` / `opacity`（尤其是全屏层、Tab 宿主、Overlay/Sheet 宿主），**必须加 `collapsable={false}`**，绝不允许 Fabric 在路由切换/Reanimated 动画帧中临时 flatten/unflatten。
- **排障捷径**：Release 包遇到“进程活着、窗口纯底色（如 `#FF4180`）无响应、`uiautomator dump` 为空”，第一反应不是查业务 loading，而是立即 `adb logcat -d --pid=<pid> | grep -E "ReactHost|MountItemDispatcher|Destroying ReactInstance"`，5 秒定性是否 Fabric 拆毁了实例。

## Keywords

- `android`, `fabric`, `view-flattening`, `unflatten`, `collapsable`, `reanimated`, `RetryableMountingLayerException`, `Unable to find viewState`, `ReactHost`, `Destroying ReactInstance`, `pink-screen`, `CommerceHost`, `importantForAccessibility`
