# Sentry measurement 三连坑：0 是「秒开满分」不是缺失（误滤致 5 倍虚高）+ 自定义配额硬上限 10 静默丢弃 + span 相邻性偏差

## Symptom

给 `native_feed_page_load` 大盘做「分阶段耗时」时连撞三件事：

1. 现有 `p50(measurements.native_feed_visible_ms)` **长期显示 0**，p90=1116ms，
   看起来像"缺失值被当 0 稀释了百分位"。
2. 想新增 9 个阶段 measurement，不知道 Sentry 能不能装下。
3. 现有 4 个「阶段 TP95」span widget 数值可疑。

最危险的是第 1 条：我据此加了 `measurements.X:>0` 过滤，p90 从 1116 → 5415，
还对外宣称"5.4 秒才是真的，之前 1.1 秒是假的"。**这是错的，是个 5 倍的回归。**

## Context

- 2026-07-27，`/Users/buyi/yongyue/leap_loopit_rn`，分支 `feature/google-ad-sdk-android`
- 私有化 Sentry 26.4.2，`org=seedleap project=loopit-mobile projectId=4`
- 代码：`src/components/native-feed/tracking/pageLoadTimingTrace.ts`、
  `scripts/sentry-e2e/dashboard/nativeFeedLoadingDashboard.js`、
  `modules/native-feed/android/.../feed/TimingCollector.kt`（真源）
- 凭据在 `.env.prod`（`set -a && . ./.env.prod && set +a`）

## Root Cause

### 坑 1（最严重）：measurement 的 0 是「满分」，不是「缺失」

`visible_ms` 量的**不是加载耗时，是用户的感知等待时间**：

```kotlin
// TimingCollector.kt:206-214
if (!trace.isReloadTrace && trace.pageShownTs > 0) {
    val shown = trace.pageShownTs          // 用户"看到这页"的时刻(active + screen visible)
    if (trace.visualReadyHeuristic > 0) {
        milestones["visible"] = (trace.visualReadyHeuristic - shown).coerceAtLeast(0)
    }
}
```

三种情形：

| 情形 | 差值 | 写入值 | 含义 |
|---|---|---|---|
| 内容先渲染好，用户后滑到（预加载命中） | 负 | **clamp 成 0** | 秒开，感知等待=0，**最好的结果** |
| 用户先滑到，内容后渲染好 | 正 | 真实毫秒 | 用户盯着白屏等了这么久 |
| `pageShownTs <= 0`（用户从未看到这页） | — | **整个 key 不写** | 无"感知等待"可言 |

线上 24h 实测：

```
总事务                    1,082,354
visible_ms == 0             764,611   ← 其中 99.9% 是 entry=snap 且 reached_visible=true
visible_ms >  0             143,379
reached_visible=false       151,923   ← 其中 visible_ms==0 的有 0 条（客户端从不伪造 0）
```

**那 76 万条 0 是真实的秒开样本。** `p50=0` 的正确解读是"过半页面秒开"，不是"数据坏了"。

加 `:>0` 等于把考满分的学生从平均分里全部剔除：

```
全量(正确)         p50=0     p90=1116  p95=2742  p99=6716
误加 :>0           p50=1583  p90=5415  p95=7593  p99=12209   ← 丢掉 76 万条秒开
严格 reached:true  p50=0     p90=1131  p95=2637  p99=6766   ← 与全量差 1.3%，不值得改
```

注释里其实已经写明设计意图（"**不再退化到 t0** —— t0 会陈旧，用它当锚会把死时间算进体感等待"），
即锚点是**刻意**选成"用户看到这页"的，就是为了让秒开诚实记 0。我把这个设计当成了 bug。

### 坑 2：自定义 measurement 每事务硬上限 10，超出静默丢弃

Sentry API 查不到这个值（`measurements-meta/` 返回 `{}`，org/project 配置无相关字段，
官方文档也没写）。**直接发探针 envelope 实测**：

- 发 20 个自定义 → 只留 `probe_cap_01`~`10`，11~20 消失
- 10 自定义 + 4 内置 `stall_*` → 自定义 10/10 全留 ⇒ **内置走白名单，不占配额**
- 丢弃时 **HTTP 200**，无告警、无 outcome、无任何可观测信号

症状只会是"某条大盘曲线莫名其妙空了"，且未必是新加的那条被丢。

### 坑 3：span 只在里程碑「恰好相邻」时才产生 → 阶段 widget 统计的是子集

`pageLoadTimingTrace.ts` 只在排序后的**相邻**里程碑之间记 span。里程碑是条件写入的，
相邻关系逐样本不同。实测 24h `domReady` 的后继分布：

```
domReady → visualReady  46%
domReady → sdkInit      45%   ← 旧 widget `from_milestone:domReady to_milestone:sdkInit` 只覆盖这一半
domReady → pageFinish    8%
```

两半的分布确实不同（`domReady→sdkInit` p90=2695 vs `visualReady→sdkInit` p90=1898），
所以这是实质性选择偏差，不是形式问题。且 `assetsCriticalLoaded→interactive` 相邻率仅 1%，
`pageStart→interactive` 从不相邻 —— **这类跨段指标用 span 根本测不出来**。

## Fix

**坑 1**：撤回 `:>0`，总量指标保持全量。客户端存真值：

```ts
// pageLoadTimingTrace.ts —— 只丢负值(里程碑乱序=脏数据)，真实 0ms 如实写入
if (fromMs === undefined || toMs === undefined) continue;   // 缺失 → 整个 key 不写
const duration = toMs - fromMs;
if (duration < 0) continue;                                  // 不是 `!(duration > 0)`
measurements[key] = { value: duration, unit: "millisecond" };
```

**存储侧存真相，是否排除 0 交给看板按语义逐指标决定**——同一个大盘里两类指标相反：

| 指标 | 0 的含义 | 看板过滤 |
|---|---|---|
| 总量 `visible_ms` / `interactable_ms` | 秒开，占 70%，真实好结果 | **不过滤** |
| 阶段 `stage_*` | 缺里程碑（覆盖率 53.7%~83.9%） | **过滤 `:>0`** |

**坑 2**：单测锁死总数 ≤10 + 大盘加"各阶段有效样本数"widget（`count_if(...,greater,0)`）盯分母，
某列掉 0 即配额掉线。

**坑 3**：阶段指标改用 `milestones[to] - milestones[from]`，与相邻性无关。
配额只有 8 格（2 总量 + 8 阶段 = 10 顶格），选法是**大段独占一格、小段并入邻居**，
保持链连续可相加：

```
①userAction→reload  ②reload→pageStart  ③pageStart→firstByte  ④firstByte→pageFinish
⑤pageFinish→visualReady  ⑥visualReady→sdkInit(p90≈1898,全链最大)
⑦sdkInit→assetsCriticalLoaded  ⑧assetsCriticalLoaded→interactive
```

8 段首尾相接，**相加 = `interactable_ms`**，可对账、可画瀑布图。
（原 FE 名单 9 项里 `sdkInit→assetsInit` p90 仅 19ms 无信息量，另 2 项跨段汇总与总量指标重复。）

## Verification

**决定性的一步是抓原始事件，而不是信 Discover 的渲染值。**
Discover 把缺失列渲染成 `0`，与真实 0 在表格里完全同形：

```bash
# 错误做法：只看 Discover，会把"真实 0"误判成"缺失"
# 正确做法：抓 raw event 看 measurements dict 里 key 到底在不在
curl -H "Authorization: Bearer $SENTRY_AUTH_TOKEN" \
  "$SENTRY_BASE_URL/api/0/projects/$SENTRY_ORG/$SENTRY_PROJECT/events/<event_id>/" \
  | jq '.measurements | keys'
# → key 存在且 value=0  ⇒ 真实 0，不是缺失
```

再用业务 tag 交叉验证 0 的语义：

```
按 loopit_nf_reached_visible_tag / loopit_nf_entry_tag 分组统计 visible_ms==0 的样本
→ 99.9% 是 entry=snap + reached_visible=true  ⇒ 0 = 秒开，不是失败
```

配额探针（直接发 envelope，不经 SDK）：

```bash
POST $host/api/$pid/envelope/?sentry_key=$key&sentry_version=7
# 三行：{event_id,sent_at,dsn} / {"type":"transaction"} / {...measurements: 20 个...}
# 回查已入库的属性名（events/ 查不到时用这个，它列的是真正 ingest 成功的字段）：
GET /api/0/organizations/$ORG/spans/fields/?project=$PID&statsPeriod=2h&type=number
```

其它门禁：18 单测绿（含"真实 0ms 如实写入"用例）、native-feed 全套 137 绿、
ESLint 干净、dashboard dry-run 23 widget、**每条生成的查询都实际打到 Sentry 确认被接受**。

另确认：root transaction 用 `loopit_nf_entry_tag:[live,cold]`（命中 60,347），
child span 用裸 `entry:[live,cold]`；**混用会静默返回 0 条**（实测裸 `entry:` 打在 root 上 count=0）。

## Prevention

1. **看到"大量 0"先分清「缺失」还是「真实 0」，再动手。** 判据不是 Discover 表格
   （它把两者渲染成同一个 0），而是 raw event 的 `measurements` dict 里 key 在不在，
   外加一个业务 tag 做语义交叉验证。这一步 5 分钟，跳过它我做出了 5 倍的错误结论。
2. **clamp≥0 的指标，0 往往是「满分」而不是「没数据」。** 凡是
   `(A - B).coerceAtLeast(0)` 形态的体感/等待类指标，先去读它的锚点注释再判断，
   本例锚点是刻意从 t0 换成 pageShownTs 的，注释里写得很清楚。
3. **同一大盘里不同指标的 0 语义可以相反**，过滤策略必须逐指标定，不能全局统一。
   存储侧永远存真值，语义过滤放在看板层并写明代价。
4. **平台配额靠实测，不靠记忆/文档。** 本例官方文档、API、org/project 配置全查不到，
   一条探针 envelope 就出结果。我曾凭记忆说"上限应该是 10"——碰巧对了，但那是运气。
5. **span-between-adjacent-milestones 天然带选择偏差。** 只要里程碑是条件写入的，
   "相邻"就是逐样本变化的筛选条件；要全量口径就得用 measurement 直接相减。
6. 用户追问"为什么是假的"是关键转折——**被追问细节时不要复述结论，去补验证**。

## Keywords

Sentry, measurement, custom measurement, 上限 10, maxCustomMeasurements, 静默丢弃,
percentile, p50=0, clamp, coerceAtLeast, 秒开, snap, pageShownTs, visualReadyHeuristic,
native_feed_visible_ms, native_feed_page_load, from_milestone, to_milestone, 相邻性偏差,
selection bias, spans dataset, transactions dataset, envelope 探针, spans/fields,
loopit_nf_entry_tag, nativeFeedLoadingDashboard, pageLoadTimingTrace, 分位数被 0 稀释
