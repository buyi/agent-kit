---
name: ui-ux-reviewer
description: UI 视觉 + UX 交互整套验收。默认两域全跑，按关键词可只跑其一。覆盖：视觉（配色/字体/图标/按钮样式/排版/插画/品牌视觉/控件外观/留白/色彩层级/质感/皮肤主题）、UX（页面跳转/手势/点击反馈/流程动线/弹窗逻辑/加载状态/报错提示/导航/滑动/功能步骤）、整套（UI 审查 / UI 验收 / 还原度 / 像 Figma 吗 / 做得对不对）。中英文模糊措辞都命中：visual check / visual diff / pixel diff / interaction test / behavior verification / ux audit / design fidelity。判断不准就触发。
---

# UI/UX 验收审计

## 模式选择

接到验收请求 → 按关键词选模式：

| 用户意图 | 跑什么 |
|---|---|
| **仅视觉**（说"配色 / 字体 / 图标 / 排版 / 视觉走查 / 像 Figma 吗 / pixel diff"等）| 视觉档（资源 + 样式 + 像素，详见 `references/visual-check.md`）|
| **仅 UX**（说"流程 / 弹窗 / 加载 / 导航 / 跳转 / 交互 / behavior"等）| UX 档（交互 + 状态 + 动画，详见 `references/ux-check.md`）|
| **整套 / 模糊措辞 / 默认**（说"UI 审查 / UI 验收 / 还原度"等）| **两域都跑** |

## 流程（5 步）

1. **改动范围**（按优先级，**取最高可用源**）：
   - 用户明确要求（"验收 X 组件 / 路径"）> `git diff origin/dev...HEAD --name-only` 过滤 UI（`src/components/**.tsx` `src/features/**.tsx` `app/**.tsx` `assets/**`）> 本会话 Edit/Write log
   - **不分组件群**，全 UI 改动作为一个整体
2. **Figma 引用**：会话内 URL/nodeId > 记忆系统 > 问用户。**找不到就停，不许猜**。然后 `mcp__plugin_figma_figma__get_design_context` + `get_metadata`。
3. **跑选定模式**（**所有档并行执行，一次消息发出全部工具调用**）：
   - 视觉档 — 详见 `references/visual-check.md`。**强制**用 `get_design_context` 拉设计稿样式值(颜色/字号/字重/letterSpacing/间距/圆角/边框等),建表逐项对比代码,禁止肉眼判"接近"。报告附样式值表;任一未授权不一致 = ❌、视觉子分封顶 89%。
   - UX 档 — 详见 `references/ux-check.md`
4. **报告 + 评分** — 公式 / 权重 / 决策门控详见 `references/scoring-and-decision.md`
5. **自动修复**（最终分 < 90%）：
   - 资源 ❌ 用 Figma raw export 覆盖
   - 样式 ❌ `Edit` .tsx 改 Figma 字面值
   - 像素 ❌ 跟资源/样式联动
   - 动画检查 ❌ `Edit` 调 spring 参数 / 加 useReducedMotion
   - **交互 ❌ 不自动改业务逻辑，只报警让用户排查**

   修完**复跑校验**生成二次报告。

## 链入下游

- **最终分 ≥ 96%** → 自动调 `ui-design-handoff` 走截图 + 录像 + 飞书推送
- **90 ≤ 最终分 < 96** → 仅出报告，等用户确认
- **最终分 < 90** → 走第 5 步 auto-fix
- **任一档跳过**（无设备 / Figma 拉不到 / 脚本未实现）→ 该档不参与；剩余权重重分配；推送时卡片注明（如"Android: skipped — no device"）

## 纪律

- **视觉以设计稿样式值逐项比对为准,不许肉眼判"接近"**(做法见流程第 3 步)。
- **动态/交互态也要验视觉**:聚焦/失焦、键盘起/收、push-pop 转场后都复测对齐(视觉错乱常只在交互后出现)。
- 找不到 Figma 引用就停，**不许猜 nodeId**。
- 用户授权偏差按 ✅ 计（避免把刻意调整当 bug 反复修）。
- Figma 导出和模拟器截图同 dpr（Figma 3x ↔ iPhone @3x）。
- 模拟器没 booted / 目标 UI 不在前台 / AX 树无 label → 停下让用户先到达页面。
- 工具缺失给安装命令立即退出：`brew install imagemagick jq`、`pipx install fb-idb` + `brew install facebook/fb/idb-companion`。
- 自动修复后必须复跑。

## 详细参考（按需读）

- `references/visual-check.md` — 视觉档三档对比的具体做法（资源 SVG diff / 样式属性对照 / 像素 magick compare）
- `references/ux-check.md` — UX 档三档对比（交互 spec 执行 / 状态比对 / 动画质量规则）
- `references/scoring-and-decision.md` — 评分公式、权重分配、模式决策表、报告输出模板

## 工具

- `scripts/crop-by-label.sh` — 按 testID/AXIdentifier 或 AXLabel 裁剪模拟器截图
- `scripts/diff.sh` — magick compare 像素差异（fuzz 容差）
- `scripts/run-interaction-spec.sh` — 跑交互规约（双平台，支持显式 testID/AXIdentifier 原语）

## spec 文件位置

```
.claude/skills/ui-ux-reviewer/specs/
└── <Component>.interactions.json   (业务侧维护，进 git 团队共享)
```

写 spec 详见 `references/ux-check.md`。
