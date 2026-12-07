# 03 · Agent-First 分形 CLI、WYSIWYG UI Studio 与真机验收 SOP

## 1. Agent-First 分形 CLI 标准契约

### 模块四件套（零例外）
每个重要目录/模块必须齐备：
1. `AGENTS.md`（**≤100 行薄入口**，只写本模块禁令与路由）
2. `module.manifest.json`（声明 `layer`、目标列表与标准命令）
3. `playbook/`（契约、状态机说明、排障手册）
4. `scripts/cli.mjs`（零第三方依赖 Node ESM，支持 `check | test | build | verify`，必支持 `--json`）

### 统一 JSON 信封与退出码
```json
{
  "ok": true,
  "module": "ios",
  "action": "verify",
  "exitCode": 0,
  "durationMs": 10649,
  "checks": [{ "id": "fsd_3plus1_dag", "ok": true, "detail": "..." }],
  "errors": [],
  "nextActions": ["..."]
}
```
静态门禁必须机械扫描：
- 3+1 DAG 方向 + 同层 `Page*` 零互引 + `Biz*` 零 UI 框架 import；
- 无 `utils/helpers/common/lib` 垃圾桶目录，无 RN/Expo/CocoaPods 残留；
- 所有 `AppRoute` 与 8 原子 `HostBridgeMethod` 穷举真接线（禁 `-> Unit` 空闭包）；
- 共享 `seed.json` 与 `contracts/mock/` 字节一致；
- `design-tokens.json` 与生成代码零漂移。

---

## 2. 双端 WYSIWYG UI Studio（`tools/ui-studio/`）

零第三方依赖本地工作台（`node tools/ui-studio/server.mjs`，默认 `http://127.0.0.1:4173`），解决**双端调样式漂移**与**点选重写定位难**两大痛点：

1. **单源 Token 真值 (`contracts/ui/design-tokens.json`)**
   - 统一定义 `preset`、`colors`、`metrics`（卡片宽高比、圆角、网格间距、按钮圆角、聊天气泡圆角与字号、导航栏高度）、`layout`（显示开关、浮层风格）。
2. **双端代码同步器 (`tools/ui-studio/sync-tokens.mjs`)**
   - 一键写入：
     - Android：`android/infra/infra-ui/.../TipsyDesignTokens.kt`
     - iOS：`ios/Packages/<App>Kit/Sources/InfraUI/TipsyDesignTokens.swift`
   - 支持 `--check --json` 挂入 CI，确保改了 JSON 必同步双端代码。
3. **点选重写工作流 (`contracts/ui/component-map.json` → `contracts/ui/rewrite-queue.json`)**
   - 画布上每个核心区块带 `data-component="<ComponentId>"`，点击即高亮并展示精确 **Android `.kt` + iOS `.swift` 路径** + **架构护栏**。
   - 输入自然语言改版需求或选快捷布局模板 → 自动生成可直接交由 Agent 双端同步执行的 Rewrite Prompt 并落盘队列。

---

## 3. 双端验收与真机运行命令模板

### Android（Gradle + ADB）
```bash
# 全仓静态门禁 + 契约仿真 + 全部单元与 Seam 测试
./bin/nl repo verify --json

# 增量受影响模块验证
./bin/nl repo affected --verify --json

# 构建并装真机
cd android && ./gradlew :app:assembleDebug
adb install -r app/build/outputs/apk/debug/app-debug.apk
adb shell am start -n <pkg>/.MainActivity
```

### iOS（SPM + Xcode + Simulator / 物理真机）
```bash
# 静态 FSD/接线/Seed 对账 + Swift XCTest + Simulator 构建
node ios/scripts/cli.mjs verify --json

# Simulator 无弹窗全路由截屏巡检
xcrun simctl boot <SIM_UDID>
xcrun simctl install <SIM_UDID> ios/build/Build/Products/Debug-iphonesimulator/<App>.app
xcrun simctl launch <SIM_UDID> <BUNDLE_ID> --skip-splash --route "<scheme>://home"
xcrun simctl io <SIM_UDID> screenshot /tmp/ios_home.png

# 物理 iPhone 签名构建 + 安装（先用 devicectl 核对已装 App，禁覆盖已有正式/测试包）
xcrun devicectl list devices
cd ios && xcodebuild -project <App>.xcodeproj -scheme <App> -sdk iphoneos \
  -destination 'id=<DEVICE_UDID>' -configuration Debug -derivedDataPath build \
  DEVELOPMENT_TEAM=<TEAM_ID> CODE_SIGN_STYLE=Automatic -allowProvisioningUpdates build
xcrun devicectl device install app --device <CORE_DEVICE_ID> ios/build/Build/Products/Debug-iphoneos/<App>.app
xcrun devicectl device process launch --device <CORE_DEVICE_ID> --terminate-existing <BUNDLE_ID>
```

### 提交前双检（必跑）
```bash
node tools/ui-studio/sync-tokens.mjs --check --json
! grep -rnE "(AKIA[0-9A-Z]{16}|AIza[0-9A-Za-z_-]{35}|sk-[0-9A-Za-z]{20,}|ghp_|gho_|BEGIN (RSA|EC|PRIVATE) KEY|eyJhbGciOi)" android/ ios/ contracts/ tools/ README.md
```
