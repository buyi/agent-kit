---
description: Figma 图标严格模式 — 在 figma-mcp-restore 的全套布局/MCP/命名规则之上，强制 §10.5：所有 icon 必须从 Figma 导出为静态 SVG 落盘到 assets/icons/，禁止 lucide / heroicons / material-symbols / fontawesome / feather / tabler / phosphor / bootstrap-icons / icon font / emoji 代替 / 手写近似 SVG / 残留 figma-alpha-api.s3.* 临时 URL。
---

# Figma Icon Strict

读取并严格遵循规则正文：

**源文件**：`/Users/buyi/.claude/skills/buyi/figma-icon-strict/SKILL.md`

执行步骤：
1. 用 Read 工具读取上面源文件的完整内容
2. 按其中的 §1–§10 条款处理 Figma 链接 / nodeId / 设计稿落地需求
3. **§10.5 是本命令的硬约束**：
   - 任何 icon / 小矢量必须从 Figma 导出为静态 SVG → 落盘 `assets/icons/{kebab-name}.svg`
   - asset URL 约 7 天过期 → 必须**立即下载**，不得在代码里残留 `figma-alpha-api.s3.*` / `figma.com/...` 临时 URL
   - **绝不**引入第三方 icon 库 / icon font / emoji 代替 / 手写"近似" SVG
   - 导出失败时按 §10.5.5 插入 TODO 占位 + 显式列出缺失项供用户核对，**不得**偷换为 lucide 等
4. 附加常规检查：StatusBar / Tab Bar 不在页面实现（§10.3），图层名标注未命中关键词表时显式列推断项（§10.4）

任意额外上下文 / Figma URL / nodeId 在调用后附带即可。
