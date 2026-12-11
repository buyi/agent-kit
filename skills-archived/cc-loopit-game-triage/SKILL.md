---
name: cc-loopit-game-triage
description: Claude 命令 /loopit-game-triage 的 Codex 兼容入口。Use when triaging a Loopit AI-generated share game (share.loopit.me/game/(id)) that misbehaves on mobile but works on web — symptoms like 手机端点击无反应/黑屏/白屏/没画面/没人物舞动/没声音/只有声音/保存按钮失灵/replay不灵/打不开. Pulls the game's built bundle from S3, beautifies it, and root-causes the bug against a catalog of known failure patterns.
---

# /loopit-game-triage → cc-loopit-game-triage

1. 先执行只读检查：`python3 /Users/buyi/yongyue/skill/shared-skills/claude-commands/scripts/catalog.py check cc-loopit-game-triage --cwd <当前工作目录>`。检查失败先解决来源/作用域问题，不执行原脚本。
2. 读取 [/Users/buyi/yongyue/skill/shared-skills/claude-commands/references/runtime.md](/Users/buyi/yongyue/skill/shared-skills/claude-commands/references/runtime.md)，按其工具映射、参数和失败处理规则解释来源。
4. 读取 [来源快照](references/claude-source.md)，按本轮用户请求执行。原文相对引用的起点是 `/Users/buyi/.claude/skills/loopit-game-triage`。

本入口只适配工作流文本。完整业务流程未在安装时执行；当前会话授权和仓库规则优先。
