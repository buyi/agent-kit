---
name: ui-refine
description: Use when buyi reports UI 细节问题（间距/字号/对齐/颜色/字重/布局错位/相对位置）并提供 figma 参考。专门处理已有屏幕的"对比修正"，不用于从 0 落码（那个走 figma-mcp-restore）。
---

# UI 细节打磨流程

> 完整交互入口走 `/buyi:ui-refine` slash command（READ-ONLY 阶段 1-3 → 等审批 → 阶段 4 实施 + 视觉验证）。
> 本 skill 是其中"流程规范"那一层，slash command 缺席时也按本规范执行。

## 何时使用

- 用户给了 **figma 链接 + 问题描述**（譬如 "Tag 详情 tab 上下间距不对"、"顶部 #xxx 大字字重偏轻"）
- 是**已有屏幕/组件**的微调，**不是**从 0 实现
- 从 0 实现：走 `figma-mcp-restore`，不走本 skill

## 心智模型

UI refine 的失败模式是 "**用户说有问题 → 立刻改 → 改完不对 → 再改**" 的死循环。本 skill 的目的是把这个循环掐断：

```
旧模式：           新模式：
用户感受 ─┐       用户感受 ─┐
          ▼                 ▼
        立刻改             先验真
          │                 │
          ▼               有差异？──── 否 ──→ 反问澄清
        效果差             │ 是
          │                 ▼
          ▼               找根因
        再改               │
                            ▼
                          给方案
                            │
                            ▼
                         等审批 ◄── 必须 stop 这里
                            │
                            ▼
                          再改 + 视觉验证
```

## 4 阶段流程（严格顺序，**不能跳过**）

### 阶段 1: 收集上下文 — READ-ONLY

**输入清单**（缺什么向用户要，不脑补）：

| 项 | 必须？ | 缺则 |
|----|-------|------|
| figma URL（带 node-id） | ✅ | 向用户要 |
| 问题描述 | ✅ | 向用户要 |
| 影响的屏幕 / 组件路径 | ⚠️ | 自己 grep（路由名 / Figma 上的文案 / 关键 token） |
| 当前实现截图 | ⚪ | 可选，能加速判断 |

**行动**：

- `Read` 屏幕代码 + 相关 styles
- figma MCP 拿设计：
  - `mcp__plugin_figma_figma__get_design_context` — 主力
  - `mcp__plugin_figma_figma__get_screenshot` — 看视觉
  - `mcp__plugin_figma_figma__get_metadata` — 看 token / 命名
- figma MCP 不可用 → 向用户要 dev mode 截图 + 标注

**禁止**：本阶段动 Edit / Write / Bash 改文件。

---

### 阶段 2: 现状分析 — READ-ONLY

**第一问：问题是否真的存在？**

把当前实现 vs figma 做 pixel/token 级对比，得出三种结论之一：

- **A** — 确实有差异 → 进根因分析
- **B** — 看起来没差异，可能用户说的是别的细节 / 别的地方 → **反问澄清**，不要硬找问题
- **C** — 只是感知偏差（不同光线 / 屏幕 / 缩放） → 礼貌确认是否还要改

**第二问（A 路径）：根因是什么？**

逐项排查（不要随便猜某一项）：

| 维度 | 排查点 |
|------|--------|
| 布局 | flex direction / justifyContent / alignItems / gap / padding / margin |
| 尺寸 | width / height / minHeight / maxHeight / aspectRatio |
| 字体 | fontSize / fontWeight / lineHeight / letterSpacing / fontFamily |
| 颜色 | color / backgroundColor / opacity / borderColor / token 是否对齐 |
| 父约束 | 父容器 padding / 兄弟元素挤占 / safeArea / 滚动容器 contentInset / contentContainerStyle |
| 状态机 | 是否某个 state / variant 才显示成那样（empty / loading / refreshing） |
| 跨端差异 | iOS vs Android：lineHeight 实现差、padding 计算差、shadow 路径差 |

**输出物**（一段简短诊断，< 200 字）：

> 当前 X 是 **N**（在 `file:line`），figma 是 **M**。差 (M-N) 的根因是 **Y**，不是表面的 Z。

举例：
> 当前 tab 上 padding 是 12（在 `TabRow.tsx:42`），figma 是 16。差 4 的根因是 `TabRow` 自己的 `paddingTop: 12`，不是父容器 `SectionList.contentContainerStyle.paddingTop`。

**禁止**：本阶段动 Edit / Write 改文件。

---

### 阶段 3: 给方案 + 等审批 — READ-ONLY

**输出格式**：

```
**改动**: `file:line` — 把 X: A 改成 X: B
**原因**: 阶段 2 的诊断（短一句）
**影响范围**: 只影响 <这个组件>，其他 <列表> 不受影响（已 grep 验证 / 显然不影响）
**风险**: 无 / 有（说明）
```

**多候选解必须列出来让用户选**，譬如：

```
方案 A — 改子元素：`Header.tsx:88` paddingTop 12 → 16
  优点：改动小、本地化
  缺点：父容器若再加 padding 会双倍

方案 B — 改父容器：`Screen.tsx:55` SectionList.contentContainerStyle.paddingTop 0 → 4
  优点：所有 children 共享，未来扩展友好
  缺点：可能影响其他 section header

请选 A 或 B（或提别的）
```

**结束语必须**显式说 "等你 ok / 选哪个"。

**禁止**：本阶段动 Edit。即使方案明显，也要等用户回复。

---

### 阶段 4: 实施 + 验证

**实施**：
- `Edit` 落地，**最小 diff**
- 不顺手改其他东西（哪怕看着不顺眼）
- 一次只处理审批通过的那个细节

**验证清单**（UI 改动必须**看图**，不能只 typecheck）：

- [ ] 启动模拟器 / 真机
- [ ] 截图对比 figma — 影响项是否对齐？
- [ ] 其他元素是否被误伤？
- [ ] 跨端（iOS + Android）若两端代码都动 → 两端都跑
- [ ] 若改的是布局 token / 复用组件 → 抽样检查 2-3 个调用点

**有差异 → 回阶段 2 重新诊断**（不是继续微调数字）。

**完成报告格式**：

```
**改动**: `file:line` — A → B
**验证**: 
  - iOS 截图: <对比结果>
  - Android 截图: <对比结果>
  - 其他影响: 无 / <列表>
**下一个**: 等你给下一个细节
```

## 反模式（绝不做）

- ❌ 用户一说就改，没确认问题真实存在
- ❌ 不找根因，直接 "padding: 8 → 12 试试看"
- ❌ 不审批就动 Edit
- ❌ 改完只 typecheck 不看图
- ❌ 一次改 N 个不相关样式（细节打磨**串行处理**）
- ❌ 把 magic number 散到组件里，能用现有 token 就用 token
- ❌ 把"借机重构"夹带进 refine 改动里
- ❌ "看起来差不多了" 就报完成，不做视觉对比

## 输出协议

每一轮 refine 回复严格分段：

**阶段 1-3（READ-ONLY 阶段）**：
1. **现状**：我看到的代码 / figma 现状（关键 file:line + 关键值）
2. **诊断**：是否有问题 + 根因
3. **方案**：准备改什么（待审批）
4. **等待**：明确说"等你 ok"

**阶段 4 完成后**：
1. **改动**：落地的 file:line + diff 摘要
2. **验证**：截图 / 真机对比结果
3. **下一个**：等用户给下一个细节（默认进入下个 refine 循环）

## 工具与项目约定

- **figma MCP**：`mcp__plugin_figma_figma__*`，按系统提示中的协议用（不重复）
- **1px 描边**：所有图片 / 头像必须用 `InsetBorderBox` / `HAIRLINE_BORDER_COLOR`（`src/components/common/InsetBorderOverlay.tsx`）
- **图片尺寸常量**：`src/config/imageDimensions.ts`（不要散写 magic number）
- **Feed 网格布局**：`src/utils/sizeChangeUtils.ts`（FEED_COLUMN_GAP / FEED_LIST_PADDING_HORIZONTAL 等）
- **沟通语言**：全程中文，匹配 buyi 偏好

## 特殊场景

| 场景 | 处理 |
|------|------|
| 用户一次列了 N 个细节 | 默认串行；除非用户**显式**说"批量先全列分析" |
| 改动很小（单个 magic number） | 影响范围 grep 可省略，但必须保留方案审批 |
| figma 和现有 token 冲突 | **优先 token**，向用户提示并问怎么办 |
| 跨端表现不一致 | 必须双端验证，单端通过不算完成 |
| 改动影响 > 1 个组件 | 升级为"小重构"，需要列影响清单再审批 |

## 检查清单

每轮结束前自检：

- [ ] 我有没有跳过阶段 1-3 直接动手？
- [ ] 根因是不是真根因，不是表面值？
- [ ] 方案是不是 file:line 级精确，不是"调一下间距"？
- [ ] 有没有等用户审批就动 Edit？
- [ ] 有没有视觉验证，不只是 typecheck？
- [ ] 有没有顺手夹带不相关改动？
