---
description: 将当前对话中的踩坑经验沉淀到 /Users/buyi/yongyue/memory/pitfalls，按 card/playbook/index 结构写入。适用于 Codex、Claude Code、本机环境、IDE、shell、移动构建、agent 协作流程等可复用经验。
---

# Pitfall Capture

把当前对话或用户提供的现象沉淀到踩坑知识库：

```text
/Users/buyi/yongyue/memory/pitfalls
```

## 触发方式

- `/pitfall`：根据当前上下文判断要沉淀什么。
- `/pitfall <一句话>`：把参数作为坑的标题或主题。
- 用户说"记一下"、"沉淀一下"、"踩坑记录"时，也按本流程执行。

## 执行步骤

### 1. 判断类型

先判断该内容属于哪类：

- 具体坑：写入 `cards/`
- 可复用流程：写入 `playbooks/`
- 项目或机器聚合：更新 `projects/`
- 信息不足：先写入 `inbox.md`，或向用户补问一个关键问题

一个具体坑优先写 `cards/`。如果解决步骤以后会重复用，再补一个 `playbooks/`。

### 2. 写 card

路径格式：

```text
/Users/buyi/yongyue/memory/pitfalls/cards/YYYY-MM-short-slug.md
```

模板：

```markdown
# Short Title

## Symptom

## Context

## Root Cause

## Fix

## Verification

## Prevention

## Keywords
```

要求：

- 写清精确报错、路径、命令、版本、日期。
- 根因要写机制，不只写现象。
- 验证要写真实执行过或应执行的检查。
- 防复发要写下次 agent 应该怎么处理。

### 3. 写 playbook

如果有固定可复用 SOP，写入：

```text
/Users/buyi/yongyue/memory/pitfalls/playbooks/<short-slug>.md
```

模板：

```markdown
# Playbook Title

## When To Use

## Procedure

## Verification

## Notes
```

### 4. 更新索引

每次新增 card 或 playbook 后，必须更新：

```text
/Users/buyi/yongyue/memory/pitfalls/INDEX.md
```

必要时更新：

```text
/Users/buyi/yongyue/memory/pitfalls/TAGS.md
/Users/buyi/yongyue/memory/pitfalls/projects/<project-or-machine>.md
```

### 5. 安全规则

绝不写入：

- token、cookie、authorization header
- 私钥、证书、keystore 密码
- Clerk JWT、GitHub token、npm token、Sentry token
- 未脱敏的服务密钥或完整敏感日志

如果原始材料含敏感信息，只保留脱敏后的后缀、hash、枚举状态或泛化描述。

### 6. 回复用户

完成后只报告：

- 新增/更新了哪些文件
- 关键标题
- 是否还需要补充信息

保持简短，不要贴整篇文档。
