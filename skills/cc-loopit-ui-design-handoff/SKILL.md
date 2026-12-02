---
name: cc-loopit-ui-design-handoff
description: Claude 命令 /ui-design-handoff 的 Codex 兼容入口。仅在 Loopit 项目中使用。视觉验收 + 双平台截图 + 录像 + 飞书推送给设计师。手动触发命中视觉验收/设计验收/发设计师/给设计/还原度达标/通过验收/handoff/visual acceptance/send to designer 等关键词；自动触发由 ui-fidelity-check 评分 ≥96% 时链入。判断不准就触发。
---

# /ui-design-handoff → cc-loopit-ui-design-handoff

1. 先执行只读检查：`python3 /Users/buyi/yongyue/skill/shared-skills/claude-commands/scripts/catalog.py check cc-loopit-ui-design-handoff --cwd <当前工作目录>`。检查失败先解决来源/作用域问题，不执行原脚本。
2. 读取 [/Users/buyi/yongyue/skill/shared-skills/claude-commands/references/runtime.md](/Users/buyi/yongyue/skill/shared-skills/claude-commands/references/runtime.md)，按其工具映射、参数和失败处理规则解释来源。
4. 读取 [来源快照](references/claude-source.md)，按本轮用户请求执行。原文相对引用的起点是 `/Users/buyi/yongyue/leap_loopit_rn/.claude/skills/ui-design-handoff`。

项目范围：`/Users/buyi/yongyue/leap_loopit_rn` 及经核实属于它的 Git worktree。

本入口只适配工作流文本。完整业务流程未在安装时执行；当前会话授权和仓库规则优先。
