---
name: lib-select
description: Use when selecting third-party libraries, comparing tech solutions, or making technology decisions
---

# 三方库选型

## Workflow
1. 明确需求（要解决什么问题）
2. 列出候选库（3-5 个）
3. 对比评估
4. 给出推荐

## 评估维度

| 维度 | 权重 | 检查点 |
|------|------|--------|
| 活跃度 | 高 | GitHub stars、最近更新、issue 响应 |
| 文档质量 | 高 | 是否完整、有无中文 |
| 包大小 | 中 | bundle size、tree-shaking |
| 类型支持 | 中 | TypeScript 支持 |
| 社区生态 | 中 | 插件、周边工具 |
| 学习曲线 | 低 | 上手难度 |

## Output Format

**需求**: [需求描述]

| 库名 | Stars | 包大小 | TS支持 | 推荐度 |
|------|-------|--------|--------|--------|
| xxx  | xxx   | xxx    | ✅/❌  | ⭐⭐⭐ |

**推荐**: [库名]
**理由**: [1-2 句话]
