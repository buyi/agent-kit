---
description: 启动一轮 UI 细节打磨会话。按 4 阶段流程：收集上下文 → 现状分析 + 根因 → 给方案等审批 → 实施 + 视觉验证。规范见 ~/.claude/skills/buyi/ui-refine/SKILL.md
---

# UI Refine — 打磨会话入口

## 触发与参数

- `/buyi:ui-refine` — 等用户后续贴 figma + 问题
- `/buyi:ui-refine <figma URL>` — 自动拉 figma 上下文，再问用户具体哪里不对
- `/buyi:ui-refine <figma URL> <问题描述>` — 一次性给齐，直接进阶段 1
- 任意自由文本 — 视为问题描述，仍走完整 4 阶段

> 一次只处理一个 UI 细节。除非用户显式说"批量"，否则严格串行。

## 执行步骤（参考 `~/.claude/skills/buyi/ui-refine/SKILL.md` 4 阶段）

### 阶段 1: 收集上下文 — READ-ONLY

**输入清单**（缺则向用户要，不脑补）：
- figma URL（带 node-id） — 必须
- 问题描述 — 必须
- 影响的屏幕 / 组件路径 — 缺则自己 grep
- 当前实现截图 — 可选

**行动**：
- `Read` 屏幕代码 + 相关 styles
- figma MCP：`mcp__plugin_figma_figma__get_design_context` / `get_screenshot` / `get_metadata`
- figma MCP 不可用 → 向用户要 dev mode 截图 + 标注

**禁止**：本阶段不动 Edit / Write。

### 阶段 2: 现状分析 — READ-ONLY

**第一问：问题是否真的存在？**
对比当前实现 vs figma，三种结论之一：
- **A** 确实有差异 → 进根因分析
- **B** 看起来没差异 → 反问澄清，不硬找
- **C** 仅感知偏差 → 礼貌确认是否还要改

**第二问（A 路径）：根因？** 逐项排查（见 SKILL 维度表）：
- 布局：flex / gap / padding / margin
- 尺寸：width / height / aspectRatio
- 字体：fontSize / fontWeight / lineHeight / letterSpacing
- 颜色：color / backgroundColor / opacity / token
- 父约束：父 padding / 兄弟挤占 / safeArea / contentInset
- 状态机：某个 state 才显示成那样
- 跨端差异：iOS vs Android

**输出**（< 200 字）：
> 当前 X 是 N（在 `file:line`），figma 是 M。差 (M-N) 的根因是 Y，不是表面的 Z。

### 阶段 3: 方案 + 等审批 — READ-ONLY

**格式**：
```
**改动**: `file:line` — 把 X: A 改成 X: B
**原因**: 阶段 2 的诊断（短一句）
**影响范围**: 只影响 <组件>，其他 <列表> 不受影响（已 grep / 显然不影响）
**风险**: 无 / 有（说明）
```

**多候选解必须列出**让用户选，**不**自己拍板。

**结束语必须**说"等你 ok / 选哪个"。

**禁止**：本阶段不动 Edit。

### 阶段 4: 实施 + 视觉验证

**实施**：
- `Edit` 落地，最小 diff
- 不顺手改其他
- 一次只处理审批通过的那个细节

**验证清单**：
- [ ] 启动模拟器 / 真机
- [ ] 截图对比 figma — 影响项对齐？
- [ ] 其他元素是否被误伤？
- [ ] 跨端（iOS + Android）若两端都动 → 两端都跑
- [ ] 若改 token / 复用组件 → 抽样 2-3 个调用点

**报告格式**：
```
**改动**: `file:line` — A → B
**验证**: iOS / Android 截图对比 + 其他影响
**下一个**: 等你给下一个细节
```

**有差异 → 回阶段 2 重诊**（不是继续微调数字）。

## 沟通约定

- 全程中文（buyi 偏好）
- 输出严格分段：现状 → 诊断 → 方案 → 等待
- 一次只处理一个细节（除非显式"批量"）
- 阶段 1-3 不动代码

## 强约束（不可破）

- ❌ 用户一说就改 — 必须先做阶段 1-2 的对比
- ❌ 不审批就动 Edit — 阶段 3 必须等用户 ok
- ❌ 改完只 typecheck 不视觉验证 — UI 改动必须看图
- ❌ 一次改 N 个不相关样式 — 串行处理
- ❌ 借机重构 — refine 只改审批通过的那一处

## 与 skill 的关系

`~/.claude/skills/buyi/ui-refine/SKILL.md` 是**信息规范层**（4 阶段定义、维度表、反模式）。
本 command 是**流程执行层**（怎么启动、怎么参数化、怎么衔接到下一轮）。

执行时**两者都遵守**：流程按本文，规范按 skill。
