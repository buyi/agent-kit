---
name: design-hardening-gate
description: 技术需求设计阶段「四表闸门」与反假绿协议（Design Hardening Gate）。适用于任何涉及跨层接线、状态机、资源池/租约、异步时序、Native/RN 桥接、双引擎灰度或中大型重构的技术方案设计、评审、OpenSpec proposal/design、RFC 或编码前打磨。强制在写第一行代码前产齐 4 张表（跨层接缝与乱序表、单一事实源与原子清理表、资源与异步五出口矩阵、反假绿 DoD 与 PR 安全半径），从源头规避“纯内核 100% 全绿但胶水层黑屏、影子状态分裂、负向边漏收口”。触发词：技术方案设计 / 设计评审 / design gate / 四表闸门 / 写代码前过一遍设计 / 防假绿 / 五出口检查 / 以后每个技术需求都这么搞。
---

# Design Hardening Gate（技术需求设计阶段四表闸门）

> 来源：2026-11-28 ～ 2026-11-30 Android `native-feed` v4 重构实战复盘——纯状态机 100% 行/分支覆盖、TLA+ 穷举与 1,577+ 单测全绿，但真机与外部审查仍接连挖出 4 个接缝黑屏 bug 与 20 个影子状态/五出口真问题。所有这些缺陷都**可以在设计阶段用 4 张硬表提前堵死**。

## 适用范围与跳过边界

**必须触发**：
- 涉及跨层状态机（Model / Composition 胶水 / Physical Runtime / UI 壳）
- 涉及池化资源、租约、WebView、Socket/连接、缓存、Timer、预加载或异步恢复协程
- 涉及 Native ↔ RN 桥接、页面生命周期、前后台/权限/广告打断、或 A/B 双引擎切换
- 预计跨多模块改动或分波次落地的中大型重构

**允许跳过**：
- 纯文案、纯样式微调、单文件无状态纯函数小修（不要过度仪式化）。

---

## 硬执行规则

1. **先填表，后写码**：在输出 `design.md`、技术方案或开始实现前，必须把下面 **4 张表** 按当前需求逐项填实。
2. **禁止敷衍占位**：任何一格写“待实现时处理 / 视情况决定 / 正常不会发生”视为**未通过闸门**，必须补齐后再动工。
3. **不新增多余文档**：若已有 OpenSpec `design.md` / RFC / 方案回复，直接作为其中独立章节写入；无需强行多建平行文档。

---

## 必交四表模板

### 表 1：跨层接缝与乱序表（防胶水层断链）

不要只画纯内核状态机，把**最外层宿主壳（RN/ExpoView/Router）→ 胶水层（Composition/Adapter）→ 内核/物理层**画进同一张边界，逐项锁死最坏乱序：

| 接缝点 | 最坏乱序 / 抢跑场景 | 设计期锁定的处理协议 |
| --- | --- | --- |
| 身份绑定 vs 生命周期 Prop | 例：可见性/挂载 prop 先于真实 `id/commandId` 到达 | 禁临时 ID 残留在全局栈/表；身份切换必须原子 `destroy(oldId)` + 迁移早到 prop + 重同步 |
| 成对生命周期标志 | 例：`detach` 置位 vs `attach` 复位、暂停 vs 恢复 | 显式列出成对入口与对称复位动作，不依赖默认初值或顺带副作用 |
| 监听注册 vs 同步回放 | 例：复用对象注册监听时同步触发 `loadFinish` 抢跑在 `attach` 前 | 建账完成前先缓冲回调，建账完成后再统一回放 |
| 跨线程 / 队列重入 | 例：后台回调、RN `invalidate()`、串行队列内重入 | 统一主线程同步串行队列；禁在 `dispatch` 内靠局部 `var` 同步返回重入结果 |

---

### 表 2：单一事实源与原子清理表（防影子状态与拆步清理）

列出所有跨层读写的状态，**每个状态只允许 1 个权威 Owner**；胶水层与回调闭包只能实时派生读取，禁止维护第二份布尔/句柄副本：

| 关键状态 | 唯一权威 Owner | 其他层读取方式（禁缓存副本） | 销毁 / 清理原子顺序 |
| --- | --- | --- | --- |
| `<state_1>` | `<owner_module>` | 实时派生读取 | **先派发副作用 + 完成物理销毁，最后删映射/注销监听** |
| `<state_2>` | `<owner_module>` | 实时派生读取 | 同上 |

**设计期红线**：
- API 设计上不允许调用方“只更新 A 忘了同步 B”。
- 严禁“先 `unregisterListener` / `map.remove` 再 `destroySession` / `destroyResource`”（必然吞掉销毁期副作用）。
- 任何历史记录 / 重放 / 缓存 Map 必须在设计表里写明**容量上限与淘汰策略**。

---

### 表 3：资源与异步「五出口矩阵」（防只画 Happy Path）

凡新引入或修改的资源（WebView / 槽位 / 租约 / Timer / Preload / 异步恢复协程 / Promise），**每一个资源都必须填满 5 个出口**：

| 退出点 | 状态机收口 | 物理资源清理 | 挂起回调 / Promise 结算（含防晚到倒灌） |
| --- | --- | --- | --- |
| ① 正常结束 | | | |
| ② 被新请求 / 同源切换覆盖 | | | 代际号 / seq 废止旧回调；立即释放或标记脏旧槽 |
| ③ 同 / 异 caller 取消 | | | 按 caller 作用域隔离不误伤他人；结算在途回调 |
| ④ 超时到期 | | | 兜底态复位；`settleOnce` 防晚到结果倒灌覆盖新态 |
| ⑤ Crash / 宿主 detach 或 destroy | | | 跨层全清理；明确写清**重入后能否再次正常打开** |

---

### 表 4：反假绿验收口径、静态门禁与 PR 安全半径（设计 DoD）

把“什么才算真通过”前置写进设计，不等上线/真机翻车再补：

| 验收维度 | 本需求必交落地项 | 明确禁止的“假绿”口径 |
| --- | --- | --- |
| 非 Mock 真实接缝联调 | 列出至少 1 组 `真实宿主壳 + 真实胶水 + 真实内核` 的乱序/中断负向集成测试 | 禁拿“纯 Model 100% 覆盖率”或“绕开外壳的隔离单测”冒充端到端通过 |
| 静态接线防漏门禁 | 新增 `Effect` / 公开方法 / 回调清单，约定静态检查或契约单测（禁 `-> Unit` 吞副作用、禁 0 生产调用方死方法） | 禁只靠注释或口头提醒“别忘接线” |
| 端到端真机三件套 | 涉及 UI / 原生渲染 / 冷启必须列出：① 已登录真实业务页（含二级页）② 截屏/录屏肉眼确认 ③ 系统态/关键日志核对 | 禁拿“未登录冷启日志含 tag + 0 crash”当绿灯 |
| PR 拆分安全半径 | 明确按 Wave 拆分计划，单 PR 目标 **≤ 150 文件**（硬红线 **< 300**，不超 GitHub diff 审查上限）；提审前合最新目标分支并跑同口径 CI lint/test | 禁攒成 300+ 文件巨型 PR 一把合 |

---

## 设计评审一票否决清单（Red Flags）

方案里出现以下任一条，**立刻打回修正，禁止写实现**：

1. “临时 ID 先塞进全局栈/表，等正式 ID 来了再换”——但没写清原子销毁旧 ID 与早到状态迁移。
2. 胶水层闭包或宿主 View 另存了一份 `keepAlive` / `quad` / `isDestroyed` 副本，需要多处手工同步。
3. 清理流程写成先 `unregisterListener` / `map.remove`，再调 `destroySession` / 派发 `ReleaseSlot`。
4. 资源/异步设计只画了正常结束路径，没写覆盖、取消、超时、crash/destroy 怎么收尾与防倒灌。
5. 设计 DoD 只写了纯状态机覆盖率或模拟器冷启无 crash，没有真实外壳联调与真机三件套。
6. 预计单 PR 改动超过 300 文件且未规划按 Wave 拆分合入。

---

## 关联知识与上游配合

- 配套 Pitfall Playbook：`/Users/buyi/yongyue/memory/pitfalls/playbooks/design-four-tables-anti-false-green.md`
- 溯源踩坑卡片：
  - `/Users/buyi/yongyue/memory/pitfalls/cards/2026-11-28-android-dual-engine-black-screen-and-false-green-verification.md`
  - `/Users/buyi/yongyue/memory/pitfalls/cards/2026-12-design-happy-path-glue-shadow-state-five-exits.md`
- 配套自检互补：新增枚举值 / 白名单字段时配合 `/Users/buyi/yongyue/memory/pitfalls/playbooks/new-observable-value-selfcheck.md`；进入实施与多轮自审时可衔接 `self-loop-dev` 与仓库 `docs/skills/code_review_guide.md`。
