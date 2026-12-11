# ThinkingData (TD) 指标只读查询手册

数据源：`https://tea-open.loopit.me/querySql` | 项目 `3` | 视图：`v_event_3`（Presto/Trino SQL 语法）。
执行入口：`python3 ~/.gemini/config/skills/feishu-mention-triage/scripts/query_td.py --sql "..."`（自动读取 `TEA_OPEN_TOKEN`，严格拦截非只读 SQL，严禁打印 token）。

## 1. 通用口径约定

- **分区必带**：始终限定 `"$part_date" >= 'YYYY-MM-DD'`（防止全表扫描超时）。
- **北京时间转换**：`date_add('second', cast((8 - coalesce("#zone_offset", 0)) * 3600 AS bigint), "#event_time")`。
- **排除模拟器与测试包**（按需）：
  - 真机过滤：`coalesce("#simulator", 'false') != 'true'`
  - 环境字段（部分事件在 `raw` JSON 里）：`try(json_extract_scalar(raw, '$.api_environment')) = 'prod'`
  - 正式包名：`coalesce("#bundle_id", try(json_extract_scalar(raw, '$.bundle_id'))) = 'com.seedleap.loopitapp'`
- **未知字段先探查 Schema / 样例**：不要盲猜列名，先查 5 条样例确认字段名和 `raw` JSON 键名。

## 2. 常用只读 SQL 模板

### A. 探查某个事件近期上报量与字段样例
```bash
python3 ~/.gemini/config/skills/feishu-mention-triage/scripts/query_td.py --sql "
SELECT \"#event_name\", \"#os\", \"#app_version\", count(*) AS cnt, count(DISTINCT \"#distinct_id\") AS devices
FROM v_event_3
WHERE \"\$part_date\" >= '2026-12-02'
  AND \"#event_name\" LIKE 'a_guest%'
GROUP BY 1, 2, 3
ORDER BY cnt DESC
LIMIT 30
"
```

### B. 查 Feed 渲染成功率（OK / EXP）按版本与平台对比
```bash
python3 ~/.gemini/config/skills/feishu-mention-triage/scripts/query_td.py --sql "
SELECT
  \"#app_version\" AS ver,
  \"#os\" AS os,
  count_if(\"#event_name\" = 'p_exp') AS exp_cnt,
  count_if(\"#event_name\" = 'p_exp_ok') AS ok_cnt,
  round(100.0 * count_if(\"#event_name\" = 'p_exp_ok') / nullif(count_if(\"#event_name\" = 'p_exp'), 0), 2) AS ok_rate_pct
FROM v_event_3
WHERE \"\$part_date\" = '2026-12-03'
  AND \"#event_name\" IN ('p_exp', 'p_exp_ok')
  AND coalesce(\"#simulator\", 'false') != 'true'
GROUP BY 1, 2
HAVING count_if(\"#event_name\" = 'p_exp') >= 50
ORDER BY ver DESC, os
LIMIT 30
"
```

### C. 查某个 AB 实验 / Compass 曝光分布
```bash
python3 ~/.gemini/config/skills/feishu-mention-triage/scripts/query_td.py --sql "
SELECT
  \"#app_version\" AS ver,
  \"#os\" AS os,
  try(json_extract_scalar(raw, '$.experiment_id')) AS exp_id,
  try(json_extract_scalar(raw, '$.variant')) AS variant,
  count(*) AS events,
  count(DISTINCT \"#distinct_id\") AS devices
FROM v_event_3
WHERE \"\$part_date\" >= '2026-12-02'
  AND \"#event_name\" = 'a_ab_exp'
GROUP BY 1, 2, 3, 4
ORDER BY devices DESC
LIMIT 30
"
```

### D. 查特定国家 / 版本的事件漏斗或明细样例
```bash
python3 ~/.gemini/config/skills/feishu-mention-triage/scripts/query_td.py --format json --sql "
SELECT \"#event_name\", \"#event_time\", \"#os\", \"#app_version\", \"#country_code\", substr(raw, 1, 400) AS raw_head
FROM v_event_3
WHERE \"\$part_date\" = '2026-12-03'
  AND \"#event_name\" = '<EVENT_NAME>'
ORDER BY \"#event_time\" DESC
LIMIT 5
"
```

## 3. 联动专用技能

- **新版本发布指标（登录成功率 / OK/EXP / Crash / ANR）**：直接跑 `/Users/buyi/yongyue/skill/shared-skills/loopit-release-metrics-poll/scripts/poll.py`。
- **内购 / 金币充值 / 道具发货订单**：直接跑 `/Users/buyi/yongyue/skill/shared-skills/loopit-iap-order-query/scripts/query_iap_orders.py`。

## 4. 汇报口径提醒

- 每个百分比必须带 **分子 / 分母**（样本量太小时标注「短窗口/小样本」）。
- 明确写出统计日期（`$part_date`）、是否分端（Android / iOS）、是否排除测试环境与模拟器。
- 不暴露原始 `#account_id` 或 `TEA_OPEN_TOKEN`。
