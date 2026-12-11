# Git 提交信息规范

## 目的
确保 Git 提交信息清晰、一致、有意义

## 何时使用
每次准备提交代码时，必须使用这个技能

> 完整 add + commit 工作流走 `/buyi:git-commit` slash command（交互式：状态汇总 → 提议 message → 等确认 → 执行）。本 skill 只是其中"信息规范"那一层。

## 规则

### 格式
```
<type>: <subject>

<body>
```

### Type 类型（必须）
- feat: 新功能
- fix: 修复 bug
- docs: 文档更新
- style: 代码格式（不影响功能）
- refactor: 重构
- test: 测试相关
- chore: 构建/工具相关

### Subject 主题（必须）
- 不超过 50 字符
- 用动词开头
- 不要句号
- 用中文或英文（统一）

### Body 正文（可选）
- 详细说明改动原因
- 如果修复 bug，说明如何重现

## 示例

✅ 好的提交：
```
feat: 添加用户登录功能

实现了邮箱和密码登录
添加了 JWT token 验证
```

❌ 坏的提交：
```
update
修改了一些东西
完成
```

## 检查清单
- [ ] Type 是否正确？
- [ ] Subject 是否清晰简洁？
- [ ] 如果是 fix，是否说明了问题？
