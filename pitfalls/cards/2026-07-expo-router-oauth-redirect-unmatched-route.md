# OAuth 回跳 URL 被 expo-router 当页面路由 → Unmatched Route；修复点在 DeepLinkIgnorer 而非 +native-intent

- **日期**：2026-07-29
- **项目**：leap_loopit_rn（feature/login-android，expo-auth-session 浏览器 OAuth）
- **关键词**：oauth2redirect, Unmatched Route, expo-router, +native-intent, useDeepLinkInterceptor, DeepLinkIgnorer, ROUTING_BYPASS_PATHS

## 症状
浏览器 OAuth 授权成功回跳后，从结果页按返回露出「Unmatched Route — Page could not be found」，URL 形如 `leaprn://oauth2redirect?state=…&code=4/0A…`（scheme 被 router 用主 scheme 重新序列化显示）。

## 根因
OAuth 回跳 URL 是**载体**（expo-auth-session 的 Linking 监听负责消费换 token），但 App 的深链系统**同时**把它当成一次页面打开：`DeepLinkService.resolveSystemPath` 归一成 `/oauth2redirect` 交给 router → `app/` 下无此文件 → 压入 Unmatched Route 屏（被业务页盖住，返回时露出）。

## 第一次修错的位置（关键教训）
先改了 `app/+native-intent.tsx` 加旁路——**无效**。因为 App 在前台时的深链走 `useDeepLinkInterceptor`（运行时 Linking 监听，直接调 `resolveSystemPath` 并自行导航），**不经过 native-intent**（那只覆盖 router 层入口）。日志实锤：URL 带上了 `_ls_id`（DeepLinkService 注入的会话参数）说明走了完整深链管道。

## 正确修复
`src/core/deeplink/entry/DeepLinkIgnorer.ts` 的 `ROUTING_BYPASS_PATHS` += `"/oauth2redirect"`——这是仓库为「外部 SDK/系统回跳非深链」设计的唯一收口（先例：TikTok 分享回跳 `/share/callback`），冷启动与前台两条路径都汇到 `resolveSystemPath` 开头的 `shouldBypassDLPath`，返回空串 = router 不导航；expo-auth-session 的监听不受影响照常拿 code。其归一化兼容 `leaprn://oauth2redirect` 与反转 client id scheme 两种形态。

## 验证
`adb shell am start -a android.intent.action.VIEW -d "leaprn://oauth2redirect?code=test" <pkg>` → App 停在当前页不动（修复前必出 Unmatched Route）。

## 预防
- 新增任何「外部服务回跳 scheme/path」（OAuth、支付、三方分享）时，第一时间把路径加进 `ROUTING_BYPASS_PATHS`。
- 排查深链问题先看日志里有没有 `_ls_id` / `resolveSystemPath` 记录，定位它走的是 native-intent 还是 interceptor 管道，再决定改哪层。
