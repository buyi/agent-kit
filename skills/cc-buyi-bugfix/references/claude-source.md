---
description: 一键 bugfix 工作流：systematic-debugging 找根因 → 等方案确认 → 改代码+测试 → 验证 → 写 bugfix doc → 等 diff 过目 → /buyi:git-commit 提交。中文沟通，强制人在回路。
---

# bugfix — 一键 bug 修复工作流

把 buyi 习惯的整套 bugfix 流程编排成单一入口。复用现有 skill / command，不重复造轮子。

## 触发与参数

- 不带参数：完全交互（用户随后贴截图 / 描述 / ticket）
- 自由文本：作为 bug 标题或 ticket 提示
  - `/buyi:bugfix RD-529 hashtag 列表不刷新`
- `--no-doc`：跳过写 bugfix doc 这一步（仅适合 typo / 改常量名一类的轻量 fix）
- `--skip-debug`：跳过根因调查阶段（已经在对话里讨论清楚了），直接进实现+commit

## 编排步骤

### Step 1 — 接收 bug 信息

从下面三个来源择一：
- 用户在对话里贴的截图（QA 报告 / Linear ticket 截图）
- 用户文字描述的现象 + 复现步骤
- args 里的 ticket 编号 / 标题提示

记录关键事实：现象、报告人、ticket 号（若有）、影响平台、是否必现。**不要在没看清现象前进 Step 2。**

### Step 2 — systematic-debugging Phase 1（根因调查）

调用 `superpowers:systematic-debugging` skill。**核心要求**：

- ❌ **不允许在没找到根因前提任何 fix**（"Iron Law"）
- 读完整错误信息和 stack trace；reproduce consistently 或在没法 reproduce 时收集更多数据
- 多组件系统加诊断 instrumentation（layer-by-layer 日志），找出究竟是哪一层失败
- 跨调用栈做 backward tracing，找到坏值的源头

输出：**根因报告**——一段简短文字，明确指出
- 哪个文件 / 哪一行 / 哪个函数有问题
- 为什么会出问题（机制层面，不是症状层面）
- 证据是什么（git log / 调用关系 / 日志 / 测试）

**`--skip-debug` 时**：跳过本步，直接读用户在对话里写的"根因"作为输入。

### Step 3 — 提议方案 + 等用户确认 ⚠️ 强制人在回路

向用户输出：

```
## 候选方案
| 方案 | 做法 | 优 | 缺 |
| A | ... | ... | ... |
| B | ... | ... | ... |
| C | ... | ... | ... |

## 我的推荐
<推荐哪个方案 + 理由>

## 待你确认
1. 选哪个方案？
2. 关键 trade-off 是否接受？
3. 有没有遗漏的边界？
```

**等用户回复**。用户回复"开始"/"ok"/选定方案后才进 Step 4。

> ❌ 不允许跳过这一步直接动手。这是 buyi 的协作底线，违反 = 流程作废。

### Step 4 — 写代码 + 写测试

**TDD 顺序**：先写 / 修测试，再改代码。
1. 先在测试文件里加新的失败 case（断言修复后的预期行为）
2. 实现修复（最小改动，单一 fix，不带"路过顺手改"的内容）
3. 跑测试，期望新 case 从 fail 变 pass

**强约束**：
- 一次只改一个根因。don't bundle 多个 fix
- 不动跟 bug 无关的文件
- 不重构、不"路过清理"
- 不引入新依赖

### Step 5 — 验证 ⚠️ 不过不能进下一步

跑下面三类检查：
1. **jest**：`npx jest <相关测试文件>` → 必须全过（含新加 case）
2. **tsc**：`npx tsc --noEmit -p tsconfig.json 2>&1 | grep <修改文件>` → 修改文件必须无新错误
3. **lint**（如有 eslint config 且改动文件 ≥ 100 行）：`npx eslint <相关文件>`

**任何一项不过**：
- 失败次数 < 3 → 回 Step 2 重新分析根因（说明根因没找对，或方案有问题）
- 失败次数 ≥ 3 → **停下来**，跟用户讨论是不是架构问题（systematic-debugging Phase 4 step 5）

> ❌ 验证不过**绝不允许**进入 Step 6 / 7 / 8。这是硬约束。

### Step 6 — 写 bugfix doc

> 默认开。`--no-doc` 时跳过本步。

路径：`/Users/buyi/yongyue/newer/doc/bugfix/<YYYY-MM-DD>-<slug>.md`

slug 规则：英文短语 / kebab-case，10-50 字符，能描述 fix 主旨。例：
- `hashtag-presets-stale-cache-fix`
- `hashtag-extract-word-boundary-fix`
- `feed-empty-state-flicker-fix`

**Doc 模板**（10 节结构）：

```markdown
# YYYY-MM-DD · <一句话现象>

> **Ticket**：<Linear/Jira 链接 + 报告人 + 报告日期>
> **分支**：<branch name>
> **修复人**：buyi
> **类型**：bug fix / 一致性修复 / 行为修复 / ...

---

## 1. 现象
<复现步骤、截图描述、QA 视角>

## 2. 影响范围
- 哪些功能 / 页面
- 哪些平台 / 版本
- 是否影响功能可用性 / 仅展示 / 仅性能

## 3. 根因
<可分小节 3.1 / 3.2 / 3.3：系统设计、漏写点、漂移历史、为什么没被早发现>

## 4. 修复
<核心改动思路 + 关键代码片段。代码片段尽量短，只展示新加 / 改动的几行 + 必要上下文>

## 5. 测试
<新增 jest case 列表 + 修订过的旧断言 + 其他验证手段>

## 6. 修复文件
| 文件 | 改动 |
|---|---|
| ... | ... |

未触及（声明）：
- 哪些文件本来怀疑要改，结论是不需要改

## 7. 行为对比
| 场景 | 修前 | 修后 |
|---|---|---|

## 8. 验证
- ✅ jest 结果
- ✅ tsc 结果
- ⏳ QA 真机回归项（需要人验的部分）

## 9. 风险
<存量数据影响 / 联动模块 / 性能 / 兼容性>

## 10. 经验沉淀
<跨项目可复用的 lesson，列 2-4 条，每条带 Action item>
```

**全程中文**（buyi 偏好）。代码块 / 文件路径 / 函数名保持英文。

### Step 7 — 展示完整 diff 等用户过目 ⚠️ 强制人在回路

跑 `git diff` 把所有未 commit 的改动列给用户：

```bash
git status
git diff <修改的文件们>
```

输出格式：

```
## 改动范围
- src/foo.ts
- src/bar.test.ts
- ...（与 bug 无关的 WIP 文件不进本次 commit）

## 完整 diff
<git diff 输出，分文件展示>

## 待你确认
diff 看着 ok 吗？没问题我接着走 commit；要改哪一处直接说。
```

**等用户回复**。用户说 ok / 改哪里 → 改完 → 再次 diff 给用户看。

> ❌ 不允许跳过 diff 展示直接 commit。这是 buyi Q2 的明确要求。

### Step 8 — 调 `/buyi:git-commit` 提交

走完整的 `/buyi:git-commit` 流程（不是 `-y`）：
- 状态收集
- 提议 commit message（按 git-commit skill 规范，type 选 fix）
- **再次等用户确认**（这一步由 git-commit command 自带）
- HEREDOC + 显式列名 add（不用 `-A`）
- 末了 `git status` 验证

> 注意：Step 7 已经让用户看过 diff，Step 8 只让用户确认 message，不再 dump diff。

### Step 9 — 收尾报告

```
## 完工
- commit: <hash> <type: subject>
- 文件：N 个，+M / -K
- doc：/Users/buyi/yongyue/newer/doc/bugfix/<filename>.md
- 待 QA 真机回归：<列出需要 QA 验的项>
```

## 强约束（不可破）

继承 `/buyi:git-commit` 全部约束 +

- ❌ **方案确认前不动手**（Step 3）
- ❌ **diff 没让用户过目不 commit**（Step 7，对应 buyi Q2）
- ❌ **测试/tsc 不过不进 commit**（Step 5，对应 buyi Q3）
- ❌ **不绑定多个不相关 fix**（一次一个根因，多 bug 多次跑命令）
- ❌ **3 次方案失败必须停下来**（systematic-debugging Phase 4 step 5）
- ❌ **doc 路径只能是** `/Users/buyi/yongyue/newer/doc/bugfix/`（buyi 偏好已写入 user memory）
- ❌ **不允许跳过 systematic-debugging**（除非显式 `--skip-debug`）
- ❌ **不引入新依赖**（bug fix 不该带新包）

## 沟通约定

- **全程中文**
- 进度回报"短而准"——每个 step 完成给一句状态
- diff 用 fenced code block；commit message 也用 code block
- 失败/异常立刻报，不藏

## 与现有 skill / command 的关系

| 编排到本 command | 角色 |
|---|---|
| `superpowers:systematic-debugging` | 根因调查方法论（Step 2） |
| `~/.claude/skills/buyi/git-commit/SKILL.md` | commit 信息规范（type / subject 格式） |
| `/buyi:git-commit` | commit 流程执行（Step 8） |

本 command 是**整套流程的入口**，把上述 3 个件按"buyi 风格"串起来：
- 强制人在回路（方案确认 + diff 过目 + message 确认）
- 默认开 doc 沉淀
- 验证不过不能 commit

## 常见场景速查

| 场景 | 处理 |
|---|---|
| Bug 描述很模糊 / 没法复现 | Step 2 加诊断 instrumentation 收证据，不要瞎猜 fix |
| 用户中途说"不对，方向变了" | 立刻回 Step 2 / Step 3，不用之前找的根因 |
| 修了两次都没修对 | 回 Step 2 重新调查，不要继续叠 fix |
| 修了 ≥ 3 次没修对 | **停下来**，告诉用户"可能是架构问题"，列出已尝试的方案，征求方向 |
| 需要修多个不相关 bug | 一次跑一遍 command，**不绑定**多 commit |
| Bug 只是改个字面常量（如颜色值） | `--no-doc --skip-debug` 走最短路径 |
| diff 里有别的 WIP 文件 | Step 7 显式列出"哪些进 commit 哪些不进"，让用户看清；commit 时只 add 本次 fix 的文件 |

## 案例参考

历史上跑过本流程的两个 bugfix：
- `2026-04-27-hashtag-presets-stale-cache-fix.md` — 行为修复（缓存层级）
- `2026-04-27-hashtag-extract-word-boundary-fix.md` — 一致性修复（多端解析对齐）

新写 doc 时可以参考它们的章节深度和措辞风格。
