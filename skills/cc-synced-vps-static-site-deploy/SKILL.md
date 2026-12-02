---
name: cc-synced-vps-static-site-deploy
description: Claude 命令 /synced:21f7bd10-1532-4939-a093-14d4e9383901_4c929cc9-e1e7-448c-b44f-709327cfefd0:vps-static-site-deploy 的 Codex 兼容入口。把一个静态站部署到自己的 DigitalOcean VPS（nginx）并挂到 Cloudflare 上，含无 SSH 时走 DO 网页控制台传文件、DNS/SSL、Search Console、Umami、Email Routing 的完整收尾。
---

# /synced:21f7bd10-1532-4939-a093-14d4e9383901_4c929cc9-e1e7-448c-b44f-709327cfefd0:vps-static-site-deploy → cc-synced-vps-static-site-deploy

1. 先执行只读检查：`python3 /Users/buyi/yongyue/skill/shared-skills/claude-commands/scripts/catalog.py check cc-synced-vps-static-site-deploy --cwd <当前工作目录>`。检查失败先解决来源/作用域问题，不执行原脚本。
2. 读取 [/Users/buyi/yongyue/skill/shared-skills/claude-commands/references/runtime.md](/Users/buyi/yongyue/skill/shared-skills/claude-commands/references/runtime.md)，按其工具映射、参数和失败处理规则解释来源。
4. 读取 [来源快照](references/claude-source.md)，按本轮用户请求执行。原文相对引用的起点是 `/Users/buyi/.claude/skills/synced/21f7bd10-1532-4939-a093-14d4e9383901_4c929cc9-e1e7-448c-b44f-709327cfefd0/vps-static-site-deploy`。

本入口只适配工作流文本。完整业务流程未在安装时执行；当前会话授权和仓库规则优先。
