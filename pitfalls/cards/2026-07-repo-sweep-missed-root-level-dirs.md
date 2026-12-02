# 全仓审计只搜 src/ app/ 漏掉根级 components/ → 三次误判「孤儿路由」，差点剥掉活功能

## Symptom

架构审计中判定 `app/feed/tag_feed.tsx` 是孤儿路由（"全仓无人 push 该路由"），
并据此在重构方案里计划剥离其种子消费分支。三轮独立查证（字面路径 grep、
常量 `FEED_TAG_PAGE_NAME` 反查、hashtag 点击处理器追踪）都得出同一错误结论。
直到全量 `tsc` 报出 `components/feed/GameFeedList.tsx(226): Expected 4 arguments,
but got 5`（另一处改动删掉了函数第 5 参）才暴露：GameFeedList 一直在写种子并
push `/feed/tag_feed`。

## Context

- 2026-07-15，`/Users/buyi/yongyue/leap_loopit_rn`（feature/discover-picks-module），
  useFeedTransitionStore per-flow 拆分重构前的写入方/消费方普查。
- 该仓库源代码分散在**多个根级目录**：`src/`、`app/`（expo-router 路由）、
  `components/`（历史遗留根级组件）、`svgs/`、`modules/`、`e2e/`。
- 所有 grep 都写成 `grep -rn "…" app src`——`components/` 从未进过搜索范围。
  两个并行的 Explore 审计 agent 也继承了同样的目录假设，结论一致所以显得
  "三重实锤"。
- 真实入口：`GameFeedList.defaultItemPress`（`enableTagFeedRoute`）——搜索
  结果页 `app/search/results.tsx` 与 Explore feed 型 tab `ExploreFeedPage.tsx`
  都在用，是高频活路径。

## Root Cause

机制上是**搜索范围假设未经验证 + 多次查证共享同一盲区**：
1. 把「src/ + app/ = 全部源码」当成事实而不是待验证假设；这个仓库的根级
   `components/` 是历史遗留但仍在生产链路上。
2. 三轮"独立"验证（字面路径 / 常量 / 调用方追踪）全部复用了同一个错误的
   目录集合——独立的是查证角度，不独立的是搜索范围，于是错误互相"确认"。
3. 曾有一次从仓库根搜索的机会（`grep -rn "8081" .`）恰好证明根级目录有货，
   但没有把「根级还有源码目录」提炼成对后续搜索的约束。

## Fix

- 用 `grep -rln "useFeedTransitionStore|setTransitionData" . --exclude-dir=node_modules
  --exclude-dir=.git`（仓库根 + 排除噪声）重做普查，找到 GameFeedList 写入方，
  同时发现 `.claude/worktrees/` 陈旧副本也会污染结果（需一并排除）。
- tag_feed 从「剥离」改为「接入新架构」：新增第 6 只 `tagFeedTransitionStore`，
  GameFeedList 写它、tag_feed 用 `useFeedTransitionSeed` 消费。
- 落地 commit：`5435f278e`。

## Verification

- `grep -rn "useFeedTransitionStore" . --include="*.ts*" --exclude-dir=node_modules
  --exclude-dir=.git | grep -v ".claude/worktrees"` 归零（唯余注释）。
- 受影响 8 套件 71 测试全绿；全量 suite 与 HEAD 基线（git stash 对比）失败集一致。

## Prevention

1. **全仓普查一律从仓库根搜**：`grep -rn <pattern> . --exclude-dir=node_modules
   --exclude-dir=.git`（或 `git grep`，天然只搜跟踪文件），再按需排除
   `.claude/worktrees` 等陈旧副本。禁止用 `app src` 这类目录白名单做
   "全仓"结论。
2. 开始审计前先跑一次 `ls -d */`（或 `git ls-files | cut -d/ -f1 | sort -u`）
   确认源码目录全集，写进审计笔记。
3. 「孤儿/死代码」判定必须至少有一条**从仓库根**出发的反向证据链；多轮查证
   要检查它们是否共享同一搜索范围——共享盲区的 N 次确认不等于 N 重证据。
4. 全量 `tsc --noEmit` 是廉价的普查兜底：类型断裂会把漏网调用方炸出来
   （本次正是靠它翻案）。

## Keywords

grep 范围, 全仓搜索, repo root, components 根级目录, 孤儿路由误判, 死代码判定,
tag_feed, GameFeedList, enableTagFeedRoute, useFeedTransitionStore, 审计盲区,
git grep, .claude/worktrees 污染, leap_loopit_rn, 三重确认偏差
