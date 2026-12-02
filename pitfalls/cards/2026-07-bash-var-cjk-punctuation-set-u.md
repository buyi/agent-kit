# bash 3.2：`$VAR` 后紧跟全角标点 + `set -u` → "VAR�: unbound variable"

## Symptoms
- 脚本在含中文的字符串插值处直接死：`./heal-harness.sh: line 66: APP�: unbound variable`
- 变量明明已赋值；报错变量名尾部带 `�`（replacement char）
- 只在 `set -u`（nounset）下暴露；不开 -u 时静默展开成空串 + 吞掉标点首字节（更隐蔽）

## Context
- 2026-07-03，`~/yongyue/new-mini-agent/heal-harness.sh` 给无头 agent 拼中文 prompt：
  `case 失败了。工作目录 = $APP。证据在 $run_dir（读 ...）。`
- macOS 自带 GNU bash 3.2.57（arm64-apple-darwin25），shebang `#!/usr/bin/env bash`

## Root cause
bash 3.2 按字节解析变量名，UTF-8 全角标点（`。` = E3 80 82、`（` 等）首字节被并入
变量名 → 实际查找的变量是 `APP\xE3`，`set -u` 下判 unbound 直接退出。

## Fix
变量后紧跟非 ASCII 字符时一律加花括号：

```bash
prompt="工作目录 = ${APP}。证据在 ${run_dir}（读 run.json）。"
```

## Verification
```bash
/usr/bin/env bash -uc 'APP=/tmp; echo "= $APP。x"'      # bash: APP�: unbound variable (exit 127)
/usr/bin/env bash -uc 'APP=/tmp; echo "= ${APP}。x"'    # = /tmp。x
```

## Prevention
- 中文/CJK 文案里做 shell 插值：**全部 `${VAR}` 花括号**，不要裸 `$VAR`
- 排查同类隐患：`grep -nP '\$[A-Za-z_][A-Za-z0-9_]*[^\x00-\x7F]' <script>`
- **grep 扫出的每一处都要修**：实测同脚本 L64/L83 两处，只修 L64 → 30 分钟后 L83
  `$loop）` 在 case PASS 播报处再炸一次，杀掉收尾阶段（教训：sweep 结果逐条清零再收工）
- 有 `set -u` 的脚本首次上线前先空跑一遍字符串拼接路径（本例 harness 从未真正跑到 fixer 步骤，写完 24h 后第一次实跑才炸）

## Keywords
bash 3.2, set -u, nounset, unbound variable, 全角标点, CJK, UTF-8 变量名, ${VAR} braces, macOS 自带 bash, heal-harness, 中文 prompt 拼接
