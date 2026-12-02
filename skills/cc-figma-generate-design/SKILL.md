---
name: cc-figma-generate-design
description: 'Claude 命令 /figma:figma-generate-design 的 Codex 兼容入口。Use this skill alongside figma-use when the task involves translating an application page, view, or multi-section layout into Figma. Triggers: ''write to Figma'', ''create in Figma from code'', ''push page to Figma'', ''take this app/page and build it in Figma'', ''create a screen'', ''build a landing page in Figma'', ''update the Figma screen to match code'', ''convert this modal/dialog/drawer/panel to Figma''. This is the preferred workflow skill whenever the user wants to build or update a full page, modal, dialog, drawer, sidebar, panel, or any composed multi-section view in Figma from code or a description. Discovers design system components, variables, and styles from Code Connect files, existing screens, and library sea'
---

# /figma:figma-generate-design → cc-figma-generate-design

1. 先执行只读检查：`python3 /Users/buyi/yongyue/skill/shared-skills/claude-commands/scripts/catalog.py check cc-figma-generate-design --cwd <当前工作目录>`。检查失败先解决来源/作用域问题，不执行原脚本。
2. 读取 [/Users/buyi/yongyue/skill/shared-skills/claude-commands/references/runtime.md](/Users/buyi/yongyue/skill/shared-skills/claude-commands/references/runtime.md)，按其工具映射、参数和失败处理规则解释来源。
3. 先确认实际依赖：Figma MCP/plugin connection。缺失时报告阻塞，不把该入口的存在说成工具已连接。
4. 读取 [来源快照](references/claude-source.md)，按本轮用户请求执行。原文相对引用的起点是 `/Users/buyi/.claude/plugins/cache/claude-plugins-official/figma/2.2.111/skills/figma-generate-design`。

原插件根目录：`/Users/buyi/.claude/plugins/cache/claude-plugins-official/figma/2.2.111`。需要 named agent 时先检查此目录的 `agents/` 是否有对应提示词；它不代表 Codex 已注册同名 agent。

本入口只适配工作流文本。完整业务流程未在安装时执行；当前会话授权和仓库规则优先。
