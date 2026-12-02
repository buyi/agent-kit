---
name: claude-commands
description: "查找和使用本机 Claude Code 迁入的命令与 Skill，按原命令名查询 Codex 对应入口、来源和缺失依赖。用户说“Claude 那个命令”、给出 /buyi:、/opsx: 或插件命令时使用。"
---

# Claude 命令兼容目录

仅在用户手动选择或明确点名时使用。更新迁移目录时沿用已保存的触发方式。

先通过以下只读查询找到原命令和对应 Codex 入口：

```sh
python3 /Users/buyi/yongyue/skill/shared-skills/claude-commands/scripts/catalog.py list '<关键词或原命令>'
```

优先使用条目中已有的 Codex 原生入口。需要兼容入口时，读取对应 SKILL.md，
执行 `catalog.py check <入口名> --cwd <当前工作目录>`，再读取其来源快照。
`unsupported` 条目只能说明限制，不执行其中的 Claude 专属初始化或清理脚本。

完整映射与依赖状态见 [catalog.md](references/catalog.md)。
适配规则见 [runtime.md](references/runtime.md)。

重新扫描/更新是维护动作；只有用户请求更新迁移目录时才运行 `sync.py`。
普通调用不更新文件，也不自动连接插件、注册 hooks、发送消息或操作设备。
