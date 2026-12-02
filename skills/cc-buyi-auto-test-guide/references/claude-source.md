---
name: auto-test
description: Use when writing tests, running tests, or checking test coverage
---

# 自动化测试

## 测试命令

| 框架 | 运行 | 覆盖率 |
|------|------|--------|
| Jest | `npm test` | `npm test -- --coverage` |
| Vitest | `npx vitest` | `npx vitest --coverage` |
| Pytest | `pytest` | `pytest --cov` |
| Playwright | `npx playwright test` | - |

## 写测试原则
1. 一个测试只测一件事
2. 测试名描述行为：`should_return_error_when_input_invalid`
3. 准备 → 执行 → 断言 (AAA 模式)

## 测试覆盖清单
- [ ] 正常路径
- [ ] 边界情况
- [ ] 错误处理
- [ ] 空值/null 处理

## Output Format

**测试类型**: [单元/集成/E2E]
**覆盖率**: [百分比]
**失败用例**: [如有]
**建议**: [如有]
