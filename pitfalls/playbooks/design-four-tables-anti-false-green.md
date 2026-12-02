# 技术需求设计阶段四表闸门与反假绿 SOP

## When To Use

启动以下任意技术需求的方案设计、OpenSpec `proposal/design`、RFC 或大重构评审时，**写第一行实现代码前必须先跑完本 SOP**：

- 涉及跨层状态机（Model / Composition 胶水 / Physical Runtime）
- 涉及池化资源、租约、WebView、连接、缓存、Timer、预加载或异步恢复协程
- 涉及 Native ↔ RN 桥接、页面生命周期、前后台/权限/广告打断或双引擎灰度
- 预计改动跨多个模块或需要分阶段合入的重构

纯文案、纯静态样式或单文件无状态小修可跳过。

## Procedure

在设计文档（或方案回复）中强制产齐以下 **4 张表**；**任何一格留空或写“待实现时处理”，不得进入编码。**

### 表 1：跨层接缝与乱序表（防胶水层断链）

把最外层壳（RN/ExpoView/Router）、胶水层（Composition/Adapter）和内核/物理层画进同一边界，逐条回答反序与对称性：

| 接缝点 | 真实到达乱序 / 抢跑场景 | 设计约束（禁止临场兜底） |
| --- | --- | --- |
| 身份绑定 vs 生命周期 Prop | 例：`screenVisible=true` 先于 `commandId` 到达 | 禁临时 ID 留在全局栈；切换时原子 `destroy(oldId)` + 迁早到状态 + 重同步 |
| 成对生命周期 | 例：`detach` 置位 vs `attach` 复位 | 写明成对入口与对称复位动作，不依赖初值或隐式副作用 |
| 监听器注册 vs 同步回放 | 例：复用实例同步回放 `loadFinish` 抢跑在 `attach` 前 | 建账前先缓冲回调，建账完成后再统一回放 |
| 跨线程 / 重入入口 | 例：RN `invalidate()` / 后台回调 / 队列内重入 | 统一主线程同步串行队列；禁止在 `dispatch` 内靠局部 `var` 回传重入返回值 |

### 表 2：单一事实源与原子清理表（防影子状态与拆步清理）

列出所有跨层读写状态，杜绝“Model 一份、胶水闭包一份、Runtime 又一份”：

| 关键状态 | 唯一权威 Owner | 其他层读取方式 | 销毁 / 清理原子顺序 |
| --- | --- | --- | --- |
| 例：`keepAlive` / 租约 | `WebViewLeases` | 实时派生读取，禁另存布尔 | 先发副作用 + 物理销毁，最后删映射/注销监听 |
| 例：当前 `documentQuad` | `PooledWebView` | 闭包不缓存旧值，每次实时读 | 同上 |

铁律：
1. API 签名上就不允许调用方“只改一半状态”。
2. 任何清理流程严禁“先 `unregisterListener` / `map.remove` 再 `destroySession` / `destroyWebView`”。
3. 所有历史 / 重放 Map 在设计期必须写明容量上限（防长会话内存缓涨）。

### 表 3：资源与异步「五出口矩阵」（防只画 Happy Path）

对设计中每个 WebView / 槽位 / 租约 / Timer / Preload / 异步恢复协程，强制填满 5 行：

| 退出点 | 状态机如何收口 | 物理资源谁清理 | 挂起回调 / Promise 如何结算（含防晚到倒灌） |
| --- | --- | --- | --- |
| ① 正常结束 | | | |
| ② 新请求 / 同源切换覆盖 | | | 代际号 / seq 废止旧回调，释放旧槽 |
| ③ 同 / 异 caller 取消 | | | 按 caller 隔离，不误伤他人；结算等待回调 |
| ④ 超时到期 | | | 复位兜底态；`settleOnce` 防超时后晚到覆盖新态 |
| ⑤ Crash / 宿主 detach 或 destroy | | | 完整跨层清理；明确重入后能否重新打开 |

### 表 4：反假绿 DoD、静态门禁与 PR 安全半径

在设计期就锁死“什么算真正做完”，而不是事后踩坑才补验收：

| 验收维度 | 必须落地的具体项 | 明确禁止的“假绿”口径 |
| --- | --- | --- |
| 非 Mock 接缝联调 | 至少 1 组穿过真实宿主壳 + 真实胶水 + 真实内核的负向/乱序集成测试 | 禁拿“纯 Model 100% 覆盖率”或“绕开 View 壳的隔离单测”代替 |
| 静态接线门禁 | 新增 `Effect` / 公开动作 / 桥接回调列清单并约定自动扫描（禁 `-> Unit` 吞副作用、禁 0 生产调用方死方法） | 禁只靠注释或人脑记“记得接线” |
| 真实端到端三件套 | 涉及 UI/原生/冷启必须验：① 已登录真实业务页（含二级页）② 截屏/录屏肉眼看图 ③ 系统态/关键日志核对（如 `RENDER_ON`） | 禁拿“未登录态冷启日志含 tag + 0 crash”报绿 |
| PR 拆分安全半径 | 提前按 Wave/阶段规划拆 PR，单 PR 尽量 ≤ 150 文件（硬红线 < 300，不超 GitHub diff 上限）；合入前按 CI 同口径跑 lint/test | 禁攒成 300+ 文件巨型 PR 一把梭 |

## Verification

设计评审过关前自检 5 问（任一答“否”即打回补设计）：

1. 是否能指着表 1 说出最坏的 2 个 Prop/回调乱序场景并给出原子处理？
2. 是否不存在两个层各自维护的可写状态副本？销毁顺序是否都是“先副作用与物理销毁，后删表/摘监听”？
3. 表 3 的 5 个出口是否每一格都有明确收口与 `settleOnce`/代际守卫？
4. 表 4 是否写明了“禁止 Mock 的真实接缝测试”与“真实设备验收三件套”？
5. 单 PR 预估文件数是否控制在审查安全半径内？

## Notes

- 来源事故：
  - [2026-11-28 Android 双引擎控制面真机黑屏与“假绿”验收三连坑](../cards/2026-11-28-android-dual-engine-black-screen-and-false-green-verification.md)
  - [2026-12 设计阶段只画理想内核+Happy Path 导致 20 个影子状态与五出口真问题](../cards/2026-12-design-happy-path-glue-shadow-state-five-exits.md)
- 配套复用 Skill：`/Users/buyi/yongyue/skill/shared-skills/design-hardening-gate/SKILL.md`
- 与 [new-observable-value-selfcheck.md](./new-observable-value-selfcheck.md) 互补：后者管“新增字段/枚举值/白名单的值域与可达性”，本 Playbook 管“跨层架构设计的接缝、状态归属、五出口与反假绿 DoD”。
