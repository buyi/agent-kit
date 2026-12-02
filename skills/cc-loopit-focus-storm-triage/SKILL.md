---
name: cc-loopit-focus-storm-triage
description: Claude 命令 /loopit-focus-storm-triage 的 Codex 兼容入口。通用「起火/灭火」native 日志抓取-分析闭环，双端各用自己工具抓（android=adb logcat / ios-sim=simctl log stream / ios-device=idevicesyslog），灭火后针对当前对话上下文里的问题分析日志。触发：起火（开始后台抓日志）/ 灭火（停止并分析）/ 点击没反应 / 点不开大图 / 白屏黑屏 / 莫名刷新 / 周期性 pause resume / onHostPause onHostResume 反复 / appState 反复 active background / freeze thaw 风暴 / 谁抢焦点 focus storm / GrantPermissionsActivity / getUserMedia 权限循环 / 抓 iOS 真机日志 / 抓 logcat / loopit-focus-storm-triage。
---

# /loopit-focus-storm-triage → cc-loopit-focus-storm-triage

1. 先执行只读检查：`python3 /Users/buyi/yongyue/skill/shared-skills/claude-commands/scripts/catalog.py check cc-loopit-focus-storm-triage --cwd <当前工作目录>`。检查失败先解决来源/作用域问题，不执行原脚本。
2. 读取 [/Users/buyi/yongyue/skill/shared-skills/claude-commands/references/runtime.md](/Users/buyi/yongyue/skill/shared-skills/claude-commands/references/runtime.md)，按其工具映射、参数和失败处理规则解释来源。
4. 读取 [来源快照](references/claude-source.md)，按本轮用户请求执行。原文相对引用的起点是 `/Users/buyi/.claude/skills/loopit-focus-storm-triage`。

本入口只适配工作流文本。完整业务流程未在安装时执行；当前会话授权和仓库规则优先。
