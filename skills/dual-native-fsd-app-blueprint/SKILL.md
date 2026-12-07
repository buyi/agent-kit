---
name: dual-native-fsd-app-blueprint
description: >-
  从 0 到 1 构建双端纯原生（Android Jetpack Compose + iOS SwiftUI/UIKit）中大型消费级 App 的标准工程蓝图（3+1 物理 FSD + 5+3 领域建模 + Agent-First 分形 CLI 机械门禁 + 反假绿跨层 Seam 测试 + 双端 WYSIWYG UI Studio）。适用于新建同类/同等规模双端原生 App、从 RN/Expo 迁纯原生、把 Android 架构 1:1 复刻到 iOS、搭建共享契约与双端 Token 同步工作台，或对多模块移动仓做架构体检。触发词：新开双端原生 App / 同类架构搭建 / 3+1 FSD 脚手架 / Android iOS 1:1 同构 / 分形 CLI 蓝图 / 照这套架构起新项目。
---

# Dual-Native 3+1 FSD App Blueprint（双端纯原生工程蓝图）

> 沉淀自 `seedleap/leap_tipsy_demo`（Android 25 Gradle 模块 ⇄ iOS 24 SPM Target + Xcode App + 零依赖 WYSIWYG UI Studio）从 0 到真机实测全流程。核心目标：**架构约束由编译器与机械 CLI 卡死、核心领域 3 秒单测、双端 1:1 镜像、杜绝“单测全绿但真机黑屏/丢单/死锁”**。

---

## 一、适用范围与铁律

**适用场景**：多 Tab 消费级原生 App（AI 陪伴、内容社区、短视频/互动流、IM/流式对话、订阅+内购混合变现）。  
**跳过边界**：单页工具 App、短期一次性 Demo（不要套 25 模块）。

### 六条全局硬红线（违背直接拦截 CI）
1. **3+1 物理 FSD 单向 DAG**：`App → Page*(N) → Biz*(8) → Infra*(8)`；同层 `Page*` **零互引**；禁 `utils`/`helpers`/`common`/`lib` 垃圾桶目录；全部 `Biz*` **0 `UIKit`/`SwiftUI`/`WebKit`/`android.view`** 依赖。
2. **双端单栈纯净**：**0 行 React Native / Expo / CocoaPods**。Android 唯一图库 **Coil 3** + 视频 **Media3 ExoPlayer**；iOS 纯 **SPM + Xcode**，常规页 **SwiftUI**，高频视频流/高频 SSE 列表精准下沉 **UIKit**（`UIPageViewController` / `UITableView`）。
3. **单源共享契约（`contracts/`）**：双端共用同一份 `design-tokens.json`、`component-map.json`、Mock `seed.json`（CI 校验字节一致）、OpenAPI、SSE Schema、错误码、埋点字典。
4. **反假绿真接线**：`App` 壳层禁空闭包 `-> Unit` / `{}` 吞副作用；所有 `AppRoute` 与 `HostBridgeMethod` 必须穷举接线并通过跨层 Seam 集成测试 + 真机/模拟器截屏肉眼核验。
5. **零硬编码真密钥**：所有第三方 SDK Key / SKU 统一收口到 `InfraKeysConfig` 占位常量（`REPLACE_WITH_*` / `.placeholder.invalid`），提交前强制正则密钥扫描。
6. **Agent-First 分形 CLI 四件套**：根仓与关键模块标配薄 `AGENTS.md`（≤100 行）+ `module.manifest.json` + `playbook/` + `scripts/cli.mjs`（JSON 信封 + 确定性退出码）。

---

## 二、7 阶段标准执行流程（从 0 到双端交付）

### Phase 0：第一性原理领域切分（写代码前必过）
1. **按「数据所有权 + 事务边界 + 变更原因」切 `Biz` 层，严禁按 UI Tab 切**：
   - **5 个业务领域聚合根**（标准模板，按业务可裁剪为 4~6 个）：`BizAuth`（身份/合规/退登）、`BizUser`（资料/人设/关系/多语种）、`BizFeed`（内容分发与创作供给）、`BizChat`（核心交互引擎 + 留存养成）、`BizBilling`（订阅权益/分桶余额/防丢单账本）。
   - **3 个跨页控制面协调器**：`BizRouter`（强类型主栈 + 4 闸门 + 动态插槽）、`BizAudioArbiter`（Key 幂等 `PauseTicketMap`）、`BizHostBridge`（8 原子宿主桥 + HTTPS 域名白名单）。
2. 复杂跨层状态机先过 `design-hardening-gate` 四表闸门。
   - 详表见 [references/01-module-topology-and-fsd.md](./references/01-module-topology-and-fsd.md)。

### Phase 1：先立共享契约与规范（`openspec/` + `contracts/`）
1. 写薄 `AGENTS.md`（≤100 行，只放全局红线与文档路由）。
2. 建立 `contracts/` 目录：
   - `project-identity.json`（Bundle ID / Package Name / URI Scheme / 占位 API Base URL）
   - `ui/design-tokens.json` + `ui/component-map.json`
   - `mock/seed.json`（真实感首屏假数据，Android `assets/` 与 iOS `BizFeed/Resources/` 字节级同源）
   - `openapi/`、`sse/`、`errors/error-codes.json`、`analytics/events.json`

### Phase 2：搭建双端物理 FSD 骨架 + 机械门禁 CLI
1. **Android**：`settings.gradle.kts` + `build-logic` + `libs.versions.toml` 建 25 模块 + 零依赖 `./bin/nl`（含 FSD 边界 / 接线完整 / Playbook 三道静态门禁 + `affected --verify`）。
2. **iOS**：`ios/Packages/<App>Kit/Package.swift` 声明 24 library + 3 testTarget，设定 `platforms: [.iOS(.v17), .macOS(.v14)]`（保证 `swift test` 在 macOS 3 秒跑完；UIKit 视图统一 `#if canImport(UIKit)` 包裹）+ `ios/<App>.xcodeproj`（用 `XCLocalSwiftPackageReference` 挂本地包，`CODE_SIGN_STYLE = Automatic`）+ `ios/scripts/cli.mjs`。
   - 门禁细则见 [references/03-fractal-cli-and-ui-studio.md](./references/03-fractal-cli-and-ui-studio.md)。

### Phase 3：先做完纯领域 `Infra*` + `Biz*` 与 8 条不变量
- 逐一落实 **8 条生产级硬不变量**（5 分区 CRC32 存储、40110 原子退登保 `BILLING_LEDGER`、Key 幂等 `PauseTicketMap`、3 槽视频池硬序+断反向填充+`bindEpoch`、单会话单活 SSE 流 5 出口、过期优先扣减+登录前 `RecoveryGate`、4 闸门路由+`DYNAMIC_SURFACE→WEB`、8 原子 HTTPS 白名单防伪造）。
- 详表与测试矩阵见 [references/02-hardening-invariants-and-seams.md](./references/02-hardening-invariants-and-seams.md)。

### Phase 4：Android 先行验收 → iOS 1:1 镜像复刻
1. **先打穿 Android 主栈与全部页面**（MOCK + 一键切 LIVE 实测 + 真机验证），沉淀稳定 UI 与交互口径。
2. **再按同一契约 1:1 复刻 iOS**：
   - 敏感存储分区接 Apple Keychain（`kSecAttrAccessibleAfterFirstUnlockThisDeviceOnly`）+ 非敏感分区 CRC32 `.nlkv`；
   - 计费接 StoreKit 2（`Product.products` + `Transaction.updates` + Simulator Sandbox 兜底）；
   - 高频竖屏视频用 `UIPageViewController` + Auto Layout 贴满底图 `UIImageView` + `AVPlayerLayer`（KVO `isReadyForDisplay` 淡入，严禁 `frame = view.bounds` 在 `0x0` 时失效！）；
   - 全屏 Overlay 必加不透明底色防底层 Tab 透底。

### Phase 5：搭建双端所见即所得 UI Studio（`tools/ui-studio/`）
- 零第三方 npm 依赖落地三件套：
  1. `sync-tokens.mjs`：从 `contracts/ui/design-tokens.json` 生成 Android `*DesignTokens.kt` 与 iOS `*DesignTokens.swift`，并提供 `--check --json` 防漂移门禁。
  2. `server.mjs` + `index.html`（默认 `:4173`）：浏览器 60fps 实时调色/比例/圆角/RTL/间距线 → 一键同步双端代码；点选任意组件自动定位 Android `.kt` + iOS `.swift` 源码并吐出结构化重写 Prompt 写入 `contracts/ui/rewrite-queue.json`。

### Phase 6：反假绿四层验收（缺一不可）
1. **静态门禁全绿**：`./bin/nl repo check --json` + `node ios/scripts/cli.mjs check --json` + `node tools/ui-studio/sync-tokens.mjs --check --json`。
2. **单测 + 8 条跨层 Seam 集成测试全绿**：Android JVM 单测 & `AppSeamIntegrationTest` + iOS `swift test`（Infra + Biz + 8 Seam）。
3. **双端打包构建全绿**：Android `assembleDebug` + iOS `xcodebuild -sdk iphonesimulator`（有真机则加 `-sdk iphoneos` 签名上机）。
4. **真机/模拟器实看截屏**：支持 `--skip-splash` 与 `--route <scheme://...>` 启动参数（避开 iOS `simctl openurl` 系统确认弹窗），对核心页面逐张截屏并用视觉检查零黑屏、零透底、零裁切、零崩溃。

### Phase 7：交付卫生
- `.gitignore` 覆盖 `**/build/`、`**/xcuserdata/`、`.build/`、`.nl-logs/`、`*.keystore`、`*.p8`。
- 全仓正则密钥扫描零命中；编写包含 Mermaid 架构图、双端对照表、模块目录、UI Studio 与 Quick Start 的专业 `README.md`。

---

## 三、按需查阅参考手册（Progressive Disclosure）

| 主题 | 参考文件 |
| --- | --- |
| 3+1 物理 FSD 模块拓扑、5+3 业务拆解铁律与依赖 DAG | [references/01-module-topology-and-fsd.md](./references/01-module-topology-and-fsd.md) |
| 8 条生产级硬不变量、8 条反假绿 Seam 测试与双端坑位清单 | [references/02-hardening-invariants-and-seams.md](./references/02-hardening-invariants-and-seams.md) |
| Agent-First 分形 CLI 规范、WYSIWYG UI Studio 与真机/模拟器验证 SOP | [references/03-fractal-cli-and-ui-studio.md](./references/03-fractal-cli-and-ui-studio.md) |
