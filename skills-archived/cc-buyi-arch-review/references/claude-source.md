---
description: 设计文档 vs 代码实现的结构化审计：抽设计契约 → 扫耦合/分层/铁律 → 出问题清单 → 一项一项过 → 输出 v1.X 设计文档草稿。中文沟通，强制人在回路。
---

# arch-review — 设计实现一致性审计

把"读设计 → 比代码 → 出清单 → 逐项过 → 文档收尾"这套流程编排成单入口。复用 systematic-debugging 的方法论，但聚焦在**架构层**而不是 bug。

## 触发与参数

- `/buyi:arch-review <design-doc-path>` — 读设计 + 自动从设计里抽 module 路径
- `/buyi:arch-review <design-doc-path> <module-path>` — 显式给 module 路径（设计太大、模块没在第一节交代）
- `--no-doc` — 跳过 v1.X 设计文档收尾（只想审完打补丁，不想立刻写文档）
- `--quick` — 跳过 Phase 4 (drift) + Phase 5 (dead code)，只跑高严重度三项（耦合 / DAG / 铁律）

## 编排步骤

### Phase 0 — 读设计 + 抽契约 ⚠️ 不抽完不进 Phase 1

读 `$1` 的全部内容（设计文档常 1500+ 行，必要时分段读 + grep）。抽出**契约**：

1. **目标 module 路径**：从"目录结构 / Layer / Source structure"那节拿（典型 §5.x）。`$2` 显式给的话以 `$2` 优先。
2. **分层 DAG**：从"分层 / 依赖方向 / Clean Structure"那节拿。列出每层定义、允许的下游、禁止的上游。
3. **外部复用清单（whitelist）**：从"复用 / 不动文件 / 已有 store / API contract"那节拿。这是模块**官方**允许跨边界 import 的列表。
4. **铁律 / 硬规则**：从"约束 / 禁用 API / 命名 / 强约束"那几节拿。常见形式：禁用 localtime API、禁用 console.log、文件位置约定、命名约定。
5. **声称的核心抽象**：扫"核心 hook / 共用组件 / state machine"这种说法。后面要查它们是否真存在 + 真被消费。
6. **路由 / URL 约定**：如果文档涉及。

**输出**：契约提取报告（10-20 行简短列表）。**等用户确认契约抽对了再进 Phase 1**。

> ❌ 不允许"边读边审"。先把契约抽干净再开扫。

### Phase 1 — 外部耦合审计

跑两类扫描：

**1.1 模块往外 import**：
```bash
grep -rEho 'from "[^"]+"' <module> --include='*.ts' --include='*.tsx' \
  | sed -E 's/from ["'"'"']//; s/["'"'"']//' | sort -u \
  | grep -E '^@|^[a-z]'
```

**1.2 模块外往里 import**（找消费方）：
```bash
grep -rEln "from ['\"][^'\"]*<module-name>[^'\"]*['\"]" <repo-root> \
  --include='*.ts' --include='*.tsx' | grep -v "<module>"
```

**对照 Phase 0 的 whitelist**：
- 在 whitelist 里 → ✅ 标"已授权"
- 不在 whitelist 但合理（基础设施 / 框架 / 资源）→ ⚠️ 标"未在文档登记"
- 内部 helper（`*Internal` / 路径深 / 一看就是私货）→ 🚨 标"高风险耦合"

特别盯：
- 跨模块 import 了对方的"内部"helper（应走 public API）
- 物理位置在 `components/` 但实际是事实公共基建的 hook（路径与角色错配）

**输出**：
| Dep | 消费方 | 是否在 whitelist | 风险 |

### Phase 2 — DAG 单向依赖审计

按 Phase 0 抽出的分层规则，逐层扫上行依赖。常见检查：

```bash
# screens → screens（一般禁）
grep -rEn "from ['\"]\./[A-Z]" <module>/screens/

# state → services / services → state（design 通常要求平行）
grep -rEn "from.*['\"]\.\./services|from.*services/" <module>/state/
grep -rEn "from.*['\"]\.\./state" <module>/services/

# hooks → 模块内 components（一般允许 type 不允许实现）
grep -rEn "from.*['\"]\.\./components" <module>/hooks/

# components → screens（禁）
grep -rEn "from.*['\"]\.\./screens|from.*['\"]\.\./\.\./screens" <module>/components/

# 上层 export 纯函数 / store（应该下沉到 state/ 的层泄漏）
grep -rEn "^export function" <module>/hooks/ | grep -vE "^.*function use[A-Z]"
```

每条违反 → 报 `file:line` + 违反了哪条规则。

**警惕设计自相矛盾**：分层规则 vs 章节里的代码示例如果打架（如"screens 不互相 import"但示例里 ParentScreen 渲染 ChildScreen），明确指出"设计自身不自洽"，这不是实现的错。

### Phase 3 — 铁律违反审计

对 Phase 0 抽出的每条铁律，运行 grep。常见模板：

```bash
# 禁用 localtime API
grep -rEn "(getFullYear|getMonth|getDate|getHours|getMinutes|getSeconds|setHours|setMonth|setDate)" <module>/

# 禁用 console
grep -rEn "console\.(log|warn|error)" <module>/

# 禁用 any
grep -rEn ": any\b|<any>" <module>/

# 命名约定（举例）
find <module> -name "*.tsx" -not -path "*/screens/*" | xargs grep -l "export function [A-Z][a-zA-Z]*Screen"
```

每个违反给出位置 + 引用的设计章节号。

### Phase 4 — 漂移审计 (`--quick` 时跳过)

**4.1 目录结构对比**：把 `find <module> -type f -name "*.ts*" | sort` 输出和设计的目录结构表逐行比：
- 设计有 / 代码无 → "Missing"
- 代码有 / 设计无 → "Undocumented"
- 子目录设计没列 → "Undocumented subdir"

**4.2 路由对比**：如果设计有 URL 约定，把实际 `app/` 目录跟设计路由表比。

**4.3 范围扩张**：grep 设计声明"不接入 / post-MVP"的功能名，看实际有没有偷偷做了。

### Phase 5 — 死代码 / 未消费抽象 (`--quick` 时跳过)

对 Phase 0 第 5 项"声称的核心抽象"，逐个 grep 名字：
- 零消费方 → 死代码（要么删要么用）
- 仅自家 export 用 → 实质未发挥作用

也扫一波"写完没人用"的组件 / hook：
```bash
for f in $(find <module>/components -name "*.tsx"); do
  name=$(basename $f .tsx)
  count=$(grep -rl "$name" <module> --include='*.tsx' --include='*.ts' | wc -l)
  [[ $count -le 1 ]] && echo "DEAD: $f"
done
```

### Phase 6 — 综合清单输出 ⚠️ 不出表不进 Phase 7

把 Phase 1-5 的所有发现汇总成单一表格：

```
## 设计 vs 实现 — 问题清单

| # | 类别 | 标题 | 严重度 | 建议处理 |
|---|---|---|---|---|
| A1 | DAG | screens/A → screens/B 互导 | 高 | Code: 移文件 / Doc: 改章节 |
| A2 | 铁律 | nextLocalMidnightMs 用 getMonth | 高 | Doc: §X 加 carve-out |
| ... | ... | ... | ... | ... |
```

类别枚举：
- **耦合**（外部 import / 内部 helper 跨模块）
- **DAG**（分层方向违反）
- **铁律**（设计明文禁用的 API / 模式）
- **漂移**（目录 / 文件 / 路由不匹配）
- **死代码**（声称的抽象没人用 / 写完没人 import）

严重度：高 / 中 / 低 — 高 = 现网风险或会让设计无效；中 = 维护债；低 = 文档同步即可。

建议处理（必须二选一并具体）：
- **Code change**：写明改哪些文件、什么性质（移位 / 删除 / 拆分 / 重写）、估个工作量
- **Doc-only**：写明设计文档哪节加什么内容、建议用词
- **Defer**：留 backlog，理由（依赖外部协调 / 收益不抵成本 / 等数据）
- **Skip**：分析后是误报，说明为什么

### Phase 7 — 一项一项过 ⚠️ 强制人在回路

按严重度高 → 低（同级按表格顺序）逐项跟用户讨论：

```
## A1：<标题>

### 现场
<file:line + 关键代码片段>

### 设计怎么说
<引用章节原文>

### 为什么这是问题
<分析。区分"设计自相矛盾" vs "实现走偏">

### 修法（按代价从小到大）
**(a) <最小代价>** ← 推荐 / 不推荐 + 理由
- 改什么、改多少、风险

**(b) <中等代价>**
- ...

**(c) <重构>**
- ...

### 我的建议
<推荐哪个 + 理由>

### 待你确认
<选哪个 / 跳过 / 改顺序？>
```

**等用户回复**。回复后：
- 选 Code change → 立刻执行，结束后跑 `tsc --noEmit` / 相关测试，错就回滚
- 选 Doc-only → 记到 v1.X 设计修订笔记里（Phase 8 用）
- 选 Defer / Skip → 记进笔记，进下一项
- 选"先放一放，整体过一遍" → 按用户指示跳到剩余项整体评估

> ❌ 不允许批量执行所有 Code change。每项单独走，做完一项确认 + 验证再下一项。

### Phase 8 — 写 v1.X 设计文档（`--no-doc` 时跳过）

收齐所有 Doc-only 修订，整理成一份新版设计文档。

**路径**：根据原文档路径 + 当前日期 + bumped 版本号生成：
- 原：`<dir>/2026-04-20-foo-design.md` (v1.6)
- 新：`<dir>/<YYYY-MM-DD>-foo-design-v1.7.md`

**写法**：
- 不复制粘贴整篇 — 在原文档基础上**显式 diff**：列每节改了什么、为什么改
- 末尾 §X 变更历史加新行：`| YYYY-MM-DD | v1.X | 来自 arch-review：<改动一览> |`
- 改动列表对应 Phase 7 里所有"Doc-only"决策

**等用户过目**：
```
## v1.X 改动汇总
| 章节 | 改动 |
|---|---|

完整文档：<path>

要改哪节直接说。
```

## 输出纪律

- **不 dump 原始 grep 输出** — 综合成表
- **每个发现注 `file:line`** — 用户能直接跳过去
- **区分事实和判断** — "设计说 X / 代码做 Y"是事实；"哪个对"是判断（让用户拍）
- **每项给 2-3 个修法**，标价格 / 风险 / 推荐
- **不批量执行** — 一项一项过，每项单独验证
- **代码改完跑 tsc**，错了立即回滚，不藏

## 强约束（不可破）

- ❌ **Phase 0 没出契约不进 Phase 1**（开扫前先把"标准"对齐）
- ❌ **Phase 6 没出综合表不进 Phase 7**（讨论前先有全貌）
- ❌ **Phase 7 一项一项走**（不允许批量改代码）
- ❌ **每个 Code change 改完 tsc 报错 / 测试挂 = 立即回滚**
- ❌ **设计自相矛盾要明确指出**（不是实现走偏，不要让用户误解）
- ❌ **不重命名运行时观测字符串**（log tag / event name / URL pattern 等改了会断现网监控）

## 与现有 skill / command 的关系

| 编排进 | 角色 |
|---|---|
| `superpowers:systematic-debugging` | Phase 7 单项分析时的方法论参考（找根因 vs 治症状） |
| `/buyi:git-commit` | Phase 7 内的 Code change 改完后由用户决定要不要 commit；本 command 不主动 commit |

本 command 不写测试、不动行为，**只审 + 文档同步 + 极小代码改动**（移文件 / 改 import / 删死代码）。要做"重构"或"加抽象"另起 `/buyi:feature` 走完整流程。

## 沟通约定

- **全程中文**
- 进度回报"短而准" — 每 phase 出一段简短状态
- 表格用 markdown
- 文件 / 行号用 `path:line` 格式
- 失败 / 矛盾 / 不确定立刻报，不藏不猜

## 常见场景速查

| 场景 | 处理 |
|---|---|
| 设计文档太长一次读不下 | 分段 read（offset/limit）+ 关键节 grep；不跳读 |
| Phase 0 抽出来的契约用户说不对 | 立刻回 Phase 0 重抽，不进 Phase 1 |
| 设计自相矛盾（铁律 vs 示例打架） | Phase 6 表里把"设计漂移"也列出来，建议处理写"Doc: 决定一边并消除矛盾" |
| 同一类问题有 N 个实例（如 11 处同种 import） | Phase 7 里合并成一项处理；改的时候逐文件改但讨论一次 |
| 高严重度但无法当场修（要跨团队） | 标 Defer，写明阻塞点 + 谁负责 + 临时 mitigation |
| 用户半路说"剩下整体过一遍" | 立刻停 Phase 7 单项节奏，转 Phase 6 风格的"剩余项整体评估"，每项判定 Code/Doc/Defer/Skip |

## 案例参考

历史上跑过本流程的：
- `2026-04-27 discover-play-landing audit` — 出了 15 项问题，6 项 Code change（A1 移文件、A3 拆 4 文件、B1 迁模型、C1 删死代码），9 项 Doc-only，最后产 v1.7 设计文档
