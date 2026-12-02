# 「瞬时登出帧」防抖窗口是一次性闩锁 → 登录成功后永久失效，冷启动埋点身份被反复摘掉

## Symptom

Loopit RN 1.3.24 冷启动，已登录用户的埋点身份在 ~600ms 内 **true→false→true→false 来回震荡**。
不是卡片 `2026-07-loopit-islogined-not-profile-ready-empty-uid` 描述的「先空后有」单调形态。

实测 logcat（android 真机 MIUI，debug + Metro，pid 9225，冷启动 23:56:54）：

```
23:57:15.011  [Loopit-Analytics] Set user ID            hasUserId=true    ← 绑上
23:57:15.986  [SSU-AF] track called eventName=af_login  hasCommonUserId=false  ← 空 uid 事件发出
23:57:16.014  [Loopit-Analytics] Set user ID            hasUserId=false   ← 被清
23:57:16.016  [Analysys] User ID cleared
23:57:16.018  [ThinkingData] ThinkingData user logged out
23:57:16.038  [MonitorService] Sentry user cleared
23:57:16.536  [IMSessionController] currentUserId=1999768038886350848    ← profile 明明在
23:57:16.556  [FB] User ID set                          hasUserId=true    ← 又绑上
23:57:16.570  [AnalyticsUserBinding] Analytics user pre-bound hasUserId=true
23:57:16.649  [FB] User ID set                          hasUserId=false   ← 又被清
23:57:16.651  [SSU-AF] setUserId skipped reason=empty_user_id
23:57:16.924  [SSU-AF] AppsFlyer additionalData cleared on logout
```

**危害比「uid 为空」大一档**：空值被下游 SDK 当作**登出语义**执行 ——
ThinkingData `logout()` 断开 distinct_id、Sentry 清用户、AppsFlyer 清 additionalData。
TD 侧表现为「同一个人在一次冷启动里裂成匿名 + 实名两个身份」。

反证：16.536 时 `IMSessionController` 手里 uid 完好 → **profile 从没丢过**，
是认证层的瞬时帧把埋点身份误清了，与 profile 迁移竞态是两回事。

## Context

- 仓库 `/Users/buyi/yongyue/leap_loopit_rn`，分支 `dev`，版本 **1.3.24**（HEAD `3cb3980e3`）
- 日期 2026-07-20，Android 真机（MIUI），**debug + Metro** 构建
- ⚠️ debug 构建时长严重膨胀（`a_launch` 落在冷启动后 +19s）。
  **窗口宽度/时长绝不可跨构建类型对比**；本卡唯一可迁移的结论是「震荡形态」本身。
- 运行时确认 `app_launch_opts: {"enable_account":true,...}` →
  走 Account 镜像 store（`Account.user ?? legacy.user`，兜底较好的那条）。
  **有兜底的路径都震荡，legacy 直读只会更差。**

## Root Cause

`src/core/auth/AuthProvider.tsx:406-427` 的 750ms 防抖窗口，守卫条件写成了「从未观测过」：

```ts
const shouldDelayUnauthenticatedResolution =
  !authStateObservedRef.current &&          // ①
  previousAuthUserIdRef.current === null && // ②
  syncedClerkUserIdRef.current === "";      // ③

if (shouldDelayUnauthenticatedResolution) {
  authStateSettleTimer = setTimeout(..., AUTH_STATE_SETTLE_DELAY_MS);  // 750ms 缓冲
} else {
  finalizeSignedOutState();   // ← 零缓冲，立即清
}
```

三个条件里有两个会被**成功登录本身**永久置反（`AuthProvider.tsx:548-549`）：

```ts
authStateObservedRef.current = true;        // ① 破
previousAuthUserIdRef.current = authUserId; // ② 破
```

且 `finalizeSignedOutState` 内部第 398 行**自己也写** `authStateObservedRef.current = true`
→ **自解除**，第一次清完就再也回不到受保护分支。

被调用的清理体（`AuthProvider.tsx:384,388`）：

```ts
Analytics.setUserId(null);   // → TD logged out / Analysys cleared / AF logout
monitorService.clearUser();  // → Sentry user cleared
```

**闩锁语义错位**：守卫想表达的是「有 uid 可丢的时候给缓冲」，写出来的是「从未观测过时给缓冲」。
两者在**首帧**场景下等价，在**恢复**场景下正好相反 ——
保护窗口只在「本进程从未观测到任何登录态」时有效，而那会儿本来就没 uid 可清；
真正需要它的场景（已绑定后 Clerk 恢复期抖一帧）它一次都不生效。

### 完整因果链

```
15.011  pre-bind 成功 → 观测到登录态 → 闩锁解除（548-549）
16.014  Clerk 抖出一帧 null → 守卫已失效 → else 分支 → 立即 finalize → 四个 SDK 全清
16.556  Clerk 恢复 → 重新绑定
16.649  又抖一帧 null → 又立即 finalize
```

### 契约漂移（本卡真正的教训）

引入者 `1aa03a3dc 盛书强 2026-04-09 Feat/login data opt (#448)`
—— 这是个**登录埋点专项优化** PR，settle 窗口本就是为修「Clerk 瞬时 null 帧污染埋点」而加，
方向完全正确，只是边界取反。缺陷三个月未暴露。

三个月后 `c13b381803 QiRong Hua 2026-07-08`
在 `src/core/analytics/AnalyticsUserBinding.ts:113-117` 写下：

```ts
// 注意：这里**不做** Sentry/全量追踪清理——本 hook 会在 Clerk 冷启动
// 恢复期看到瞬时 signed-out 帧，直接清会误删 hydrate 回来的全量授权。
// 清理统一挂在 AuthProvider.finalizeSignedOutState（自带 750ms settle
// 窗口的「最终登出判定」）里的 monitorService.clearUser()。
```

即：**依据注释描述的行为，把更多清理职责显式委托给了这个窗口**，
前提假设「它自带 750ms 缓冲、可靠」——而该窗口在已绑定后一次都不生效。

于是缺陷后果被放大：从「某些帧没缓冲」→「埋点身份被整个摘掉」。
这是一次跨三个月、两个作者的**契约漂移**：注释描述的是**意图**不是**实际行为**，
而下游按注释做了架构决策。

## Fix

**尚未实施。** 两处必须一起改，只改 `AuthProvider` 治标不治本：

1. 放宽守卫 —— 语义从「从未观测过」改为「有 uid 可丢」：
   ```ts
   const shouldDelayUnauthenticatedResolution =
     syncedClerkUserIdRef.current === "" || previousAuthUserIdRef.current !== null;
   ```
   第 416 行已有 `if (isCancelled || latestAuthUserIdRef.current) return;` 复查兜底，
   **放宽不会吞掉真登出**：真登出时 750ms 后 `latestAuthUserIdRef` 仍是 null，照常收敛。

2. 去掉 `finalizeSignedOutState` 内第 398 行的自解除，否则保护对后续帧仍然失效。

3. 更新 `AnalyticsUserBinding.ts:116-117` 注释为**实际契约**，
   否则下一个人还会照着它再委托一次。

待拍板的取舍：
- 真登出延迟 750ms 生效 → 这 750ms 内事件仍带旧 uid。
  接受？还是拆开（uid 立即清、Sentry/全量追踪延迟清）？

## Verification

- 抓取用 skill `loopit-focus-storm-triage`（起火/灭火），日志 43049 行。
- 归档 `~/yongyue/loopit-verify-runs/20260720-android-uid-race-1324/`（repo 外，不入 git）。
- 定位路径：`AnalyticsUserBinding`（排除）→ `grep setUserId(null)` →
  `AuthProvider.finalizeSignedOutState` → blame 守卫/闩锁三处。

**测试真空**：`src/__tests__/core/auth/` 下 grep `finalizeSignedOut` / `settle` **零命中**，
该 settle 窗口从引入起无任何回归测试。修复必须同 commit 补
「已绑定 → 瞬时 null 帧 → 不清空」用例。

**未证明项**（勿当结论汇报）：
- 「1.3.24 埋点飙升是新 `element_exposure` 事件族 + Picks 模块放大」——
  本轮落地页是 Home feed，未进发现页 Play tab，`element_exposure` **一条未抓到**，
  仅代码推理，**未被日志证实**。
- 本 bug 自 2026-04-09 存在，**不是 1.3.24 回归**（`git log -S'AUTH_STATE_SETTLE_DELAY_MS'` 仅一条）。
  1.3.24 飙升的成因仍未定位。

## Prevention

- **防抖/settle 窗口的守卫条件，要按「保护对象存不存在」写，不是按「是否首次」写。**
  自检：把守卫条件念成一句话——「什么时候给缓冲」——如果答案里出现"第一次"，
  就要问「第二次之后谁保护」。
- **凡是 `ref.current = true` 型一次性闩锁，先问「谁复位」。**
  没有复位路径 = 该保护只生效一次；若闩锁还写在被保护的分支体内部，就是自解除。
- **注释描述的是意图，不是行为。** 跨模块委托职责（「清理统一挂在 X」）前，
  必须实读 X 的代码确认它真做到了，并在 X 处留反向引用；
  只读注释就委托 = 把别人的 TODO 当 SLA。
- **空值写入前先问下游把它当什么。** `setUserId(null)` 在多数 SDK 里不是"置空字段"
  而是 **logout 语义**（TD `logout()` / AF 清 additionalData / Sentry clearUser），
  一次误清就断开整条会话归因。
- **debug + Metro 构建的时长数据不可跨构建类型对比**，只有形态/顺序可迁移。

## Keywords

loopit, 1.3.24, AuthProvider, finalizeSignedOutState, AUTH_STATE_SETTLE_DELAY_MS,
authStateObservedRef, previousAuthUserIdRef, latestAuthUserIdRef, settle 窗口, 防抖,
一次性闩锁, one-shot latch, 自解除, 瞬时 signed-out 帧, Clerk 冷启动恢复,
AnalyticsUserBinding, preBindAnalyticsUserIdFromCache, Analytics.setUserId,
monitorService.clearUser, ThinkingData logout, Analysys, AppsFlyer, Sentry user cleared,
埋点身份, 空 uid, empty uid, 身份震荡, 串号, 契约漂移, 注释非 spec,
enable_account, 冷启动, cold start, logcat, 起火灭火, focus-storm-triage
