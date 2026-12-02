# 补偿动作必须单调收敛：evict→refill 反馈边把容量不足放大成活锁

## Symptom

- Android Home NativeFeed 持续黑屏/loading，DebugPanel `pool total=3 occupied=3 idle=0`，`acquires/evictions` 每秒 +27，进程不崩（livelock 非 deadlock）。
- 复现：Remix 开着触发 RN root 重建（dev 下改已加载的 `FeatureService.ts` 触发 Fast Refresh）。

## Context

- Loopit RN，`modules/native-feed` Android WebViewPool（3 颗池）+ SlotManager 三槽窗口 + FeedPagingPresenter。
- 2026-07-10 事故，07-13 修复（commit `5b7c00e29`）。事故文档：`leap_loopit_rn/docs/incidents/2026-07-10-android-native-feed-webview-slot-eviction-reconcile-livelock.md`。

## Root Cause

三个条件同时成立才成灾（缺一即止）：
1. **容量赤字**：Overlay snapshot 用裸 WebView ID 把「已无存活 owner」的旧 active 复活，owner-only cleanup 因裸 ID 分不清「别人的 vs 没主的」而跳过 → 孤儿 active 钉死 1 颗（3→2）。
2. **自动补偿反馈边**：`onSlotEvicted → handler.post → reconcile` 无条件补齐三槽。
3. **补偿非单调**：PRELOAD 也能破坏性 reclaim → 补一个洞挖一个洞。
关键史实：该反馈边 3 月被正确删除过（`5c738e55e4`），4 月又被加回（`57f31eb29f`）——**没有制度化的修复会被 revert 回来**。

## Fix

两道独立防线（任一成立即无活锁）：
- 断反馈边：邻居丢了不补、current budget=1 一次性恢复；破坏性 reclaim 收归 CURRENT 特权，PRELOAD 无 idle 合法降级返回 null。
- 杀燃料：active 三别名（active/pending/snapshot）统一 `ActiveReservation(webViewId, ownerScopeId)` 租约，恢复兑现前验活 fail-closed；owner 注销 compare-clear；reclaim 豁免只认 LIVE。

## Verification

- 活性回归哨兵：`capacity deficit with orphan active converges without eviction storm`（孤儿+赤字场景断言驱逐恰好 1 次）。
- 真机同一事故机：evictions 1093→2；`ORPHAN_ACTIVE_SNAPSHOT_DROPPED`/`compareClearOwnedBy` 日志证明防线命中。

## Prevention

- 铁律已入 `AGENTS.md`：补偿不得制造同类新缺口 + 必须有显式终止条件；降级是合法稳态。
- 附带教训（Codex 五轮对抗审查）：**布尔幂等是全生态契约**——overlayPause 改深度计数会被「独占音频 JS+native 双重 block / handoff / reinforce」卡死门禁，防嵌套要靠带 owner 的 token，不是计数。

## Keywords

livelock, evict refill feedback loop, WebViewPool, orphan active, reservation, 补偿单调收敛, PRELOAD reclaim, overlay snapshot
