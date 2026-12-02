# Google OAuth client 类型认知坑：类型 ≠ 平台，= 「谁扮演 client 角色 + 藏不藏得住 secret」

## Symptom

- Android One Tap / Credential Manager 报 `DEVELOPER_ERROR (status 10)` 秒失败。
- 浏览器 PKCE 流在授权页报 `Error 400: invalid_request`（redirect_uri 不被接受），或换 code 被索要 client_secret。
- 方案评审时的直觉困惑：「Android 端登录为什么代码里填 Web client id？」「浏览器 OAuth 为什么反而用 Android client id？」

## Context

leap_loopit_rn 去 Clerk 直连 Google（2026-07-29），GCP 项目 519754590301。三链路：Credential Manager One Tap/按钮流（serverClientId=Web 型 bt82…）、expo-auth-session 浏览器 PKCE（client_id=Android 型 g8sk…）。

## Root Cause

Google 的 client 类型按 **OAuth 协议角色的安全形态**划分，不按调用平台：

- **Web application 型 = 机密客户端**：跑在服务器、持得住 secret；换 code 必须带 secret；回跳只准 https 地址。
- **Android/iOS 型 = installed-app 公共客户端**：装在用户设备、藏不住 secret → PKCE 自证；回跳走自定义 scheme（反转 client id）。

由此推出的四条规则（每条踩错都有对应报错）：

1. **Credential Manager 的 `setServerClientId` 必须填 Web 型**——参数指名"token 收件人=你家后端"，App 自身身份由「包名+SHA-1 ↔ 项目内 Android 白名单条目」隐式校验（Android 条目永不出现在代码里）。填 Android 型 → DEVELOPER_ERROR。官方文档原话："your server's client ID, not your Android client ID"。
2. **客户端直换的浏览器 PKCE 流必须用 Android 型**——Web 型注册不了自定义 scheme 回跳、且换 code 索要 secret（App 拿不出）。
3. **code 绑定授权时的 client_id，授权用谁兑换必须用谁**——不能"g8sk 授权、bt82 兑换"混搭。"正式化用 bt82"意味着授权环节同用 bt82+https 回调（服务端回调架构：code 直达后端 → 后端换 token 建 session → **再发一次 302 把浏览器弹回 App scheme**，App 收到的是自家凭证。Clerk 老链路即此形态，bt82 名叫"clerk重定向"的由来）。
4. **浏览器流不校验调用方包名/签名**（只认回跳 scheme）——实测 g8sk 登记包名 `.test`、实际 App 是主包照样通过；客户端身份约束弱于 Credential Manager，这是兑换应收归后端的安全依据。

## Fix

- 见 newer/doc《Loopit-Android-Google直连登录三链路全流程明细.md》与《去Clerk直连Google-会话沉淀》。
- GCP 配置坑：新版控制台 Android client 需展开高级设置勾选「**启用自定义 URI 方案**」，否则反转 scheme 回跳被拒（invalid_request）。

## Verification

2026-07-29 真机：路径③（g8sk + PKCE + 反转 scheme）端到端通过，id_token 实测 `aud=azp=g8sk`；路径①②沿用 bt82（Clerk 现网即此配置）。

## Prevention

- 判断填哪个 client id 只问一句：**「这一步谁在兑换/谁收 token？」** 服务器 → Web 型；App 本体 → Android 型。
- 迁移/清理 GCP 时：同一「包名+SHA-1」组合全 Google 只能注册在一个项目——换项目要先删旧条目，有登录不可用窗口期；复用旧项目永远优先。
- Android 白名单条目（代码 grep 不到）删除前必须逐条比对现役签名 SHA-1（debug/upload/Play 三套）。

## Keywords

serverClientId, DEVELOPER_ERROR, status 10, invalid_request, Web application, installed app, public client, confidential client, PKCE, code_verifier, 反转 client id, custom URI scheme, 启用自定义 URI 方案, clerk重定向, aud, azp, code 绑定 client_id, 服务端回调, 302 弹回, 包名 SHA-1 全局唯一
