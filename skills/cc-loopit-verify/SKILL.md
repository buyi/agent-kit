---
name: cc-loopit-verify
description: Claude 命令 /loopit-verify 的 Codex 兼容入口。用真机/模拟器验证 Loopit 图片与头像渲染（基于 SmartCachedImage 的 [imgchk] dev 日志 + scripts/verify-images.mjs 工具 + adb 遍历各场景路由）。触发：图片验收 / 真机验证图片 / 验证 SmartCachedImage / 头像加载 / over-fetch / 缓存命中 / Cookie-CF 403 风险排查 / loopit-verify / 遍历所有场景抓图片日志。
---

# /loopit-verify → cc-loopit-verify

1. 先执行只读检查：`python3 /Users/buyi/yongyue/skill/shared-skills/claude-commands/scripts/catalog.py check cc-loopit-verify --cwd <当前工作目录>`。检查失败先解决来源/作用域问题，不执行原脚本。
2. 读取 [/Users/buyi/yongyue/skill/shared-skills/claude-commands/references/runtime.md](/Users/buyi/yongyue/skill/shared-skills/claude-commands/references/runtime.md)，按其工具映射、参数和失败处理规则解释来源。
4. 读取 [来源快照](references/claude-source.md)，按本轮用户请求执行。原文相对引用的起点是 `/Users/buyi/.claude/skills/loopit-verify`。

本入口只适配工作流文本。完整业务流程未在安装时执行；当前会话授权和仓库规则优先。
