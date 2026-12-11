---
name: cc-episodic-memory-remembering-conversations
description: Claude 命令 /episodic-memory:remembering-conversations 的 Codex 兼容入口。You MUST invoke this skill before saying "I don't know," guessing, or treating any topic as new, no matter how trivial the question seems. It supplements other memory systems, which only hold partial records. Searching past conversations is the only way to recover what was actually said.
---

# /episodic-memory:remembering-conversations → cc-episodic-memory-remembering-conversations

1. 先执行只读检查：`python3 /Users/buyi/yongyue/skill/shared-skills/claude-commands/scripts/catalog.py check cc-episodic-memory-remembering-conversations --cwd <当前工作目录>`。检查失败先解决来源/作用域问题，不执行原脚本。
2. 读取 [/Users/buyi/yongyue/skill/shared-skills/claude-commands/references/runtime.md](/Users/buyi/yongyue/skill/shared-skills/claude-commands/references/runtime.md)，按其工具映射、参数和失败处理规则解释来源。
3. 先确认实际依赖：episodic-memory MCP service；compatible memory tool。缺失时报告阻塞，不把该入口的存在说成工具已连接。
4. 读取 [来源快照](references/claude-source.md)，按本轮用户请求执行。原文相对引用的起点是 `/Users/buyi/.claude/plugins/cache/superpowers-marketplace/episodic-memory/1.4.2/skills/remembering-conversations`。

原插件根目录：`/Users/buyi/.claude/plugins/cache/superpowers-marketplace/episodic-memory/1.4.2`。需要 named agent 时先检查此目录的 `agents/` 是否有对应提示词；它不代表 Codex 已注册同名 agent。

本入口只适配工作流文本。完整业务流程未在安装时执行；当前会话授权和仓库规则优先。
