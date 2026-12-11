---
name: loopit-verify-ios
description: 用 iOS 模拟器/真机验证 Loopit 图片与头像渲染（SmartCachedImage 的 [imgchk] dev 日志 + scripts/verify-images.mjs + xcrun simctl 遍历各场景路由）。Android 版走 loopit-verify。触发：iOS 图片验收 / iOS 真机验证图片 / 模拟器验证 SmartCachedImage / simctl 抓图片日志 / loopit-verify-ios。
---

# Loopit 图片验收 · iOS 版

逐场景驱动 App → 抓 `[imgchk]` 日志 → `verify-images` 断言 → 出逐组件报告。**只读验证。** 与 Android 版（`loopit-verify`）同一套工具/判据/红线，差异只在驱动手段。

## 0. 前提
1. **模拟器或真机就绪**：模拟器 `xcrun simctl list devices booted` 能看到 booted 的；真机需信任+描述文件。
2. **debug 包在跑 + Metro 活着**：`[imgchk]` 受 `__DEV__` 守卫，只有 Debug(Metro) 构建打。模拟器 `npm run ios`（或 `expo run:ios`）；真机 `npm run ios:test`（`expo run:ios --scheme leaprn --configuration Debug --device`）。最省事让用户起好 Metro + app 连上停主界面。
3. **已登录** + **日志开关 ON**（DevTools → Logging → Image debug logging）。
4. **bundleId**：`com.seedleap.loopitapp.test`（test）/ `com.seedleap.loopitapp`。scheme=`leaprn`。

## 1. 日志源（iOS 关键差异）
iOS dev 的 `console.log` **主要进 Metro 终端**，不一定进 os_log。所以两条路：
- **首选 = 抓 Metro stdout**（最可靠）：用户起 Metro 时 `npm start 2>&1 | tee /tmp/imgchk/metro.log`，操作完 `npm run verify:images -- report /tmp/imgchk/metro.log`。
- **备选 = simctl log stream**（仅模拟器，需先确认能抓到 `[imgchk]`）：`npm run verify:images -- capture --platform ios --duration 30`（工具内部 `xcrun simctl spawn booted log stream --predicate 'eventMessage CONTAINS "[imgchk]"'`）。抓不到就回退 Metro。
- **真机**：无 simctl；用 Metro stdout，或 Console.app / `idevicesyslog`(libimobiledevice) 导出后 `report <file>`。

## 2. 驱动 & 遍历场景
**simctl 不能 swipe**（无 `adb input` 等价），所以 iOS **滚动靠手动**：我 `capture`/抓 Metro 时你来滑动各场景。切路由仍可脚本化（deep link）。
> 不用 maestro：它需装 driver app + 配置，本流程不依赖；要全自动滚动可另接，但默认手动滑。

**切场景路由**（deep link，模拟器）：
```bash
xcrun simctl openurl booted "leaprn:///discover/chart_list"     # 跳路由
xcrun simctl openurl booted "leaprn://expo-development-client/?url=http://localhost:8081"  # 连/重连 Metro
xcrun simctl launch booted com.seedleap.loopitapp.test          # 启动
```
路由清单同 Android 版：explore / discover/{chart_list,topic_list,save_like_list,makers_list,following_list} / notifications{,/likes,/following} / profile{,/relation-list,/browse-history} / drafts / create / search / edit-profile。

**截图**：`xcrun simctl io booted screenshot /tmp/imgchk/x.png`。

## 3. [imgchk] 字段 & 判据
同 Android 版：单行 `[imgchk] {json}`，字段 `event/scene/label/uri/host/natW/natH/rndW/rndH/kb/ms/hit/transformed/error`。判据：error / 双重 cdn-cgi=ERROR；incomplete / cf-not-transformed(仅 host_not_on_cloudflare) / overfetch / rescroll-miss / huge-decode=WARN。`label` 逐组件点名（已给 51 调用点加 debugLabel）。

**Allowlist 例外（同 Android）**：走原生 `<Image source={{uri}}>` 的图（见 `scripts/image-component-allowlist.json` `direct-image-uri`）不打 `[imgchk]`，需人工眼检 —— 最关键是 **SplashActivityOverlay 闪屏广告**：冷启动命中广告时确认秒显无闪烁、Skip 可用、点击跳转正常（故意不迁 SmartCachedImage）。CI `direct-image-uri` 规则已冻结清单，新增直出会被拦。

## 4. 🔴 Cookie/CF 403 红线（同 Android）
`cdn.loopit.me`/`cdn.pagesapp.net`=旧 AWS CloudFront 签名域，删 cookie 后可能 403。`--cf-zones cdn.loopit.me,cdn.pagesapp.net` 圈风险面，最终需后端确认。

## 5. 存档
跑完拷 `/tmp/imgchk/*` → `~/yongyue/loopit-verify-runs/<date>-ios/`（repo 外，别入 git，丢 bundle.js 噪声）。

## 6. iOS 坑
- simctl 无滑动指令 → 滚动只能手动（或自接 UI 自动化）。
- console.log 走 Metro 非 os_log → simctl log stream 可能抓不到，先验证、抓不到回退 Metro。
- 真机要 trust + provisioning；首次 `expo run:ios` 编译很慢。
- Metro 默认 8081；模拟器直连 localhost:8081，无需 adb reverse。

完整文档：仓内 `docs/image-acceptance.md`。
