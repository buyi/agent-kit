---
name: loopit-iap-order-query
description: 查询 Loopit 内购、金币充值与游戏内消费订单数据的标准工作流。通过 ThinkingData (TEA) Open API (`tea-open.loopit.me/querySql`, 项目 3 `v_event_3`) 一键拉取 `a_recharge_*` / `a_purchase_*` 的生产/测试漏斗、成功入账 (`credited`) 明细、按日趋势、失败归因与游戏道具发货 (`delivered`) 汇总，并明确 TD 客户端口径与 Google Play Console / App Store Connect 真实法币账单的边界。适用于排查内购转化、核对充值订单、分析支付取消/失败原因或查询近期金币消耗情况。
---

# Loopit 内购与订单数据查询

本技能用于在本地通过 **ThinkingData (TEA) 只读 SQL** 快速查询 Loopit 的金币充值（IAP）与游戏内金币消费订单数据，并提供可复跑的一键汇总脚本 [query_iap_orders.py](scripts/query_iap_orders.py)。

## 1. 数据源、凭证与铁律

1. **数据源**
   - ThinkingData Open API：`https://tea-open.loopit.me/querySql`
   - 项目与视图：项目 `3`，SQL 视图 `v_event_3`
   - 认证方式：仅从环境变量 `TEA_OPEN_TOKEN` 读取。
   - **安全铁律**：严禁把 `TEA_OPEN_TOKEN`、原始 `#account_id` 或任何支付凭据写入文件、日志、报告或聊天回复。若环境变量缺失，提示用户在本地 shell 中配置，不要让用户贴在对话里。
2. **口径边界（汇报时必须说明）**
   - **仅客户端埋点**：TD 目前仅有客户端上报的 `a_recharge_*`（法币充金币）和 `a_purchase_*`（金币买游戏道具）事件，**暂无服务端支付/账单事件（`s_*`）**，也没有实际法币金额（USD/本地币种）、平台抽成、退款/拒付记录。
   - **无法单独判定测试卡单**：`raw.api_environment = 'prod'` 仅表示请求打到生产后端，不能区分 Google Play License Tester / Apple Sandbox 验收单与真实扣款。研判时须结合版本、国家/地区、账号集中度及 `also_in_test_env` 标记辅助识别。
   - **法币账单需走商店后台或后端订单库**：如需精确法币净收入、退款或单笔商店订单号，需对照 Google Play Console / App Store Connect 或后端订单库。若通过内置浏览器查 Play Console，Agent 无法代操作 `accounts.google.com` 登录页，需由用户在内置浏览器面板手动完成登录后再由 Agent 只读查看。
3. **默认过滤口径**
   - 默认统计 `api_environment = 'prod'`、正式包 `com.seedleap.loopitapp`，且排除模拟器（`#simulator != 'true'`）。
   - 时间字段按 UTC+8 展示：`date_add('second', cast((8 - coalesce("#zone_offset", 0)) * 3600 AS bigint), "#event_time")`，查询同时约束 `$part_date` 分区。

## 2. 事件与字段速查

客户端埋点定义位于仓库 `src/features/coin-commerce/model/commerceTracking.ts` 与 `createCommerceTracking.ts`：

| 链路 | 核心事件 | 成功判定 | 常见异常/终态字段 |
| --- | --- | --- | --- |
| **金币充值 (IAP)** | `a_recharge_entry_exp` → `a_recharge_entry_clk` → `a_recharge_get_exp` → `a_recharge_get_clk` → `a_recharge_order_bound` → `a_recharge_submit` → `a_recharge_state`（另含 `a_recharge_recover`、`a_recharge_check_clk`、`a_recharge_close`） | `a_recharge_state` 且 `flow_result = 'credited'` | `flow_result` (`cancelled`/`failed`/`pending`/`unknown`/`updated`)、`failure_stage` (`catalog`/`preorder`/`store`/`verify`)、`reason_kind` (`user_cancelled`/`catalog_load_error`/`book_mismatch`/`store_result_unknown` 等) |
| **游戏内金币消费** | `a_purchase_pay_exp` → `a_purchase_pay_clk` → `a_purchase_submit` → `a_purchase_state`（另含 `a_purchase_close`） | `a_purchase_state` 且 `flow_result = 'delivered'` | `flow_result` (`blocked`/`unknown`/`updated`)、`failure_stage` (`quote`/`submit`/`confirmation`)、`reason_kind` |

- **`raw` JSON 常用字段**（查询时统一用 `try(json_extract_scalar(raw, '$.<key>'))` 提取）：
  - `api_environment`（`prod` / `test`）、`bundle_id`（`com.seedleap.loopitapp` / `com.seedleap.loopitapp.test`）
  - `store_product_id`（如 `com.seedleap.loopitapp.coins.pack80.v1`）、`catalog_product_id`、`total_coins`
  - `sdk_code`（如 `user-cancelled`、`store-purchase-not-started`、`billing-unavailable`）、`backend_code`、`backend_reason`、`is_recovery`
- **已被客户端拦截的字段（TD 中不存在）**：`entity_id`、`request_id`、`flow_id`、`parent_flow_id`、`commerce_book` 在上报前已被 `STOPPED_FIELDS` 剔除，不要在 SQL 中强依赖它们。

## 3. 一键查询命令

脚本路径：`~/yongyue/skill/shared-skills/loopit-iap-order-query/scripts/query_iap_orders.py`（纯 Python 3 标准库，无第三方依赖）。

### A. 全量订单体检（漏斗 + 按日趋势 + 入账明细 + 失败归因 + 道具发货）
```bash
python3 ~/yongyue/skill/shared-skills/loopit-iap-order-query/scripts/query_iap_orders.py \
  --mode all --start 2026-10-28 --end 2026-11-26 --env prod
```

### B. 仅查最近 N 天成功入账订单明细（默认脱敏账号哈希 + 标出测试环境重合账号）
```bash
python3 ~/yongyue/skill/shared-skills/loopit-iap-order-query/scripts/query_iap_orders.py \
  --mode credited --days 14 --env prod
```

### C. 仅查 Android（Google Play）按日漏斗与失败原因
```bash
python3 ~/yongyue/skill/shared-skills/loopit-iap-order-query/scripts/query_iap_orders.py \
  --mode daily --days 7 --env prod --os Android

python3 ~/yongyue/skill/shared-skills/loopit-iap-order-query/scripts/query_iap_orders.py \
  --mode failures --days 14 --env prod --os Android
```

### D. 输出 JSON 或预演 SQL（不发网络请求，用于核对口径）
```bash
python3 ~/yongyue/skill/shared-skills/loopit-iap-order-query/scripts/query_iap_orders.py \
  --mode summary --days 7 --dry-run

python3 ~/yongyue/skill/shared-skills/loopit-iap-order-query/scripts/query_iap_orders.py \
  --mode all --days 7 --format json
```

## 4. 结果校验与汇报清单

输出给用户前，逐项核对：
1. **明确口径**：写清查询日期范围（`$part_date`）、环境过滤（`prod` / `test` / `all`）、是否排除模拟器。
2. **分端对账**：Android（Google Play）与 iOS（App Store）分开列示，不要把测试环境与模拟器混进生产转化率。
3. **异常与疑似内测提醒**：若 `credited` 订单高度集中在少数账号、特定国家（如新加坡/中国）或预发版本号，明确标注疑似内测/验收单。
4. **隐私脱敏**：默认仅报告聚合人数、笔数、金币总量或 8 位账号哈希，不泄露真实 `#account_id` 或令牌。
