---
name: cc-buyi-bugfix
description: Claude 命令 /buyi:bugfix 的 Codex 兼容入口。一键 bugfix 工作流：systematic-debugging 找根因 → 等方案确认 → 改代码+测试 → 验证 → 写 bugfix doc → 等 diff 过目 → /buyi:git-commit 提交。中文沟通，强制人在回路。
---

# /buyi:bugfix → cc-buyi-bugfix

1. 先执行只读检查：`python3 /Users/buyi/yongyue/skill/shared-skills/claude-commands/scripts/catalog.py check cc-buyi-bugfix --cwd <当前工作目录>`。检查失败先解决来源/作用域问题，不执行原脚本。
2. 读取 [/Users/buyi/yongyue/skill/shared-skills/claude-commands/references/runtime.md](/Users/buyi/yongyue/skill/shared-skills/claude-commands/references/runtime.md)，按其工具映射、参数和失败处理规则解释来源。
4. 读取 [来源快照](references/claude-source.md)，按本轮用户请求执行。原文相对引用的起点是 `/Users/buyi/.claude/commands/buyi`。

本入口只适配工作流文本。完整业务流程未在安装时执行；当前会话授权和仓库规则优先。
