# 代码验证命令

运行完整的代码验证流程，确保代码质量。这是最重要的验证循环。

## 验证步骤

按顺序执行以下检查：

### 1. TypeScript 类型检查

```bash
npx tsc --noEmit
```

### 2. ESLint 检查

```bash
npm run lint
```

## 执行要求

1. **按顺序执行**上述两个命令
2. 如果有错误，**详细列出所有错误**
3. 对每个错误**提供修复建议**
4. **修复所有错误**后，重新运行验证确认通过
5. 验证通过后报告 "✅ 验证通过"

## 错误处理优先级

1. **TypeScript 错误** (必须修复)
   - 类型不匹配
   - 导入路径错误
   - 未定义变量

2. **ESLint 错误** (必须修复)
   - error 级别问题

3. **ESLint 警告** (建议修复)
   - warning 级别问题

## 常见错误快速修复

### Cannot find module '@/xxx'
→ 检查文件是否存在，路径是否正确

### Type 'xxx' is not assignable to type 'yyy'
→ 检查类型定义，添加类型转换或修正数据

### 'xxx' is defined but never used
→ 删除未使用的变量/导入，或添加 `_` 前缀

## 成功标准

```
✅ TypeScript: 0 errors
✅ ESLint: 0 errors
```
