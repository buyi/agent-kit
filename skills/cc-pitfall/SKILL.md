---
name: cc-pitfall
description: Claude 命令 /pitfall 的 Codex 兼容入口。将当前对话中的踩坑经验沉淀到 ~/project/agent-memory/pitfalls（兼容软链 /Users/buyi/yongyue/memory/pitfalls），按 card/playbook/index 结构写入。适用于 Codex、Claude Code、本机环境、IDE、shell、移动构建、agent 协作流程等可复用经验。
---

# /pitfall → cc-pitfall

1. 先执行只读检查：`python3 /Users/buyi/yongyue/skill/shared-skills/claude-commands/scripts/catalog.py check cc-pitfall --cwd <当前工作目录>`。检查失败先解决来源/作用域问题，不执行原脚本。
2. 读取 [/Users/buyi/yongyue/skill/shared-skills/claude-commands/references/runtime.md](/Users/buyi/yongyue/skill/shared-skills/claude-commands/references/runtime.md)，按其工具映射、参数和失败处理规则解释来源。
4. 读取 [来源快照](references/claude-source.md)，按本轮用户请求执行。原文相对引用的起点是 `/Users/buyi/.claude/commands`。

本入口只适配工作流文本。完整业务流程未在安装时执行；当前会话授权和仓库规则优先。
