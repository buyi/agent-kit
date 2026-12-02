---
name: loopit-verify
description: 用真机/模拟器验证 Loopit 图片与头像渲染（基于 SmartCachedImage 的 [imgchk] dev 日志 + scripts/verify-images.mjs 工具 + adb 遍历各场景路由）。触发：图片验收 / 真机验证图片 / 验证 SmartCachedImage / 头像加载 / over-fetch / 缓存命中 / Cookie-CF 403 风险排查 / loopit-verify / 遍历所有场景抓图片日志。
---

# Loopit 图片真机验收

逐场景驱动 App → 抓 `[imgchk]` 日志 → 工具断言 → 出逐组件报告。**只读验证，不改业务代码。**

## 0. 前提（缺一不可，先确认再动手）
1. **设备连着**：`~/Library/Android/sdk/platform-tools/adb devices` 能看到（adb 通常不在 PATH，用全路径或 `export ANDROID_HOME=$HOME/Library/Android/sdk; export PATH=$ANDROID_HOME/platform-tools:$PATH`）。MIUI 需开「USB 安装」+「USB 调试(安全设置)」。
2. **debug 包在跑 + Metro 活着**：`[imgchk]` 受 `__DEV__` 守卫，**只有 debug(Metro) 构建才打**，release/releaseTest(`__DEV__=false`)不打。最省事是让用户本地 `npm run android:test` 装好 + `npm start` 起 Metro + app 已连上停主界面。
3. **已登录**：feed/profile/通知/头像需登录态；登出只剩登录页。
4. **日志开关 ON**：DevTools → Logging → "Image debug logging"（`imageDebugLoggingFlag`，debug 默认开）。
5. **appId**：`com.seedleap.loopitapp.test`（test 包）/ `com.seedleap.loopitapp`（prod）。scheme=`leaprn`。

> 若 app 没连上 Metro（停在 dev launcher / DevLauncherError）：`adb reverse tcp:8081 tcp:8082`(Metro 端口)，再 `adb shell am start -a android.intent.action.VIEW -d "leaprn://expo-development-client/?url=http%3A%2F%2Flocalhost%3A8081"`。连不稳常因 **Watchman daemon 崩**(Metro exit 7)→ `watchman shutdown-server; pkill -f watchman`，或临时 `mv .watchmanconfig .watchmanconfig.bak`(完事还原) 让 Metro 走 node 监听。

## 1. 跑验证（核心）
工具：`scripts/verify-images.mjs`（`npm run verify:images -- <args>`）。两模式：
```bash
# 解析任意日志（最通用）
adb logcat -d | npm run verify:images -- report -
# 实时抓 N 秒（同时另开一窗 adb 切路由+滑动，或手动操作）
npm run verify:images -- capture --duration 30 --cf-zones cdn.loopit.me,cdn.pagesapp.net
```
> 不用 maestro：它需装自己的 driver APK，MIUI 上被 USB 安装策略拦（实测 INSTALL_FAILED_USER_RESTRICTED），且非必需——adb 驱动零额外安装。

### 遍历所有场景（推荐做法）
对每个路由：`logcat -c` → deep-link 跳转 → `input swipe` 滚动 → 抓 `[imgchk]`。**关键坑**：
- adb 在 shell 循环里**吃 stdin** → 每条 adb 命令加 `</dev/null`。
- 本机 shell 是 **zsh，`for x in $VAR` 不分词** → 用数组 `routes=(a b c)`。
- deep-link 路由（expo-router）：`adb shell am start -a android.intent.action.VIEW -d "leaprn:///<route>"`。

```zsh
ADB=~/Library/Android/sdk/platform-tools/adb
routes=(explore discover/chart_list discover/topic_list discover/save_like_list discover/makers_list \
  discover/following_list notifications notifications/likes notifications/following profile \
  profile/relation-list profile/browse-history drafts create search edit-profile)
for r in $routes; do
  "$ADB" logcat -c </dev/null >/dev/null 2>&1
  "$ADB" shell am start -a android.intent.action.VIEW -d "leaprn:///$r" </dev/null >/dev/null 2>&1; sleep 3
  for i in 1 2 3 4; do "$ADB" shell input swipe 540 1600 540 600 280 </dev/null >/dev/null 2>&1; sleep 1; done
  "$ADB" logcat -d </dev/null 2>/dev/null | grep "\[imgchk\]" > "/tmp/imgchk/${r//\//_}.log"
done
```
组件级归因看 `"label"` 字段（如 `ChartRow.cover` / `NotificationItem.avatar`）——已给 51 个调用点加 `debugLabel`。

## 2. [imgchk] 字段 & 判据
单行 JSON，前缀 `[imgchk] `，logcat tag `ReactNativeJS`。字段：`event`(load_start/loaded/error) `scene` `label`(组件) `uri` `host` `natW/natH` `rndW/rndH` `kb` `ms` `hit` `transformed`(+`transformReason`) `error`。

工具判据：**error / 双重 cdn-cgi** = ERROR；**incomplete / cf-not-transformed / overfetch / rescroll-miss / huge-decode** = WARN。
- `cf-not-transformed` 只看 `host_not_on_cloudflare`（`already_transformed` 是 mapper 层已转、幂等，正常）。
- `rescroll-miss` 噪声大（同图多行 + `hit=duration<50ms` 粗估），真缓存率要接 ImageTelemetry。

### ⚠️ Allowlist 例外（抓不到 `[imgchk]`，要人工眼检）
少数图走原生 `<Image source={{uri}}>`（见 `scripts/image-component-allowlist.json` 的 `direct-image-uri`），**不经 SmartCachedImage → 不打 `[imgchk]`**，工具看不见。最关键一个：
- **SplashActivityOverlay（闪屏广告，远程）**：冷启动命中广告时触发（或清 `SplashActivityCache` 重启）。人工确认：广告封面**秒显无白屏/闪烁**（冷启动预取命中）、Skip 倒计时可用、点击跳转正常。**故意不迁** SmartCachedImage（与原始 cover_url 预取强耦合）。
- 其余（裁剪/截图/相机/举证/附件/评论选图）都是本地 file:// 图，眼检能渲染即可。
> CI 的 `direct-image-uri` 规则已冻结此清单，新增 `<Image source={{uri}}>` 会被拦。

## 3. 🔴 Cookie/CF 403 红线（人工拍板）
`cdn-cf.loopit.me`=新 Cloudflare（已迁）；**`cdn.loopit.me` / `cdn.pagesapp.net`=旧 AWS CloudFront 签名域**。SmartCachedImage 已删 cookie → 旧域图若需签名 cookie 会 **403**。工具用 `--cf-zones cdn.loopit.me,cdn.pagesapp.net` 圈出风险面（chart_list/following_list/create/explore/notifications 的 banner、头像、remix-demo 图），**最终需后端确认这些资源是否已迁/是否依赖 cookie**。

## 4. 截图 & 存档
- 截图：`adb exec-out screencap -p > x.png`（被 Android Studio 屏幕共享占用时会失败）。读屏上文字（RN 视图 uiautomator 多半读不到）：`adb shell uiautomator dump`。
- **存档**：跑完把 `/tmp/imgchk/*` 拷到持久目录 `~/yongyue/loopit-verify-runs/<date>-<platform>/`（repo 外，别入 git；丢掉 bundle.js 等噪声）。

## 5. 完整文档
仓内 `docs/image-acceptance.md`（[imgchk] 标准 + 判据 + 用法 + 红线）。
