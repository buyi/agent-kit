# 指定用户事故：关联与取证

## 1. 先锁定调查对象

收集用户给出的 UID、日期/时区、Android/iOS、版本或大致时间。先利用本次任务上下文，缺少关键条件再询问。用户修正 UID/日期后立即更新锚点，不能继续沿用上一个用户。

记录一张身份表，各字段不是别名：

| 字段 | 作用与限制 |
|---|---|
| `user.id` | Error/Event 的 Sentry 用户字段；恢复前或退出后可能为空 |
| `loopit_user_id_tag` | API transaction 用户标签，与 `user.id` 分开查询 |
| `auth_device_id` | 认证设备标识，如 Android ID；通常可作为事件 tag 查询 |
| `contexts.device.id` | 事件中的精确设备标识；字段不一定能直接索引，必要时读详情比对 |
| `device` | 通常只是机型；同机型不能证明同一设备 |
| `distinct_id` | 安装/分析关联标识；不是 UID，来源与稳定性要核对 |
| `trace` / `contexts.trace.trace_id` | Sentry trace |
| `loopit_trace_id_tag` / `loopit_trace.id` | API 逻辑请求 ID，通常关联 `X-Trace-Id`；须确认所属请求 |
| `flow_id` | 认证或路由流程；可能跨多个 Sentry trace |
| `loopit_session.id` | App 会话；不是认证 session_id 或 refresh session |

优先用精确标识查；需要用机型/版本扩大范围时，限定故障附近时间，再逐事件核对设备/用户，排除其他用户。

## 2. 三种数据集相互补证

### Errors

先查目标 UID、日期、环境；再按 auth_device_id 或精确线索补无 UID 事件。区分 `captureMessage`、`captureError` 与 native exception；日志级别 error 不等于崩溃，缺少 handled 字段也不能自动称 unhandled crash。

读取事件 tags、contexts、extra/context、entries/breadcrumbs。错误发生时的事件只能记录到当时或上报附近，不能证明之后发生了什么。

### Logs

从已知 `flow_id` 查起，同时记录返回的 trace。再追新 trace、route flow。不要在第一条 trace 查空就结束。

认证旧流水常用 `flow_event`，新 fact 记录可能改用 `checkpoint`；不能只保留一种 schema。原始诊断 detail 可能在 `data_json`，不一定是平铺索引字段。

### API Transactions —— 本次事故最有价值的补查入口

按 `loopit_user_id_tag` 查询 `transactions`，关注 `loopit_api_e2e/*`。故障后的记录可能匿名，补查已知 Sentry trace 或故障窄窗口的设备/版本。

打开**故障之后**的 API transaction 完整事件，检查 entries 中的 breadcrumbs。即使 API 本体 HTTP 200，它也可能携带稍早的：

- 401/403 请求结果；
- TokenRefresh T4/T8、OC_REVOKED、宿主进入 CLEAN；
- CleanupDone、生命周期变化、后续匿名请求。

记录两层事实：**承载事件本体**是什么请求、**历史 breadcrumb**又是什么请求。不能把承载事件的 HTTP 状态、API trace ID 或登录模式套到其中的失败请求上。

同一窗口可出现 SDK 重复采集的 HTTP breadcrumbs。相邻 1ms 的同方法/URL/状态不足以证明发了两次请求；需要独立请求标识或代码旁证。

## 3. 时间线与用户操作

- 把 UTC 统一换到用户时区；列表时间可能只有秒，精确毫秒取 breadcrumb、startTimestamp 或日志精度字段。
- 分列：时间、观察到的操作/状态、证据定位、推断边界。
- 同一 telemetry_event_id 的重复 route terminal 去重；不同事件的同一 breadcrumb 也去重，保留证据来源。
- 点击 `Svg`、图片或 TouchableOpacity 只能证明触摸目标；没有业务事件/标签就不认定“分享成功”“点击退出”。
- 区分 app 进后台、新进程启动、设备重启；不能用日志空窗推断杀进程、卸载或清数据。
- HTTP 200 只证明 HTTP 层结果；有业务码时同时检查 `loopit_biz.code/result`。
- XMPP 断连与登录失效分开归因。断连后的业务请求成功可证明仍有部分能力可用，但不能证明所有业务正常，也不能仅凭先后关系排除所有间接影响。

## 4. 结合代码，不把历史修复当现网

先定位线上 release/dist、App 原生版本、JS/OTA 标识及自定义 API build。存在冲突时并列报告，别自行选一个覆盖。

检查相关目录与 release 的差异及本地未提交修改；遵循仓库的 CodeGraph/搜索规则。聚焦字段生产点和状态迁移，不进行无关架构审查。

需要实验时，直接调用生产函数，使用人工输入、fake clock/存储；隔离在临时目录，输出状态/枚举/布尔，不输出凭证。明确“证明这个分支可达”和“证明本用户走了这个分支”的差异。

只有相邻日志、字段长度或测试复现时，不写成唯一根因。

## 5. 给环境信息时

从事件的 `contexts.app/device/os/react_native_context`、tags、release/dist 提取：

- production/staging、版本/build/包名；
- 机型、系统及系统 build、真机/root、前后台、启动时间；
- Wi-Fi/蜂窝/online、内存低标志、电量等与问题相关的快照；
- 精确 device ID、认证 device ID、Sentry trace、auth/route flow、证据 event ID。

标明快照来自失败事件还是稍后承载事件。`online=true` 不是服务器一定可达；存储剩余容量不证明 SecureStore 读取正常；API 自定义 build 与原生 build 不一致要显式指出。无需倾倒全部权限、用户资料或原始 headers/body。

## 6. 何时停、交付什么

先尝试已知身份与时间窗、跨 flow/trace、后续 API breadcrumbs，再决定证据是否已到边界。检查结果是否达到 limit；有分页/采样限制就说明，不能称完整流水。

通常交付一段结论和紧凑时间线，按需附脱敏 JSON/查询条件。明确：

1. 已实锤的直接过程；
2. 代码支持但尚未归因的候选；
3. 缺的最小证据及应在哪个日志源找。

例如缺 `access_expires_at` 就去找上次签发响应的安全字段；缺 `error_code/retry_action` 就给 UID/设备、精确时间窗和已确认请求标识。不要把 Sentry trace 冒充服务端 trace，也不要索要 AT/RT 原文。
