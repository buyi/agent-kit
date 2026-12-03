# ThinkData 指标归因先核原始时间线：`p_slide` 触发 `analyticsEventQueue` 满批 `await flush()` 阻塞 `p_exp` 3~4s 造假慢尾与 A/B 误判

- Date: `2026-12-03`
- Scope: `leap_loopit_rn`（`src/shared/analytics/loopit-delivery/analyticsEventQueue.ts`、`src/components/native-feed/hooks/useNativeFeedTracking.ts`、ThinkData `v_event_3` 真机 A/B）

## Symptom

- 2026-12-03 在 Redmi `M2104K10AC`（Android 13）上对 `origin/dev`（`22c9edae4b`）与 PR #1263（`8f68a6f678`）独立 `stagingRelease` 包做同手势 ThinkData `v_event_3` 实测 A/B：
  - 汇总表表面看 `dev` 基线 `reuse`（回滑复用）`OK/EXP` 跌到 `6/12 (50.0%)`、耗时 P50 `3.272s`（`3.003s ~ 3.895s`），而 PR #1263 为 `12/12 (100.0%)`、`0.001s`。
  - 仅凭汇总表草率归因成“v2 `perfBridge` 3 秒超时兜底”，被用户追问后反查源码发现**代码里根本没有 3 秒快照超时**。
  - 拉出逐事件原始时间戳后，发现 **PR #1263 自己也在 Phase 3 出现了完全同型的 `3.062s ~ 3.595s` 慢 `p_exp_ok`**，且每一次 `3s+` `p_exp_ok` 前面都 1:1 紧跟着一次 `p_slide → p_tot` 之间的 **`2.7s ~ 4.3s` 停顿**。

## Context

- 日期：2026-12-03
- 实测环境：Redmi `M2104K10AC`（Android 13，WiFi）、独立 `stagingRelease`（`APP_ENV=test`、`arm64-v8a`、`control_plane = unified / v2`）、ThinkData `v_event_3`。
- 涉及文件：
  - `src/components/native-feed/hooks/useNativeFeedTracking.ts`（`finishConsumerSessionWithTerminalEvents`）
  - `src/features/feed/tracking/events/feedConsumptionEvents.ts`（`p_slide` 走 `trackFeedConsumptionEvent`）
  - `src/shared/analytics/analyticsClient.ts`（`await analyticsDeliveryClient.enqueue(queueEntry)`）
  - `src/shared/analytics/loopit-delivery/analyticsEventQueue.ts`（`enqueue()` 满 `batchSize` / `maxQueueSize` 时 `await this.flush()`）

## Root Cause

1. **代码根因（埋点队列 HTTP 阻塞污染翻页交接链，`dev` 与 PR 共有）**：
   - 滑走旧页 A → 新页 B 时，`finishConsumerSessionWithTerminalEvents` 先 `await reportProjectSlide(...)`（`p_slide`），等它 resolve 后才发 `p_tot`/`p_brb`，而 `GameExposureLifecycle` 必须等关闭边界完成才发旧页 `p_leave` 与新页 `p_exp`。
   - `p_slide` 走的是异步 `analyticsClient.track()`（非 `trackAnalyticsEventWithSyncThinkingData`）：发完 ThinkingData 后会 `await analyticsDeliveryClient.enqueue(queueEntry)`。
   - `analyticsEventQueue.ts:95-103` 在 `this.queue.size >= batchSize`（或 `maxQueueSize`）时直接执行 **`await this.flush()`**，原地等待 Trace HTTP 批量上报请求返回（测试网单次耗时 `2.7s ~ 4.3s`）。
   - 结果：新页 B 的 `p_exp` 被堵住 3 秒才真正发出，但 `td_track_t` 回填的是 3 秒前滑动时刻；等 `flush()` 返回后 `p_exp` 放行，`p_exp_ok` 紧跟在 50~150ms 后上报，导致 `#duration = t_now - td_track_t` 凭空膨胀 **`+2.7s ~ +4.3s`**；若这 3 秒内再次滑走，中间页被压缩成 `23~42ms` 短命曝光，直接丢失 `p_exp_ok`。
2. **分析根因（仅看汇总表倒推机制，未先核原始时间线）**：
   - `dev` 轮恰巧在 Phase 2 撞上 17 次 `flush` 阻塞，PR #1263 轮撞上 7 次（落在 Phase 3），单轮 A→B 网络抖动不均匀被误读成“PR 把 3 秒耗时优化到 1ms”。

## Fix

- **归因纠偏（本轮已完成）**：在 ThinkData 查询脚本中按 `#event_time - td_track_t > 0.5s` 标记并剥离受 `analyticsEventQueue` `flush` 阻塞污染的样本，得到真实干净样本口径（`dev` 基线 `15/18 = 83.3%` vs PR #1263 `28/28 = 100.0%`，正常样本耗时本身无性能差异）。
- **代码待修（另开独立 PR，不混入 `native-feed` PR）**：
  - 将 `analyticsEventQueue.enqueue()` 中满批触发的 `flush()` 改为非阻塞后台触发（`void this.flush()`），或将终态关闭链中的 `p_slide` 切到 `trackFeedConsumptionEventWithSyncThinkingData` 出口，禁止 Trace HTTP 阻塞 `p_tot → p_leave → p_exp` 交接链。

## Verification

- 查询 ThinkData `v_event_3` 原始事件对比 `td_track_t` 与 `#event_time`：
  - 验证 `p_slide`（`19:03:36.442`）→ `p_tot`（`19:03:39.397`，gap `2.955s`）→ `p_exp`（`19:03:39.403`，`td_track_t = 19:03:36.294`）→ `p_exp_ok`（`19:03:39.458`，`dur = 3.161s`）在 `dev` 与 PR #1263 上呈完全一致的 1:1 对应关系。
  - 剔除滞后 `>0.5s` 污染样本后复算干净样本率：`dev` `15/18 (83.3%)` vs PR #1263 `28/28 (100.0%)`。

## Prevention

1. **指标归因铁律**：凡是看到扎堆的 `3s+` 慢尾或异常漏报，**禁止只看汇总表倒推代码机制**；必须先拉逐事件时间线，检查三个差值：
   - 同一事件的 `#event_time - td_track_t`（识别客户端排队/阻塞）；
   - 相邻前置事件间隔（如 `p_slide → p_tot → p_leave → p_exp`）；
   - 代码里是否真的存在对应超时常量（先 `rg` 核实，绝不凭印象编造“3 秒超时”）。
2. **端侧真机 A/B 纪律**：小样本单机测试务必记录并过滤埋点队列阻塞样本，优先采用 **ABAB 交替多轮** 对冲网络抖动；明确区分“真实加载性能提升”与“埋点/状态机口径纠偏”。

## Keywords

thinkdata, v_event_3, p_exp_ok, p_slide, analytics-queue, analyticsEventQueue, flush-blocking, td_track_t, event_time, ab-testing, attribution-trap, loopit, 2026-12-03
