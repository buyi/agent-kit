---
name: cc-codex-gpt-5-4-prompting
description: Claude 命令 /codex:gpt-5-4-prompting 的 Codex 兼容入口。Internal guidance for composing Codex and GPT-5.4 prompts for coding, review, diagnosis, and research tasks inside the Codex Claude Code plugin
---

# /codex:gpt-5-4-prompting → cc-codex-gpt-5-4-prompting

1. 先执行只读检查：`python3 /Users/buyi/yongyue/skill/shared-skills/claude-commands/scripts/catalog.py check cc-codex-gpt-5-4-prompting --cwd <当前工作目录>`。检查失败先解决来源/作用域问题，不执行原脚本。
2. 读取 [/Users/buyi/yongyue/skill/shared-skills/claude-commands/references/runtime.md](/Users/buyi/yongyue/skill/shared-skills/claude-commands/references/runtime.md)，按其工具映射、参数和失败处理规则解释来源。
3. 先确认实际依赖：original codex-companion CLI scripts; Claude-only gate flags do not port。缺失时报告阻塞，不把该入口的存在说成工具已连接。
4. 读取 [来源快照](references/claude-source.md)，按本轮用户请求执行。原文相对引用的起点是 `/Users/buyi/.claude/plugins/cache/openai-codex/codex/1.0.6/skills/gpt-5-4-prompting`。

原插件根目录：`/Users/buyi/.claude/plugins/cache/openai-codex/codex/1.0.6`。需要 named agent 时先检查此目录的 `agents/` 是否有对应提示词；它不代表 Codex 已注册同名 agent。

本入口只适配工作流文本。完整业务流程未在安装时执行；当前会话授权和仓库规则优先。
