# bash `$var` 紧跟多字节字符报 unbound + awk 处理 uiautomator dump 的 multibyte 崩

## Symptom

两个独立但同源（非 ASCII 字节）的 shell 坑，在驱动脚本里同时出现：

1. `set -u` 下：`script.sh: line 231: MONGOOSE�: unbound variable`——变量明明在前面赋过值。
2. awk 处理 `uiautomator dump` 输出：`awk: towc: multibyte conversion failure on: '�'`，脚本中断。

## Context

- bash 脚本 `set -uo pipefail`，含中文 echo。出错行形如 `echo "  - 已停 $MONGOOSE，等掉线..."`（`$MONGOOSE` 后**紧跟全角逗号 `，`**，UTF-8 `EF BC 8C`）。
- awk 在 `LC_ALL`/`LANG` 为 UTF-8 时，解析含**非 UTF-8 字节**的 uiautomator dump（消息正文/emoji/截断字节）会崩。

## Root Cause

1. `$MONGOOSE，`：bash 取变量名后紧跟多字节字符的首字节，某些 locale 下该字节被并进标识符 → 实际查的是 `MONGOOSE<坏字节>`，与 `MONGOOSE` 不是同一个名 → `set -u` 判未绑定。`"$MONGOOSE"`（后跟 ASCII `"`）则正常——所以同一变量有的行报错有的不报，极具迷惑性。
2. awk 默认按当前 locale 解释多字节；dump 里混入非法 UTF-8 字节序列 → `towc` 转换失败 → 整个 awk 退出。

## Fix

1. 变量一律用 **`${var}` 花括号界定**边界：`echo "已停 ${MONGOOSE}，等掉线"`、`docker start ${MONGOOSE}`。
2. 处理可能含坏字节的输入时给 awk 加 **`LC_ALL=C`**（按字节处理，不做多字节转换）：
   ```bash
   adb logcat -d | LC_ALL=C awk '...'
   tr '>' '\n' < dump.xml | grep ImageView | LC_ALL=C awk -F'[][,]' '...'
   ```

## Verification

```bash
bash -n script.sh                       # 语法
LC_ALL=C grep -c $'\xef\xbf\xbd' script.sh   # 替换字符 U+FFFD 计数应为 0
```
重跑脚本不再 `unbound variable` / `multibyte conversion failure`。

## Prevention

- 脚本里**所有** `$var` 后面可能跟非 ASCII 文案的，统一写 `${var}`。
- 任何 `awk` 处理外部二进制/UI dump/日志（可能非 UTF-8）的，前面加 `LC_ALL=C`。
- 中文文案尽量不要紧贴 `$var`；或干脆 echo 用 ASCII。

## Keywords

bash, set -u, unbound variable, 多字节, 全角逗号, ${var}, 花括号, awk, LC_ALL=C, towc multibyte conversion failure, uiautomator dump, locale, U+FFFD, 替换字符
