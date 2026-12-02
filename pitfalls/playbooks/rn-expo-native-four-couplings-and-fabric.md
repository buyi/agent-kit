# Native ↔ Expo/RN 四条耦合通道与 Fabric 第一性原理速查

## When To Use

- 排查任何「启动卡死 / 找不到 `"main"` / 粉屏白屏僵死 / 改代码不生效 / 原生模块报错 / 路由或布局怎么挂载」问题时，先从第一性原理定位问题落在哪条通道，不要盲猜业务代码。
- 新人上手或大改启动链路（`index.ts` / `app/_layout.tsx` / Native 入口）前快速核对边界。

## Procedure

### 1. Native 与 Expo/RN 之间的 4 条耦合通道

Native 和 JS/Expo 不是一团浆糊，它们之间只有 **4 条清晰接口**：

| # | 耦合通道 | 具体是谁 | 管什么（一句话） | 典型故障信号 |
| --- | --- | --- | --- | --- |
| 1 | **画面入口（UI 挂载）** | **`AppRegistry`**（暗号 `"main"`） | Native 窗口 ↔ Expo Router 根树：Android `MainActivity.getMainComponentName() = "main"` / iOS `AppDelegate withModuleName: "main"` 喊 `"main"`，JS 侧 `index.ts` → `require("expo-router/entry")` → `AppRegistry.registerComponent("main", () => App)` 交出 `app/_layout.tsx` | `Application "main" has not been registered`；卡在原生 Splash 永远不进 JS 界面 |
| 2 | **Bundle 加载** | **`ReactHost` / `ExpoReactDelegate` + `expo-updates`** | 决定加载哪份 JS 代码：内置 `index.android.bundle` / `main.jsbundle`、OTA 热更包、还是开发期 Metro | 改了代码不生效（连错 Metro / `adb reverse` 断开 / OTA 回滚）；连续 reload 撞上加载窗口卡死 |
| 3 | **能力与视图桥** | **Expo Modules Core + RN TurboModule / Fabric** | JS 调原生方法 & 渲染原生 UI：`native-feed`、`native-im`、`RNThinkingAnalyticsModule`、`Reanimated` 等经 autolinking 编译进 Native，运行期经 JSI / NativeModules / Fabric 通信 | 原生桥 FIFO 乱序（如 `getDistinctId` 抢在 `TD.init` 前）；Fabric `RetryableMountingLayerException` 导致 `ReactHost` 拆毁实例露出纯底色僵死 |
| 4 | **构建与配置** | **`app.config.js` / `expo-constants` / Manifest / Info.plist** | 打包期注入环境变量、Deep Link Scheme、推送/权限/SDK Key，运行期 JS 通过 `Constants.expoConfig.extra` 读回 | 环境变量未生效（改 `.env` 未重启 Metro）；OAuth clientId / scheme / 环境错配 |

> **关键区分**：`AppRegistry` 注册的是**画面入口（React 根组件）**，不是桥能力；桥能力归第 3 条（Expo Modules / TurboModule / Fabric）。

### 2. 从 `index.ts` 到 `app/_layout.tsx` 的完整挂载链（上半场 → 下半场）

1. Native 起 JS 引擎，读 `package.json` 的 `"main": "./index.ts"`，执行上半场（纯 JS/Native 进程底座，无 React UI）：
   - 先做基础设施、监控、日志、Account 读盘、Analytics/TD 初始化、Auth/游客生命周期；
   - `installAppRootProvider()` 通过 `AppRegistry.setWrapperComponentProvider(...)` 装外层统一包装器（DevTools）；
   - 最后同步执行 `require("expo-router/entry")`（**不可被 `await` 阻塞**）。
2. `expo-router/entry` → `entry-classic.js` → `renderRootComponent(App)` → `AppRegistry.registerComponent("main", () => App)`。
3. `<ExpoRoot context={ctx} />` 扫描 `app/` 目录，按 Expo Router 约定把 `app/_layout.tsx` 作为根布局挂载，渲染出完整嵌套链：
   ```text
   Native MainActivity ("main")
     └─ AppRootProvider          (index.ts 装的外套)
         └─ ExpoRoot             (expo-router/entry 装的路由器)
             └─ RootLayout       (app/_layout.tsx：Provider 树 + SplashOverlay + InitialLayout 路由闸门)
   ```

### 3. Fabric 是干嘛用的？（RN 新架构渲染引擎）

**Fabric = React Native 新架构（New Architecture / Bridgeless）的 C++ 渲染管线**，负责把 JS 写出的 `<View>` / `<Text>` 真正变成屏幕上的 Android View / iOS UIView：

```text
JS 侧 React 渲染
  → ① C++ ShadowTree（用 Yoga 算布局坐标 w/h/x/y）
  → ② View Flattening（压平优化：把纯布局/无视觉作用的嵌套 <View> 省略掉，减少原生层级）
  → ③ Diff 产出 MountItem 指令批次（CREATE / REMOVE / INSERT / UPDATE PROPS / UPDATE LAYOUT / DELETE）
  → ④ UI 线程 SurfaceMountingManager 执行 MountItem，操作真正的 Android ViewGroup / iOS UIView
```

**「压平（flatten）」vs「现场解平（unflatten）」直观图解：**

- **平时压平**：JSX 写了 `216（外盒）→ 264（无样式/默认无障碍的纯占位中盒）→ 262（内容）`。Fabric 为了省原生控件，在 Android 真实视图树里根本不建 `264`，直接挂成 `216 ──→ 262`。
- **运行期解平**：某帧突然给 `264` 加上必须由真实原生 View 承载的属性（如 `importantForAccessibility="no-hide-descendants"`、`accessibilityElementsHidden`、`opacity`）。Fabric 被迫现场拆树重装：
  ```text
  REMOVE [262]->[216]   // 先把 262 从 216 摘下
  INSERT [264]->[216]   // 现场把 264 塞进 216（撞上 Reanimated 并发刷 commit 易漏 CREATE [264] → 崩！）
  INSERT [262]->[264]   // 再把 262 塞进 264
  ```
- **`collapsable={false}` 的本质**：从节点出生就告知 Fabric 禁止压平，以后动态切换无障碍/显隐属性只走 `UPDATE PROPS`，永不触发运行期拆树重装。

**日常开发必须记住的 3 条 Fabric 铁律：**
1. **View Flattening 防解平铁律**：只要 `<View>` 上挂了动态切换的 `importantForAccessibility` / `accessibilityElementsHidden` / `opacity`（尤其是全屏层、Tab 宿主、Overlay/Sheet 宿主），**必须加 `collapsable={false}`**，绝不允许 Fabric 在路由切换/Reanimated 动画帧中临时 flatten/unflatten。
2. **Release 包里 Fabric Mounting 异常不是弹窗，而是静默拆毁整个 React 实例**：`ReactHostImpl.handleHostException` 会执行 `Destroying ReactInstance`，Android 进程活着但页面全空、露出原生窗口底色（如 `#FF4180` 纯粉屏）僵死。
3. **区分「TurboModule」与「Fabric」**：TurboModule 管 **JS ↔ Native 方法调用（数据/能力桥）**，Fabric 管 **JS ↔ Native 视图渲染（UI 树管线）**，两者合称 RN New Architecture。

### 4. 遇到疑难卡死/白屏/粉屏时的第一性原理 4 步定界

1. **先抓证据再重启**：`adb logcat -d --pid=<pid>` + `screencap` + `uiautomator dump`（**严禁先 `logcat -c` 或先杀进程**）。
2. **看 React 实例死没死**（通道 3 · Fabric）：搜 `ReactHost` / `MountItemDispatcher` / `Destroying ReactInstance`；命中即为 Fabric 拆毁实例。
3. **看 `"main"` 挂上没**（通道 1 · `AppRegistry`）：搜 `Running "main"` / `has not been registered`；没跑到说明 `index.ts` 上半场抛错或卡死在 `require("expo-router/entry")` 之前。
4. **看 Bundle 和配置对不对**（通道 2 & 4）：查 `dumpsys package`、`app.config` extra、Metro/OTA 状态，确认跑的是你想测的那份代码和环境。

## Verification

- 查 Native 入口暗号：`rg -n '"main"|getMainComponentName|withModuleName' android/app/src/main/java/ ios/`
- 查 Expo Router 入口链路：看 `package.json` `"main"`、`index.ts` `require("expo-router/entry")` 与 `node_modules/expo-router/entry-classic.js`。
- 查 Fabric 压平风险：`rg -n 'importantForAccessibility=' src/ app/`，核对动态分支节点是否带 `collapsable={false}`。

## Notes

- 关联真实事故卡片：`cards/2026-12-android-fabric-unflatten-reanimated-pink-screen-freeze.md`、`cards/2026-07-loopit-ios-fabric-shadowtree-commit-starvation-1024.md`、`cards/2026-09-rn-bridgeless-dev-reload-race-stuck-splash.md`。
