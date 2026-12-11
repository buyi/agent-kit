---
name: cc-synced-google-workspace
description: 'Claude 命令 /synced:21f7bd10-1532-4939-a093-14d4e9383901_4c929cc9-e1e7-448c-b44f-709327cfefd0:google-workspace 的 Codex 兼容入口。Read this before the first Google Drive, Docs, Sheets or Slides connector call whenever the task creates or changes a Google file. Use this skill whenever the user wants to create or change a Google Doc, Sheet or Slides file in their Google Drive. Triggers include: a request that names Google Docs, Sheets, Slides or Drive and asks to make, edit, format, copy or rename a file; a docs.google.com link with a request to change that file, even a one-line fix or suggested edits; and any follow-up change to a Google file from earlier in the chat, even "change it" or "add a tab". Includes helper scripts for document positions, cell ranges and slide layout. However, if the user asks for a doc, deck or spreadsheet withou'
---

# /synced:21f7bd10-1532-4939-a093-14d4e9383901_4c929cc9-e1e7-448c-b44f-709327cfefd0:google-workspace → cc-synced-google-workspace

1. 先执行只读检查：`python3 /Users/buyi/yongyue/skill/shared-skills/claude-commands/scripts/catalog.py check cc-synced-google-workspace --cwd <当前工作目录>`。检查失败先解决来源/作用域问题，不执行原脚本。
2. 读取 [/Users/buyi/yongyue/skill/shared-skills/claude-commands/references/runtime.md](/Users/buyi/yongyue/skill/shared-skills/claude-commands/references/runtime.md)，按其工具映射、参数和失败处理规则解释来源。
3. 先确认实际依赖：Google Workspace connector or reviewed local CLI。缺失时报告阻塞，不把该入口的存在说成工具已连接。
4. 读取 [来源快照](references/claude-source.md)，按本轮用户请求执行。原文相对引用的起点是 `/Users/buyi/.claude/skills/synced/21f7bd10-1532-4939-a093-14d4e9383901_4c929cc9-e1e7-448c-b44f-709327cfefd0/google-workspace`。

本入口只适配工作流文本。完整业务流程未在安装时执行；当前会话授权和仓库规则优先。
