---
name: cc-buyi-figma-icon-strict-guide
description: Claude 命令 /buyi:figma-icon-strict 的 Codex 兼容入口。Strict variant of figma-mcp-restore. Same cross-platform layout (safe areas, full-width column, flex chrome, Hero cover) + Figma MCP extraction (§8 metadata geometry, naming rules), PLUS §10.5 hard rule — every icon / small vector must be exported from Figma as a static SVG and stored under assets/icons; bans third-party icon libraries (lucide / heroicons / material-symbols / fontawesome / feather / tabler / phosphor / bootstrap-icons / icon fonts), emoji-as-icon, hand-drawn approximations, and any leftover figma-alpha-api.s3.* / figma.com/* asset URLs in code. Ignore StatusBar and Tab Bar—do not implement on pages. Use for Figma URLs, design-to-code, or component extraction whenever icon source-of-truth must c
---

# /buyi:figma-icon-strict → cc-buyi-figma-icon-strict-guide

1. 先执行只读检查：`python3 /Users/buyi/yongyue/skill/shared-skills/claude-commands/scripts/catalog.py check cc-buyi-figma-icon-strict-guide --cwd <当前工作目录>`。检查失败先解决来源/作用域问题，不执行原脚本。
2. 读取 [/Users/buyi/yongyue/skill/shared-skills/claude-commands/references/runtime.md](/Users/buyi/yongyue/skill/shared-skills/claude-commands/references/runtime.md)，按其工具映射、参数和失败处理规则解释来源。
4. 读取 [来源快照](references/claude-source.md)，按本轮用户请求执行。原文相对引用的起点是 `/Users/buyi/.claude/skills/buyi/figma-icon-strict`。

本入口只适配工作流文本。完整业务流程未在安装时执行；当前会话授权和仓库规则优先。
