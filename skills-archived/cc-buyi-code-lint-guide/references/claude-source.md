---
name: code-lint
description: Use when checking code quality, linting, or formatting before commit
---

# 代码检查

## 检查命令

| 类型 | 命令 |
|------|------|
| ESLint | `npx eslint .` |
| Prettier | `npx prettier --check .` |
| TypeScript | `npx tsc --noEmit` |
| Python | `ruff check .` 或 `flake8` |

## 自动修复

| 类型 | 命令 |
|------|------|
| ESLint | `npx eslint . --fix` |
| Prettier | `npx prettier --write .` |
| Python | `ruff check . --fix` |

## 提交前清单
- [ ] lint 通过
- [ ] 类型检查通过
- [ ] 格式化完成
- [ ] 无 console.log / print 调试代码

## Output Format

**检查结果**: ✅ 通过 / ❌ 有问题
**问题列表**: [如有]
**修复命令**: [如需要]
