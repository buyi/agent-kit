# 不变量只写在注释里 → 同一结构连发四个自造 bug（自研登录技术遥测 2026-08-24）

## Symptom

一批新写的代码（`src/_app/auth/flow-telemetry/`，约 1900 行 + 100 条自测）
本地 **100 条单测全绿**、`tsc` 无新增错误、`eslint` 0 error、架构 lint 通过，
外部 code review 一轮抓出 **4 个真实缺陷**（2×P1，2×P2）：

1. `jit_started` 在 TD 初始化前发送，被 Android TD SDK 静默丢弃 → 换签成功率分母缺失、率可 >100%
2. 原生错误自由文本经白名单字段 `cause` 进入**全量用户**的 Sentry Logs → 隐私敞口且不可撤回
3. 新增的 `route_not_started` 终止值在生产路径上**永远产不出来**（死值）
4. 换签成功出口漏清 `authedFlow` 引用 → 后续事件挂到已结算 flow 上

自测一个都没抓到。

## Context

- 仓库 `/Users/buyi/yongyue/leap_loopit_rn`，分支 `feature/loopit-new-login-refactor2`
- 任务：给自研登录栈加技术遥测（TD 算率 + Sentry Logs 留全过程）
- 全部四个缺陷都是**新写代码自己的问题**，不是老代码的坑

## Root Cause

四条不是四种毛病，是**同一个结构**的四次发作：

### A. 不变量活在散文里，不活在类型/结构里（缺陷 2、4）

- 缺陷 2：文件头明写「**值必须过形状检查**」，但白名单实现成扁平的
  `ReadonlySet<string>` —— 数据结构里**没有"这个 key 的值域是什么"这个概念**。
  于是把 `cause`（= `${kind}:${detail}`，detail 是原生 `error.message` 前 300 字符）
  塞进白名单时，没有任何东西提醒"你刚放进来一个值域无界的字段"。
- 缺陷 4：「结算要清 anchor」这条不变量**靠手抄了四遍**，抄漏第四遍。

### B. 测了自己的函数，没测生产可达性（缺陷 3）

单测断言的是「传 `not_executed` 进来会得到 `route_not_started`」——
**测的是我写的函数**。生产路径上真正调 `reportRouteOutcome` 的地方**必然先调过**
`reportRouteStarted`，所以两类会塌成一类；而真正静默的那类
（落地钩子根本没被调用）连一条记录都不产生。
**新增的可观测值从没被问过"生产上谁会产生它"。**

### C. 把代码注释当行为事实（连带缺陷）

`events.ts` 里 `A_MACHINE_STARTED` 的注释写着
「新建申请单走 spawn，`I1_INTENT_LOGIN` 只在复用已开单时才发」。
照此接线，把 `login_started` 锚在 `A_MACHINE_STARTED` 上。
**真机跑一次就证伪**：④ SignInAttempt 全仓不发这个事件
（只有 ⑥JitExchange `jitExchange.ts:530` 和 ②TokenRefresh `tokenRefresh.ts:358` 发），
它在构造期发的是 `I1_INTENT_LOGIN` 自环 transition（`signInAttempt.ts:698`）。
注释与代码不符已久，而我只取了注释这一个证据。

### D. 已有规则没被执行（元根因）

pitfalls / memory 里**早就有**对应条目，四条全没执行：
- 「状态/不变量编码五硬规则」——含"不变量先定覆盖窗口再选实现层"（对应 A）
- 「审查 finding 三问闸门：可达性/可证伪/谁会看见」——只当成审**别人**的闸门，
  从没拿它审**自己新增的每一个可观测值**（对应 B）
- 「闭合性断言两个方向同等取证」（对应 C）

**所以再加一条规则无效。有效的只有把"靠记得"换成"违反了就跑不通"。**

## Fix

按不可撤回程度排序修复（顺序本身也是结论：先修不可撤回的，再修只有一次机会的）：

1. **凭证文本（不可撤回）** `sanitizeAuthFlowDetail.ts`
   - `cause`/`reason` 只接受短码形状 `^[A-Za-z0-9_]{1,40}(\s*:\s*[A-Za-z0-9_]{1,40})?$`，
     不匹配**整条丢弃**，不做压缩兜底
   - 全部字符串值增加凭证形状拒绝：bearer 前缀、三段点分 base64url、
     `token=`/`secret`/`api_key` 赋值、40+ 连续高熵串
   - 关键认知：**压缩/截断 ≠ 安全**。JWT 的前 80 字符仍然是 JWT；
     且 JWT 完全命中普通"安全字符集"，只靠字符集拦不住
2. **TD 启动窗口（只有一次机会的流量）** 新建 `createStartupBufferedMetricPort.ts`
   - 未就绪压队列、就绪后**按原序**补发；32 条上限 + 10s 超时；丢弃走 warn 日志不静默
   - **不去改全 App 启动顺序**：那条链上挂着 Account/AppsFlyer/Firebase，风险远大于缺陷本身
3. **死值可达性** 控制器加落地超时（握手成功时武装 15s，与落地内部 20s pending 重试拉开），
   到点按"有没有发起过跳转"落 `route_not_started` / `route_failed`；
   装配层已知提前返回显式上报，reason 与超时区分
4. **引用泄漏** 抽出 `releaseFlow()`，四个结算出口共用

## Verification

```bash
cd /Users/buyi/yongyue/leap_loopit_rn
npx jest --silent                       # 12 failed suites / 80 failed tests = 基线逐条一致
npx tsc --noEmit -p tsconfig.json | wc -l   # 207 = 基线
npm run lint:architecture               # passed
npx eslint src/_app/auth src/core       # 0 errors
git diff --check                        # clean
```

**注意**：`npx jest` 必须在**仓库根**执行。一次在 `openspec/changes/<change>/`
子目录里跑，得到 160 failed suites / 481 failed tests 的假象（工作目录不对，
rootDir 解析错），差点当成真回归。

真机验证（Android，`adb reverse tcp:8081 tcp:8081`）拿到完整链路：
`I1_INTENT_LOGIN → login_started → handshake_succeeded → route_started → route_succeeded`
同一个 `auth_flow_id` 贯穿 13 条记录，`flow_seq` 严格单调。

## Prevention

**下次 agent 必须按这三条机械执行，不要靠"记得"：**

### 1. 白名单/枚举类结构：加成员必须显式声明值策略

```ts
// ✗ 扁平名单：加一个成员 = 塞一个字符串，值域没人问
const ALLOWED_KEYS: ReadonlySet<string>

// ✓ 名单 + 策略：加成员必须选一个策略，没有"默认放行"
const KEY_POLICY: Record<string, "shortCode" | "boundedToken" | "number" | "boolean">
```

判据：**"加了个字段但没想过它的值域" 应该编译不过**，而不是靠 reviewer 发现。

### 2. 每个新增的可观测值，必须指得出生产触发路径

新增任何 `terminalStage` / `reasonKind` / 状态枚举值时，**先回答"生产上谁在什么条件下产生它"再写实现**。
答不出 = 死值，要么删要么补触发路径。
可固化成一条测试：遍历枚举，每个值都要在**接线层 fixture**（不是单测手工构造）里出现过。

这就是「三问闸门」的**自用版**——原来只用来审别人，必须同时用来审自己新增的每一个值。

### 3. 行为性断言只认发出点，不认注释

要说「X 事件由 Y 发出」，必须 grep 到 `emitEvent({ name: "X" })` 那一行。
注释、设计文档、旧 PR 描述一律是**二手来源**。
**发现注释与代码不符当场修**（本次已修 `events.ts` 那段），否则下一个人接着被误导。

### 4. 重复的清理逻辑一律收口成单一函数

出现"第 N 个出口也要做同样的清理"时，立刻抽函数；
更强的做法是把被清理字段的写权限收进闭包，让第 N+1 个出口**绕不过去**。

### 5. 承认自测的盲区，外部审查不是可选项

**自信程度与正确率在这里不相关，甚至负相关**——本次论证得最用力的那条
（`route_started`）错得最彻底。自己写的测试是自己理解的投影，覆盖不到自己的盲区。
新增成体系的代码（尤其带状态机/不变量的）**必须过外部审查**，不能以"单测全绿"结案。

## 已落地的机械化范本（照抄这三处）

三条 Prevention 都已在仓库里实现，改的时候有现成参照：

| 机制 | 文件 | 效果 |
| --- | --- | --- |
| 名单 → 值策略映射 | `src/_app/auth/flow-telemetry/sanitizeAuthFlowDetail.ts` 的 `DETAIL_POLICY` | 加 key 必须选 `shortCode`/`number`/`boolean`/`token` 之一，**没有默认放行**；`policy === undefined` 即出不去 |
| 枚举可达性闸门 | `__tests__/authFlowTelemetry.test.ts` 的 `TERMINAL_STAGE_SCENARIOS` + `NOT_PRODUCED_BY_CONTROLLER` | 遍历 `AUTH_FLOW_TERMINAL_STAGES`（类型从数组派生），每个取值要么有**按真实事件序驱动**的场景，要么显式声明不可产生；加了新值不分类 → 测试失败 |
| 结算状态收口 | `authFlowTelemetry.ts` 的 `registry` 闭包 | `flows`/`anchored`/`settled` 全在闭包里，外部拿不到 Map、写不了 `settled`；结算只有 `release()` 一条路，第 N+1 个出口**绕不过去**（`settled` 用 `WeakSet` 而不是 flow 上的布尔位） |

实测结果：12 个终止阶段**全部可达**，无豁免项——也就是说闭集里没有死值了。

## Keywords

不变量 类型编码 白名单 值域无界 死值 可达性 生产路径 code review 盲区
自测全绿 遥测 telemetry sanitize 凭证泄漏 JWT 形状 启动顺序 SDK 未就绪
静默丢弃 ThinkingData Sentry Logs authedFlow 引用泄漏 releaseFlow
loopit 自研登录 flow-telemetry jest 工作目录 rootDir
