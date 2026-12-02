# adb shell 造 app-private fixture 的两个坑（printf 多行截断 / run-as sh -c 相对路径栽在 cwd `/`）

## Symptom

真机验证 Android crash SDK 的 `CrashStore.dedupeLoops()`（同签名墓碑收敛成 1 份）时，
出现「磁盘去重没生效」的假故障：

- 注入 3 份同签名循环墓碑 + 1 份独立墓碑后启动 app，磁盘上 `tombstone-loop-1/2/3.txt` 全都还在，没被收敛。
- 但 Robolectric 单测 `dedupeLoops collapses same-signature tombstones` 是绿的。
- 后来加轮询脚本查文件数，`loop_txt=0 loop_reported=0` 恒为 0，看起来文件「凭空消失」。

两个现象其实是**两个独立的 adb/shell 坑**，都不是 SDK 的问题。

## Context

- 设备：MIUI（Redmi，`model:M2104K10AC` chopin），`adb` 走 `~/Library/Android/sdk/platform-tools/adb`。
- 目标：把测试墓碑写进 app 私有目录 `files/native-crash/tombstones/`，只能经
  `run-as com.seedleap.loopitapp`。
- 造 fixture 的老写法：`adb shell` 里 `printf -- '--- section:base ---\ncrash_loop_sig=...\n...'`
  生成 `/data/local/tmp/nctmb-*.txt`，再 `run-as ... cp` 进 app 目录。
- 本机 shell 是 zsh。

## Root Cause

**坑 1：`printf` 多行内容经 `adb shell` 在第一个空格处被截断。**
`adb shell 'printf -- "a b\nc"'` 会经过「host 端 shell 解析 → adb 传输 → device 端 sh 再解析」两层。
带空格/`\n` 的字面量在这个链路里被拆词、`\n` 不被 device sh 的 printf 当转义，
结果 `/data/local/tmp/nctmb-loop-1.txt` 只写进了 **2 字节**（`--`，即 `--- section:base ---` 被空格切断后的头两个字符）。
→ 每份注入墓碑的 `crash_loop_sig` 都是空的。而 `dedupeLoops()` **按设计跳过空签名**
（空签名=普通独立崩溃，不参与合并），所以「没收敛」恰恰是正确行为——去重逻辑压根没被真正喂到数据。

**坑 2：`run-as PKG sh -c 'ls files/...'` 的相对路径基于 cwd `/`，不是 app home。**
`adb shell run-as PKG <cmd>` 直接跑命令时，工作目录是 app 数据目录（`/data/data/PKG`），
所以 `run-as PKG ls files/native-crash/tombstones` 能列出文件。
但一旦套 `run-as PKG sh -c '...'`，那个 `sh` 的 cwd 是 `/`（root），
`files/native-crash/tombstones/` 相对 `/` 不存在 → `ls` 静默返回空 → `grep -c` 恒 0。
轮询脚本的 `loop_txt=0` 就是这么来的，文件其实一直在。
同理 `run-as PKG sh -c 'rm -f files/...*'` 的 glob 也匹配不到，清理静默失败。

## Fix

**造 fixture：本地写文件 + `adb push`，绝不在 shell 里现拼多行。**
```bash
# 本地（Mac）写好带真实换行的 fixture
printf -- '--- section:base ---\ncrash_loop_sig=ISE@Foo#bar\ncrash_loop_count=3\n...' > /tmp/fix/tombstone-loop-3.txt
# push 到设备中转，再 run-as cp 进 app 私有目录（逐文件、字面路径）
adb push /tmp/fix/tombstone-loop-3.txt /data/local/tmp/ncfix-loop-3.txt
adb shell run-as PKG cp /data/local/tmp/ncfix-loop-3.txt files/native-crash/tombstones/tombstone-loop-3.txt
```

**读/删 app 私有文件：用 `run-as PKG <cmd>` 直连形式，别套 `sh -c` + 相对路径。**
```bash
adb shell run-as PKG ls -la files/native-crash/tombstones      # ✅ cwd=app home
# 需要 sh -c/glob 时，用 app home 的绝对路径：
adb shell run-as PKG sh -c 'cd files/native-crash/tombstones && rm -f tombstone-*.txt'  # 显式 cd
```

## Verification

改用 push+cp 注入后，on-device `cat` 确认 fixture 有 233 字节且 `crash_loop_sig=ISE@Foo#bar` 完整；
启动 app 后 `run-as PKG ls`（直连形式）确认：`tombstone-loop-1/2.txt` 已删、`tombstone-loop-3.txt`（count 最大）保留、独立 `solo-1.txt` 不动；
logcat 见 `reporting pending crashes {count: 2, groups: 2}` + `crash reported {crashId: loop-3, loopCount: 3}`。dedupeLoops 真机闭环。

## Prevention

- 下次 agent 造任何多行 fixture 进 Android 设备：**一律本地写文件 + `adb push`**，不要 `adb shell 'printf/echo 多行'`——host+device 双层 shell 会截断。判断「注入是否成功」先 `ls -la` 看**字节数**，别只看文件在不在。
- `run-as` 读写 app 私有文件优先用 `run-as PKG <cmd>` 直连（cwd 已是 app home）；一旦看到 `sh -c` + 相对路径返回空/删不掉，先怀疑 cwd 是 `/` 而非 home，改绝对路径或显式 `cd`。
- 排查「策略没生效」类真机故障：先确认**喂进去的数据本身是对的**（字节数、关键字段），再怀疑被测逻辑——本例 SDK 全程无辜，两轮都栽在注入侧。呼应「注释≠spec / 日志≠UI，先跑数据再定级」。

## Keywords

adb shell, adb push, run-as, printf 截断, 多行 fixture, cwd, sh -c 相对路径, MIUI, app private files, /data/local/tmp, dedupeLoops, native-crash, 假故障, 数据注入
