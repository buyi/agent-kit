# import 清单 ≠ 调用证据：验证要落到符号和方法级

## Symptom

判断「RN bridge setActive 有活调用方（Discover timeline feed）」，据此设计了一套过渡期 owner 注册方案——实际上那条路径是死代码。

## Context

- Loopit RN 活锁修复期间排查 `WebViewPoolModule.setActive` 的 JS 调用方（2026-07-13）。
- `grep -l` 显示 `useTimelineFeedScreen.ts` 等文件 import 了 `components/pool`。

## Root Cause

- 把「文件 import 了 X 包」直接当成「在用 X 的危险能力」。实际点开看：discover hooks 只 import 了 `useFileChooserSafeAppState`（无害工具）；真正调 `setActive` 的 `usePoolMedia` 只剩一行死 re-export，全仓无消费者。

## Fix

三步验证链，一步不可省：
1. `grep -l` 找文件 → 2. 看 **import 的具体符号** → 3. 对每个符号 grep **调用点**（必要时再查调用点所在组件是否被挂载）。

## Verification

`usePoolMedia` 消费者：全历史 `-S` 检索证明 3 月首页原生化（`52893d348`）后归零。

## Prevention

- 结论里写「X import 了 Y」时必须能回答「import 的是哪个符号、谁调用、谁挂载」。
- 对「危险能力是否可达」的判断，宁可多花两条 grep 到方法级。

## Keywords

import evidence, dead code, grep -l 误判, usePoolMedia, 调用链验证
