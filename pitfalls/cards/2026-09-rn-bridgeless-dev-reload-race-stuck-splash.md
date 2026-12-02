# RN 新架构 dev 包连续重载撞上 bundle 加载窗口 → 卡死在启动屏（进程活、JS 活、界面没挂）

- **日期**：2026-09-15
- **项目**：leap_loopit_rn（Expo 54 / RN 0.81.5 / `newArchEnabled=true` bridgeless / Hermes；通用于 USB 真机 + dev bundle 工作流）
- **设备**：Xiaomi M2104K10AC（`jrrk8thawg55rkqg`），debuggable dev 包 1.3.44
- **关键词**：粉屏, splash 卡住, 进不去, dev reload, bridgeless, ReactHost, JavaScriptContextHolder null, "main" has not been registered, stopSurface failed, Global was not installed, Metro 多设备共享

## 症状
- Android 打开 App 一直停在启动屏纯色（Loopit 为粉色 `#FF4180`），几分钟不动，看起来"进都进不去"。
- 进程在（`pidof` 有值、`topResumedActivity=.MainActivity`），`logcat -b crash` 里没有新崩溃。
- `uiautomator dump` 只有 ~10 个原生节点（FrameLayout/LinearLayout/ComposeView），**一个 RN 视图都没有**。
- 此前出现过 JS 报错（`--pid` 过滤 logcat 可见，均带 `[runtime not ready]` 前缀）：
  ```text
  E ReactNativeJS: [runtime not ready]: Error: Exception in HostFunction: Attempt to invoke virtual method 'long com.facebook.react.bridge.JavaScriptContextHolder.get()' on a null object reference
  E ReactNativeJS: [runtime not ready]: Invariant Violation: "main" has not been registered. ...
  E ReactNativeJS: [runtime not ready]: Error: Non-js exception: AppRegistryBinding::stopSurface failed. Global was not installed.
  ```
- 之后 JS 其实又跑起来了（鉴权握手、feature flag 日志都正常），但屏幕仍停在启动屏。

## 已确认的事实（本次取证）
1. **进程没换、JS runtime 6 分钟内重建 4 次**：进程 pid 10017 于 16:51:41 启动；`ReactNativeJS` 线程 id 依次 10393(16:52:33 失败) → 10501(16:53:03 失败，恰隔 30s) → 10865(16:54 正常出日志) → 11491(16:57:55 JS 正常但界面未挂)。**同进程换 JS 线程 id = 发生了 JS 重载**，是区分"重载"与"冷启动"的直接证据。
2. **报错链语义**：bundle 执行期间 JS 同步调用了某个原生模块（HostFunction），它取 JS runtime 指针时 `JavaScriptContextHolder` 已为 null（实例已销毁或未就绪）→ 模块求值中断，`AppRegistry.registerComponent("main")` 没执行 → 框架拆旧 surface 时 runtime 不完整，`stopSurface` 也失败。
3. **框架自己承认这个竞态**：`expo-modules-core/android/.../ExpoBridgeModule.kt` `installModules()` 注释写明 bridgeless 下 BridgelessReactContext 可能已就绪而 ReactInstance 未就绪，于是 `tryWaitSync(waitMs = 100, retries = 10)` 忙等。仓内多处原生模块直接取指针：Reanimated `NativeProxy`、Worklets `WorkletsModule`（`Objects.requireNonNull(...).get()`）、Expo `UIManagerModuleWrapper.getJavaScriptContextRef()`（无判空，NPE 文案与本次报错格式吻合，但**未拿到堆栈，未确认就是它**）、Nitro、GestureHandler、Screens。
4. **加载窗口很长**：dev bundle ~45MB（`curl localhost:8081/node_modules/expo-router/entry.bundle?platform=android&dev=true` → 200 / 45,027,315 bytes / 38s），USB 冷启动实测 **~66s** 才出首帧（`uiautomator` 节点数 10 → 23 → 18 → 119）。这段窗口里任何一次重载都可能撞上。
5. **不是代码问题**：同一 Metro 下 bundle 编译无错；`am force-stop` + 冷启动后首页、会话列表、群聊页均正常，无 JS 报错/原生崩溃（唯一 `SyntaxError` 来自首页游戏 WebView 的 `index.html`，与 App 无关）。

## 推断（与证据一致，未直接证明）
- 卡粉屏的成因：前两次失败时 `stopSurface` 没拆干净，Activity 上的 surface 留在异常态；后续重载 JS 虽跑通，但没有重新挂到 Activity → 只剩窗口背景（启动屏色）。
- 重载触发源**未确认**（见"本次踩的二次坑"），候选：
  - Metro 文件监听：两个 Agent 会话同时批量改文件 / 提交，非组件文件改动触发整包 reload；
  - **同一 Metro 被多设备共享**：本次 8081 的 Metro 是 16:42 由 `expo run:ios --device` 起的，同时给 iOS 真机供包；在 Metro 按 `r` / DevTools Reload 会广播到所有已连接设备；
  - 16:51 刚装包，首次加载期间 dev menu / dev launcher 又触发一次 reload（16:52:33 距进程启动 ~52s ≈ 首包加载耗时；两次失败间隔 30s 像超时重试，来源未找到）。

## 修复（止血）
```bash
adb shell am force-stop com.seedleap.loopitapp
adb shell monkey -p com.seedleap.loopitapp -c android.intent.category.LAUNCHER 1
# dev 包冷启动要等 ~60s+，前几十秒粉屏是正常加载，不是卡死
```
热重载（`r` / `curl localhost:8081/reload` / 摇一摇 Reload）**救不回来**，必须杀进程冷启动。

## 验证
- 冷启动后轮询 `uiautomator dump` 节点数，从 ~10 涨到上百即 RN 界面已挂载：
  ```bash
  adb shell uiautomator dump /sdcard/ui.xml >/dev/null; adb shell cat /sdcard/ui.xml | tr '>' '\n' | grep -c "node "
  ```
- `logcat --pid=$(adb shell pidof <pkg>)` 无 `[runtime not ready]` / `has not been registered`。

## 本次踩的二次坑：先 `logcat -c` 再复现，把原始证据清掉了
复现冷启动前执行了 `adb logcat -c`，16:52 前后完整堆栈（哪个模块抛 NPE）与重载触发记录全部丢失，只剩之前过滤出来的片段 → 触发源与抛错模块都无法再确认。

## 预防 / 下次取证顺序
1. **卡住时先落盘再动手**：`adb logcat -d -v threadtime > stuck-$(date +%H%M%S).log`（默认 main+system+crash 全缓冲），拿到完整 NPE 堆栈再 force-stop；**禁止先 `logcat -c`**。
2. 同时看 Metro 终端（本次在 `expo run:ios` 那个会话里）卡住前是否有 `Reloading` / `Bundling` 重建记录，定位触发源。
3. 判定口诀：**进程活 + JS 线程 id 变了 + 界面树无 RN 视图 = 重载撞时序卡死**，杀进程冷启动；不是代码问题前不要改代码。
4. 多设备共用一个 Metro 时，避免在 Android 首包加载（前 ~60s）期间做 Reload 或批量改文件（多 Agent 并行改仓库时尤其注意）；需要隔离时给 Android 单独起一个 Metro 端口。
5. 与"改动不生效"区分：那个是 App 连不上 Metro 继续跑旧 bundle（界面正常、行为旧），见 [RN dev「改动不生效」双坑](2026-07-rn-dev-change-not-taking-effect-adb-reverse-metro-env.md)；本卡是连得上但重载把 surface 弄坏（界面空白）。
