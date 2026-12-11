---
name: buyi:auto-loop
description: 自动循环执行任务直到达成验收标准。用户只需提供目标、验收标准、最大重试次数，agent 自主完成。
---

# Auto Loop - 自主循环执行

用户提供三个参数，agent 自动组装 prompt 并启动 Ralph 循环。

## 参数解析

从用户输入中提取（支持中英文）：

| 参数 | 说明 | 默认值 |
|------|------|--------|
| **目标 (goal)** | 要完成的任务描述 | 必填 |
| **验收标准 (criteria)** | 怎样算完成（可以是命令、检查点列表） | 必填 |
| **最大重试 (max)** | 最大循环次数 | 10 |

## 输入格式示例

```
/auto-loop
目标：修复 auth.ts 中的 token 刷新逻辑
验收标准：npm test 全部通过，无 TypeScript 错误
最大重试：5
```

或一行式：
```
/auto-loop 修复登录崩溃 | 验收：npx tsc --noEmit 无报错 && npm test 通过 | 重试：8
```

或纯自然语言（agent 自行提取）：
```
/auto-loop 帮我把所有 console.log 替换成 logger，跑 lint 没报错就算完成，最多试 3 次
```

## 执行流程

### Step 1: 解析用户意图

从用户消息中提取 goal、criteria、max。如果缺少必填项，**立即询问**，不要猜测。

### Step 2: 生成验证命令

根据 criteria 生成一条**可执行的验证命令**（shell command），用于每轮迭代结束时自动检查。

例如：
- "TypeScript 无报错" → `npx tsc --noEmit`
- "测试全部通过" → `npm test`
- "lint 无报错" → `npm run lint`
- 多条件用 `&&` 组合

如果验收标准无法用命令表达（如"代码可读性更好"），标记为 `MANUAL_CHECK`，每轮结束由 agent 自行判断。

### Step 3: 组装并启动循环

生成以下格式的 prompt，然后通过 Bash 调用 setup 脚本启动：

```bash
# 创建 .claude 目录（如不存在）
mkdir -p .claude

# 写入状态文件
cat > .claude/ralph-loop.local.md << 'STATEEOF'
---
active: true
iteration: 1
max_iterations: {MAX}
completion_promise: "LOOP_COMPLETE"
started_at: "{ISO_TIMESTAMP}"
---

## 目标
{GOAL}

## 验收标准
{CRITERIA}

## 验证命令
```
{VERIFY_CMD}
```

## 工作规则
1. 先阅读相关代码，理解现状
2. 做出修改
3. 运行验证命令检查结果
4. 如果验证通过，输出 <promise>LOOP_COMPLETE</promise>
5. 如果验证失败，分析原因，记录失败信息，然后**正常结束当前轮次**（不要输出 promise）
6. 每轮开头先检查上轮的修改和失败记录，避免重复同样的错误

## 进度追踪
每轮结束前，在工作目录写一个 `.claude/loop-progress.local.md`，记录：
- 当前轮次做了什么
- 验证结果（通过/失败）
- 失败原因分析
- 下轮计划

这样下一轮可以直接读取，不走弯路。
STATEEOF
```

### Step 4: 输出启动确认

告诉用户：
```
Loop 已启动:
- 目标: {GOAL}
- 验收: {CRITERIA}
- 验证命令: {VERIFY_CMD}
- 最大轮次: {MAX}
- 取消: /cancel-ralph
```

然后**立即开始第一轮工作**（读代码 → 修改 → 验证）。

## 关键规则

- **不要空转**：每轮必须有实质性修改，不能只是重复读代码
- **不要死循环同一个错误**：如果连续 2 轮在同一个点失败，换个思路
- **进度文件是命脉**：`.claude/loop-progress.local.md` 让下一轮知道上轮做了什么
- **验证通过才输出 promise**：绝对不能在验证未通过时声称完成
