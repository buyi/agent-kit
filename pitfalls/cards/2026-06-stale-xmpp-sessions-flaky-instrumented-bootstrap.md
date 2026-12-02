# 陈旧 XMPP 会话/进程/daemon 堆积 → instrumented bootstrap 偶发崩越来越频（删旧建新）

## Symptom

反复跑同一个 androidTest 停泊夹具（每次连真服务端做 bootstrap）。一开始偶发崩（~40%，重试就过），跑得越多**崩得越频**，最后连试 3 次都崩、`Test run failed to complete. Instrumentation run failed due to Process crashed`（报告 `<failure>` 体空、无 Java FATAL，难抓栈）。

## Context

- 夹具 bootstrap：`initialize → switchToAccount(alice) → seedDemoData → client.start()` 连 MongooseIM（XMPP，固定 resource）。
- 多次跑后查服务端：`mongooseimctl session list` 攒到 **23 个会话**。

## Root Cause

崩在 bootstrap 早期、且越跑越频，根因是**陈旧状态堆积**：
- 上轮停泊/崩掉的测试进程**没干净退出**，其 XMPP 会话仍挂在服务端 → 新连接 resource 冲突 / SASL 异常 → 原生层崩（无 Java 栈，像被 kill）。
- gradle daemon 旧状态、设备上残留的测试进程也叠加。

`mongooseimctl session list` 数量持续涨 = 没人清旧会话的直接证据。

## Fix

**每次跑前"删旧建新"**（治本），别只靠重试：
```bash
adb shell am force-stop <testpkg>        # 杀上轮残留测试进程 → 关掉它挂在服务端的 XMPP 会话
( cd android && ./gradlew --stop )        # 收掉旧 gradle daemon
sleep 2                                    # 等会话在服务端释放
# bootstrap 整体重试次数也调高（3→5）兜偶发
```
应急（已攒一堆陈旧会话时）：`docker restart <mongoose>` 一次性清空服务端会话。

## Verification

清理后 `mongooseimctl session list` 回落；bootstrap 一次就停泊（不再连崩 3 次）。

## Prevention

任何"反复连真服务端做 bootstrap"的测试/脚本：跑前显式清上轮残留（force-stop 进程 + 停 daemon），不要依赖测试自己的 `@After`（崩/被杀时不执行）。固定 resource 的长连接尤其要保证旧会话被回收，否则 resource 冲突会随次数恶化。

## Keywords

instrumented test, bootstrap 偶发崩, Process crashed, 无 Java 栈, XMPP, MongooseIM, session list 堆积, resource 冲突, SmackSaslException, am force-stop, gradlew --stop, 删旧建新, 重试, docker restart, flaky
