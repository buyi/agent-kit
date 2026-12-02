---
name: loopit-global-motion-rules
description: 用于 Loopit RN 项目中任何动效、全局动效规则、动画曲线、动画时长、页面侧拉/返回、push/pop、底部面板、半屏面板、bottom sheet、gorhom sheet、弹窗、确认弹窗、alert/dialog、权限引导、Toast/轻提示、popover/气泡、tab 切换、底 tab 反馈、reduceMotion、motion token、motion adapter 的设计、实现、迁移或 review。输出与说明必须使用中文，英文术语只作为代码/API alias。
---

# Loopit 全局动效规则入口

这是 Claude 的项目级触发入口，不是完整规则源。完整规则只维护在 `docs/skills/loopit_global_motion_rules.md`。

## 必须执行

1. 先读取 `docs/skills/loopit_global_motion_rules.md`。
2. 按其中的 surface 分类、MotionType / Phase、owner、primitive / adapter、reduceMotion 规则执行。
3. 对用户输出、方案、review 结论必须使用中文。
4. 不要在本文件复制完整规则；需要改规则时只改 canonical 文档。

## 快速边界

- Claude skill entry: `.claude/skills/loopit-global-motion-rules/SKILL.md`
- Canonical rule: `docs/skills/loopit_global_motion_rules.md`
- Runtime rule source: `src/core/motion`
