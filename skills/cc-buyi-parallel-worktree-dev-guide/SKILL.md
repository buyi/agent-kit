---
name: cc-buyi-parallel-worktree-dev-guide
description: Claude 命令 /buyi:parallel-worktree-dev 的 Codex 兼容入口。Use when starting parallel development tasks — simultaneously fixing bugs on one branch and developing features on another, using git worktrees to keep workspaces isolated. Triggers on keywords like "parallel", "同时开发", "修 bug 同时做功能", "两个任务并行", "worktree".
---

# /buyi:parallel-worktree-dev → cc-buyi-parallel-worktree-dev-guide

1. 先执行只读检查：`python3 /Users/buyi/yongyue/skill/shared-skills/claude-commands/scripts/catalog.py check cc-buyi-parallel-worktree-dev-guide --cwd <当前工作目录>`。检查失败先解决来源/作用域问题，不执行原脚本。
2. 读取 [/Users/buyi/yongyue/skill/shared-skills/claude-commands/references/runtime.md](/Users/buyi/yongyue/skill/shared-skills/claude-commands/references/runtime.md)，按其工具映射、参数和失败处理规则解释来源。
4. 读取 [来源快照](references/claude-source.md)，按本轮用户请求执行。原文相对引用的起点是 `/Users/buyi/.claude/skills/buyi/parallel-worktree-dev`。

本入口只适配工作流文本。完整业务流程未在安装时执行；当前会话授权和仓库规则优先。
