---
name: cc-loopit-global-motion-rules
description: Claude 命令 /loopit-global-motion-rules 的 Codex 兼容入口。仅在 Loopit 项目中使用。用于 Loopit RN 项目中任何动效、全局动效规则、动画曲线、动画时长、页面侧拉/返回、push/pop、底部面板、半屏面板、bottom sheet、gorhom sheet、弹窗、确认弹窗、alert/dialog、权限引导、Toast/轻提示、popover/气泡、tab 切换、底 tab 反馈、reduceMotion、motion token、motion adapter 的设计、实现、迁移或 review。输出与说明必须使用中文，英文术语只作为代码/API alias。
---

# /loopit-global-motion-rules → cc-loopit-global-motion-rules

1. 先执行只读检查：`python3 /Users/buyi/yongyue/skill/shared-skills/claude-commands/scripts/catalog.py check cc-loopit-global-motion-rules --cwd <当前工作目录>`。检查失败先解决来源/作用域问题，不执行原脚本。
2. 读取 [/Users/buyi/yongyue/skill/shared-skills/claude-commands/references/runtime.md](/Users/buyi/yongyue/skill/shared-skills/claude-commands/references/runtime.md)，按其工具映射、参数和失败处理规则解释来源。
4. 读取 [来源快照](references/claude-source.md)，按本轮用户请求执行。原文相对引用的起点是 `/Users/buyi/yongyue/leap_loopit_rn/.claude/skills/loopit-global-motion-rules`。

项目范围：`/Users/buyi/yongyue/leap_loopit_rn` 及经核实属于它的 Git worktree。

本入口只适配工作流文本。完整业务流程未在安装时执行；当前会话授权和仓库规则优先。
