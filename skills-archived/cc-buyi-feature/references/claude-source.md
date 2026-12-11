---
description: 一键 feature 工作流：需求背景 → 方案简要（等确认）→ 实施 → 验证 → 写 feature doc → 等 diff 过目 → /buyi:git-commit 提交。中文沟通，强制人在回路。最关键：需求 + 方案两件事必须显式说清楚。
---

# feature — 一键 feature 开发工作流

把 buyi 习惯的整套 feature 流程编排成单一入口。复用现有 skill / command，不重复造轮子。

## 触发与参数

- 不带参数：完全交互（用户随后贴需求描述 / 设计稿）
- 自由文本：作为 feature 标题或需求提示
  - `/buyi:feature L3 feed 边界 toast`
- `--no-doc`：跳过写 feature doc 这一步（仅适合 < 5 行的小补丁，例如加个 prop 透传）
- `--single-platform`：只做单端，不做跨端对齐检查（明确单端任务时用）

## 编排步骤

### Step 1 — 接收需求信息

从下面三个来源择一：
- 用户在对话里贴的设计稿 / Figma 链接 / Linear ticket
- 用户文字描述的需求 + 验收标准
- args 里的 feature 标题提示

记录关键事实：目标、用户场景、验收标准、跨端要求、ddl（若有）。**不要在没看清需求前进 Step 2。**

### Step 2 — 阶段 1：需求背景 ⚠️ 强制人在回路

走 `buyi:feature` skill 的阶段 1（6 项清单），向用户输出**需求复述**：

```markdown
## 需求复述
**目标**：<一句话>
**用户场景**：<谁、在哪、做什么时触发>
**现状 / 痛点**：<没这个功能的体验缺失>
**验收**：
  - [ ] <标准 1>
  - [ ] <标准 2>
**跨端**：<Android / iOS / 双端 / 仅 web>
**关联面**：<相关模块 + 不改的边界>

## 待你确认
- 我理解的对吗？
- 还有遗漏吗？
```

**等用户回复**。用户回复"理解对"/"补充 X"后才进 Step 3。

> ❌ 不允许跳过这一步直接出方案。需求没敲死，方案是空中楼阁。

### Step 3 — 阶段 2：方案简要 ⚠️ 强制人在回路

走 `buyi:feature` skill 的阶段 2，向用户输出**方案对比表**：

```markdown
## 候选方案
| 方案 | 核心思路 | 改动 | 半径 | 跨端 | 取舍 |
|------|---------|------|------|------|------|
| A | ... | ... | ... | ... | ... |
| B | ... | ... | ... | ... | ... |

## 我的推荐
<推荐哪个方案 + 理由>

## 关键决策点
1. <决策 1：例如阈值用 ratio 还是绝对值>
2. <决策 2：例如双端是否同步做还是先 Android>
3. <决策 3>

## 待你确认
- 选哪个方案？
- 关键决策怎么拍？
- 有遗漏的边界吗？
```

**等用户回复**。用户选定方案 + 决策后才进 Step 4。

> ❌ 不允许跳过方案确认直接动手。这是 buyi 的协作底线。

### Step 4 — 阶段 3：实施

按确认的方案动手。**强约束**：

- 一次只做一个 feature；不 bundle 多个不相关功能
- 方案里没列的文件不动；要扩范围**回 Step 3** 重新拍板
- 跨端任务：双端都做完才算 Step 4 完成（除非 `--single-platform`）
- 不重构、不"路过清理"、不引入新依赖（除非阶段 2 显式列出）
- 不加防御代码（`try/catch` 吞错、`?? default` 兜底）—— feature 边界条件必须明确处理

**节奏**：
1. 主端实现 → 局部跑通
2. 另一端补齐 → 双端注释互相引用
3. 集成点 / 边界 case
4. 删掉调试日志（probe / debug-only）

### Step 5 — 阶段 4：验证 ⚠️ 不过不能进下一步

跑下面四类检查：

1. **自动化测试**（如有）：`npx jest <相关测试文件>` → 必须全过
2. **类型**：`npx tsc --noEmit -p tsconfig.json 2>&1 | grep <修改文件>` → 修改文件无新错误
3. **编译**（涉及 native）：双端 build 都过
4. **跨端一致性**（除非 `--single-platform`）：双端行为对齐 — 同一手势 / 同一 prop / 同一事件 payload

**任何一项不过**：
- 失败次数 < 3 → 回 Step 3 重新审视方案（说明方案没考虑全 / 或边界情况漏了）
- 失败次数 ≥ 3 → **停下来**，跟用户讨论是不是方案不对

> ❌ 验证不过**绝不允许**进入 Step 6 / 7 / 8。

### Step 6 — 写 feature doc

> 默认开。`--no-doc` 时跳过本步。

路径：`/Users/buyi/yongyue/newer/doc/feature/<YYYY-MM-DD>-<slug>.md`

slug 规则：英文短语 / kebab-case，10-50 字符。例：
- `native-feed-overscroll-toast`
- `l2-feed-tabrow-sticky`
- `caption-input-hashtag-highlight`

**Doc 模板**（8 节结构，详见 SKILL.md）：

```markdown
# YYYY-MM-DD · <feature 一句话名>

> **需求来源**：<谁提的 + 链接 + 日期>
> **分支**：<branch name>
> **作者**：buyi
> **状态**：已上线 / 灰度中 / WIP

## 1. 需求背景
## 2. 方案简要
## 3. 跨端对齐
## 4. 改动文件
## 5. 关键设计取舍
## 6. 验收
## 7. 风险 & 已知边界
## 8. 后续 (followup)
```

**全程中文**（buyi 偏好）。代码块 / 文件路径 / 函数名保持英文。

> 重点：第 1、2 节是 doc 灵魂——3 个月后接手的人靠这两节快速读懂"为什么 + 怎么做"。

### Step 7 — 展示完整 diff 等用户过目 ⚠️ 强制人在回路

跑 `git diff` 把所有未 commit 的改动列给用户：

```bash
git status
git diff <修改的文件们>
```

输出格式：

```
## 改动范围
- <file 1>
- <file 2>
- ...（与本 feature 无关的 WIP 文件不进本次 commit）

## 完整 diff
<git diff 输出，分文件展示>

## 待你确认
diff 看着 ok 吗？没问题我接着走 commit；要改哪一处直接说。
```

**等用户回复**。用户说 ok / 改哪里 → 改完 → 再次 diff 给用户看。

> ❌ 不允许跳过 diff 展示直接 commit。对应 buyi Q2 的明确要求。

### Step 8 — 调 `/buyi:git-commit` 提交

走完整的 `/buyi:git-commit` 流程（不是 `-y`）：
- 状态收集
- 提议 commit message（按 git-commit skill 规范，type 选 feat 或 improve）
- **再次等用户确认**（这一步由 git-commit command 自带）
- HEREDOC + 显式列名 add（不用 `-A`）
- 末了 `git status` 验证

> 注意：Step 7 已经让用户看过 diff，Step 8 只让用户确认 message，不再 dump diff。

### Step 9 — 收尾报告

```
## 完工
- commit: <hash> <type: subject>
- 文件：N 个，+M / -K
- doc：/Users/buyi/yongyue/newer/doc/feature/<filename>.md
- 待真机回归：<列出需要 QA / 自己真机验的项>
- 后续 (followup)：<doc 里第 8 节的 1-3 条>
```

## 强约束（不可破）

继承 `/buyi:git-commit` 全部约束 +

- ❌ **需求复述未确认前不出方案**（Step 2）
- ❌ **方案确认前不动手**（Step 3）
- ❌ **diff 没让用户过目不 commit**（Step 7，对应 buyi Q2）
- ❌ **测试 / tsc 不过不进 commit**（Step 5，对应 buyi Q3）
- ❌ **跨端任务单端就交付**（除非 `--single-platform`）
- ❌ **不绑定多个不相关 feature**（一次一个，多 feature 多次跑命令）
- ❌ **3 次方案失败必须停下来**
- ❌ **doc 路径只能是** `/Users/buyi/yongyue/newer/doc/feature/`（buyi 偏好已写入 user memory）
- ❌ **不引入新依赖**（除非阶段 2 显式拍板要加）

## 沟通约定

- **全程中文**
- 进度回报"短而准"——每个 step 完成给一句状态
- diff 用 fenced code block；commit message 也用 code block
- 失败 / 异常立刻报，不藏

## 与现有 skill / command 的关系

| 编排到本 command | 角色 |
|---|---|
| `buyi:feature` SKILL.md | feature 工作流方法论（4 阶段） |
| `~/.claude/skills/buyi/git-commit/SKILL.md` | commit 信息规范（type / subject 格式） |
| `/buyi:git-commit` | commit 流程执行（Step 8） |

本 command 是**整套流程的入口**，把上述 3 个件按"buyi 风格"串起来：
- 强制人在回路（需求确认 + 方案确认 + diff 过目 + message 确认）
- 默认开 doc 沉淀（重点写"为什么 + 怎么做"）
- 验证不过不能 commit
- 跨端任务必须双端一起完成

## 常见场景速查

| 场景 | 处理 |
|---|---|
| 需求描述很模糊 / 设计稿没敲定 | Step 2 反复问，不到位就停下来等。**不要凭印象出方案**。 |
| 用户中途说"方向变了" | 立刻回 Step 2 / Step 3，**作废**之前的需求复述 / 方案，重新拍。 |
| 跨端任务，一端做完发现另一端实现不通 | 立刻回 Step 3 调整方案，不要硬上。两端方案要同时立得住。 |
| 实施过程发现"还得改 X 文件"（方案没列） | 停下，回 Step 3 同步用户。**不允许私自扩范围**。 |
| 阈值 / 参数需要调多次才合适 | 阶段 2 时通过快速验证拍定常量，避免实施期反复改。 |
| Feature 只是加一个 prop 透传 / 接事件 | `--no-doc` + `--single-platform`（如适用），走最短路径。 |
| 需要做多个不相关 feature | 一次跑一遍 command，**不绑定**多 commit。 |
| diff 里有别的 WIP 文件 | Step 7 显式列出"哪些进 commit 哪些不进"，让用户看清；commit 时只 add 本 feature 文件。 |

## 案例参考

历史上跑过本流程的 feature：
- `native-feed-overscroll-toast` — L3 feed 边界 toast，Android + iOS 双端

新写 doc 时可以参考它们的章节深度和措辞风格。**重点学习**第 1、2 节（需求背景 / 方案简要）的写法——这两节是 doc 的灵魂。
