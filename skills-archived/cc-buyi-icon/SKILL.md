---
name: cc-buyi-icon
description: Claude 命令 /buyi:icon 的 Codex 兼容入口。Figma 图标严格模式 — 在 figma-mcp-restore 的全套布局/MCP/命名规则之上，强制 §10.5：所有 icon 必须从 Figma 导出为静态 SVG 落盘到 assets/icons/，禁止 lucide / heroicons / material-symbols / fontawesome / feather / tabler / phosphor / bootstrap-icons / icon font / emoji 代替 / 手写近似 SVG / 残留 figma-alpha-api.s3.* 临时 URL。
---

# /buyi:icon → cc-buyi-icon

1. 先执行只读检查：`python3 /Users/buyi/yongyue/skill/shared-skills/claude-commands/scripts/catalog.py check cc-buyi-icon --cwd <当前工作目录>`。检查失败先解决来源/作用域问题，不执行原脚本。
2. 读取 [/Users/buyi/yongyue/skill/shared-skills/claude-commands/references/runtime.md](/Users/buyi/yongyue/skill/shared-skills/claude-commands/references/runtime.md)，按其工具映射、参数和失败处理规则解释来源。
4. 读取 [来源快照](references/claude-source.md)，按本轮用户请求执行。原文相对引用的起点是 `/Users/buyi/.claude/commands/buyi`。

本入口只适配工作流文本。完整业务流程未在安装时执行；当前会话授权和仓库规则优先。
