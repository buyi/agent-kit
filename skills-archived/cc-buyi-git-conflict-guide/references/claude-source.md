---
name: git-conflict
description: Use when resolving git merge conflicts, PR has conflicts, or need to sync feature branch with main/dev
---

# Git 冲突解决

## 场景
- PR 显示有冲突无法合并
- feature/bugfix 分支落后于 main/dev
- 需要同步最新代码并解决冲突

## Workflow

```
┌─────────────────────────────────────────────────┐
│  1. 确认当前状态                                  │
│     git status / git branch                     │
└─────────────────────────────────────────────────┘
                      │
                      ▼
┌─────────────────────────────────────────────────┐
│  2. 保存当前工作                                  │
│     git stash (如有未提交的修改)                  │
└─────────────────────────────────────────────────┘
                      │
                      ▼
┌─────────────────────────────────────────────────┐
│  3. 更新目标分支                                  │
│     git fetch origin                            │
│     git checkout main && git pull               │
└─────────────────────────────────────────────────┘
                      │
                      ▼
┌─────────────────────────────────────────────────┐
│  4. 回到功能分支，合并/变基                        │
│     git checkout feature-xxx                    │
│     git merge main  或  git rebase main         │
└─────────────────────────────────────────────────┘
                      │
                      ▼
┌─────────────────────────────────────────────────┐
│  5. 解决冲突                                     │
│     编辑冲突文件 → git add → 继续                 │
└─────────────────────────────────────────────────┘
                      │
                      ▼
┌─────────────────────────────────────────────────┐
│  6. 验证                                         │
│     编译通过 + 功能测试正常                        │
└─────────────────────────────────────────────────┘
                      │
                      ▼
┌─────────────────────────────────────────────────┐
│  7. 推送更新                                     │
│     git push (merge) 或 git push -f (rebase)    │
└─────────────────────────────────────────────────┘
```

## 命令速查

### 方式一：Merge（推荐，保留历史）

```bash
# 1. 确认当前分支
git branch
git status

# 2. 保存未提交的修改（如有）
git stash

# 3. 更新目标分支
git fetch origin
git checkout main
git pull origin main

# 4. 回到功能分支，合并
git checkout feature/xxx
git merge main

# 5. 解决冲突（如有）
# 编辑冲突文件，删除 <<<<<<< ======= >>>>>>> 标记
git add .
git commit -m "merge: 合并 main 分支，解决冲突"

# 6. 验证
npm run build  # 或项目对应的构建命令
npm test       # 运行测试

# 7. 推送
git push origin feature/xxx

# 8. 恢复暂存（如有）
git stash pop
```

### 方式二：Rebase（线性历史，需要 force push）

```bash
# 1-3 同上

# 4. 回到功能分支，变基
git checkout feature/xxx
git rebase main

# 5. 解决冲突（如有）
# 每次冲突后：
git add .
git rebase --continue
# 如果要放弃：git rebase --abort

# 6. 验证（同上）

# 7. 强制推送（⚠️ 注意：会覆盖远程分支）
git push origin feature/xxx --force-with-lease
```

## 冲突解决技巧

### 冲突文件标记

```
<<<<<<< HEAD (当前分支)
你的代码
=======
他人的代码
>>>>>>> main (目标分支)
```

### 解决方法

| 情况 | 操作 |
|------|------|
| 保留我的 | 删除对方代码和标记 |
| 保留对方的 | 删除我的代码和标记 |
| 两者都要 | 手动合并，删除标记 |
| 都不要 | 重写这部分代码 |

### 常用工具

```bash
# 使用 VS Code 解决
code .

# 使用 merge tool
git mergetool

# 查看冲突文件列表
git diff --name-only --diff-filter=U
```

## Checklist

### 合并前
- [ ] 当前分支工作已提交或 stash
- [ ] 已 fetch 最新远程代码
- [ ] 确认目标分支（main 还是 dev）

### 解决冲突时
- [ ] 理解两边代码的意图
- [ ] 所有 `<<<<<<<` 标记已删除
- [ ] 代码逻辑正确

### 合并后
- [ ] 编译通过
- [ ] 测试通过
- [ ] 功能正常
- [ ] 已推送到远程

## 常见问题

### Q: Merge 还是 Rebase？

| 场景 | 推荐 |
|------|------|
| 团队协作、公共分支 | Merge |
| 个人分支、想要干净历史 | Rebase |
| 不确定 | Merge（更安全） |

### Q: Rebase 后 push 被拒绝？

```bash
# 使用 --force-with-lease（比 -f 更安全）
git push --force-with-lease
```

### Q: 合并搞砸了怎么办？

```bash
# Merge 撤销
git merge --abort  # 合并过程中
git reset --hard HEAD~1  # 合并完成后

# Rebase 撤销
git rebase --abort  # 变基过程中
git reflog  # 找到之前的 commit，然后 reset
```

### Q: 如何预览冲突？

```bash
# 模拟合并，不实际执行
git merge --no-commit --no-ff main
git merge --abort  # 查看后取消
```

## Output Format

**当前分支**: `feature/xxx`
**目标分支**: `main`
**冲突文件**:
- `src/xxx.ts`
- `src/yyy.ts`

**解决方案**: [Merge / Rebase]
**验证状态**: ✅ 编译通过 / ❌ 有问题
**下一步**: [推送 / 继续修复]
