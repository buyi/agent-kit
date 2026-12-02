---
description: 交互式 add + commit 流程：先查状态、总结改动、提议 message，等用户确认后再写。中文沟通，永不 push、永不 amend、永不 --no-verify。
---

# git-commit — 交互式提交流程

完整 add & commit 工作流，对齐 buyi 的协作风格："先确认方案才能动手"。

## 触发与参数

- 不带参数：交互式，等用户确认后才 add + commit
- `-y` / `--yes`：跳过确认直接执行（用户已经心里有数）
- 任意自由文本：作为 commit message 主题提示，仍走交互流程
- `<path1> <path2> ...`：限定 add 路径（仅 add 这些文件，其他忽略）

示例：
- `/buyi:git-commit` — 全交互
- `/buyi:git-commit -y` — 直接提交全部改动
- `/buyi:git-commit 修复 hashtag presets 缓存` — 用这句作为主题提示
- `/buyi:git-commit src/foo.ts src/bar.ts` — 只 commit 这两个文件

## 执行步骤

### 1. 状态收集（并行三条 Bash）

```
git status                 # 看 untracked + modified（不要加 -uall）
git diff                   # 看 unstaged 改动
git diff --staged          # 看已 staged 改动
git log -10 --oneline      # 看近期 commit 风格
```

如果还没读过具体改动文件、又不清楚改了什么，**追加** `git diff <file>` 或 `Read` 关键改动文件，确保总结准确。**绝不**在不了解改动的情况下编 commit message。

### 2. 改动总结（中文，2-4 行）

按 file 分组，每行一个改动点。聚焦"为什么"而不是"做了什么"。例：

```
改动概览：
- src/components/caption-input/hooks/useHashtagRecommendations.ts
  → 删 module 级缓存，改成"每次进 tag 模式重拉"，修复 bug
- doc/2026-04-27-…
  → 同步设计文档
```

### 3. 提议 commit message

严格按 `~/.claude/skills/buyi/git-commit/SKILL.md` 规范：

```
<type>: <subject>

<body 可选>
```

**type 选择**（必须）：
- `feat`: 新功能
- `fix`: 修复 bug
- `docs`: 仅文档
- `style`: 格式（不影响功能）
- `refactor`: 重构（不改行为）
- `test`: 测试
- `chore`: 构建/工具

**subject**：
- ≤ 50 字符
- 动词开头
- 无句号
- 中英文统一（默认中文，匹配用户偏好）

**body**（可选）：
- 复杂改动写"为什么"
- bug fix 写"如何复现 / 根因"
- 多文件改动列要点

### 4. 安全检查（自动跳过的文件）

下列**绝不** add，扫描时检测到要警告并跳过：
- `.env` / `.env.*`
- `*.key` / `*.pem` / `credentials*.json`
- 任何 > 10MB 的二进制（防仓库膨胀）
- `node_modules/` / `build/` / `dist/`（这类一般 .gitignore 已挡，但兜底）

如果用户**显式**要 add 这类文件（罕见），明确警告再确认。

### 5. 等待确认（除非 `-y`）

把"改动概览"+"提议的 commit message"打出来，问：

> 确认后我执行 add + commit。要修改 message 直接回复新版本，要追加 body 直接说，不动就 "ok" 即可。

等用户回复。

### 6. 执行（只有用户确认后）

按顺序：

```bash
# Step A: add
# 如用户传了路径参数，只 add 这些；否则按 git status 列出的 modified + untracked 显式列名 add
# 不要用 git add -A 或 git add .（避免误添敏感文件）
git add <file1> <file2> ...

# Step B: commit（必须用 HEREDOC 保证格式）
git commit -m "$(cat <<'EOF'
<type>: <subject>

<body>

Co-Authored-By: Claude Opus 4.7 (1M context) <noreply@anthropic.com>
EOF
)"

# Step C: 验证
git status
```

### 7. 钩子失败处理

如果 pre-commit hook 失败（lint/format/test）：

1. **不要** `--no-verify` 绕过
2. **不要** `--amend` 上一个 commit（hook 失败时 commit 没发生，amend 会改到上一个 commit 上）
3. 看 hook 输出 → 修问题 → 重新 `git add` + `git commit`（**新 commit**）
4. 修复时如果改动较大，回到 step 2 重新总结

## 强约束（不可破）

- ❌ **绝不 push**：除非用户明确说"push" / "推上去"
- ❌ **绝不 amend**：除非用户明确说"amend" / "改上一个"
- ❌ **绝不 --no-verify**：hook 失败就修问题
- ❌ **绝不 --no-gpg-sign**
- ❌ **绝不改 git config**
- ❌ **绝不强推到 main/master**：如果用户要求且确实是 force-push，明确警告
- ❌ **绝不空 commit**：没改动就直接报告"无改动可提交"
- ❌ **绝不用 -i 交互模式**：不支持 stdin 交互

## 沟通约定

- **全程中文**（buyi 偏好）
- 总结要"短而准"——subject 一行、body 抓重点
- 提议 message 用**代码块**展示，方便用户直接 quote 修改
- 执行后 `git status` 输出贴一下，让用户看到 working tree 干净没有

## 常见场景速查

| 场景 | 处理 |
|---|---|
| 改了多个不相关功能 | **建议拆分多次 commit**，提示用户分批 |
| 仅文档/注释改动 | type 用 `docs`，subject 简短 |
| 同时有 fix + refactor | 按主要意图选 type，body 提其余次要点 |
| 改动只在 .gitignore 内 | 不会显示在 status 里，提醒用户先 untrack |
| 远端已分叉（behind） | 不自动 pull/rebase，只报告状态等指示 |
| working tree 干净 | "没有改动可提交"，结束 |

## 与 skill 的关系

`~/.claude/skills/buyi/git-commit/SKILL.md` 是**信息规范层**（type 字典、subject 长度等格式约束）。
本 command 是**流程执行层**（怎么收集、怎么提议、怎么确认、怎么落地）。

执行时**两者都遵守**：流程按本文，message 格式按 skill。
