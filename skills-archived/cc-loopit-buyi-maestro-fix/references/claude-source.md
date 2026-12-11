---
description: 分析测试失败报告并自动修复代码问题
---

# /maestro-fix - 分析并修复测试失败

读取最新的测试失败报告，分析错误并自动修复。

## 执行步骤

### 1. 读取失败报告

```bash
# 读取最新报告
cat test/output/latest_report.md
```

如果没有报告，提示用户先运行 `/maestro-test`。

### 2. 读取截图

```
Read test/output/error_screen.png
```

查看截图中的错误信息，识别：
- 红屏错误类型（TypeError, ReferenceError 等）
- 错误消息
- 堆栈信息

### 3. 获取视图层级

```bash
cat test/output/hierarchy.json | head -200
```

查找：
- 当前显示的页面/组件
- 可见的错误文本
- 缺失的预期元素

### 4. 使用 maestro-testing 技能

应用 maestro-testing 技能进行分析：

1. **错误分类** - 确定错误类型
2. **定位代码** - 找到问题文件和行号
3. **生成修复** - 确定修复策略

### 5. 应用修复

使用 Edit 工具修改代码：

```
Edit {file_path}
old_string: {buggy_code}
new_string: {fixed_code}
```

### 6. 验证修复

```bash
maestro test test/flows/home_test.yaml
```

### 7. 输出报告

```markdown
## 修复报告

**错误类型**: {error_type}
**问题文件**: {file_path}:{line_number}
**修复状态**: ✅ 成功 / ❌ 需要进一步分析

### 问题描述
{error_description}

### 修复内容
```diff
- {old_code}
+ {new_code}
```

### 验证结果
{test_result}
```

## 错误处理

### 无法定位代码

如果错误堆栈不在项目代码中：

```markdown
## 无法自动修复

错误发生在外部依赖中，无法自动修复。

**错误位置**: node_modules/xxx/...

### 建议
1. 检查依赖版本是否正确
2. 查看依赖的 issue tracker
3. 考虑升级或降级依赖版本
```

### 修复后仍失败

```markdown
## 修复未解决问题

已应用修复但测试仍失败。

### 已尝试
{fix_description}

### 新错误
{new_error}

### 下一步
是否继续尝试其他修复方案？
```
