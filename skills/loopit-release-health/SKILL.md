---
name: loopit-release-health
description: 用 Sentry Release Health 和 ThinkData 核查 Loopit 指定版本的 ANR、Crash、曝光 OK/EXP 及安装当日登录成功率，适用于发版和灰度观察。
---

# Loopit 版本指标

统一使用一个北京时间截止点，并记录取数时间。新版本刚放量时，把两端的会话、用户、曝光和安装样本数写在比例旁边。对照版本使用相同时间窗和筛选条件。

## Sentry 稳定性

使用 seedleap-sentry 的只读认证与主机。对 `loopit-mobile`、`production` 调用组织 `sessions/` 接口，按 `release` 分组取 `sum(session)`，从结果中选出精确版本和构建。用同项目的 transactions 或 errors 按 `release, os.name` 确认平台。检查分组上限和未匹配构建；主流量构建、内部构建和商店包有不同的识别依据。

- 对每个平台，把已核实的完整 release 名组成一个 `query=release:["包名@版本+构建",…]` 请求。Sessions 拒绝通配符。时间段、分桶和每页分组数共同影响查询上限，核对响应的实际 `start/end`。
- 取 `sum(session)`、`count_unique(user)`、`crash_rate(session)` 和 `crash_rate(user)`。同窗按 `session.status` 分组的 `crashed` 给出崩溃会话数。平台去重用户使用一个跨构建查询；同一个人可能出现在多个构建。
- Android 加取 `anr_rate()`、`foreground_anr_rate()`。保留空值与零的区别。iOS 若需卡死信号，另查 errors 的 `error.mechanism:AppHang`，给事件数和 issue。手动 fatal、系统退出、App Hang 与 crashed session 分开标识。
- Android 的 `[NativeCrash]` 可能在下次启动后补报。用 Sentry `contexts.native_crash.crash_id` 与 TD `a_java_crash.crash_id` 去重对账，用 `crash_ts`（Unix 毫秒）和 `crash_app_version` 归因，区分 `crash_type=jvm/native/anr`。上报时的 release 可能已经升级。TD 按设备算率时，使用同端同版本启动设备集合，核对受影响设备也在分母内。

## TD 业务指标

使用 ThinkData 项目 3、UTC+8。精确到分钟的历史快照按原始事件换算后的北京时间过滤，使用左闭右开区间。日粒度事件分析返回的当天总数可能越过请求中的小时截止；用小时分布或只读 SQL 核验。SQL 的分区预留客户端时区跨日范围。

- **OK/EXP** 分别统计 `p_exp_ok` 和 `p_exp` 的次数，再取比值。按问题选择全页面或首页、全体或真机，标明选择。跨平台汇总使用分子与分母的总和。抽查 `#bundle_id`、`#simulator`、`app_environment` 和构建字段的实际覆盖，字段缺失时说明渠道分辨能力。
- **登录成功率** 优先用用户指定的看板。使用 R02 的安装当日口径时，先固定安装实例，按安装后、同日、截止前的业务事件确认成功。包含有效恢复，按实例去重。跨日窗口以“实例 × 安装日”计数；刚入组的设备观察时间短。用户指定交互登录尝试时，改用对应的 flow 入口与终态。

R02 的参数化只读查询见 [r02-login.sql](references/r02-login.sql)。替换起始日期、北京时间截止点和目标版本后执行；它同时返回新兼容、旧确认两套分子，默认采用新兼容。若看板更新，请与当前事件定义对齐。
