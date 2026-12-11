---
name: cc-superpowers-claude-developing-claude-code-plugins
description: Claude 命令 /superpowers-developing-for-claude-code:developing-claude-code-plugins 的 Codex 兼容入口。Use when working on Claude Code plugins (creating, modifying, testing, releasing, or maintaining) - provides streamlined workflows, patterns, and examples for the complete plugin lifecycle
---

# /superpowers-developing-for-claude-code:developing-claude-code-plugins → cc-superpowers-claude-developing-claude-code-plugins

1. 先执行只读检查：`python3 /Users/buyi/yongyue/skill/shared-skills/claude-commands/scripts/catalog.py check cc-superpowers-claude-developing-claude-code-plugins --cwd <当前工作目录>`。检查失败先解决来源/作用域问题，不执行原脚本。
2. 读取 [/Users/buyi/yongyue/skill/shared-skills/claude-commands/references/runtime.md](/Users/buyi/yongyue/skill/shared-skills/claude-commands/references/runtime.md)，按其工具映射、参数和失败处理规则解释来源。
4. 读取 [来源快照](references/claude-source.md)，按本轮用户请求执行。原文相对引用的起点是 `/Users/buyi/.claude/plugins/cache/superpowers-marketplace/superpowers-developing-for-claude-code/0.3.1/skills/developing-claude-code-plugins`。

原插件根目录：`/Users/buyi/.claude/plugins/cache/superpowers-marketplace/superpowers-developing-for-claude-code/0.3.1`。需要 named agent 时先检查此目录的 `agents/` 是否有对应提示词；它不代表 Codex 已注册同名 agent。

本入口只适配工作流文本。完整业务流程未在安装时执行；当前会话授权和仓库规则优先。
