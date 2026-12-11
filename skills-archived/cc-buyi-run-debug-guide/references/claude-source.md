---
name: run-debug
description: Use when debugging code, encountering errors, or troubleshooting issues
---

# 运行调试

## Workflow
1. 复现问题
2. 定位范围
3. 查找根因
4. 验证修复

## 调试清单

### 第一步：信息收集
- [ ] 错误信息完整复制
- [ ] 复现步骤明确
- [ ] 环境信息（Node版本、浏览器等）

### 第二步：定位
- [ ] 是前端还是后端？
- [ ] 是代码逻辑还是环境问题？
- [ ] 最近改了什么？

### 第三步：排查
- [ ] 加 console.log / print 定位
- [ ] 检查网络请求
- [ ] 检查数据格式
- [ ] 检查依赖版本

### 第四步：验证
- [ ] 修复后复现测试
- [ ] 边界情况测试

## Output Format

**问题**: [描述]
**根因**: [原因]
**修复**: [方案]
**验证**: [如何确认修复]
