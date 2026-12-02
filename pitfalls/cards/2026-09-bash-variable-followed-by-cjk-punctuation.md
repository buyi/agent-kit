# bash 里 `$var` 后面紧跟中文标点 → `unbound variable`（变量名被当成 `var（`）

## Symptom

```
guards/hooks/confine-writes.sh: line 9: root�: unbound variable
control/review.sh: line 23: mode�: unbound variable
```

`set -u` 下脚本直接退出；没有 `set -u` 时变量静默展开为空。同一天在两个脚本里各踩一次（2026-09-10，workflow 仓库）。

## Context

- macOS zsh 调 `bash`，脚本用 `set -euo pipefail`
- 触发写法：`"…允许 $root、$CARD_DIR…"`、`"审查模式：$mode（自 … 起）"`
- 中文顿号 `、`、全角括号 `（` 紧跟在 `$name` 之后

## Root cause

bash 在 UTF-8 locale 下解析 `$name` 时，把紧随其后的多字节字符的首字节也吞进了变量名（错误信息里的 `root�` 就是被截断的多字节字符）。ASCII 标点不会触发，所以平时写英文提示不会遇到。

## Fix

所有会被中文标点紧跟的变量一律写成 `${name}`：

```bash
"…允许 ${root}、${CARD_DIR}…"
"审查模式：${mode}（自 ${since:0:7} 起）"
```

## Verification

修改后 `bash -n` 通过，`echo '{…}' | guards/hooks/confine-writes.sh` 正确输出 BLOCKED 并 exit 2；`control/review.sh` 正常拼出 prompt。

## Prevention

- 写中文提示信息的 shell 脚本，变量统一 `${}` 包裹，不要依赖 `$name` 简写。
- hook / 裁判脚本上线前跑一次「已知应拒绝」样本，这类解析错误会在第一次拒绝时暴露（本次就是这样发现的）。

## Keywords

bash, unbound variable, 中文标点, 全角括号, 顿号, `${var}`, set -u, hook, UTF-8
