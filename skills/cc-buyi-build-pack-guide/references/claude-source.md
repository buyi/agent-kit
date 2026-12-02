---
name: build-pack
description: Use when building, packaging, or preparing for deployment
---

# 打包构建

## 构建前检查
- [ ] 环境变量配置正确
- [ ] 依赖版本锁定 (lock file)
- [ ] 无未提交的代码

## 常见构建命令

| 场景 | 命令 |
|------|------|
| 前端开发 | `npm run dev` |
| 前端生产 | `npm run build` |
| Node.js | `npm run start` |
| Docker | `docker build -t app .` |
| Python | `pip install -e .` |

## 构建失败排查
1. 清除缓存：`rm -rf node_modules && npm install`
2. 检查 Node 版本：`node -v`
3. 查看详细日志：`npm run build --verbose`

## Output Format

**构建目标**: [dev/prod/docker]
**命令**: `[命令]`
**产物位置**: [路径]
**注意事项**: [如有]
