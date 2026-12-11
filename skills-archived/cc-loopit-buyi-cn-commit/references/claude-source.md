# 中国版提交命令

创建带 [CN] 前缀的 git commit，用于中国版开发。

## 执行步骤

### 1. 查看变更状态

```bash
git status
```

### 2. 查看具体改动

```bash
git diff
git diff --staged
```

### 3. 分析变更内容

根据变更内容，确定 commit 类型：
- 新功能 → `[CN] 添加 xxx`
- 修改功能 → `[CN] 修改 xxx`
- 移除功能 → `[CN] 移除 xxx`
- 修复问题 → `[CN] 修复 xxx`
- 重构代码 → `[CN] 重构 xxx`
- 样式调整 → `[CN] 调整 xxx 样式`
- 文案更新 → `[CN] 更新 xxx 文案`

### 4. 生成 commit message

格式要求：
```
[CN] 简短描述 (50字以内)

详细说明 (如有必要):
- 改动点 1
- 改动点 2

Co-Authored-By: Claude Opus 4.5 <noreply@anthropic.com>
```

### 5. 执行提交

```bash
git add <相关文件>
git commit -m "<message>"
```

## 示例 commit messages

```
[CN] 移除评论功能

- 删除 CommentService 和相关组件
- 清理 Feed Item 中的评论按钮
- 移除评论相关的 API 调用

Co-Authored-By: Claude Opus 4.5 <noreply@anthropic.com>
```

```
[CN] 添加中文文案支持

- 创建 src/constants/texts.ts 文案文件
- 替换登录页面硬编码文案

Co-Authored-By: Claude Opus 4.5 <noreply@anthropic.com>
```

## 注意事项

1. **不要**提交包含敏感信息的文件 (.env, credentials 等)
2. **不要**提交 node_modules 或其他忽略的文件
3. **确保**验证通过后再提交 (先运行 /verify)
4. commit message **必须**以 `[CN]` 开头
