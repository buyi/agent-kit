# Playbook: Clerk + Google One Tap 登录全流程与三方核对

## When To Use

- 排查 Loopit (`leap_loopit_rn`) Google 登录失败 / 无 session / 切环境后登不上。
- 需要理解 One Tap（原生）vs OAuth（浏览器）两条链路，或核对 client id 配置。
- 改动登录配置、Clerk 实例、Google OAuth client 前后做一致性验证。

## Background：两条链路别混

| | Google One Tap（原生，主路） | Google OAuth（浏览器，降级兜底） |
|---|---|---|
| 入口 | `useSignInWithGoogle().startGoogleAuthenticationFlow()` | `useOAuth({strategy:'oauth_google'}).startOAuthFlow()` |
| Google 返回 | **ID Token（JWT）** | authorization code → 换 token |
| 用 redirect URI | 否 | 是（`.../v1/oauth_callback`） |
| 用 client secret | 否 | 是 |

一套 Google custom credentials 同时服务两条链路（Clerk 后台的 EASIE 共享警告即此）。

## Procedure：One Tap 完整 11 步（结合代码）

1. `login.tsx`：`beginExternalAuthPending("google_one_tap")` 标记登录中 + 埋点。
2. clerk-expo `getGoogleClientIds()` 读 `Constants.expoConfig.extra.EXPO_PUBLIC_CLERK_GOOGLE_WEB_CLIENT_ID`（本仓库已改为按环境联动的 getter）。
3. `ClerkGoogleOneTapSignIn.configure({ webClientId, iosClientId })`。
4. `nonce = randomUUID()`（防重放）。
5. `presentExplicitSignIn({ nonce })` → 调原生（Android: GIS/Credential Manager；iOS: GIDSignIn）弹账号选择卡。
6. 用户选 Google 账号。
7. Google 本地签发 ID Token，关键 claims：`iss=accounts.google.com`、`aud=webClientId`、`sub=用户id`、`email/name`、`nonce`、`exp`。response.type ∈ success/cancelled/noSavedCredentialFound。
8. `signIn.create({ strategy: "google_one_tap", token: idToken })` 发给 Clerk。
9. **Clerk 后端核验**：① Google 公钥验签 ② `aud == 本 Clerk 实例 Google connection 的 Client ID`（命门，错配在此被拒）③ nonce/exp/iss。
10. 分支：老用户→返回 createdSessionId；新用户→`status==="transferable"`→`signUp.create({transfer:true})` 自动建号。
11. `setActive({session})` 点亮登录态，写 tokenCache(SecureStore)；`ClerkAccountBinder` 同步到 Account/本地 store。

### 降级与熔断（login.tsx 特有）

- One Tap 结果分类（`getGoogleOneTapProviderResult`）：`cancel`=用户取消，**不降级**；`no_saved_credential`/`no_session`/error → 按 `oneTapFallbackPolicy` 降级到 OAuth 浏览器流（`startGoogleFlow`）。
- 熔断器 `useGoogleOneTapCircuit` / `oneTapFallbackPolicy.getForceOAuthAttemptIndex()`：连续失败到阈值后**直接强制走 OAuth**，不再先弹原生。
- `setActive` 重试：仅 Google 首次绑号场景允许一次重试（防链路悬挂），用 ref 读最新值。

## Verification：三方一致性核对（每次改登录配置都跑）

webClientId 必须三处完全一致：

1. **仓库**：`src/config/EnvConfig.ts` 的 `ENV_CONFIGS[env].clerkGoogleWebClientId`
   - test = `519754590301-58iv...`，prod = `519754590301-bt82...`
2. **Google Cloud Console**：项目 `519754590301`（**不是** Firebase `571343220980`）→ APIs & Services → Credentials → OAuth 2.0 Web application
   - URL: `https://console.cloud.google.com/apis/credentials?project=519754590301`
   - client id 数字前缀 = 项目编号，靠前缀判断有没有站错项目。
3. **Clerk Dashboard**：分别切 prod / dev 两个实例 → Configure → SSO Connections → Google → Use custom credentials → Client ID
   - prod 实例 `clerk.silllycat.ai`（`pk_live`）→ `bt82...`
   - dev 实例 `ace-bluebird-76.clerk.accounts.dev`（`pk_test`）→ `58iv...`

OAuth 降级链路另需：Google client 的 Authorized redirect URIs 含 `https://<clerk实例域名>/v1/oauth_callback`。

## Notes

- 切环境是「持久化 + 整包重启」，非热切：`setEnvironment` 写 Storage 后必须 reload。
- iOS client id 未纳入环境动态切换（本仓库只对 web client id 装 getter）。
- 凭证安全：client id / publishableKey 公开可入库；**client secret（GOCSPX-…）、Clerk JWT 绝不写入知识库**，泄露需在 Google Console reset 后回 Clerk 同步。
- 相关卡片：`cards/2026-06-loopit-clerk-onetap-env-clientid-mismatch.md`。
