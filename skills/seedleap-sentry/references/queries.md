# 连接、查询字段与可复用命令

## 连接

沿用本机已认证的 `sentry` CLI。只查看 host 等非秘密配置，不运行会把所有环境变量或凭证打印出来的命令：

```bash
env | rg '^SENTRY_(URL|HOST|FORCE_ENV_TOKEN)='
sentry auth status
```

本实例使用 token 身份，不使用 OAuth/device login。若确实缺少认证，让用户在本机安全设置 token，不让其粘贴到聊天。原有 macOS 配置方式：

```zsh
launchctl setenv SENTRY_URL https://sentry-1.sddev.org
launchctl setenv SENTRY_HOST https://sentry-1.sddev.org
launchctl setenv SENTRY_FORCE_ENV_TOKEN 1
read -rs 'SENTRY_AUTH_TOKEN?Sentry token: '
launchctl setenv SENTRY_AUTH_TOKEN "$SENTRY_AUTH_TOKEN"
unset SENTRY_AUTH_TOKEN
```

随后重启使用该环境的应用。不要在已有认证可用时重新设置或重复登录。

网络受 sandbox 限制时，按执行环境的权限流程重试同一只读请求，说明目标 host；不能绕过自动审批拒绝。CLI 的缓存只读提示不代表只读 API 失败，先看实际响应。

## 普通 Issue 查询

```bash
sentry project list seedleap --json
sentry issue list seedleap/loopit-mobile --query 'is:unresolved environment:production' --period 24h --limit 20 --json
sentry issue view ISSUE_SHORT_ID --json
sentry issue events ISSUE_SHORT_ID --limit 20 --json
```

Issue 列表用于发现问题；用户事件/恢复后续必须再查下面的数据集。

## 数据集和字段

使用组织 events API：`organizations/seedleap/events/`，`project=4`。当前实例支持 `errors`、`logs`、`transactions`。切项目要查 ID，不把 4 当通用值。

| 数据集 | 查谁 | 常用返回字段 |
|---|---|---|
| errors | `user.id:UID`、`auth_device_id:ID`、`device:MODEL release:"RELEASE"` | timestamp、id、title、issue、trace、user.id、auth_event |
| logs | `flow_id:FLOW`、`trace:TRACE`、已验证的 distinct_id | timestamp、id、message、severity、trace、flow_id、flow_event、checkpoint、reason_kind、data_json |
| transactions | `loopit_user_id_tag:UID`、`trace:TRACE`，或窄窗 device/release | timestamp、id、transaction、trace、loopit_api_path_tag、loopit_trace_id_tag、loopit_http_status_code_tag、loopit_biz_code_tag、loopit_error_type_tag |

Logs 新路由 fact 还可查 `requested_surface`、`route_terminal`、`destination_kind`、`route_reason`、`login_entry_reason`、`login_entry_class`、`telemetry_event_id`。没有 `flow_event` 不代表该行无内容；先看 checkpoint/schema。

API tags 镜像 `contexts.trace.data` 的 dotted attributes。列表为空或字段不支持时，读代表事件的实际 schema，不无限猜字段。`completed_login_entry` 等布尔/数值字段可能需要匹配实例的类型查询语法；null 不等于 false。

## 只读辅助脚本

以下命令从技能目录执行；工具调用时可改用技能解析出的绝对路径。脚本使用 CLI 的现有认证，固定只读入口，参数通过 argv 传递，不拼 shell。

```bash
python3 scripts/sentry_read.py --help
python3 scripts/sentry_read.py query --help
python3 scripts/sentry_read.py event --help
```

设定实际调查时间；以下日期仅演示 +08:00 格式，不能当作下一次的默认时间。UID/ID 占位符必须换成已确认值。

```bash
START='2026-10-01T00:00:00+08:00'
END='2026-10-02T00:00:00+08:00'

python3 scripts/sentry_read.py query errors \
  --query 'user.id:UID environment:production' \
  --start "$START" --end "$END" --limit 100

python3 scripts/sentry_read.py query transactions \
  --query 'loopit_user_id_tag:UID environment:production' \
  --start "$START" --end "$END" --limit 100

python3 scripts/sentry_read.py query logs \
  --query 'flow_id:FLOW_ID' \
  --start "$START" --end "$END" \
  --field timestamp --field id --field trace --field flow_id \
  --field flow_event --field checkpoint --field reason_kind --field data_json
```

一条 flow 发现多个 trace 时，使用查询的 OR；URL 编码由脚本处理，避免 CLI explore 的复杂 OR 重写失败：

```bash
python3 scripts/sentry_read.py query transactions \
  --query 'trace:TRACE_A OR trace:TRACE_B' \
  --start "$START" --end "$END"
```

**接着打开后续 API 事件**，不能只停在列表：

```bash
python3 scripts/sentry_read.py event EVENT_ID --view breadcrumbs
python3 scripts/sentry_read.py event EVENT_ID --view full
```

完整视图有 `_meta`、各 contexts 和 tags，适合核对过滤位置、环境和字段差异；breadcrumbs 视图适合还原前后过程。输出仍需按任务最小必要原则摘取，不能当作可任意转发整份用户数据的授权。

脚本支持 dry-run 与离线 JSON 输入；以 `--help` 的参数位置为准。离线输入只用于处理已取得的证据，不能把人工样例写成现场数据。

## 范围、分页与标识

- 每次 query 最多返回一页，limit 上限 100。达到 limit 时缩小时间窗或采用实例支持的分页方式；保留分页状态，不能称已查全。
- 同时保留查询起止、数据集、过滤条件和查询时刻。日志时间秒级时，精确先后用 breadcrumb 或原事件时间确认。
- helper 默认脱敏原始用户标识、常见 PII 和凭证；保留诊断短码、时间与设备/trace/flow 标识。不要为了看错误码关闭凭证脱敏。
- 不把不同 ID 混用：API `loopit_trace_id_tag` 可用于关联该请求；Sentry trace 包含多个事件；承载后续 breadcrumbs 的 API ID 不能冒充其中 401 的请求 ID。

## 源码导航（路径需按故障版本确认）

- 查询字段与采样：`src/core/monitor/api-e2e/ApiE2EConfig.ts`、`SENTRY_DASHBOARD_PLAN.md`。
- API Error 上报：`src/shared/network/apiRequestDiagnostics.ts`、`executeApiRequest.ts`。
- 认证 4xx 诊断抑制：`src/_app/auth/authHttpPort.ts`。
- Auth Logs 字段：`src/_app/auth/flow-telemetry/reportAuthFlowLog.ts`、`authFlowRecord.ts`。
- 路由字段：`durableAuthRouteTelemetry.ts`、`resolveLoginEntryContext.ts`。
- 通用镜像是否启用：`mirrorSupportLogToSentry` / full-trace gate；普通用户不保证有完整共享日志。
