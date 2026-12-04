---
name: loopit-release-metrics-poll
description: 查询 Loopit 一次版本健康快照，或从首例起持续对比两个版本及 Android v2/v1 灰度。用 ThinkData 与 Sentry 生成同窗指标和 HTML，排查加载、划走、漏 OK 与修复包覆盖。
---

# Loopit 版本与引擎灰度观察

先确认目标版本、对照版本和统计窗口。以下命令从本技能目录执行，使用 Python 3.10+。在线采集需要进程环境中的 `TEA_OPEN_TOKEN` 和已登录自托管实例的 `sentry` CLI；离线预演、重渲染只用 Python 标准库。

## 选择入口

**只问一次版本核心指标**，沿用轻量入口。它给出真机全页面 OK/EXP、R02 新装当日登录、production 崩溃会话和 Android 前台/后台/未知 ANR。`--compare` 可省略。没有显式起点时首次取北京当天，后续还给出从上次成功截止起的增量。

```sh
python3 scripts/poll.py --target 1.3.65 --compare 1.3.64
```

**问灰度能否全量、要 3 秒划走率、容器或加载对比**，使用累计入口。两版都列 Android/iOS 核心指标和加载耗时，目标版本再拆 Android v1/v2/未归组。需要对照版也拆引擎时，用同一起止时间把对照版作为另一份报告的目标版本。发版准备时可以只预演，不需要凭据或已知首例时间。

```sh
python3 scripts/release_report.py --target 1.3.65 --compare 1.3.64 --plan
```

首次在线采集在以下两种起点中选其一。

- 团队已给出起点或已有发布记录，用 `--since "$ROLLOUT_START"`。值为北京整分钟，例如格式 `YYYY-MM-DD HH:MM`。
- 要从首次观测开始，用 `--discover-from "$SEARCH_FROM"`，搜索起点取目标版本可能出现之前。它在有限区间查正式 bundle 的真机安装/曝光与精确版本的 Sentry production 会话，保存两源证据和最早有样本的分钟。若区间不足以覆盖发布、已有预览包混入或问题特指商店包，请先核对分发渠道及构建来源。尚无样本或来源不完整时保留查询回执，稍后用同一搜索起点重试。

```sh
python3 scripts/release_report.py --target 1.3.65 --compare 1.3.64 --discover-from "$SEARCH_FROM"
```

**后续周期只换截止点**。同一 `--out` 和版本组合自动复用 `anchor.json`，两版共用北京时间左闭右开窗口，每个新截止都重查整个累计区间，跨日也从原起点算。若用户要独立的最近十分钟或半小时，用该短窗的 `--since`、`--at` 和单独的 `--out`；累计值相减会混入补报。全设备口径默认保留。只有用户指定或本轮已核定异常设备，才传 `--exclude-device` 额外生成两组同步剔除后的对照。

```sh
python3 scripts/release_report.py --target 1.3.65 --compare 1.3.64 --at "$CUTOFF"
```

脚本每次执行一轮。用户明确要求定期同步时才创建调度，保存版本、首例搜索起点或已确认的固定起点、输出根目录和频率，后续每轮调用同一入口。若约定整点/半点，使用 `--half-hour-offset 0`；约定 :28/:58 时用 `28`。用户叫停时关闭对应调度。准备下个版本的技能或运行 `--plan` 本身无需调度。

## 读取结果和发布判断

命令输出报告 JSON 与 HTML 路径。默认目录为 `~/.local/share/loopit-release-polls/rollouts/<版本组合>/`。部分来源失败时返回状态 1 并输出带 `.partial.report` 的文件，来源错误可在 HTML 和 JSON 查到；同截止重跑可补齐。没有样本时保留 0/0，缺来源显示缺项。已完成的同窗快照可直接复用。

- **五项核心指标。** TD 的 `p_exp_ok / p_exp` 和 `p_3s_slide / p_exp` 均为事件次数比。后者从首次有效互动计时。另列曝光后不足 1/2/3 秒的首次上下滑，按客户端时钟、设备/作品/曝光视图匹配，每次曝光至多一次，分母为全部曝光。R02 以安装实例和北京时间安装日去重。崩溃率用 Sentry 同窗生产崩溃会话/全部会话；Android 前台 ANR 用事件/万会话。
- **引擎与速度。** v2/unified、v1/legacy 与未归组分别展示，设备跨引擎去重。版本放量、按 distinct_id 配引擎的比例、真实曝光份额各自列出。比较直接加载、预加载、复用的同次 OK/EXP；报告含按 v2 该方式曝光量折算的最终 OK 净差。业务耗时 `p_exp_ok.#duration` 只覆盖成功样本，`raw.start_duration` 可含离屏预加载。Sentry 的阶段 P95、根事务 P95、TD 曝光到 OK 的客户端时差分别核对。严重事件可能重投、含重启镜像并与 ANR 重叠；分容器没有会话分母时只列事件数。
- **来源边界。** 首例发现的 TD 查询额外限定正式包名。报表的 TD 版本指标沿用项目 3 的真机及环境筛选，R02 排除已标记的模拟器，均未再按包名筛选。若同版本混有多个包或渠道，单独核对后再做商店包归因。
- **报告。** 发布观察先写固定起点和截止，再用一句给出当前建议及相对上次的变化。按影响列三条有分子分母或现场原件的洞见，最后写什么证据会改变判断。新版本使用本次证据形成初始判断。小样本、来源失败或尚无可确认修复包均应如实写出。

要让消息和 HTML 共用本轮结论，先用报告生成洞见模板，填写 `verdict`、三条 `insights` 和 `next_check`，然后离线渲染。模板携带版本、窗口和本份数据的指纹，避免把剔除设备前的结果或未补齐的结果当作当前结论。

```sh
python3 scripts/release_report.py --insights-template "$REPORT_JSON" > "$INSIGHTS_JSON"
# 填写本次的判断、三条证据和复核条件后再渲染
python3 scripts/release_report.py --render "$REPORT_JSON" --insights "$INSIGHTS_JSON"
```

## 有差距时继续查什么

手里有 Android `native_feed_page_load` 原始事务 ID 时，可用 `scripts/trace_visit.py` 把一次曝光的原生回调与 TD 的 OK、离开和作品可玩事件对齐。命令、匹配条件，以及早划设备配对、PR 回放、Watchdog 和镜像去重，见[灰度差值取证](references/rollout-diagnostics.md)。需要追 release 或 crash 会话异常时，可结合[版本健康核验](../loopit-release-health/SKILL.md)。
