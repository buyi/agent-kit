---
name: cc-buyi-git-commit
description: Claude 命令 /buyi:git-commit 的 Codex 兼容入口。交互式 add + commit 流程：先查状态、总结改动、提议 message，等用户确认后再写。中文沟通，永不 push、永不 amend、永不 --no-verify。
---

# /buyi:git-commit → cc-buyi-git-commit

1. 先执行只读检查：`python3 /Users/buyi/yongyue/skill/shared-skills/claude-commands/scripts/catalog.py check cc-buyi-git-commit --cwd <当前工作目录>`。检查失败先解决来源/作用域问题，不执行原脚本。
2. 读取 [/Users/buyi/yongyue/skill/shared-skills/claude-commands/references/runtime.md](/Users/buyi/yongyue/skill/shared-skills/claude-commands/references/runtime.md)，按其工具映射、参数和失败处理规则解释来源。
4. 读取 [来源快照](references/claude-source.md)，按本轮用户请求执行。原文相对引用的起点是 `/Users/buyi/.claude/commands/buyi`。

本入口只适配工作流文本。完整业务流程未在安装时执行；当前会话授权和仓库规则优先。
