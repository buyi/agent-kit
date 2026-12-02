---
name: cc-loopit-ui-ux-reviewer
description: Claude 命令 /ui-ux-reviewer 的 Codex 兼容入口。仅在 Loopit 项目中使用。UI 视觉 + UX 交互整套验收。默认两域全跑，按关键词可只跑其一。覆盖：视觉（配色/字体/图标/按钮样式/排版/插画/品牌视觉/控件外观/留白/色彩层级/质感/皮肤主题）、UX（页面跳转/手势/点击反馈/流程动线/弹窗逻辑/加载状态/报错提示/导航/滑动/功能步骤）、整套（UI 审查 / UI 验收 / 还原度 / 像 Figma 吗 / 做得对不对）。中英文模糊措辞都命中：visual check / visual diff / pixel diff / interaction test / behavior verification / ux audit / design fidelity。判断不准就触发。
---

# /ui-ux-reviewer → cc-loopit-ui-ux-reviewer

1. 先执行只读检查：`python3 /Users/buyi/yongyue/skill/shared-skills/claude-commands/scripts/catalog.py check cc-loopit-ui-ux-reviewer --cwd <当前工作目录>`。检查失败先解决来源/作用域问题，不执行原脚本。
2. 读取 [/Users/buyi/yongyue/skill/shared-skills/claude-commands/references/runtime.md](/Users/buyi/yongyue/skill/shared-skills/claude-commands/references/runtime.md)，按其工具映射、参数和失败处理规则解释来源。
3. 先确认实际依赖：Figma MCP/plugin connection。缺失时报告阻塞，不把该入口的存在说成工具已连接。
4. 读取 [来源快照](references/claude-source.md)，按本轮用户请求执行。原文相对引用的起点是 `/Users/buyi/yongyue/leap_loopit_rn/.claude/skills/ui-ux-reviewer`。

项目范围：`/Users/buyi/yongyue/leap_loopit_rn` 及经核实属于它的 Git worktree。

本入口只适配工作流文本。完整业务流程未在安装时执行；当前会话授权和仓库规则优先。
