---
name: seedleap-sentry
description: Inspect Seedleap/Loopit production incidents in self-hosted Sentry at sentry-1.sddev.org. Use for errors, captureError, UID/deviceId investigations, API reports, login loss, XMPP disconnects, and reconstructing user actions around a failure.
---

# Seedleap Sentry 故障排查

把用户反馈还原为可复核的时间线，区分日志事实、代码解释和仍缺的证据。默认只读 Sentry 与源码；本技能不授权修改线上配置、发消息、修代码或发布。

## 默认环境与入口

- Host：`https://sentry-1.sddev.org`
- Organization：`seedleap`
- Project：`loopit-mobile`，已知 project ID 为 `4`；切项目时先确认 ID。
- Environment：`production`
- 展示时间默认 `Asia/Shanghai`；查询使用明确的 UTC 起止时间，日期不明确时先利用上下文确认。
- 使用已配置的 `sentry` CLI 身份；不要把 token、cookie、Authorization、AT/RT 写进技能、报告或终端输出。

首次连接、CLI 故障或简单 Issue 查询，读 [连接与查询命令](references/queries.md)。

## 按问题选择证据

- **近期问题概览**：Issue 列表 → 代表事件详情。列出时间范围、版本、影响用户数与错误类型。
- **指定用户／设备／掉登录／操作流程**：读 [用户事故排查流程](references/user-incident.md)，同时考虑 Errors、Logs、API Transactions。
- **AT 不可用／刷新失败／XMPP 与掉登录关系**：在事故流程基础上读 [认证归因与历史陷阱](references/auth-evidence.md)，对照实际故障版本复核，不能照搬历史结论。
- **要环境信息**：优先取目标事件或同设备同启动的紧邻事件快照，说明快照来源与请求本身的区别。

## 核心查询顺序

1. 锁定 UID、日期与时区、系统、版本；从事件确认精确设备，避免把同机型不同用户合并。
2. Errors 查 UID／`auth_device_id`；Logs 追 `flow_id` 和 Sentry `trace`。登录恢复时可能尚无 `user.id`，会话清理后也可能丢失用户标签。
3. API Transactions 用 `loopit_user_id_tag` 查用户；必要时按已知 trace 或窄时间窗的设备/版本补查无 UID 记录，并核对 `contexts.device.id`。
4. **打开错误之后发生的 API transaction 的完整事件**，检查它携带的 breadcrumbs。成功 API 也可能保存之前的 401、T4、清理过程；只查报错事件会截断后续证据。
5. 从新发现的 flow、trace 或事件接着查；一个 flow 可跨 trace。用事件 ID／telemetry_event_id 去重，保留真实时间精度。
6. 结合对应 release 的源码解释状态迁移。记录版本匹配程度；“主仓与 release 无差异”不等于“已绑定线上 APK/OTA 的确切提交”。

不要仅凭没有结果宣布“没有发生”：先检查采样、时间窗、身份标签缺失、数据集、过滤规则和分页是否覆盖。

## 工具

已有快捷脚本保留普通 Issue 查询：

```bash
bash scripts/seedleap_sentry.sh issues 24h 20
bash scripts/seedleap_sentry.sh issue ISSUE_SHORT_ID
```

`scripts/sentry_read.py` 为事故排查提供只读 events 查询、事件详情和脱敏输出。先运行 `--help`；具体查询字段与示例见 [queries.md](references/queries.md)。该工具不扫描全部历史、不自动翻完所有页，也不存储凭证。

## 证据与交付

- **日志已确认**：给时间、字段、事件链接或脱敏证据文件。
- **代码推断／最小实验**：明确版本和人工输入；可复现代码分支不等于本用户命中。
- **尚未实锤**：写出缺的最小证据，例如失败接口的 `error_code/retry_action`、上张 AT 的到期时刻，而不是索要 token 原文。
- 报告只保留必要标识。UID 等用户标识默认脱敏；用户明确要求的排查关联 ID 可提供。保留诊断字段、时间和枚举值。
- 把 `contexts.device.id`、`auth_device_id`、Sentry trace、HTTP `X-Trace-Id`、auth flow、route flow、App session 分别标注，不统称 deviceId/traceId。
- 不把承载 breadcrumbs 的 transaction 本身、稍后的环境快照，误说成失败请求的响应或当时的认证状态。
- 结束时给出当前最强结论和限制；证据不足时准确停在可证明的层级，保留后续可复用的脱敏查询与时间线。
