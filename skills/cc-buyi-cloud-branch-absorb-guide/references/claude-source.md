---
name: cloud-branch-absorb
description: Use when pulling a Claude Code cloud-generated branch to locally review, critically evaluate, and selectively redevelop. Triggers on keywords like "cloud branch", "absorb", "redevelop", "review cloud implementation", "辩证吸收", "云端分支".
---

# Cloud Branch Absorb — 云端实现辩证吸收

## Overview

云端 Claude Code 生成的代码是**设计草稿**，不是最终实现。本地需要：审查设计意图 → 评估每个文件 → 保留精华 / 重写问题部分 → 产出生产级代码。

## When to Use

- 拉取了一个 `claude/xxx` 云端分支
- 需要把云端实现选择性融入本地代码
- 不想盲目 merge，要辩证性吸收

## Core Workflow

```dot
digraph absorb {
  rankdir=TB;
  "1. Fetch & Analyze" -> "2. Design Review";
  "2. Design Review" -> "3. File-by-File Triage";
  "3. File-by-File Triage" -> "4. Redevelop";
  "4. Redevelop" -> "5. Verify & Cleanup";
}
```

### Step 1: Fetch & Analyze

```bash
git fetch origin <branch>
git log origin/<branch> --oneline -10
git diff dev...origin/<branch> --stat
```

Output: 文件列表 + commit 历史，了解改动范围。

### Step 2: Design Review

找 PLAN.md 或 commit message 中的设计文档，回答：

| 问题 | 判断 |
|------|------|
| 核心设计思路是否合理？ | 一个字段 vs 多个字段、状态机是否过度设计 |
| 文件拆分是否合理？ | 粒度太细/太粗 |
| 与现有架构是否一致？ | store 模式、命名规范、目录结构 |
| 有无遗漏场景？ | 边界条件、错误处理 |

**产出**：设计层面的 Keep / Modify / Reject 决策。

### Step 3: File-by-File Triage

对每个新增/修改文件做三分类：

| 分类 | 含义 | 动作 |
|------|------|------|
| **Keep** | 质量好，符合项目规范 | 直接采用或微调 |
| **Rework** | 思路对但实现有问题 | 保留接口设计，重写实现 |
| **Drop** | 不需要或设计错误 | 不采用，可能需要替代方案 |

**产出**：Triage 表格，每个文件一行，附理由。

### Step 4: Redevelop

按 Triage 结果执行：

- **Keep 文件**：checkout 到本地，检查 import 路径和命名规范
- **Rework 文件**：在本地从零写，参考云端的接口定义和数据流
- **Drop 文件**：确认不影响其他文件的依赖

关键原则：
- **不要 cherry-pick 整个 commit**，逐文件处理
- **先写被依赖的文件**（store → service → component）
- **每写完一个模块就验证**，不要最后才测

### Step 5: Verify & Cleanup

- 确认无遗留的云端代码（PLAN.md 等不该上线的文件）
- 运行构建验证
- Review 最终 diff

## Common Cloud Code Issues

| 问题 | 表现 | 处理 |
|------|------|------|
| 过度设计 | 简单功能拆 5+ 文件 | 合并到合理粒度 |
| 命名不一致 | 不符合项目约定 | 改为项目规范 |
| Mock 残留 | `// TODO: 替换为真实 API` | 接入真实实现或标注清楚 |
| 样式硬编码 | 魔法数字、颜色不走主题 | 使用项目 design tokens |
| 缺少错误处理 | 只有 happy path | 补充边界处理 |
| PLAN.md 混入 | 设计文档提交到代码里 | 移除或移到 doc 目录 |

## Quick Reference

```bash
# 查看云端分支全部改动
git diff dev...origin/<branch>

# 只拉单个文件到本地
git show origin/<branch>:path/to/file > path/to/file

# 对比单个文件
git diff dev...origin/<branch> -- path/to/file
```
