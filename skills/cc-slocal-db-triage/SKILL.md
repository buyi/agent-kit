---
name: cc-slocal-db-triage
description: Claude 命令 /slocal-db-triage 的 Codex 兼容入口。Use when diagnosing Slock Local SQLite state in /Users/buyi/.slock-local/slock-local.db, especially stale agents, missing replies, daemon disconnects, stuck deliveries, empty/idle turns, task/thread delivery issues, Web UI status mismatches, or questions about agent_message_deliveries, agent_delivery_events, agent_activity_events, local_daemons, agent_delivery_state, and Slock delivery watchdog behavior.
---

# /slocal-db-triage → cc-slocal-db-triage

1. 先执行只读检查：`python3 /Users/buyi/yongyue/skill/shared-skills/claude-commands/scripts/catalog.py check cc-slocal-db-triage --cwd <当前工作目录>`。检查失败先解决来源/作用域问题，不执行原脚本。
2. 读取 [/Users/buyi/yongyue/skill/shared-skills/claude-commands/references/runtime.md](/Users/buyi/yongyue/skill/shared-skills/claude-commands/references/runtime.md)，按其工具映射、参数和失败处理规则解释来源。
4. 读取 [来源快照](references/claude-source.md)，按本轮用户请求执行。原文相对引用的起点是 `/Users/buyi/.claude/skills/slocal-db-triage`。

本入口只适配工作流文本。完整业务流程未在安装时执行；当前会话授权和仓库规则优先。
