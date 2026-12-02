---
name: cc-buyi-im-heal-guide
description: Claude 命令 /buyi:im-heal 的 Codex 兼容入口。native-im 自愈 loop（交互档 A）。跑 E2E case → 发现问题 → 定根因 → 改 native-im 源码 → 重装复跑，直到绿或止损。改工作区+跑绿即止，diff 给人过目，绝不 commit。触发：native-im 自愈 / im heal / 跑 im case 自己修 / 修到绿。
---

# /buyi:im-heal → cc-buyi-im-heal-guide

1. 先执行只读检查：`python3 /Users/buyi/yongyue/skill/shared-skills/claude-commands/scripts/catalog.py check cc-buyi-im-heal-guide --cwd <当前工作目录>`。检查失败先解决来源/作用域问题，不执行原脚本。
2. 读取 [/Users/buyi/yongyue/skill/shared-skills/claude-commands/references/runtime.md](/Users/buyi/yongyue/skill/shared-skills/claude-commands/references/runtime.md)，按其工具映射、参数和失败处理规则解释来源。
4. 读取 [来源快照](references/claude-source.md)，按本轮用户请求执行。原文相对引用的起点是 `/Users/buyi/.claude/skills/buyi/im-heal`。

本入口只适配工作流文本。完整业务流程未在安装时执行；当前会话授权和仓库规则优先。
