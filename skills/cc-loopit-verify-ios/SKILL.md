---
name: cc-loopit-verify-ios
description: Claude 命令 /loopit-verify-ios 的 Codex 兼容入口。用 iOS 模拟器/真机验证 Loopit 图片与头像渲染（SmartCachedImage 的 [imgchk] dev 日志 + scripts/verify-images.mjs + xcrun simctl 遍历各场景路由）。Android 版走 loopit-verify。触发：iOS 图片验收 / iOS 真机验证图片 / 模拟器验证 SmartCachedImage / simctl 抓图片日志 / loopit-verify-ios。
---

# /loopit-verify-ios → cc-loopit-verify-ios

1. 先执行只读检查：`python3 /Users/buyi/yongyue/skill/shared-skills/claude-commands/scripts/catalog.py check cc-loopit-verify-ios --cwd <当前工作目录>`。检查失败先解决来源/作用域问题，不执行原脚本。
2. 读取 [/Users/buyi/yongyue/skill/shared-skills/claude-commands/references/runtime.md](/Users/buyi/yongyue/skill/shared-skills/claude-commands/references/runtime.md)，按其工具映射、参数和失败处理规则解释来源。
4. 读取 [来源快照](references/claude-source.md)，按本轮用户请求执行。原文相对引用的起点是 `/Users/buyi/.claude/skills/loopit-verify-ios`。

本入口只适配工作流文本。完整业务流程未在安装时执行；当前会话授权和仓库规则优先。
