# Clerk Google One Tap 登录失败：运行时切环境后 webClientId 被构建期焊死，与 Clerk 实例 aud 不匹配

## Symptom

- Android `.test`/`.prod` 包在 DevTools 里运行时切换 API 环境（test↔prod）后，Google One Tap 登录失败 / 无 session。
- 同一个包，切环境前能登、切完就登不上；或本地默认配置下 Google 登录直接失败。
- 失败发生在 `signIn.create({ strategy: "google_one_tap", token: idToken })` 这一步被 Clerk 后端拒绝。

## Context

- 仓库：`leap_loopit_rn`，登录走 `@clerk/clerk-expo` 的 `useSignInWithGoogle`（原生 One Tap），失败降级到 `useOAuth` 浏览器流。
- 入口代码：`app/(auth)/login.tsx`；client id 源：`src/config/EnvConfig.ts`。
- App 支持运行时切 API 环境（`EnvConfigService.setEnvironment`，dev/preview 包允许）。切环境会连带换 Clerk 实例（prod/test 各一套 publishableKey）。
- 修复提交：PR #664（commit 581f4e1e…，2026-06-15）。

## Root Cause

机制链（关键在「构建期固化 vs 运行期切换」错位）：

1. `app.config.js` 在**打包那一刻**把 `process.env.EXPO_PUBLIC_CLERK_GOOGLE_WEB_CLIENT_ID` 写进 `Constants.expoConfig.extra`，**一个包里就是一个静态字符串**。
2. `@clerk/clerk-expo` 的 `getGoogleClientIds()` 在登录时读 `Constants.expoConfig.extra.EXPO_PUBLIC_CLERK_GOOGLE_WEB_CLIENT_ID`，传给原生 One Tap。
3. Google 用这个 webClientId 签出 ID Token，token 的 `aud`（受众）= webClientId。
4. Clerk 后端验 ID Token 时，会比对 `aud == 当前 Clerk 实例 Google connection 里配的 Client ID`。
5. 运行时切环境只换了 Clerk 实例（publishableKey 变），但 webClientId 还是焊死的旧值 → token 的 `aud` 与 Clerk 实例的 Client ID 对不上 → 第 4 步拒绝。

额外隐性 bug：旧 `.env.local.example` 默认填 prod 的 client id，而本地默认 Clerk key 是 `pk_test`（test 实例）→ 一边 test 一边 prod，天生错配。

## Fix

把「焊死的静态字符串」改成「跟当前环境联动的 getter」（`src/config/EnvConfig.ts`）：

- `ENV_CONFIGS` 给 prod/test **各存一个** `clerkGoogleWebClientId`。
- 新增 `installExpoExtra()`：用 `Object.defineProperty` 把 `extra.EXPO_PUBLIC_CLERK_GOOGLE_WEB_CLIENT_ID` 改成 getter → 返回 `getClerkGoogleWebClientId()` → `ENV_CONFIGS[currentEnv].clerkGoogleWebClientId`；defineProperty 失败兜底普通赋值。
- `index.ts` 顶部 `import "@/src/config/EnvConfig"` **必须最先执行**（模块底部副作用调用 `installExpoExtra()`，要赶在任何 Clerk hook 读 extra 之前装好 getter）。
- 切环境不是热替换：`setEnvironment` 只写内存 + Storage + 通知监听者；真正让 Clerk 换实例靠 **整包重启**（`DevSettings.reload()` / `Updates.reloadAsync()`），重启后 EnvConfig 从 Storage 读回 env，publishableKey 和 webClientId 一起切到同一环境。
- `.env.local.example` 默认值从 prod 的 `bt82...` 改成 test 的 `58iv...`，与默认 `pk_test` 对齐。

注意：iOS client id（`EXPO_PUBLIC_CLERK_GOOGLE_IOS_CLIENT_ID`）**没**纳入这套动态切换，本次主要修 Android web-client-id 路径。

## Verification

三方一致性核对（任一处对不上就会卡在 ID Token aud 校验）：

| 环境 | 仓库 `EnvConfig.ts` | Google Cloud 项目 `519754590301` | Clerk 实例 (Configure→SSO→Google→custom credentials) |
|---|---|---|---|
| test | `519754590301-58iv...` | Web client「Android - Clerk Dev Web Client」(2026-06-07建) | `pk_test` 实例 `ace-bluebird-76.clerk.accounts.dev`，Client ID=`58iv...` |
| prod | `519754590301-bt82...` | Web client「clerk重定向」(2025-11-01建) | `pk_live` 实例 `clerk.silllycat.ai`，Client ID=`bt82...` |

- Clerk 后台核对要**分别切到 prod / dev 两个实例**（右上角实例切换器），它们的 Google connection 配置完全独立。
- One Tap 的 client id 属于 Google 项目 `519754590301`，**不是** Firebase 项目 `571343220980`（`leap-mobile-5f139`，其 `oauth_client` 为空）。client id 数字前缀 = 所属项目编号，靠前缀就能判断站没站对项目。

## Prevention

- 任何「按环境分流」的运行期配置，都不能依赖构建期 `process.env` / `extra` 静态注入；要么走 `EnvConfigService` 的 getter，要么明确只支持单环境包。
- 改 Google/Clerk 登录配置时，记住「webClientId 三方必须一致」：仓库 ENV_CONFIGS ↔ Google 项目 519754590301 的 Web client ↔ Clerk 对应实例 custom credentials。
- Clerk 凭证有 EASIE 共享警告：同一套 custom credentials 被原生 One Tap 和浏览器 OAuth 降级链路共用，改一处影响两条登录路径。
- 排查登录失败先定位卡在哪步：`aud` 不匹配 → 看三方 client id；redirect 不匹配 → 只影响 OAuth 降级链路（看 Google client 的 Authorized redirect URIs 是否含 `https://<clerk实例域名>/v1/oauth_callback`）。
- 切环境后必须重启 App 才生效（持久化 + reload 模式），不是热切。

## Keywords

clerk, google one tap, onetap, webClientId, EXPO_PUBLIC_CLERK_GOOGLE_WEB_CLIENT_ID, aud, id token, env switch, 环境切换, 登录失败, clerk-expo, useSignInWithGoogle, installExpoExtra, EnvConfig, expoConfig.extra, 519754590301, ace-bluebird-76, silllycat, EASIE, oauth fallback, loopit
