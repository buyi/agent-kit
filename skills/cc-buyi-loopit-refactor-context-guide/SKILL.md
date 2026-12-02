---
name: cc-buyi-loopit-refactor-context-guide
description: Claude 命令 /buyi:loopit-refactor-context 的 Codex 兼容入口。Use when doing any Loopit technical refactoring, migration, architecture work, or KMP development. Must load project docs before making decisions. Triggers on keywords like loopit, KMP, refactor, migrate, native rewrite, bridge, flavor, overseas, inland.
---

# /buyi:loopit-refactor-context → cc-buyi-loopit-refactor-context-guide

1. 先执行只读检查：`python3 /Users/buyi/yongyue/skill/shared-skills/claude-commands/scripts/catalog.py check cc-buyi-loopit-refactor-context-guide --cwd <当前工作目录>`。检查失败先解决来源/作用域问题，不执行原脚本。
2. 读取 [/Users/buyi/yongyue/skill/shared-skills/claude-commands/references/runtime.md](/Users/buyi/yongyue/skill/shared-skills/claude-commands/references/runtime.md)，按其工具映射、参数和失败处理规则解释来源。
4. 读取 [来源快照](references/claude-source.md)，按本轮用户请求执行。原文相对引用的起点是 `/Users/buyi/.claude/skills/buyi/loopit-refactor-context`。

本入口只适配工作流文本。完整业务流程未在安装时执行；当前会话授权和仓库规则优先。
