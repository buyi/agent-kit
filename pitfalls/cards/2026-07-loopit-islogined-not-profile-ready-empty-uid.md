# `Account.isLogined` 担保不了 profile 就位 → 冷启动前 5 秒整批埋点 user_id 为空

## Symptom

Loopit RN 冷启动后头几秒，发出的埋点事件 `user_id` 为空字符串。用户处于登录态，
但这批数据在服务端像匿名用户，归不到人头上。

实测单次冷启动窗口内 **11 条事件全部空 uid**，不只曝光埋点：

```
a_launch  a_fg  a_tot  a_ping_heart  p_exp
a_open_deeplink  a_open_deeplink_page  a_expose_deeplink_page
a_splash_ad_req  a_splash_ad_fail ×2
```

启动、活跃、时长这些核心指标全部被污染。窗口宽度实测 **5.4 秒**，不依赖弱网。

> ⚠️ **姊妹卡（症状同、根因不同，勿混淆）**：
> [`2026-07-auth-settle-window-one-shot-latch-clears-analytics-identity`](2026-07-auth-settle-window-one-shot-latch-clears-analytics-identity.md)
> —— 那张是**认证瞬时帧误判登出**把已绑定的 uid **清掉**（形态：有→空→有→空 震荡，
> 且触发 TD/AF/Sentry 的 logout 语义）；本卡是 **profile 迁移竞态**导致 uid **从没到过**
> （形态：空→有 单调）。两者都产出空 uid、会叠加，**修一个不解决另一个**。
> 排查时先看形态是「震荡」还是「单调」来分流。

## Context

- 仓库 `/Users/buyi/yongyue/leap_rn_latest`，版本 **1.3.9**（tag `1.3.9` → commit `2e4a45dd0`，在 `dev` 线上）
- 日期 2026-07-20，Android 真机（MIUI），debug 包
- 注意 1.3.9 与 1.3.25 埋点架构不同：1.3.25 有 `GameExposureLifecycle` 单槽协调器，
  1.3.9 没有，走 `components/native-feed/tracking/exposure.ts` + `data/track/projectExposureMatcher.ts`。
  **照 1.3.25 写的排查方案在 1.3.9 上 file:line 全对不上，必须重写。**

## Root Cause

门禁 `app/_layout.tsx:1787`：

```ts
if (isOtherLoading && !Account.isLogined) return null;
```

只要 `Account.isLogined` 为 true 就放行首页，**哪怕启动判定尚未完成**。首页一挂载就发曝光。

而 `isLogined` 和埋点要的 `user_id` 来自 **MMKV 里三条不同的 key，且是两个系统的两套编号**：

| key | 内容 | 谁用 |
|---|---|---|
| `active.userId` | 活跃账号指针，值是 **Clerk 身份 ID** | `isLogined` |
| `account:<id>:auth` | `StoredAuth{authUserId, authToken?, lastAuthToken?}` | `isLogined` |
| `account:<id>:user` | `StoredUser{authUserId, profile}`，profile 里才有 **Loopit 业务 user_id** | 埋点 |

```ts
// src/core/account/core/store/AccountStore.ts:64
get isLogined(): boolean {
  return !!this.cache.getAuth() && this.cache.getAuthUserId() !== null;
}
```

前两条本地 MMKV 同步读，冷启动瞬间可用；第三条本地无缓存时**必须拿 Clerk ID 去业务后端换**
（`/hand_shake` 或 `/user/profile`）。

**「auth 在、profile 不在」是结构上必然存在的中间态**，不是偶发时序问题。
门禁拿认证系统的状态去担保业务系统的数据已就位。

埋点取值处 `src/core/track/TrackContext.ts:147`：

```ts
const user = useUserStore.getState().user;      // 经 userStoreAdapter
const userId = user?.user_id?.toString() || ""; // 拿不到就填空，不等不重试不报错
```

注意 `useUserStore` 是 **flag 切换的替身**（`src/core/account/adapters/userStoreAdapter.ts`）：
`enable_account` 开 → Account 镜像 store（读法 `Account.user ?? legacy.user`）；关 → legacy 直读。
flag 由 Compass AB 后端下发，`AppInfo.canAccessDevTools`（= isDebug）只是 default，
**不能靠猜，必须打日志确认走哪条路**。

### 不需要手动清理也会中的真实路径（代码推导，未实测频率）

`src/core/account/loopit/auth/migrateClerkToAccountOnce.ts:41-46`：

```ts
cache.setAuthUserId(authUserId);      // ✓ 指针
cache.setAuth({ authUserId });         // ✓ auth → isLogined 立刻 true（不检查 authToken 有无值）
const profile = readLegacyProfile();   // 从 MMKV 读 "user-storage"
if (profile) cache.setUser(profile, authUserId);   // ← 条件写入，读不到就不写
```

而 legacy store 写在 **AsyncStorage**，靠 `initStorage.ts` 的
「**Fire-and-forget 全量迁移，不 await，不阻塞 cold start**」搬到 MMKV。
两个迁移之间无同步保证：

- MMKV 迁移先完成 → 正常
- **Clerk 迁移先跑 → `readLegacyProfile()` 返回 null → 只写 auth 不写 user → bug 状态固化**

且有 sentinel `KEY_CLERK_MIGRATED` 不重试，抢输就一直空着直到某次网络 profile 请求填上。

其他路径：首次登录后立刻杀 App（`connectAuthSessionProvider.ts:29` 先 setAuth，profile 等网络）；
登录 handshake 失败分支（`clearUser()` 在 `await signOut()` 之前）；
切账号（`getUser()` 有 `snap?.authUserId === id` 校验，不匹配返回 null）。

## Fix

**尚未实施**，三个方向：

- **A（推荐）** 门禁加 profile 条件 + 超时兜底：
  ```ts
  if (isOtherLoading && !(Account.isLogined && Account.user) && !waitTimedOut) return null;
  ```
  代价结构好：profile 缓存命中时 MMKV 同步读，`Account.user` 立刻有值，正常用户零感知，
  只有本来就会出 bug 的冷启动会多等。
  **必须配超时（2-3s）**，否则 profile 接口挂掉的用户打不开 App，把埋点问题换成可用性事故。
- **B** 埋点层挂起补发：uid 空且 isLogined 时事件入暂存队列，等 `user.update` 补齐再发。
  不碰启动性能，但改动面大（11 类事件、队列时序、超时丢弃、view_id 语义），且属兜底非根治。
- **C** A+B 并行。

⚠️ `_layout.tsx:1785` 注释写明「已登录直接渲染 Stack(Home)」是**当初有意做的启动速度优化**，
方案 A 是在部分回退它，属**取舍而非纯 bug 修复**，需拉原作者 + 数据侧一起定。

## Verification

复现实测（详见 playbook `loopit-identity-race-repro`）：清空两侧 profile 保留 auth → 冷启动。

拿到的实锤（单设备、单次冷启动、同一 view_id）：

```
23:31:57.299  A/root-gate  isOtherLoading=true  blocked=false  hasUser=false
23:31:58.787  C/enqueue    p_exp     uid=""                  viewId=1784561518719
23:31:59.779  A/root-gate  hasUser=true    ← profile 到位，窗口关闭
23:32:01.000  C/enqueue    p_exp_ok  uid=1999768038886350848 viewId=1784561518719
```

同一 view_id 先空后有 → 排除「不同用户 / 统计口径 / 设备差异」所有替代解释。
**没用 Proxyman，第一轮裸跑就出**（原方案以为要卡两道网络断点）。

意外发现：Account 比 legacy 早到 0.9 秒，靠 `Account.user ?? legacy.user` 兜底顶住；
若 AB 关掉 flag 走 legacy 直读，空窗更长。

日志归档 `~/yongyue/loopit-verify-runs/20260720-android-uid-race/`。

**线上真实频率未证明** —— 复现是人为清 profile 造的。要定频率只能查 TD 里
`user_id` 为空的 `a_launch` 占比，看是否集中在某版本发布后头几天（能对上就坐实迁移竞态）。
结论应表述为「机制确凿、影响严重、触发条件偏窄」，不是「人人都中」。

## Prevention

- **登录态判断分层**：`isAuthorized`（有凭证）/ `isLogined`（凭证+指针）/ 「profile 就位」是三件事。
  任何拿登录态当门禁放行条件的地方，先问「它担保的是认证数据还是业务数据」。
- **凡是 `if (x) write(x)` 的条件写入**，都要问「x 拿不到时留下什么状态、会不会被 sentinel 固化」。
- **跨存储引擎的迁移**（AsyncStorage → MMKV）与**读该数据的消费方**之间必须有同步保证，
  否则就是竞态。注释里写「不 await 不阻塞 cold start」的地方尤其要查谁在同步读它。
- 排查前先确认**版本架构差异**：1.3.9 vs 1.3.25 埋点模块完全不同，
  别把新版本写的方案直接套到老版本（见 Symptom/Context）。

## Keywords

loopit, 1.3.9, isLogined, Account, profile, user_id, 空 uid, empty uid, 埋点, 竞态, race,
p_exp, p_exp_ok, view_id, a_launch, TrackContext, buildCommonParams, userStoreAdapter,
enable_account, Compass, AB flag, MMKV, AccountCache, StoredAuth, StoredUser,
migrateClerkToAccountOnce, readLegacyProfile, initStorage, fire-and-forget 迁移,
_layout 门禁, root gate, isOtherLoading, 冷启动, cold start, Clerk
