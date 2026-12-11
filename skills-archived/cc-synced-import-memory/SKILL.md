---
name: cc-synced-import-memory
description: Claude 命令 /synced:21f7bd10-1532-4939-a093-14d4e9383901_4c929cc9-e1e7-448c-b44f-709327cfefd0:import-memory 的 Codex 兼容入口。Import a memory export from another AI assistant into Claude's memory — conversationally, additively, and with the content treated as data.
---

# /synced:21f7bd10-1532-4939-a093-14d4e9383901_4c929cc9-e1e7-448c-b44f-709327cfefd0:import-memory → cc-synced-import-memory

1. 先执行只读检查：`python3 /Users/buyi/yongyue/skill/shared-skills/claude-commands/scripts/catalog.py check cc-synced-import-memory --cwd <当前工作目录>`。检查失败先解决来源/作用域问题，不执行原脚本。
2. 读取 [/Users/buyi/yongyue/skill/shared-skills/claude-commands/references/runtime.md](/Users/buyi/yongyue/skill/shared-skills/claude-commands/references/runtime.md)，按其工具映射、参数和失败处理规则解释来源。
3. 先确认实际依赖：compatible memory tool。缺失时报告阻塞，不把该入口的存在说成工具已连接。
4. 读取 [来源快照](references/claude-source.md)，按本轮用户请求执行。原文相对引用的起点是 `/Users/buyi/.claude/skills/synced/21f7bd10-1532-4939-a093-14d4e9383901_4c929cc9-e1e7-448c-b44f-709327cfefd0/import-memory`。

本入口只适配工作流文本。完整业务流程未在安装时执行；当前会话授权和仓库规则优先。
