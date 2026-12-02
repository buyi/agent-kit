---
name: loopit-refactor-context
description: Use when doing any Loopit technical refactoring, migration, architecture work, or KMP development. Must load project docs before making decisions. Triggers on keywords like loopit, KMP, refactor, migrate, native rewrite, bridge, flavor, overseas, inland.
---

# Loopit Refactor Context

## Overview

Loopit 正在从 React Native 全面重写为 KMP 原生应用。所有技术决策必须参考项目文档，确保一致性。

## When to Use

- 任何 Loopit 项目的技术重构、迁移、架构设计
- KMP shared 模块开发
- Android/iOS 原生模块开发
- Bridge 协议设计与实现
- 依赖选型、flavor 配置
- 页面迁移、功能对等验证

## Required: Load Context First

在开始任何实质工作之前，**必须先读取以下文档**：

```
/Users/buyi/yongyue/newer/doc/
├── TECH_SPEC.md                                    # 技术规格（架构、页面清单、Bridge、API、排期）
├── RN_DEPENDENCIES_AUDIT.md                        # RN 依赖全量审计（迁移对照表）
└── 2026-02-14-loopit-native-architecture-design.md # 架构设计决策记录
```

**读取方式：** 用 Read 工具读取相关文档，根据当前任务选择需要的文档。

| 任务类型 | 必读文档 |
|---------|---------|
| 架构决策 | TECH_SPEC.md + architecture-design.md |
| 依赖选型 | RN_DEPENDENCIES_AUDIT.md |
| 页面开发 | TECH_SPEC.md（3.1 页面清单 + 4.7 导航架构） |
| Bridge 开发 | TECH_SPEC.md（4.5 Bridge 模块 + 6.1 协议规范） |
| flavor 配置 | TECH_SPEC.md（4.8 双区架构）+ RN_DEPENDENCIES_AUDIT.md |
| KMP shared 层 | TECH_SPEC.md（4.4 模块结构）+ architecture-design.md |

## Key Decisions (Quick Reference)

| 决策项 | 结论 |
|--------|------|
| Android UI | XML + ViewBinding (NOT Compose) |
| iOS UI | UIKit (NOT SwiftUI) |
| 共享逻辑 | KMP shared 模块 |
| 网络 | Ktor Client (KMP) |
| 序列化 | kotlinx.serialization |
| DI (Android) | Hilt |
| DI (KMP) | Koin |
| 导航 (Android) | Fragment Navigation |
| 列表 (Android) | RecyclerView |
| 图片 (Android) | Glide |
| 日志 | Napier (KMP) |
| 双 flavor | overseas (com.seedleap.loopit) + inland (com.seedleap.loopit.cn) |

## Project Paths

| 路径 | 说明 |
|------|------|
| `~/yongyue/newer/doc/` | 重构文档（本 skill 的核心参考） |
| `~/yongyue/newer/Loopit_KMP/` | KMP 新项目 |
| `~/yongyue/newer/loopit_android/` | Android 原生实验项目 |
| `~/yongyue/leap_loopit_rn/` | 海外 RN 项目 (dev 分支) |
| `~/yongyue/leap_loopit_rn_zh/` | 国内 RN 项目 (dev 分支) |

## Common Mistakes

- 做技术决策前没读文档，导致选型与已有决策冲突
- 忘记区分 overseas/inland flavor 的差异
- 把国内专有 SDK 放到了 shared 或 overseas 里
- Bridge 协议改动没参考 TECH_SPEC 6.1 的规范
