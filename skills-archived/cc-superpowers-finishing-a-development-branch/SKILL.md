---
name: cc-superpowers-finishing-a-development-branch
description: Claude 命令 /superpowers:finishing-a-development-branch 的 Codex 兼容入口。Use when implementation is complete, all tests pass, and you need to decide how to integrate the work - guides completion of development work by presenting structured options for merge, PR, or cleanup
---

# /superpowers:finishing-a-development-branch → cc-superpowers-finishing-a-development-branch

1. 先执行只读检查：`python3 /Users/buyi/yongyue/skill/shared-skills/claude-commands/scripts/catalog.py check cc-superpowers-finishing-a-development-branch --cwd <当前工作目录>`。检查失败先解决来源/作用域问题，不执行原脚本。
2. 读取 [/Users/buyi/yongyue/skill/shared-skills/claude-commands/references/runtime.md](/Users/buyi/yongyue/skill/shared-skills/claude-commands/references/runtime.md)，按其工具映射、参数和失败处理规则解释来源。
4. 读取 [来源快照](references/claude-source.md)，按本轮用户请求执行。原文相对引用的起点是 `/Users/buyi/.claude/plugins/cache/superpowers-marketplace/superpowers/6.0.3/skills/finishing-a-development-branch`。

原插件根目录：`/Users/buyi/.claude/plugins/cache/superpowers-marketplace/superpowers/6.0.3`。需要 named agent 时先检查此目录的 `agents/` 是否有对应提示词；它不代表 Codex 已注册同名 agent。

本入口只适配工作流文本。完整业务流程未在安装时执行；当前会话授权和仓库规则优先。
