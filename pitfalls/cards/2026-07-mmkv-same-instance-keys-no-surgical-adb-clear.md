# 想「只清 profile 保留登录态」？先看存储引擎：MMKV 同实例不同 key，adb 层只能整删

## Symptom

要复现「已登录但没有用户资料」的状态，第一反应是用 adb 清数据：

```bash
adb shell pm clear com.seedleap.loopitapp
```

结果登录凭证也一起没了，`Account.isLogined` 变 false，被测的门禁正常拦截，**反而复现不了**。

## Context

- 2026-07-20，Loopit RN 1.3.9，Android 真机，debug 包
- 目标：造出 `isLogined=true` 但 `Account.user=null` 的状态
- 相关 bug 见 `cards/2026-07-loopit-islogined-not-profile-ready-empty-uid.md`

## Root Cause

auth 和 profile 是**同一个 MMKV 实例里的不同 key**，不是不同文件：

```ts
// src/core/account/core/store/cache/AccountCache.ts:36
private readonly storage = StorageEngine.named("account");

const KEY_ACTIVE_USER = "active.userId";        // 活跃账号指针
const authKey = (id) => `account:${id}:auth`;   // 凭证  ← 要保留
const userKey = (id) => `account:${id}:user`;   // profile ← 只想清这个
const handshakeKey = (id) => `account:${id}:handshake`;
```

设备上 `files/mmkv/account/` 就是这一个实例。**MMKV 是二进制格式，shell 层没有
「删掉其中一个 key」的手段** —— 要么整个目录删掉（auth 跟着没），要么不动，没有中间档。

三条 adb 路线全堵：

| 方式 | 结果 |
|---|---|
| `pm clear` | auth 一起没 → 复现不了 |
| 删 `files/mmkv/account/` | 同上 |
| `run-as` + sqlite3 改 AsyncStorage | 设备上**没装 sqlite3**（实测 `Permission denied`），且只覆盖 legacy 那一半 |

对比：AsyncStorage 是 SQLite（`databases/RKStorage`），理论上可以 pull → 本地改 → push 回去
做 key 级手术；**MMKV 不行**。存储引擎决定了排查手段的粒度。

## Fix

只能走**进程内 JS API**（key 级删除只有它给得了）：

```ts
await useUserStoreLegacy.persist.clearStorage();  // 断持久化来源
useUserStoreLegacy.getState().setUser(null);      // 清内存
Account.store.setActiveUser(null);                // → cache.clearUser(activeId)，只删 :user
```

`AccountStore.setActiveUser(null)` → `AccountCache.clearUser(activeId)` →
`storage.remove(userKey(id))`，**精确只删 profile，不动 auth 和指针**。

两个源都要清：埋点经 adapter 读，`enable_account` 开时读法是 `Account.user ?? legacy.user`，
只清一个另一个会兜底顶上。

**不能用 `clearUser()`**（adapter 的）—— 它会顺带 `ViewIdService.clearViewId()`，
而 view_id 是配对 p_exp / p_exp_ok 的关键字段，清掉就拿不到证据。

落地成 devtools 按钮见 playbook `loopit-identity-race-repro`。

## Verification

```bash
adb shell run-as com.seedleap.loopitapp ls -la files/mmkv/    # 确认包 debuggable + 看实例目录
adb shell run-as com.seedleap.loopitapp ls -la databases/     # RKStorage = AsyncStorage
adb shell which sqlite3                                        # 多数设备没有
```

清理后自检日志应为：`accountIsLogined: true, accountUserId: '', legacyUserId: ''`。

注意同包名可能有多个变体：实测 `com.seedleap.loopitapp` 可 `run-as`（debuggable），
`com.seedleap.loopitapp.test` 不可（release 包）。

## Prevention

- **动手清数据前先问「这两样东西是不是同一个存储实例」**。同实例 → adb 无能为力，
  直接找进程内 API；不同实例/SQLite → 才考虑 adb 手术。
- 看到需求是「保留 A 清掉 B」，先去 cache 层找有没有现成的细粒度 API
  （本例 `clearUser(authUserId)` 早就存在），别急着上 `pm clear`。
- 清理函数的**副作用**要读一遍再用：`clearUser()` 附带清 viewId，
  在需要 viewId 做证据链的场景里是致命的。

## Keywords

mmkv, adb, pm clear, run-as, sqlite3, AsyncStorage, RKStorage, StorageEngine,
AccountCache, setActiveUser, clearUser, 只清 profile, 保留登录态, 存储引擎,
key 级删除, debuggable, loopit, 复现状态构造
