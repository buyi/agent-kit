# 迁移只搬「用」不搬「删」：死壳数月后会被当活路径设计方案

## Symptom

RN 池编排层（`PoolManager.ts` sessionToken / `usePoolMedia` / bridge `setActive`）在首页原生化 4 个月后仍完整躺在仓库里；后来者（我）把它当活路径，差点为它设计一整套 owner 注册方案；事故文档甚至写了错误归因（「755670b915 删除了 PoolManager」——实际从未删除，只是失去消费者退役）。

## Context

- Loopit RN：2026-03-03 `52893d348` 首页迁 native-feed，旧 RN 池编排失去全部消费者；2026-07 活锁修复时死壳被再次「发现」。

## Root Cause

- 迁移的 DoD 只包含「新路径工作」，不包含「旧路径下线」。死壳不报错、不阻塞，无人有动机删。
- 死壳的危害滞后出现：误导归因、误导设计、掩护漂移（jest 全局 mock 的缺口靠 inline mock 掩盖数月）。

## Fix

- 迁移收尾必须有「删除清单」：旧入口、旧 hook、re-export、双端 bridge 方法、全局 mock 条目。
- 已存在的死壳：入口切断（非 null 拒绝+告警日志）先行，整体删除单独 PR。

## Verification

- bridge↔全局 mock 契约测试（`nativeFeedBridgeMockContract.test.ts`）首跑抓出 3 个历史 mock 缺口——死壳掩护漂移的实证。

## Prevention

- 迁移 PR 模板问一句：「旧路径何时删？谁负责？」写不出答案就在 incident/挂账里立项。

## Keywords

migration cleanup, dead code shell, PoolManager sessionToken, 迁移删除清单, mock 漂移
