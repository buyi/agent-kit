# 认证归因：检查项与版本限定案例

## 通用判断原则

从“缺了什么”追到字段生产代码，再从状态机输入追到副作用。不同版本可改变分支、日志字段和过滤配置，以下实现细节需要复核。

| 观察 | 可以说 | 还不能说 |
|---|---|---|
| `bootUsable=false` | 本机启动判定没有可直接使用的 AT | AT 从未保存、RT 也丢了、服务端踢人 |
| `source=restore` | 正在恢复历史会话 | 历史 AT 尚未过期、所有存储读取都成功 |
| `A_HANDSHAKE_FAILED` | 一次握手阶段失败 | 握手请求已到服务端、握手失败直接造成退出 |
| `T4_REFRESH_REJECTED` | 刷新结果进入拒绝/终止分支 | 一定是 FORCE_LOGIN，而非本地条件或其他 stop |
| `self_session_revoked` | 客户端归类为非主动会话失效 | 服务端主动踢人、其他设备登录 |
| `reason_kind=unknown` | 当前归因字段未给出已识别原因 | 服务端没有明确错误码 |
| `requested_surface=self_login` | 请求登录入口 | 登录页已真实显示 |
| `route_ready` / `destination_kind=tabs` | 路由遥测产生这些值 | 屏幕一定是 tabs；先查分类器与实际路径 |

## AT 不可用：按这几层检查

1. 冷启动注入 AT 的读取函数：单次快照还是多次读取？是否将缺票、缺有效期、异常一起映射 null？
2. 持久化记录校验：active/self_authenticated 是否要求 AT/RT 非空？是否校验到期时间仍在未来？
3. boot usable 判定与后续取票安全窗口是否不同？不要把“剩余不足 10 秒”套到仅判断 `expiresAt > now` 的布尔值上。
4. 到期时间来源、单位、时区和本机 clock；服务端 ISO → epoch ms 与 JWT exp 秒分开看。
5. 上次签发成功的实际 `access_expires_at`，以及后台续期策略。测试的 60 秒或示例的 24 小时都不能代表生产 TTL。
6. 刷新失败的分类与后果：retry、stop、wipeCredentials、身份校验、持久化失败分别如何处理。

只要多个输入能产生同一条日志，就保留分支，不用“最像”替代实锤。

## 2026-09、1.3.44 调查得到的版本限定经验

这是实现核对的导航，不是后续事故的预设答案。不要把本次 UID、设备、时间、trace/flow 固化为默认查询。

- `src/_app/auth/assembleAuth.ts` 的 `readColdAccess` 分别读 AT 与到期时间；任一 null 则不注入。
- `src/entities/auth/model/tokenRefresh.ts` 的 bootUsable 是 `bootAccess != null && expiresAt > clock.now()`；到期票和未读到票共用 false。
- `src/entities/auth/storage/selfAuthStateStore.ts` 要求认证记录内 AT/RT、身份与到期时间结构合法，但不要求 AT 尚未过期。完整历史会话可 phase=active 而 bootUsable=false；临时读取失败也能得到同样组合。
- 该版 `tokenRefresh` 忽略 `stop.wipeCredentials` 差异，所有 stop 转 T4。独立人工实验曾验证 stop(false) 也调用 onRevoked，但没有证明某位用户必然命中这个问题。
- `authState` 的握手失败重试，与 TokenRefresh 的刷新重试是两套过程；时间隔一秒不等于第二次刷新。结合 machine 名、T3/T5/T2/T4 和 payload 是否含 attempt 判断。
- `src/_app/auth/authHttpPort.ts` 抑制认证 4xx 的独立 API Error capture；没有 captureError 不等于没有 HTTP 401。继续查 API transaction 与 breadcrumbs。
- `authFlowTelemetry` 在 cache_restore 下过滤 info 流水，终局仅保留归一后的 reasonKind；`failHandshake` 仅取 traceId；不在 reason 白名单的服务端码会落 unknown。后续 API 事件可能补回中间状态。
- API E2E 上报有采样；读取事件中的 `loopit_sample.rate`，不能把未采到刷新 transaction 当作刷新没发出。
- 新登录 `/new-auth/login` 曾被 `_layout.tsx` 的目的地分类器漏判，默认写成 tabs；单凭 destination_kind 不能判屏幕。
- 原生 release/dist 与 API 自定义 build 曾不一致。相关源码与 release 分支一致仍不能替代实际构建/OTA 绑定。

上述路径以当时仓库为准；代码移动后用符号/日志字面量重新定位，别只依赖行号。

## `[Filtered]` 与 `_meta` 的边界

Sentry 可能过滤 URL、cause、带 auth 的字段和值。先分清客户端没上报、客户端归一丢失、服务端入库前过滤，避免无限换字段查同一空值。

`_meta` 的原文长度可以在**已匹配的有限代码分支**中排除长度不同的固定字符串，但不能凭长度恢复 URL 或唯一错误码。相同长度可能有多个候选，服务端码表也可能漂移。

例如：T4 的全部生产来源已确认，其中两个本地固定 cause 的长度均不符，剩余来源指向 API outcome；这是带版本前提的排除推断。它仍不告诉你 API 的具体 error_code/retry_action，更不能因此认定 stop(false) 缺陷命中。

不尝试绕过权限或改变线上脱敏规则来恢复字段。把缺的原始安全错误码交给已有授权的服务端日志通道核对；无需取得凭证原文。
