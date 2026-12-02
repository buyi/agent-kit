---
name: cc-buyi-ui-refine
description: Claude 命令 /buyi:ui-refine 的 Codex 兼容入口。启动一轮 UI 细节打磨会话。按 4 阶段流程：收集上下文 → 现状分析 + 根因 → 给方案等审批 → 实施 + 视觉验证。规范见 ~/.claude/skills/buyi/ui-refine/SKILL.md
---

# /buyi:ui-refine → cc-buyi-ui-refine

1. 先执行只读检查：`python3 /Users/buyi/yongyue/skill/shared-skills/claude-commands/scripts/catalog.py check cc-buyi-ui-refine --cwd <当前工作目录>`。检查失败先解决来源/作用域问题，不执行原脚本。
2. 读取 [/Users/buyi/yongyue/skill/shared-skills/claude-commands/references/runtime.md](/Users/buyi/yongyue/skill/shared-skills/claude-commands/references/runtime.md)，按其工具映射、参数和失败处理规则解释来源。
3. 先确认实际依赖：Figma MCP/plugin connection。缺失时报告阻塞，不把该入口的存在说成工具已连接。
4. 读取 [来源快照](references/claude-source.md)，按本轮用户请求执行。原文相对引用的起点是 `/Users/buyi/.claude/commands/buyi`。

本入口只适配工作流文本。完整业务流程未在安装时执行；当前会话授权和仓库规则优先。
