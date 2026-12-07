# 02 · 8 条生产级硬不变量、8 条反假绿 Seam 测试与双端避坑清单

## 1. 必须写进类型与状态机的 8 条硬不变量

1. **5 分区存储隔离 + CRC32 写读回校验**
   - 固定 5 分区：`AUTH` / `APP_PREFS` / `CHAT_CACHE` / `BILLING_LEDGER` / `AB_CACHE`。
   - 敏感分区（`AUTH`、`BILLING_LEDGER`）在 App 壳层分别映射 **MMKV AES-128**（Android）与 **Apple Keychain**（iOS）；`BILLING_LEDGER` 写入后必须 `putAndVerify()` 读回成功才允许向商店 `acknowledge`/`finish`。
2. **原子单次退登（`40110`）**
   - `runAccountExitOnce(expectedGen, reason)` 按代际号严格幂等：只清 `AUTH` + `CHAT_CACHE`、取消全部活跃生成流、重置路由到登录页；**严禁触碰 `BILLING_LEDGER` 与 `APP_PREFS`**。
   - 未登录公开 LIVE 探测遇到 HTTP 401（且本地无真实 token）时，**禁止误触发 `40110` 踢退**。
3. **Key 幂等音频锁票（禁裸 `count++/--`）**
   - 任何页面/弹窗/后台/拔耳机暂停一律调用 `acquirePauseTicket(ticketId, ownerId, reason)`，退出时按 `releaseAllByOwner(ownerId)` 兜底清空，重复加票/解票严格幂等。
4. **3 槽视频池硬序 + 断反馈边 + `bindEpoch`**
   - 槽位恒定 `<= 3`（active / next / prev）。
   - 切后台严格先发 `stopAndDetachSurface(slot)` 再发 `releasePlayer(slot)`，并置 `backgroundEvicted = true` 拦截后台期间任何 `onPageSettled` 触发的反向预热。
   - 异步首帧回调必须核对 `bindEpoch == slot.bindEpoch`，过期回调一律静默丢弃。
5. **单会话单活 SSE 流 + 5 出口矩阵**
   - 同一 `conversationId` 并发发起新消息或 Retell 时，必须先取消旧流并自增 `generationSeq`。
   - 5 条出口全闭环：`completed` / `userCancelled` / `failed` / `timedOut` / `clearedByAccountExit`，每条出口都保证清理 `activeTasks`、归位 `isStreaming = false` 并打结算埋点。
6. **分桶扣减 + 登录前计费恢复门**
   - 虚拟货币扣减严格按有效期顺序：`Promo → Sub → Purchased`（永不为负）。
   - `BILLING_LEDGER` 上限 32 条、30 天 TTL；在 `SessionManager` 尚未登录态时抵达的 Play Billing / StoreKit 2 收据必须进 `RecoveryGate` 缓冲，待登录成功钩子自动回放核销。
7. **4 闸门路由 + 动态插槽降级**
   - 顺序过 4 关：白名单解析 → URI 归一化 → 350ms 防连点去重 → 冷启缓冲（`.booting`）/ 未登录挂起队列（登录后自动 replay）。
   - `DYNAMIC_SURFACE` 在动态引擎未装配前自动降级为 `WEB`，零崩溃。
8. **HostBridge HTTPS 严格域名白名单**
   - 解析 `URLComponents` 校验 `scheme == "https"`、`user == nil`、`password == nil`、且 `host == allowed || host.hasSuffix("." + allowed)`，明确拦截 `http://`、`https://evil.com/.allowed`、`https://allowed@evil.com`。

---

## 2. 双端必写的 8 条反假绿跨层 Seam 集成测试

Android（`AppSeamIntegrationTest.kt`）与 iOS（`AntiFalseGreenSeamTests.swift`）必须 1:1 覆盖以下 8 条跨层接缝：

| # | Seam 测试场景 | 验证核心 |
| :-: | --- | --- |
| 1 | `40110` 撤销会话全链路 | 清 `AUTH`+`CHAT_CACHE`、取消活跃 SSE 流、路由归位 `.login`，同时 `BILLING_LEDGER` 完好保留 |
| 2 | 冷启 DeepLink 缓冲与释放 | `.booting` 期收到的 DeepLink 缓冲，待 `bootstrap()` 完成后自动导航到位 |
| 3 | 拔耳机暂停视频池 | `onHeadphoneUnplugged()` 下发锁票 → 视频池活跃槽立刻转 `.paused`，解票后恢复 |
| 4 | 后台驱逐断反向填充 | `onEnterBackground()` 后严格先 Detach 再 Release；后台期间翻页触发 0 个 `prepareSlot` |
| 5 | HostBridge 路由与防伪造 | 伪造 Host 被拒且不改路由；合法白名单调 `openPaywall` 真实推动 `ShellRouter` |
| 6 | 计费恢复门登录回放 | 未登录期落盘的商店收据在 `completeSignIn` 后自动从恢复门吐出 |
| 7 | 推送权限三步漏斗顺序 | 埋点严格按 `a_push_perm_exp → a_push_perm_clk → a_push_perm_result` 落入 Outbox 且带公共属性 |
| 8 | 创作→对话→扣钻→列表回写 | 创作发布角色 → 进房发消息 → 按顺序扣钻 → 成功后自动刷新会话列表最后一条预览 |

---

## 3. 已踩实坑清单（写双端代码时直接规避）

- **iOS `Package.swift` 双平台编译**：声明 `platforms: [.iOS(.v17), .macOS(.v14)]` 并在 `Page*` 与 UIKit Runtime 外套 `#if canImport(UIKit)`，既能让 `swift test` 在 macOS 秒跑，又不影响 `xcodebuild -sdk iphonesimulator/iphoneos`。
- **iOS `Combine` 显式导入**：纯 Foundation 模块里用 `ObservableObject` / `@Published` 必须显式 `import Combine`；`async` 方法内用 `lock.withLock { ... }` 替代裸 `lock()/unlock()` 消除 Swift 6 警告。
- **iOS 跨模块 `public struct` 构造器**：SPM 跨模块访问的 `public struct` 必须手写 `public init(...)`，否则默认生成的成员构造器为 `internal` 导致编译失败。
- **iOS `UIPageViewController` 子 VC 零尺寸底图坑**：`viewDidLoad` 时 `view.bounds` 可能为 `.zero`，底图 `UIImageView` 和 `AVPlayerContainerView` 必须用 **Auto Layout 4 边约束**（禁用 `frame = view.bounds + autoresizingMask`），且 `AVPlayerContainerView` 用 KVO `isReadyForDisplay` 淡入避免缓冲黑屏。
- **iOS 全屏 Overlay 透底坑**：`ZStack` 叠层页（如聊天房）底层必须垫不透明主题底色 + `GeometryReader` 裁剪背景图，否则底层 Tab 会透过半透明渐变遮罩漏出来。
- **iOS 模拟器自动截屏避坑**：`xcrun simctl openurl` 会弹系统确认框挡住画面，App 应内置调试启动参数 `--skip-splash` 与 `--route <scheme://...>`，让自动化脚本直达任意页面截净图。
- **Xcode 项目防污染**：`.gitignore` 必须包含 `**/xcuserdata/`、`ios/build/`、`ios/Packages/**/.build/`；模拟器 CI 传 `ARCHS=arm64 ONLY_ACTIVE_ARCH=YES CODE_SIGNING_ALLOWED=NO`，工程内保持 `CODE_SIGN_STYLE = Automatic` 方便真机签名。
