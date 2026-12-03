# Sentry 指标与日志只读查询手册

默认自托管实例：`https://sentry-1.sddev.org` | Org：`seedleap` | Project：`loopit-mobile`（Project ID：`4`） | Environment：`production`。
鉴权复用本机已认证的 `/Users/buyi/.local/bin/sentry` CLI（严禁打印 token 或重复登录）。

## 1. 快速选型

| 排查场景 | 推荐入口 |
| --- | --- |
| 新版本 Crash / 前台 ANR / 后台 ANR 对比上一版 | `python3 /Users/buyi/yongyue/skill/shared-skills/loopit-release-metrics-poll/scripts/poll.py --target <ver> --compare <prev>` |
| 近期 Top Issue / 新增异常 / 某类报错趋势 | `sentry issue list` / `sentry issue view` / `sentry issue events` |
| 单用户事故（掉登录、白屏、卡死、API 失败）、查 `errors` / `logs` / `transactions` & breadcrumbs | `python3 /Users/buyi/yongyue/skill/shared-skills/seedleap-sentry/scripts/sentry_read.py` |

深入排查复杂用户事故时，优先再读 `/Users/buyi/yongyue/skill/shared-skills/seedleap-sentry/SKILL.md`。

## 2. 常用只读命令

### A. 查近期热门 / 指定关键词或版本的 Issue
```bash
sentry issue list seedleap/loopit-mobile \
  --query 'is:unresolved environment:production' \
  --period 24h --limit 20 --json

# 按版本或平台过滤（例：Android ANR）
sentry issue list seedleap/loopit-mobile \
  --query 'is:unresolved environment:production os.name:Android error.type:ApplicationNotResponding' \
  --period 24h --limit 20 --json

# 看单个 Issue 详情与代表事件
sentry issue view <ISSUE_SHORT_ID> --json
sentry issue events <ISSUE_SHORT_ID> --limit 10 --json
```

### B. 查单用户 / 单设备 / 单接口的 Errors、Logs、Transactions
```bash
SENTRY_READ="/Users/buyi/yongyue/skill/shared-skills/seedleap-sentry/scripts/sentry_read.py"
START='2026-12-03T00:00:00+08:00'
END='2026-12-03T23:59:59+08:00'

# 1) Errors（按 UID 或 auth_device_id）
python3 "$SENTRY_READ" query errors \
  --query 'user.id:<UID> environment:production' \
  --start "$START" --end "$END" --limit 50

# 2) API Transactions（注意用户标签为 loopit_user_id_tag）
python3 "$SENTRY_READ" query transactions \
  --query 'loopit_user_id_tag:<UID> environment:production' \
  --start "$START" --end "$END" --limit 50

# 3) Structured Logs（按 flow_id 或 trace）
python3 "$SENTRY_READ" query logs \
  --query 'flow_id:<FLOW_ID>' \
  --start "$START" --end "$END" \
  --field timestamp --field id --field trace --field flow_id \
  --field flow_event --field checkpoint --field reason_kind --field data_json

# 4) 拉完整事件 breadcrumbs 还原前后文
python3 "$SENTRY_READ" event <EVENT_ID> --view breadcrumbs
```

## 3. 研判注意事项

- 展示时间统一换算为 **北京时间 (`Asia/Shanghai`)**，写清查询起止与环境（`production` / `staging`）。
- 查不到事件不能直接断言“没发生”，需检查时间窗、采样、是否缺少 `user.id` 标签或分页上限（单页最多 100 条）。
- 区分 `contexts.device.id`、`auth_device_id`、Sentry `trace`、`loopit_trace_id_tag`（HTTP `X-Trace-Id`）和 `flow_id`，不要混称。
- 回复群聊草稿时对用户 UID 做脱敏或仅留必要排查短码。
