---
name: cc-superpowers-lab-using-tmux-for-interactive-commands
description: Claude 命令 /superpowers-lab:using-tmux-for-interactive-commands 的 Codex 兼容入口。Use when you need to run interactive CLI tools (vim, git rebase -i, Python REPL, etc.) that require real-time input/output - provides tmux-based approach for controlling interactive sessions through detached sessions and send-keys
---

# /superpowers-lab:using-tmux-for-interactive-commands → cc-superpowers-lab-using-tmux-for-interactive-commands

1. 先执行只读检查：`python3 /Users/buyi/yongyue/skill/shared-skills/claude-commands/scripts/catalog.py check cc-superpowers-lab-using-tmux-for-interactive-commands --cwd <当前工作目录>`。检查失败先解决来源/作用域问题，不执行原脚本。
2. 读取 [/Users/buyi/yongyue/skill/shared-skills/claude-commands/references/runtime.md](/Users/buyi/yongyue/skill/shared-skills/claude-commands/references/runtime.md)，按其工具映射、参数和失败处理规则解释来源。
4. 读取 [来源快照](references/claude-source.md)，按本轮用户请求执行。原文相对引用的起点是 `/Users/buyi/.claude/plugins/cache/superpowers-marketplace/superpowers-lab/0.5.0/skills/using-tmux-for-interactive-commands`。

原插件根目录：`/Users/buyi/.claude/plugins/cache/superpowers-marketplace/superpowers-lab/0.5.0`。需要 named agent 时先检查此目录的 `agents/` 是否有对应提示词；它不代表 Codex 已注册同名 agent。

本入口只适配工作流文本。完整业务流程未在安装时执行；当前会话授权和仓库规则优先。
