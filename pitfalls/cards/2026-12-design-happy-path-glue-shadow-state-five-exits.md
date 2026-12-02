# 设计阶段只画“理想内核 + Happy Path” → 纯状态机 100% 全绿仍爆出 20 个胶水层影子状态与五出口真问题

## Symptom

- `leap_loopit_rn` PR `#1249`（`refactor/webview-rebuild-v4`，Android `native-feed` 控制面重写，334 文件）在 **1,577+ 单测全绿、纯 Kotlin 状态机 100.0% 行/分支覆盖（2,889/2,889 行、1,354/1,354 分支）、10/10 mutation kill、TLA+ 5 条总不变量穷举通过、15/15 合同门禁全过** 的情况下：
  1. 2026-11-28 真机切 `unified` 登录后二级页直接黑屏且缺原生操作区（4 个 `app/` 胶水层接缝 bug + 3 个验收“假绿”盲区，见 [2026-11-28-android-dual-engine-black-screen-and-false-green-verification.md](./2026-11-28-android-dual-engine-black-screen-and-false-green-verification.md)）。
  2. 2026-11-30 多轮自动审查（无霸哥 + henry's bot）又打回 12 个真问题（5 P1 + 7 P2）；按同一归因模型反向扫胶水层，再主动检出 8 个同类真问题（6 P1 + 1 P2 + 1 P3），合计 **20 个真问题**全部漏过纯内核单测。

## Context

- 日期：2026-11-28 ～ 2026-12-01（合入 `dev` 提交 `192175e6ad`）
- 仓库与复盘真源：
  - `/Users/buyi/yongyue/leap_loopit_rn/docs/incidents/2026-11-28-android-unified-control-plane-black-screen-and-false-green.md`
  - `/Users/buyi/yongyue/leap_loopit_rn/docs/incidents/2026-11-30-native-feed-v4-shadow-state-and-five-exit-blindspots.md`
  - `/Users/buyi/yongyue/leap_loopit_rn/docs/skills/code_review_guide.md`（`状态单一事实源、五出口清单与大重构边界`）
- 典型失效模块：`FeedHostComposition.kt`、`GameHostComposition.kt`、`UnifiedWebViewRuntime.kt`、`FullscreenSession.kt`、`WebViewPoolModel.kt`、`PlaybackControlGateway.kt`、`DataReportRuntime.ts`。

## Root Cause

4 类**在设计阶段就没被评审和锁死**的结构盲区，覆盖了全部 20+4 个问题：

1. **只设计纯状态机，忽略胶水层接缝与乱序**：设计文档跳过 `ExpoView` 壳与 `Composition` 胶水，导致 `screenVisible=true` 先于 `commandId` 到达产生幽灵宿主、`onAttachedToWindow` 忘清 `detached`、`loadFinish` 同步回放抢跑在 `attachWebView` 之前。
2. **跨层影子状态 + 拆步清理**：Model、胶水闭包与 Physical Runtime 各自保留 `keepAlive`、`quadRef`、`isDestroyed` 等第二份副本；清理时“先删 map/注销监听，再调物理销毁/发副作用”，直接吞掉 `ReleaseSlot` / `DetachWebView` 与物理 `destroy()`。
3. **只画正向闭环，漏枚举资源/异步「五出口」**：未系统定义被新请求覆盖、同/异 caller 取消、超时到期、crash 或宿主 detach/destroy 时的状态收口、物理清理与回调结算（导致加载中释放槽架空 `GUARDED`、多批 `preload` 不释放旧槽、`onModuleDestroy` 吞挂起 Promise、`INLINE` 崩溃后永久打不开、慢恢复覆盖关闭偏好）。
4. **验收口径“假绿” + 单 PR 超出审查半径**：拿纯 Model 100% 覆盖 + 未登录态冷启日志代替真实壳联调与真机截屏；334 文件大 PR 超过 GitHub 300 文件 diff 上限，弱化单次审查精度。

## Fix

1. 代码层：全部修复 20 个跨层影子状态与五出口问题（见仓内 `2026-11-30` 复盘与提交 `192175e6ad`），并把胶水层负向中断路径纳入回归单测。
2. 门禁层：新增 `modules/native-feed/android/scripts/check-app-wiring-completeness.js` 接入 `npm run lint:native-feed-contracts`，机械审计 259 个蓝区公开方法生产可达性、禁止 `-> Unit` 吞副作用、锁定回调/物理桥接线与先删监听反模式（Gate 4 ratchet 清零）。
3. 流程层：将设计阶段前置防线固化为独立 Playbook（[design-four-tables-anti-false-green.md](../playbooks/design-four-tables-anti-false-green.md)）与跨工具共享 Skill（`design-hardening-gate`）。

## Verification

- `npm run lint:native-feed-contracts`（FSD Clean 139/164、App-Wiring 259 方法 0 死动作 / 0 吞副作用 / 7+8 全接线、Gate 4 ratchet=0）。
- `:native-feed:testDebugUnitTest :native-feed:testReleaseUnitTest` + 真机 Redmi Note 10 Pro `stagingE2eRelease` 已登录态实测截屏与 `dumpsys` 核对 `RENDER_ON`。

## Prevention

以后**每个涉及跨层接线、状态机、资源池/租约、异步时序、Native/RN 桥接或重构的技术需求**，在写代码前强制执行 [design-four-tables-anti-false-green.md](../playbooks/design-four-tables-anti-false-green.md) / Skill `design-hardening-gate`，在设计文档填满 **4 张必交表** 再动工：

1. **跨层接缝与乱序表**（Prop/回调反序、临时 ID 原子切换、成对生命周期对称性）
2. **单一事实源与原子清理表**（每份状态唯一 owner、先发副作用+物理销毁再删表/摘监听）
3. **资源与异步五出口矩阵**（正常 / 覆盖 / 取消 / 超时 / crash&destroy + 代际号与 `settleOnce`）
4. **反假绿 DoD 与静态门禁表**（非 Mock 真实壳联调 + 静态接线防漏 + 真机三件套 + 单 PR ≤ 150 文件分波次合入）

## Keywords

design-gate, false-green, shadow-state, five-exits, glue-layer, native-feed, v4, state-machine, composition-root, single-source-of-truth, check-app-wiring-completeness, pr-size
